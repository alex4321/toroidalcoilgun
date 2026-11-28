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
   - in a close-fitting bore the ball is off-axis by only ~0.2 mm.
   For short coils (~10–30 mm) the ring curvature hardly matters. A long coil (the dense
   variant in [design.md](design.md), ~36° ≈ 80 mm) is visibly curved: its middle sits ~6 mm
   off the chord, about one bore radius. The force near the ends is still fine. L from the
   straight model is expected to be off by a few percent; check it later.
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
| **Tube** | bore radius, outer radius; C_rr, sliding μ, air column on/off | FEMM (radii only), mechanics |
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
    W --> S[Simulator<br/>Python + numpy/scipy]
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
  - check flags (active-coil violations, table range exceeded).
- Plots and animation of the ring (ball position, which coils are on) in `notebooks/`, from the
  time series. This is cheap and works for every frame.
- Field images: only for a few chosen instants. Rebuild the axisymmetric model at that x and
  current, then save the density plot with `mo_showdensityplot` and `mo_savebitmap`. Not "every
  N steps" of the full run.

## Known gaps and how to cover them

| Gap | Effect | Plan |
|---|---|---|
| Eddy currents in the steel ball | drag and heating, more at high speed | estimate with a time-harmonic FEMM run at the equivalent pass frequency; later add a velocity-dependent drag term |
| Eddy currents in the outer core | slower turn-off | avoid by design (ferrite, slit); a time-harmonic check if needed |
| Hysteresis / remanence | residual pull-back | soft materials; bench test |
| Ring curvature, off-axis ball | small force error | the planar side study gives the bound |
| Coil heating (R rises) | less current late in a shot | R(T) from an energy-per-coil estimate; refine later |

## Suggested layout

```
params/                 shared JSON: wire, coil types (with outer core), projectile, tube,
                        ring (coil instances), electronics, controller, run
femm/coilgun/           MicroPython modules imported by FEMM scripts (geometry builders, materials)
femm/build_coil_table.py   coil type → data/tables/<hash>/single.csv, pair.csv
femm/render_snapshot.py    one state → field PNG
sim/                    native Python: wrapper (params, table cache, calls FEMM), tables
                        (load + interpolate/invert), circuit, mechanics, controller, checks,
                        run.py → data/runs/<name>.npz
notebooks/              visualization: plots, ring animation, parameter sweeps
```

The FEMM-side code stays MicroPython, per AGENTS.md. The simulator is native Python with numpy and
scipy, since it never runs inside FEMM. If we keep this, AGENTS.md and `requirements.txt` need that
line added.

## Milestones

1. **Coil sanity.** One coil, no projectile: L from FEMM vs. Wheeler (as `examples/solenoid.py`
   does), and R and N from our wire calculation.
2. **Force table.** Add the ball and run the sweep. Check that F ≈ ½·i²·dL/dx in the linear
   (unsaturated) region, and look at F(x) for a few currents.
3. **Coil pair.** Two-coil sweep at the chosen pitch. Measure the cross term and M₁₂ against
   the single-coil sum, and compare the two winding polarities.
4. **Single pass.** One coil, ball starting at rest or at a given speed, option A vs. C. This
   should reproduce the suck-back difference from [electronics.md](electronics.md). Spot-check
   one instant against a direct FEMM solve.
5. **Full ring.** All coils with the pre-coded schedule, friction and air drag. Compare the spin-up
   curve with the estimates in [design.md](design.md).
6. **Sweeps.** Coil length / turns / spacing, bus voltage and turn-off option vs. final speed and
   efficiency.
