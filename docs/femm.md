# FEMM Modeling Notes

_How the FEMM models are set up: scripts, geometry, mesh, materials, boundary conditions,
exported results — and how they feed the time-domain simulation of a shot._

## What FEMM can and cannot do for us

FEMM solves **one static snapshot at a time**: given the geometry, the materials and the coil
currents, it returns fields, forces, flux linkage and inductance. For our magnetic problems it has
no time stepping, no motion and no circuit with switches.

| Need | Who does it |
|---|---|
| Field, force on the projectile, flux linkage at a given position and current | FEMM (magnetostatic, axisymmetric) |
| Coil current over time (source, MOSFETs, turn-off option A / B / C) | Our circuit ODE |
| Projectile motion, friction, air drag, lock | Our mechanics ODE |
| Timing (which coil is on when) | Our controller (pre-coded schedule first, see [electronics.md](electronics.md)) |
| Eddy currents in the ball, residual magnetization | Not in a magnetostatic solve — separate estimates (below) |

So **both** the mechanics **and** the time behaviour of the magnetics are ours. FEMM only supplies
the static magnetic characteristics.

## Correcting the first plan

The first draft of this note had the following ideas. Each one is followed by how it changes.

1. **"Step `dt` and solve FEMM at every step."**
   That is far too slow. One solve takes ~0.2–1 s under Wine. A shot takes 1–2 s with ~100 laps
   ([design.md](design.md)), and the turn-off is ~80 µs, so `dt` must be ≲ 5 µs. That makes
   ~10⁵–10⁶ steps, or days of FEMM time per shot.
   **Instead:** precompute **lookup tables** for one coil once (a few hundred to ~1000 solves,
   ~10–20 min). Then the shot simulation runs in plain Python in seconds. This is the standard
   method for switched-reluctance motors, which this machine is.

2. **"Magnetic interactions of turned-on and recuperating coils."**
   To FEMM a recuperating coil is just a coil carrying some current. The recuperation (options
   A / B / C) is a **circuit** behaviour: it sets how fast that current falls. It lives in the
   circuit ODE, not in the FEMM model. The table already covers any current, including the
   decaying one.

3. **"Residual magnetics" in the outer core or projectile.**
   The magnetostatic solver uses a single-valued B-H curve, so there is no hysteresis and no
   remanence. Choose magnetically soft materials so that this matters little:
   - outer core: soft iron, laminations or ferrite;
   - projectile: watch hardened bearing steel, which keeps some magnetization.
   Treat remanence as a known gap and check it on the bench.

4. **"Tube material properties like friction."**
   Friction is not a FEMM property. It is a **mechanics** parameter: C_rr, and the sliding μ for
   skid phases ([design.md](design.md)). Magnetically, the plastic or epoxy tube is just air
   (μr = 1, σ = 0). In FEMM it only fixes two radii:
   - the bore (ball clearance);
   - the coil inner radius (the tube outer radius).

5. **"Each object holds references to FEMM objects."**
   That works for the *builder* that draws a model, but not for the shot simulation. The
   simulation never touches FEMM, so it holds only state and table lookups. FEMM is reopened
   only to draw the occasional snapshot image (see Outputs).

6. **The ring geometry.**
   FEMM is 2D, planar or axisymmetric, and cannot model discrete coils on a ring. The working
   approximation is to **unroll the ring locally**. Model one coil as a straight axisymmetric
   solenoid, with the ball as a sphere on its axis. This is valid because:
   - the force comes from near the coil ends, where the tube is locally almost straight;
   - the ball stays within a few tenths of a millimetre of the coil axis (below).
   **A straight coil must fit over the curved tube.** Along the coil, the tube's outer wall
   bulges outward most at the coil's middle (R + r_t from the ring centre), and its inner wall
   curves inward most at the coil's ends (√((R − r_t)² − (L/2)²)). The coil bore must span both,
   so its axis sits midway between them, slightly inside the tube centreline, and

     r_in,min = [ (R + r_t) − √((R − r_t)² − (L/2)²) ] / 2   (+ clearance)

   with r_t the tube's *outer* radius. `config.validate` enforces this (`coilsim/ring.py:
   coil_fit`), with `tube.coil_clearance_mm` (default 0.2 mm) for the former and play.
   - 20 mm coil, r_t = 7.05 mm: 7.15 mm at R = 250 mm, 7.26 mm at R = 125 mm. The first
     configs had r_in = 7.05 mm (= r_t), which does not fit; they now use 7.5 mm.
   - 80 mm coil (the dense layout in [design.md](design.md)) at R = 125 mm: **10.5 mm**. Its
     middle sits ~6 mm off the chord, so long coils pay for the curve with a much wider bore
     and a weaker field on the ball.
   - The ball rides the tube's outer wall, so it is off the coil axis by up to 0.30 mm
     (R = 250 mm) or 0.41 mm (R = 125 mm) for the 20 mm coil; each run logs this. The FEMM model
     puts it on the axis.
   The planar model of radial force vs. offset ([design.md](design.md)) is a separate side
   study.

7. **Wire and coil electrical parameters.**
   FEMM can take a magnet-wire material (wire diameter), but it knows nothing about insulation
   build or winding packing. We compute those ourselves and give FEMM the turns count:
   - turns N from the winding window and the insulated wire OD (turns per layer × layers);
   - resistance R from the copper diameter and the total wire length.
   FEMM gives L and the force; we compare its DC resistance with ours as a check.

8. **The outer core is a conductor too.**
   A solid steel shell or end caps form a closed conductive loop around the coil, the same
   problem as a metal tube. It slows down turn-off with eddy currents, and the magnetostatic model
   will not show this. So use ferrite, laminations, or a shell slit lengthwise.

## Objects and parameters

All parameters live in plain data files (JSON). Both sides read the same files:
- the FEMM-side MicroPython (table building, snapshots);
- the native-Python simulator.

| Object | Parameters | Used by |
|---|---|---|
| **Wire** | copper Ø, insulated OD, resistivity (temperature) | coil builder, circuit |
| **Coil type** | geometry: inner radius (= tube outer), outer radius, length along the tube; winding: wire → N, R; outer core (below) | FEMM model, circuit |
| **Outer core** (optional, part of a coil type) | material (B-H curve), shell inner/outer radius, end caps yes/no + thickness, slit/laminated | FEMM model |
| **Coil instance** | which coil type; placement on the ring (start angle, or centre angle + arc length); winding polarity; driver channel | simulator, controller |
| **Projectile** | shape (ball Ø), material (B-H curve, σ for eddy estimate), mass | FEMM model, mechanics |
| **Tube** | inner radius (ball bore), outer radius (inner + wall), coil clearance; C_rr, sliding μ, air column on/off | coil-fit check, mechanics (FEMM sees only the coil bore) |
| **Ring / gun** | ring radius R, list of coil instances, lock angle, exit condition | mechanics, controller |
| **Electronics** | source V_oc / R_int / I_max, bus capacitor, MOSFET R_ds,on, diode V_f, turn-off option A/B/C (+ clamp V) | circuit |
| **Controller** | pre-coded on/off schedule (by time or by position), PWM current limit | circuit |
| **Run** | integrator tolerance / max `dt`, end time, output interval | simulator |

Only the **coil type** (with the projectile and the tube bore) goes into FEMM. Identical coils
share one type and so one set of tables. A coil instance only says where a coil of that type sits
and how it is wired and driven. Mixing types (for example a shorter coil next to the lock) needs
tables per type, and pair tables per pairing of neighbouring types.

`dt` belongs to the simulator, not to FEMM. Use an adaptive ODE integrator with a max step of
~1–2 µs during switching edges; fixed `dt` is the fallback.

## Pipeline

The code splits into two scripting parts:

1. **FEMM side** (MicroPython, runs inside FEMM): builds the single-coil and pair tables for a
   coil type, and renders field snapshots on request. It never steps through time.
2. **Native side** (Python):
   - **Wrapper:** loads the parameters and makes sure the tables exist for each coil type. Tables
     are cached under a hash of the coil type, projectile and bore parameters. A missing table is
     built by calling part 1. Then it runs the simulator.
   - **Simulator:** circuit, magnetics from the tables, mechanics, controller and lock, all in one
     coupled loop (current depends on λ(x), force on i and x, motion changes x). Runs the
     active-coil check and the energy ledger.
   - **Visualization:** reads the saved time series and produces plots and a ring animation with
     all debug data: currents, voltages, forces, losses, check flags. It can call part 1 for field
     images at chosen instants.

FEMM is called **before** a run (tables) and **after** it (snapshots), never during it.

```mermaid
flowchart LR
    P[params/*.json] --> W[Wrapper<br/>native Python]
    W -- table missing --> B[FEMM: table builder<br/>MicroPython]
    B --> T[(tables per coil type<br/>single: F,λ of x,i<br/>pair: F,λ₁,λ₂ of x,i₁,i₂)]
    T --> W
    W --> S[Simulator<br/>Python + numpy]
    S --> O[(time series + flags:<br/>s, v, i_k, V_k, F, V_bus, losses)]
    O --> N[Visualization: plots, ring animation]
    O -. chosen instants .-> R[FEMM: snapshot renderer<br/>MicroPython]
    R --> I[field images]
```

### 1. Coil table (FEMM, once per coil type)

- Axisymmetric model: coil + optional outer core + ball on axis + air, open boundary (`mi_makeABC`).
- Sweep:
  - ball position x from far before the coil to far after it, in steps of ~0.5 mm, finer near
    the ends;
  - current i from 0 to I_max, ~10–15 values.
  Move the ball with `mi_selectgroup` + `mi_movetranslate` rather than redrawing it.
- Per solve, record:
  - axial force on the ball (weighted stress tensor, `mo_blockintegral(19)`);
  - flux linkage λ (`mo_getcircuitproperties`).
- Output: a CSV table `x, i, F, λ`.
- One table serves every coil instance of this type. Coil k sees x = s − s_k, where s is the
  ball's arc position on the ring and s_k the coil's (polarity flips nothing here: a lone coil
  pulls an iron ball the same way for either current sign).
- Mutual coupling between neighbouring coils is ignored here. That holds only while coils are
  spaced well apart: with 8 coils evenly around R = 125 mm, ~98 mm apart, the neighbour's field
  at the ball is ~0.1 %.

### 1b. Two-coil table (dense spacing)

Forces from two coils do not simply add. In the linear case

F = ½·i₁²·dL₁/dx + ½·i₂²·dL₂/dx + **i₁·i₂·dM₁₂/dx**,

and the cross term is missing from single-coil tables. Saturation of the ball makes even this
formula inexact. The coils are also coupled as circuits through M₁₂: a coil switching off induces
a voltage in its neighbour. Rough size of the error (the field beyond a coil's end falls ~1/d³):

| Layout | Pitch | Cross-term error |
|---|---|---|
| 8 coils spread evenly | ~98 mm | negligible |
| ~24 coils | ~30 mm | ~5 %, matters |
| Coils nearly touching (dense variant in [design.md](design.md): long coils ~3° apart) | — | single-coil tables unusable; the ball at a junction feels coil k's exit end and coil k+1's entry end together |

- Same straight axisymmetric model, two coils at the real pitch, two circuits. Both coils' outer
  cores are included: they are part of the flux path between the neighbours.
- Sweep ball position from the centre of coil k to the centre of coil k+1 (plus margin) ×
  i₁ × i₂. Record F, λ₁, λ₂. That is ~60 × 10 × 10 ≈ 6000 solves, ~1–2 h, once per design.
  Every pair is identical, so one table serves all pairs.
- The simulator picks the pair nearest the ball. The two coils can carry any currents at
  once (both on, one decaying while the other ramps, PWM). Other coils still have their
  circuits tracked with self-inductance only, but their force on the ball is ignored.
  Getting i₁, i₂ back from λ₁, λ₂ is a two-variable Newton solve per step.
- **Winding polarity matters.** The cross term changes sign with the neighbours' relative
  polarity. Use the real winding direction, or include negative i₂ to compare both options.
- **Active-coil rule** (what the tables can represent): near the ball, at most two **adjacent**
  coils carry current, and they are the pair nearest the ball. Coils far from the ball may
  still be decaying; only their circuits matter. A third coil with current near the ball would
  need a three-coil table. Avoid it with timing: the previous coil's turn-off should finish
  before the next-but-one turns on.
- First check the size of the effect: compare the two-coil sweep with the sum of single-coil
  forces at the chosen pitch.

**As built** (`table.coupling: "pair"`; `coilsim/pair_table.py`, `femm_tables.get_pair_table`):
- **FEMM:** `coil_table.py` takes a `group` (K coils at a pitch, one circuit each, every current
  vector solved) and records the total force, every coil's flux linkage and the per-ball forces.
  The sweep covers positions up to the midpoint and is mirrored for the rest (the pair is
  symmetric: A ↔ B, chain reversed). It is split into chunks of positions that run as parallel
  FEMM instances; 4,494 solves for the chain/ferrite design took 7 min on 14.
- **Current grid in (σ, s):** σ = i_A + i_B up to twice the single table's top current, and
  s = i_B/σ. Normalised, λ_A/σ = L_A·(1 − s) + M·s is exactly linear in s for an unsaturated
  pair, so trilinear interpolation recovers self- and mutual inductance. F/σ² is exactly
  quadratic in s, so it is interpolated quadratically in s. (A first attempt in polar
  coordinates (ρ, θ) blurred the small mutual term into the large self term near the axes.)
  6 σ levels × 7 shares by default (`pair_n_sigma`, `pair_n_share`).
- **Simulator:** before each step it picks the neighbouring pair (same type, at the table's
  pitch) in which both coils carry current; if several, the one with the most current. Their
  circuits are solved together: J·di/dt = V − R·i − ∂λ/∂x·v, with J the 2×2 matrix ∂λ/∂i. The
  chain feels the pair table's force. All other coils keep the single-coil model. When the
  active pair changes, the stored energy differs slightly between the models (the neighbour's
  core); that difference is booked as `model_switch` so the energy ledger stays closed. It was
  ≤ 0.6 % of the input in the runs below.
- Tested against a synthetic pair with exact L_A, L_B, M: values, inductance matrix, force =
  ∂W′/∂x, mirroring; uncoupled pair = single-coil run; coupled start-up slope = J⁻¹·V; ledger
  closes. A real FEMM pair checks: an unpowered air-core neighbour leaves L unchanged, and M is
  positive and reciprocal.
- **Measured coupling** (1.0 mm wire, 8 mm build, ferrite shell + caps, 43.6 mm pitch): the
  mutual inductance is 2 µH with the chain far away (0.4 % of L = 494 µH). The shells keep each
  coil's flux to itself. With the chain between the coils, M is 17–34 µH (~5 %): its iron
  bridges them. Forces with both coils on are within ~10 % of the sum of two single coils.
- **Three coils** are not modelled. In the switch-on range that helps (−55 … −65 mm) no third
  coil carries current near the chain. Only the −87 mm setting has one (16 % of the time), and
  it is no faster.

### 2. Shot simulator (native Python)

State: arc position s, speed v, and for each coil its flux linkage λ_k, plus V_bus.

- **Circuit** for each coil:
  - dλ_k/dt = V_k − R·i_k, where i_k = i(x_k, λ_k) is found by inverting the table;
  - V_k depends on the switch state: bus voltage when on, −(V_bus + 2V_f) in option C turn-off,
    −V_f in A, −V_clamp in B.
  - Back-EMF (the projectile's motion changing λ) is included automatically because λ depends
    on x.
- **Bus:** source V_oc − R_int·I, the bus capacitor, and energy returned in option C.
- **Mechanics:**
  - m_eff·dv/dt = Σ F(x_k, i_k) − C_rr·m·v²/R − F_air(v);
  - m_eff = 7/5·m for a rolling ball.
  Skid after pulses comes later as a refinement.
- **Controller:** turns coils on and off from the pre-coded schedule; optical sensors come later.
- **Lock:** at the exit condition the run switches from the ring to the barrel and stops there.
- **Active-coil check**, every step: does any coil outside the nearest pair carry more than a
  small threshold current within the table's x range? It is checked during the run, not just on
  the schedule, because decay time depends on the circuit. A violation is flagged in the output
  (time, coils, currents), never silently ignored.
- **Energy ledger**, as a correctness check:
  energy from the source = KE + Joule loss + diode/clamp loss + friction + air + energy stored in
  the cap.

### 3. Outputs

- Time series (CSV or `.npz`):
  - s, v, lap number;
  - i_k and V_k per coil;
  - force on the ball, and which pair it came from;
  - V_bus;
  - the cumulative losses and the energy-ledger error;
  - check flags (active-coil violations, table range exceeded — a `range` event and
    `summary.table_range`).
- Plots and animation of the ring (ball position, which coils are on) in `coilsim/viz.py` and
  `coilsim/animation.py`, from the time series. This is cheap and works for every frame.
- Field images: only for a few chosen instants. Rebuild the axisymmetric model at that x and
  current, then save the density plot with `mo_showdensityplot` and `mo_savebitmap`. Not "every
  N steps" of the full run.

## Known gaps and how to cover them

| Gap | Effect | Plan |
|---|---|---|
| Eddy currents in the steel ball | drag and heating, more at high speed | **estimated** (2026-12-10): AC FEMM tables (`coil_table.py` with `freqs`, `femm_tables.get_eddy_table`), applied at the equivalent frequency of the ball's field change (`coilsim/eddy.py`, `projectile.eddy_currents`) |
| Eddy currents in the outer core | slower turn-off | avoid by design (ferrite, slit); a time-harmonic check if needed |
| Hysteresis / remanence | residual pull-back | soft materials; bench test |
| Ring curvature, off-axis ball | small force error | the planar side study gives the bound |
| Coil heating (R rises) | less current late in a shot | modelled: one temperature per coil, R(T), no cooling during a shot |

## Implementation (current state)

```
configs/*.json          shot configurations: coil types (with outer core), coil instances,
                        projectile, tube, ring, electronics, start, table sweep, run settings
femm/coil_table.py      MicroPython, inside FEMM: one coil type → single-coil sweep CSV
coilsim/                native Python:
  config.py               JSON → dataclasses + validation
  winding.py              turns, resistance (and Wheeler L as a check) from geometry + wire
  femm_tables.py          wrapper: table job, cache data/tables/<hash>/, runs FEMM when missing
  table.py                CoilTable: bilinear in F/i² and λ/i, mirrored half sweep, coenergy
  ring.py, mechanics.py   1D ring geometry; wall load, rolling resistance, air drag
  circuit.py              coil drive for options A / B / C, source with R_int and I_max
  simulator.py            coupled RK4 loop, schedule / position controller, lock, checks, ledger
  schedule.py             derive a schedule from a position run and write it into a config
  logs.py, viz.py         text log, records CSV, summary plot
  animation.py            ring animation (GIF / PNG frames), blitted and rendered in parallel
  api.py                  simulate(config, out_dir) — the one entry point
tests/                  pytest: every module, analytic cases, one real FEMM sweep
```

`simulate()` runs the whole chain: FEMM tables (or cache) → simulation → `log.txt` (state at
every logged instant plus events), `records.csv`, `summary.json`, `summary.png` and two
animations. Logging is every 0.1 ms while the run is *busy* (a coil recuperating, or on and within
reach of the ball) and every 1 ms otherwise.
- `shot_constant.gif`: every frame covers the same simulated time (5 ms), so the ball moves on
  screen as it really does.
- `shot_variable.gif`: 1 ms per frame while busy, 10–20 ms otherwise. This is
  slow motion around the pulses, so the ball seems to crawl near a coil and race between coils;
  that is the frame timing, not the physics. Each frame shows the simulated time it covers.

`--frames` also writes every frame of both as PNGs.

Rendering the animations used to be ~95 % of a run (~170 ms per frame against ~1 s for the
whole simulation). The static picture is now drawn once and each frame only redraws the ball,
coil colours, state text and cursors (blitting). Frames are rendered and colour-quantised in
parallel processes: ~13 ms per frame on 16 cores. Output matches the old renderer to within
GIF quantisation noise (≤ 0.01 % of pixels).

How the pieces described above are implemented today:
- The ball moving the coil in the FEMM model is done the other way round: the coil (with its
  outer core) moves and the ball stays on the axis, so the axis boundary is never torn.
- **Controller**, `controller` in the config. Every coil pass is a *pulse*. Modes:
  - `"pulses"`: fixed timings with one `{coil, on_ms, off_ms}` per pulse, so every pulse of
    every coil has its own times (overlaps allowed). Inline (`pulses`) or, for long shots with
    thousands of pulses, a CSV next to the config (`pulses_file`: `coil,on_ms,off_ms`).
    Internally turned into the same time → coils-on timeline as `"schedule"`, with steps
    landing exactly on every switching time.
  - `"planned"`: a rough speed-aware rule that picks each pulse's switch points from the
    speed at that moment. Coil k switches on at local x = on_x_mm − v·lead_on (not before
    `on_x_min_mm`) and off at off_x_mm − v·lead_off. The leads default to the coil's own
    current rise time L·I/V_bus and turn-off time (L·I/(V_bus + 2·V_D) for option C, via the
    clamp for B, the L/R decay for A), each times `on_lead_scale` / `off_lead_scale`; or set
    them in seconds. This stands in for what sensors plus an MCU would do, and is how fixed
    per-pulse timings are planned; exact optimisation of each pulse comes later.
  - `python -m coilsim.schedule --pulses configs/<name>.json` runs the config's planning mode
    (`position` or `planned`, kept as `derived_from`) and freezes every pulse into
    `<name>.pulses.csv` (exact times, so a replay reproduces the run).
  - Every run writes `pulses.csv`: per pulse the coil, lap, on / off time, the projectile's
    local x and speed at both moments, the current at switch-off, and when and where it
    reached zero.
  - `"schedule"`: pre-coded timing. A list of `{"t_ms": …, "on": [coil numbers]}`. From each
    time on, exactly the listed coils are on. Every other coil that was on switches off and
    recuperates (its current decays through the turn-off path). Integration steps land exactly
    on the entry times.
  - `"position"`: each coil's window `on_x_mm` … `off_x_mm` in its local x. These act as ideal
    sensors, with no speed-dependent advance.
  - `python -m coilsim.schedule configs/<name>.json` runs the position windows and writes their
    switching times into the config as a schedule. That is how the three configs got theirs.
    Schedule times are stored unrounded, so a replay takes exactly the same integration steps
    and reproduces the position run (all six configs match to 6 digits). See "Schedules are
    exact but brittle" below for why this matters.
  - The electronics model is described under "Electronics model" below.
- **Neighbouring coils:** single-coil tables by default; with `table.coupling: "pair"` two
  neighbours carrying current together are modelled with a two-coil table (section 1b). The
  active-coil check flags any coupling the model in use does not cover.
- **Energy ledger** uses W = i·λ − W′ from the table. It closes to ≲ 0.05 % on the FEMM tables,
  which also confirms that FEMM's stress-tensor force agrees with its flux linkage.
- Ball eddy currents (estimate, `projectile.eddy_currents`) and the sealed-ring air column
  (`tube.air_model: "column"`) exist since 2026-12-10, both off by default.
- Not yet: field snapshots, skid after pulses (only a bound, `summary.skid`).

### Electronics model

Everything below is in the config's `electronics` section (`coilsim/circuit.py`,
`coilsim/simulator.py`); defaults reproduce the simple model.

| Piece | Config | Model |
|---|---|---|
| Source | `v_oc`, `r_int`, `i_max` | V_oc − R_int·I, current limited to I_max |
| Recuperation limit | `i_sink_max` | max current the source takes back; 0 = a BMS that refuses charge |
| State of charge | `capacity_ah`, `v_oc_empty` | V_oc falls linearly with the charge drawn |
| Bus | `c_bus`, `bus_clamp` | capacitor; optional TVS (conducts above `v_on` through `r`) or brake chopper (resistor `r` switched in above `v_on`, out below `v_off`) |
| Current regulation | `i_limit`, `i_band` | PWM by hysteresis: on until i_limit + band/2, freewheel until i_limit − band/2. Freewheel path: A through D1, B through the clamp (wasteful), C through Q1 + D2 (≈ 0 V) |
| Switches | `r_on`, `switch_delay_s` | MOSFET resistance; every command (on, off, PWM) reaches the switch after the delay |
| Diodes | `v_diode`, `r_diode` | V_f = v_diode + r_diode·I |
| Coil heating | `wire.material` (`copper`, `aluminium`, or own properties) | one temperature per coil: C_th·dT/dt = R(T)·i², R(T) = R₂₀·(1 + α·(T − 20 °C)); conductor mass only, no cooling |
| Stress check | `ratings` | peaks of coil current, source current (both ways), bus voltage, MOSFET off-state voltage, coil temperature; each one over its rating is flagged |

The simulator lands its steps on every switching threshold (PWM band edges, zero current, brake
on/off, delayed commands), as it already did for schedule entries.

Left out on purpose: MOSFET switching transitions, diode reverse recovery, wiring inductance
and capacitor ESR (nanosecond–microsecond effects: voltage spikes and PCB layout, not the
ball's motion; a circuit simulator is the tool for those), skin and proximity effect.

`ring8_realistic` turns these on: a 6 Ah battery (V_oc 22 → 18 V), a BMS that takes no charge
back plus a brake chopper at 26 V, a 5 A PWM limit, a 1 µs switch delay, V_f(I) and part ratings.
- 8.5 m/s instead of 10.5: the 5 A limit (vs ~7.5 A unregulated) means less force. The current
  is flat-topped by chopping (1262 chops).
- The brake never fires. Each turn-off returns ~40 mJ, which lifts the 2.2 mF bus by only
  ~0.4 V, and the next coil draws it back out. The bus sits at 22.4 V between pulses.
- No rating exceeded: coil 5.1 A, MOSFET 23.1 V, coil temperature +0.1 °C.

**Projectile shapes.** The projectile is a rounded rod: radius, length, corner radius; a
sphere by default. FEMM draws that profile (quarter-circle corners, skipped when zero-length).
The sweep range grows by the rod's half-length, and sphere jobs keep their old cache keys. A
sphere rolls (`tube.c_rr`, +2/5 m spin inertia), a rod slides (`tube.mu_slide`, no spin). The
config check samples the rod's whole surface to make sure it fits the curved bore, and
reports the longest that would. Results: [design.md](design.md), "Simulation Results".

**Ball chains.** `projectile.count` balls in a row, `gap_mm` apart (in FEMM: one block per
ball, its own group; the CSV gets one force column per ball, front first, and mirroring maps
ball k at −x to ball n−1−k at +x). The simulator moves the chain as one rolling body. From
the per-ball forces and the common acceleration it computes the push at each contact, front to
back: P_k = P_(k−1) + m_ball·a − F_k + friction_k (+ drag on the front ball). Rubbing at the
contacts costs 2·μ_ball·ΣP_k (the surfaces slide at 2·v) and is in the energy ledger. A negative
P_k means the coils would pull the chain apart there; it is logged, timed and summarised.

**Spacers and cage.** With `spacer_radius_mm`, a smaller sphere sits between each pair of
main balls: FEMM draws it as one more element, and it rolls (+2/5 spin inertia) but carries no
wall friction (its load goes to the main balls). Each contact costs friction on its push and
on its pull:

| Construction | On the push | On the pull |
|---|---|---|
| free | 2·μ_ball (balls slide at 2·v) | can't pull: flagged as separation |
| spacers | c_rr_contact (rolling) | can't pull: flagged |
| cage | μ_cage (ball on the pocket web, slides at v) | μ_cage |
| spacers + cage | c_rr_contact | μ_cage |

A cage adds its own mass (no spin), sliding on the wall at `tube.mu_slide`. Separation counts
only pulls larger than 0.05 N (`CHAIN_TOL`). Smaller ones are friction-level drift: while
coasting, the main balls carry the wall friction but the spacers do not, so the rear ball lags
very slightly.

**Grid search** (`coilsim/sweep.py`). A spec names a base config and axes. An axis is a
dotted path with plain values, or a list of linked settings with a label; `*` addresses every
list element. Every combination is expanded into a config. The distinct coil tables are built
first, deduplicated by table hash, in parallel FEMM instances; then all runs go in parallel
processes without plots. `constraints` (min/max on result columns, e.g. `bus_min_v`,
`coupled_frac`) mark runs invalid, and invalid runs rank after all valid ones. Output:
`results.csv` / `.json`, plus the best valid run as `best.json`. The 768-run ring16_chain3
sweep took 12 min (12 tables) + 18 min (runs) on 14 workers.

**Parallel FEMM.** Each FEMM instance gets its own IPC port (derived from the process id), so
independent tables can be built at the same time; five chain tables took ~4 min instead of
~15.

`ring16_cover`: 16 coils over 8/9 of a 125 mm ring, tube 10 mm OD, 7.5 mm ball, 1.0 mm wire,
20 A PWM, 10 mF bus. Results and what they mean are in [design.md](design.md) ("Simulation
Results"). Simulator notes:
- FEMM table: 64 positions × 8 currents (to 25 A), 2.5 min. L = 0.448 mH (Wheeler 0.450 mH).
- 51 k steps, 11 s including both animations; 6295 PWM chops; energy ledger error ≤ 0.025 %.
- Building it exposed a table-grid bug: a sweep range that was not a whole number of steps
  (63.4 mm) left an uneven last step. The range is now rounded up to whole steps.

### First results (2026-11-29)

All three use the same short coil: 20 mm long, winding r = 7.5–15 mm (over a tube of inner /
outer radius 5.55 / 7.05 mm; 7.5 mm leaves room for the ring's curve, see item 6 above), 0.5 mm
wire → 468 turns, 2.85 Ω. FEMM gives L = 2.66 mH with the ball far away (Wheeler 2.64 mH) and
3.25 mH with the ball centred. The other settings: 22 V bus, option C, 5 g steel ball starting at rest,
on/off at x = −25 / −3 mm, exit after 5 laps.

| Config | Ring | Coils | Pulses | Ring speed at lock | Time | Efficiency (KE / source) |
|---|---|---|---|---|---|---|
| `toy2` | R = 0.25 m | 2 | 10 | 5.8 m/s | 1.98 s | 0.9 % |
| `ring4` | R = 0.25 m | 4 | 20 | 7.9 m/s | 1.55 s | 1.2 % |
| `ring8` | R = 0.125 m | 8 | 40 | 10.5 m/s | 0.61 s | 1.7 % |

What they show (sensible, not optimised):
- Each pulse adds less speed as the ball gets faster, because it spends less time in the coil.
- Almost all input energy goes into the coil's I²R. The coil is a slow, high-L/R design
  (τ ≈ 1 ms), and it is held on for the whole window, so the current flows long before and
  after the ball is in the strong-force region. This is the obvious target for tuning.
- With the fixed −3 mm switch-off, the current reaches zero 1–4 mm *past* the coil centre at
  the higher speeds (suck-back begins). A speed-dependent switch-off advance is needed.

**Long windows** (`*_long` configs). Each coil switches on just after the ball passes the
previous coil and stays on until 3 mm before its own centre, so a coil is on ~96–99 % of the
time (vs 4–24 % above):

| Config | Ring speed at lock | vs short window | Source energy | Efficiency |
|---|---|---|---|---|
| `toy2_long` | 6.1 m/s | +4 % | 314 J (vs 9.5 J) | 0.03 % |
| `ring4_long` | 8.6 m/s | +9 % | 239 J (vs 12.6 J) | 0.08 % |
| `ring8_long` | 12.3 m/s | +17 % | 81 J (vs 16.1 J) | 0.47 % |

- The ball meets a coil that is already at full current instead of one still ramping up, so
  each pulse pushes a bit harder. The coil does nothing useful while the ball is out of its
  reach (±55 mm), though. That time is pure I²R heat: 5–33× the energy for 4–17 % more speed
  (and the busiest coil of `toy2_long` warms by 7.7 °C in one shot).
  The denser the coils, the smaller the useless part, hence ring8 gains the most.

**Schedules are exact but brittle.** Any position-based switching can be written as a time
schedule (that is how all six configs get theirs), but a schedule fits only the exact conditions
it was computed for. With long windows the coil is at full current long before the ball arrives,
so only the switch-off moment matters: a ball that arrives late meets an early switch-off, gets
less push and arrives later still. A timing error therefore grows ~4× per pulse.
- (Numbers from before the coil bore was widened to 7.5 mm.) Rounding the stored times to
  0.1 µs turned `toy2_long` from 6.32 into 5.28 m/s (0.1 mm
  error at the 3rd switch-off, 144 mm by the 10th). Even 1e-12 s rounding changed the integrator's
  step pattern enough to show. So times are stored unrounded, and the replay is exact.
- Same `toy2_long` schedule, physics changed slightly: bus 22.0 → 21.9 V gives 1.66 m/s
  (position mode: 6.29); rolling resistance +3 % gives 2.55 m/s (position: 6.31).
- A smaller integration step does not help: the integration is already accurate, and the
  problem is any mismatch between the conditions a schedule was made for and the ones it runs
  in. After changing any parameter, regenerate the schedule (`python -m coilsim.schedule`).
- On real hardware the mismatches are much larger, which is the case for sensors there.

## Milestones

1. ✅ **Coil sanity.** One coil, no projectile: L from FEMM vs. Wheeler (as `examples/solenoid.py`
   does), and R and N from our wire calculation.
2. ✅ **Force table.** Add the ball and run the sweep. Check that F ≈ ½·i²·dL/dx in the linear
   (unsaturated) region, and look at F(x) for a few currents.
3. **Coil pair.** Two-coil sweep at the chosen pitch. Measure the cross term and M₁₂ against
   the single-coil sum, and compare the two winding polarities.
4. ✅ (synthetic table, in tests) **Single pass.** One coil, ball starting at rest or at a given speed, option A vs. C. This
   should reproduce the suck-back difference from [electronics.md](electronics.md). Spot-check
   one instant against a direct FEMM solve.
5. ✅ (first version: `toy2`, `ring4`, `ring8`) **Full ring.** All coils with the pre-coded schedule, friction and air drag. Compare the spin-up
   curve with the estimates in [design.md](design.md).
6. **Sweeps.** Coil length / turns / spacing, bus voltage and turn-off option vs. final speed and
   efficiency.
