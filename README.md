# Toroidal Coilgun

Design and modelling of a **toroidal, low-voltage, low-current coilgun**. A steel ball circulates
in a closed ring-shaped tube, and coils around the ring accelerate it over many laps instead of
one barrel-length burst. When it is fast enough, a lock opens and the ball leaves tangentially
into a barrel.

![Toroidal coilgun layout](docs/resources/toroid_layout.png)

The magnetics are solved with [FEMM](https://www.femm.info) (finite elements, run under Wine).
A native-Python simulator (`coilsim/`) uses FEMM's results to simulate a whole shot: coil
circuits, drive electronics, battery and ball mechanics.

## Current results

"Ring speed at lock" is the projectile's speed in the ring when it reaches the lock for the
last time. The lock and the barrel are not modelled yet, so muzzle speed is not known
([open-questions.md](docs/open-questions.md), C1).

Each config runs 5 laps from rest with a 5 g steel ball (1.7 g in `ring16_cover*`, an 8 g chain
in `ring16_chain3*`, a 12 g rod in `ring8_core_rod*`) and a 22 V bus (36 V where named)
(option C drive: energy recovered at turn-off).

| Config | Coils | Ring radius | Ring speed at lock | Time | Efficiency (ball KE / battery) |
|---|---|---|---|---|---|
| `toy2` | 2 | 250 mm | 5.8 m/s | 1.98 s | 0.90 % |
| `ring4` | 4 | 250 mm | 7.9 m/s | 1.55 s | 1.24 % |
| `ring8` | 8 | 125 mm | 10.5 m/s | 0.61 s | 1.72 % |
| `toy2_long` | 2 | 250 mm | 6.1 m/s | 1.95 s | 0.03 % |
| `ring4_long` | 4 | 250 mm | 8.6 m/s | 1.49 s | 0.08 % |
| `ring8_long` | 8 | 125 mm | 12.3 m/s | 0.57 s | 0.47 % |
| `ring8_realistic` | 8 | 125 mm | 8.5 m/s | 0.83 s | 1.30 % |
| `ring16_cover` | 16 | 125 mm | 18.6 m/s | 0.41 s | 0.54 % |
| `ring8_core` | 8 | 125 mm | 11.8 m/s | 0.50 s | 3.53 % |
| `ring16_cover_core` | 16 | 125 mm | 20.4 m/s | 0.39 s | 0.75 % |
| `ring16_cover_ferrite` | 16 | 125 mm | 20.3 m/s | 0.39 s | 0.74 % |
| `ring8_core_rod` (Ø10×20 rod, sliding μ 0.1) | 8 | 125 mm | 8.6 m/s | 0.50 s | 2.18 % |
| `ring8_core_rod_lowfric` (same, μ 0.01) | 8 | 125 mm | 16.3 m/s | 0.35 s | 13.42 % |
| `ring8_core_chain3` (3 balls, ideal rolling contacts) | 8 | 125 mm | 13.9 m/s | 0.45 s | 8.14 % |
| `ring8_core_chain3_cage` (3 balls + spacers + light cage) | 8 | 125 mm | 10.4 m/s | 0.64 s | 6.05 % |
| `ring16_chain3_fast` (chain Ø7.5, ferrite, 40 A PWM) | 16 | 125 mm | 36.4 m/s | 0.19 s | 6.20 % |
| `ring16_chain3_efficient` (chain Ø7.5, ferrite, 40 A PWM) | 16 | 125 mm | 35.1 m/s | 0.20 s | 9.30 % |
| `ring16_chain3_36v` (chain Ø7.5, ferrite, 40 A PWM, 36 V) | 16 | 125 mm | 41.9 m/s | 0.15 s | 10.44 % |
| **`ring16_chain3_36v_early`** (same, coils on early, pair-coupled model) | 16 | 125 mm | **49.6 m/s** | 0.14 s | 8.76 % |

- **Best 5-lap run: 49.6 m/s at 8.8 % efficiency** (`ring16_chain3_36v_early`). That is a chain of
  three Ø7.5 mm balls (spacers + light cage), 16 ferrite-shelled coils covering the ring, 40 A
  PWM and a 36 V bus, with each coil switched on early so its current is built up when the
  chain arrives. At speed the limit is how fast each coil's current can build up (L·I/V), so
  voltage and early switch-on matter as much as current. Neighbouring coils are modelled
  together with two-coil FEMM tables, and barely couple (ferrite shells). One coil at a time
  gives 41.9 m/s at 10.4 %. With 48 V and per-pulse timing, 3 s shots reach ~94–96 m/s (below).
- **The air-core, single-ball coils tested first were far too weak** for the 55–85 m/s target:
  0.05–0.7 W of mechanical power against the ~50–100 W the design estimates assume.
- **An outer core (iron, or ferrite, which works as well here) doubles the force at the same
  current**, but the ball's small size limits the gain (`*_core` configs).
- **Covering the ring with coils helps** (`ring16_cover`).
- **A rod-shaped projectile fills the coil**: 5–10× the ball's efficiency, but only if it can
  roll or slide almost without friction. Sliding on plastic (μ ≈ 0.1) loses more than the shape
  gains.
- **A chain of balls** (`projectile.count`) keeps rolling and fills the coil. Built with spacer
  balls between the main ones (contacts roll instead of rubbing) and a light cage (catches
  the occasional pull apart), it reaches ~2.3× the ball's efficiency and ~2.4× its exit energy.
  A plain chain rubs steel on steel under its own magnetic squeeze and does worse than one
  ball.
- **Timing on the real device needs sensors.** A fixed time schedule reproduces a simulated run
  exactly, but it falls apart when anything changes slightly.

**3 s shots, best timings** (sweep `configs/sweeps/ring16_timing.json`; 1.0 mm wire, 8 mm
build, ferrite, 40 A, two-coil model; summaries in `runs/<config>/`):

| Config | Projectile | Bus | Timing | v at 0.5 / 0.75 / 3 s |
|---|---|---|---|---|
| `ring16_ball_48v` | 1 ball Ø7.5 (1.7 g) | 48 V | fixed windows | 74.9 / 89.0 / **95.7 m/s** |
| `ring16_ball_36v_planned` | 1 ball Ø7.5 | 36 V | planned per pulse | 77.0 / 87.3 / 90.7 m/s |
| `ring16_chain3_48v` | chain3 + cage + spacers (8 g) | 48 V | fixed windows | 87.2 / 88.5 / 88.4 m/s |
| `ring16_chain3_48v_planned` | chain3 + cage + spacers | 48 V | planned per pulse | 89.1 / 93.0 / **93.7 m/s** |

- **Speed levels off within ~0.75 s** (93–100 % of the final speed). After that, wall
  friction and drag (∝ v²) eat what the capped coil current can give in a shorter and
  shorter pass. Efficiency at the plateau is 0.4–1.5 %.
- **A vertical ring changes nothing with position sensing**, but it shifts every pulse by
  0.2–1.1 ms, and replaying the horizontal pulse times on it ends at 5–11 m/s. Timing needs
  sensing (design.md, "Gravity: Vertical Ring").
- **The bore wall is over its strength:** peak contact pressure 127 MPa (ball) / 143 MPa
  (chain3) against ~100 MPa for epoxy; a Ø7.6 bore instead of Ø8 brings it to ~90–100 MPa
  (open-questions.md, C2).
- **The new physics costs 5–15 %, except for the fast ball** (2026-12-10; design.md, "Eddy
  Currents, Ball Material and Air"). With hardened 52100 balls, eddy currents and a sealed ring
  together the 3 s ball drops from 95.7 to 67.4 m/s, the chain from 93.7 to 85.5 m/s. The ball's
  loss is mostly the air column it drives round the sealed ring. Evacuating the ring to ~10 kPa
  more than recovers it (98.7 m/s).
- **Homing needs a sensor**: a sensorless walk of the coils cannot park the ball (nothing
  damps it), and a fixed schedule then fails from every start (design.md, "Homing").
- Next levers, roughly: less friction beats more power (v ∝ (V·I)^0.2 but ∝ friction^−0.4).
  See design.md, "Where More Speed Could Come From" and "TODO".

Details and the reasoning are in [docs/design.md](docs/design.md) ("Simulation Results").

## Repository layout

| Path | What |
|---|---|
| [`docs/`](docs/) | Design notes: [design.md](docs/design.md) (concept, friction, tube, geometry, results), [electronics.md](docs/electronics.md) (battery, coil drive options, controller), [femm.md](docs/femm.md) (modelling approach and simulator internals), [open-questions.md](docs/open-questions.md) (review of weaknesses and open questions, with responses) |
| [`femm/`](femm/) | FEMM under Wine: setup script, runner `run-py.py`, FEMM-side script [`coil_table.py`](femm/coil_table.py), examples, Markdown copies of the FEMM manuals ([femm/README.md](femm/README.md)) |
| [`coilsim/`](coilsim/) | The shot simulator (Python) |
| [`configs/`](configs/) | Shot configurations (JSON), one per scenario |
| [`tests/`](tests/) | pytest suite |
| `data/tables/` | Cache of FEMM coil tables (generated, not tracked) |
| [`scripts/`](scripts/) | Study scripts: `timing_long_shots.py` (3 s re-runs of a sweep's best timings), `gravity_twins.py` (horizontal vs vertical ring), `homing_study.py`, `effects_compare.py` (every config under the eddy / 52100 / air-column physics), `build_tables.py` (pre-build the FEMM tables, any material, with AC tables) |
| `runs/` | Simulation outputs (generated; small snapshots whitelisted in `.gitignore`: summaries, plots, pulse timings, sweep results) |

## Setup

**1. FEMM (only needed to build coil tables).** FEMM 5 is a Windows program run under Wine. You
need `wine` installed. Download the installer named in [femm/README.md](femm/README.md) into
`femm/`, then:

```bash
cd femm && ./setup-wine.sh
```

This creates a private Wine prefix and installs FEMM into `femm/femm5/` (generated, not tracked).
It is safe to re-run.

**2. Python environment.**

```bash
python3 -m venv .venv
```

```bash
.venv/bin/pip install -r requirements.txt
```

## Running

**Tests.** The full suite takes ~25 s and includes one real FEMM sweep. Use `-m "not femm"` to
skip it (no Wine needed):

```bash
.venv/bin/python -m pytest
```

```bash
.venv/bin/python -m pytest -m "not femm"
```

**A shot.** This runs one config end to end:

```bash
.venv/bin/python -m coilsim configs/ring16_cover.json
```

1. It builds the FEMM force / flux-linkage table for each coil type, or reads it from
   `data/tables/`. A new coil type takes ~2–3 min; a cached one is instant.
2. It simulates the shot: coil circuits, PWM, bus and battery, ball mechanics, lock.
3. It writes to `runs/<name>/`:

| File | Content |
|---|---|
| `log.txt` | Coil-type summary, peak stresses, then one line per logged instant ("at time t: mechanical state …, electrical state …") interleaved with events (coil on/off, current decayed, lap, lock opens, warning flags) |
| `records.csv` | The same data as columns: position, speed, forces, bus and battery, per-coil state / current / voltage / temperature, energy ledger |
| `summary.json` | Ring speed at the lock (`v_end`), efficiency, energy breakdown, peaks, exceeded ratings, the full config |
| `summary.png` | Speed, coil currents, forces, voltages, energy, coil temperatures over time |
| `shot_constant.gif` | Animation, equal simulated time per frame: the ball moves as fast as it really does |
| `shot_variable.gif` | Animation in slow motion around each pulse, faster while coasting; each frame shows its own Δt |

Options: `--out DIR` (another output directory), `--frames` (also every frame as PNG),
`--no-viz` (no plots, much faster).

**Coil timing.** Configs drive their coils from a time schedule (`controller.mode: "schedule"`).
To regenerate it from the coils' position windows (`on_x_mm` / `off_x_mm`), for example after
changing any parameter, run:

```bash
.venv/bin/python -m coilsim.schedule configs/ring16_cover.json
```

This rewrites the config's schedule in place; `--dry-run` only prints it. Or set
`"controller": {"mode": "position"}` to switch on positions directly (ideal sensors).

With `--pulses`, every pulse gets its own on / off time in `<config>.pulses.csv`
(`mode: "pulses"`), planned by the config's `position` or `planned` mode. `planned` moves each
pulse's switch points with the current speed (by the coil's rise / turn-off time). Every run
also writes `pulses.csv`: each pulse's times, the projectile's position and speed at
switch-on / off, and the current.

**Grid search.** A sweep spec (see [configs/sweeps/](configs/sweeps/)) names a base config and
axes of options. Each axis is either a path with plain values (`"electronics.i_limit": [10, 20,
40]`; `*` means every list element, e.g. `coils.*.off_x_mm`) or a list of linked settings. Every
combination is one run:

```bash
.venv/bin/python -m coilsim.sweep configs/sweeps/ring16_chain3.json
```

It builds the coil tables the runs need in parallel FEMM instances, runs everything in
parallel (no plots), prints the top results and writes `runs/sweeps/<name>/results.csv` plus
the winner as a runnable `best.json`.

**From Python.**

```python
from coilsim.api import simulate

res = simulate("configs/ring8.json", "runs/ring8")      # or a dict, or out_dir=None
print(res.summary["v_end"], res.summary["peaks"])
print("\n".join(res.lines[:20]))                         # the human-readable log
```

**FEMM directly.** Scripts run inside FEMM's own Python (MicroPython):

```bash
femm/run-py.py femm/examples/hello_mpy.py
```

## Writing a config

Copy one from `configs/` and edit it. Lengths in mm unless the key says otherwise; angles are
measured from the lock along the direction of travel. Each section, with its key fields:

| Section | Key fields |
|---|---|
| `coil_types` | `r_in_mm`, `r_out_mm`, `length_mm`; `wire` (`d_cu_mm`, `d_ins_mm`, `material`: `copper` / `aluminium` / own properties); optional `outer_core` |
| `coils` | one per coil: `type`, `angle_deg` (centre), `on_x_mm` / `off_x_mm` (position window relative to the coil centre, negative = before it) |
| `projectile` | `radius_mm`, `material` (FEMM library name, or `52100 hardened (approx)`: hardened bearing steel, `coilsim/materials.py`); `eddy_currents` (eddy currents in the balls from AC FEMM tables: drag, coil loss, weaker pull — `coilsim/eddy.py`); a rounded rod via `length_mm` and `corner_radius_mm` (defaults give a sphere; corner = radius gives a capsule, 0 a cylinder); optional `mass_g`. A sphere rolls, a rod slides (`tube.mu_slide`) and must fit the curved bore. Spheres can form a chain: `count`, `gap_mm` (magnetic gap), `mu_ball` (friction between touching balls), `spacer_radius_mm` (+ `c_rr_contact`), `contact`: `free` / `cage` (+ `mu_cage`, `cage_mass_g`) |
| `tube` | `inner_radius_mm`, `outer_radius_mm`, `coil_clearance_mm`, `c_rr` (rolling resistance), `mu_slide` (sliding friction for rods), `drag_cd`; wall material for the contact check: `wall_e_gpa`, `wall_poisson`, `wall_strength_mpa`; `mu_grip` (static friction that keeps a pushed ball rolling); `air_model`: `open` (the ball's own drag) or `column` (sealed ring: the ball is a leaky piston driving the air column), `air_pressure_kpa` (scales `air_density`; 0 = evacuated) |
| `ring` | `radius_m`, `exit_after_laps`, `orientation` (`horizontal` default, or `vertical`: gravity along the tube), `bottom_deg` (lowest point of a vertical ring) |
| `electronics` | `topology` (`A` / `B` / `C`, see [electronics.md](docs/electronics.md)), source `v_oc` / `r_int` / `i_max` / `i_sink_max` / `capacity_ah` / `v_oc_empty`, `c_bus`, `bus_clamp` (TVS or brake chopper), `r_on`, `v_diode` / `r_diode`, `switch_delay_s`, PWM `i_limit` / `i_band`, `ratings` |
| `start` | `angle_deg`, `v`, `coil_temp_c` |
| `controller` | `mode`: `position` (fixed windows), `planned` (each pulse's switch points moved by speed × lead: `planner`), `pulses` (fixed timings, one `{coil, on_ms, off_ms}` per pulse, inline or `pulses_file` CSV), `schedule` (`{"t_ms", "on": [coils]}` timeline); optional `homing` (`coil`, `step_ms`, `hold_ms`, `settle_ms`): walk the coils once round the ring before the shot, ending on `coil`; fixed timings start after it |
| `table` | FEMM sweep: `x_step_mm`, `n_currents`, `i_max`; `coupling`: `none` (single-coil tables) or `pair` (two-coil tables: neighbouring coils carrying current together are modelled with their mutual coupling; `pair_n_sigma`, `pair_n_share`) |
| `run` | `t_max_s`, logging and animation intervals, integrator limits |

Loading validates the config. One check is that every straight coil fits over the curved tube;
the error message gives the minimum bore. The full list of fields with defaults is in
[coilsim/config.py](coilsim/config.py).

## How it works

```mermaid
flowchart LR
    C[configs/*.json] --> W[coilsim wrapper]
    W -- table missing --> F[FEMM, femm/coil_table.py]
    F --> T[(data/tables: force and flux linkage of x, i)]
    T --> W
    W --> S[Simulator]
    S --> R[runs/: log, CSV, plots, GIFs]
```

- **FEMM solves only static snapshots.** For each coil type it sweeps ball position × coil
  current once (axisymmetric: the ring is unrolled locally around each coil) and records the
  force on the ball and the coil's flux linkage.
- **The simulator integrates everything in time.** It handles the coil circuits (drive
  options A / B / C, PWM, delays, heating), the bus and battery (internal resistance, state of
  charge, recuperation limit, clamp), the ball (rolling resistance, drag, laps, lock) and the
  controller. It checks itself with an energy ledger that closes to < 0.05 % on simple
  setups, < 1 % on the fast-switching chain runs.
- **Approximations:** neighbouring coils are coupled only through two-coil tables
  (`table.coupling: pair`), not three; coupling beyond that is flagged, with an error bar
  (`coupling_error`). Eddy currents in the ball are an estimate from AC FEMM solves
  (`projectile.eddy_currents`), not a transient solve; the projectile is on the coil axis.

The full design is in [docs/femm.md](docs/femm.md).
