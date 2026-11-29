# Electronics Notes

_Drive circuitry for the low-current / low-voltage toroidal accelerator._

Mechanical side (ring size, friction, tube material, spin-up estimates) is in [design.md](design.md).
All numbers below are first-order estimates; coil values are placeholders until the FEMM coil
models give real L, R and force curves.

## System Overview

```mermaid
flowchart LR
    SRC["Power source<br/>V_oc, R_int, I_max"] --> BUS["DC bus<br/>bulk capacitor + TVS clamp"]
    BUS --> DRV["Coil drivers ×N<br/>(MOSFET switch stages)"]
    DRV --> COILS["Coils 1..N"]
    MCU["Controller"] -->|gate signals| DRV
    DRV -->|coil current sense| MCU
    SENS["Position sensing<br/>models: pre-coded timing<br/>device: optical gates"] --> MCU
    MCU --> LOCK["Lock actuator"]
```

## Power Source

### Abstract source model

For modeling, the source is an ideal voltage source with internal resistance and a current limit:

```
        R_int
  ┌────/\/\/\────●── V_bus = V_oc − I·R_int   (I ≤ I_max)
  │
 (+) V_oc
 (−)
  │
  └──────────────●── GND
```

| Parameter | Meaning |
|---|---|
| V_oc | open-circuit voltage (depends on state of charge) |
| R_int | internal resistance incl. wiring/BMS → voltage sag under load |
| I_max | max allowed current (cell rating, BMS limit, fuse) |

Both a battery and a supercapacitor bank fit this model, with different parameters:

| | 18650 pack (6S2P, P30B-class) | Supercapacitor bank |
|---|---|---|
| V_oc | 25.2 V full → ~18 V empty; nearly flat over one shot | falls during the shot: V = √(V₀² − 2E/C) |
| R_int | ~10–20 mΩ per cell (check datasheet) → ~45 mΩ for 6S2P, + ~15–30 mΩ wiring/BMS | ESR, ~10–30 mΩ per module |
| I_max | ~20 A/cell continuous (~40 A pack), ~35 A/cell bursts | very high; limited by wiring/switches |
| Energy | ~130 Wh (~480 kJ) | e.g. 16 V / 58 F ≈ 7 kJ |

### Power budget

The spin-up estimates in [design.md](design.md) use **mechanical** power delivered to the
projectile (50–100 W → ~55–85 m/s with a smooth plastic/epoxy bore; a shot takes ~1–2 s).
Electrical input is that divided by coil efficiency η — the main unknown, to come from FEMM:

| η (assumed) | Electrical power for 100 W at the ball |
|---|---|
| 10 % (typical hobby coilguns are 1–5 %) | ~1 kW |
| 30 % (motor-like, optimistic) | ~330 W |
| 50 % (very optimistic) | ~200 W |

The design is **power-limited, not energy-limited**: one shot is ~1.5 kJ at 1 kW for 1.5 s,
while a single 3 Ah 18650 cell stores ~39 kJ.

### Battery

Pack notation: **S** = cells in series (voltage adds), **P** = parallel strings (capacity and
current add). Li-ion 18650: 3.6 V nominal, 4.2 V full, ~3.0 V empty.

Baseline candidate: **6S2P of Molicel P30B** (or P28A) — 12 cells.

| | 6S2P |
|---|---|
| Voltage | ~22 V nominal (25.2 V full, ~18 V empty) |
| Capacity | 6 Ah, ~130 Wh (~480 kJ → ~250–300 shots at 1.5 kJ) |
| Power at 10 A/cell (20 A pack) | ~420 W |
| Power at 20 A/cell (40 A pack) | ~800 W |
| Short bursts at ~35 A/cell (70 A pack) | ~1.2 kW |
| Mass | ~0.56 kg cells, ~0.65 kg with BMS and wiring |
| Cost (ballpark, verify with seller) | ~$7/cell → ~$85 cells, ~$100 with BMS and strip; balance charger extra |

Delivered to the ball: ~40–80 W at η = 10 %, ~125–240 W at η = 30 %. Covers the 100 W target
at η ≳ 25 % (gentle) or ≳ 12–15 % (hard). If η comes out lower, add strings (6S3P, 6S4P) or a
supercapacitor buffer.

Why 6S rather than 3S: same power at half the current (1 kW ≈ 45 A at 22 V vs. ~90 A at 11 V),
so thinner wiring, cheaper switches, less I²R loss — while staying well under the ~60 V DC
extra-low-voltage limit, consistent with the low-voltage design intent. 6S is also common in
power tools/RC, so chargers, BMS boards and MOSFETs are easy to source.

### Peak-power buffer (option)

A shot lasts only 1–2 s, so a supercapacitor bank charged from a small battery between shots
can supply the peak; the battery then only covers the average power. Worth it if η turns out low.

## Coil Switching

The switch is an **N-channel MOSFET**. The harder part is turning a coil **off**.

### The turn-off problem

A coil carrying current I stores E = ½·L·I². Its current cannot stop instantly: if the MOSFET
just opens, the coil voltage spikes until something breaks down (usually the MOSFET). So every
coil needs a path for its current after switch-off, and the **voltage across the coil during
that decay sets how fast the field dies**:

  t_off ≈ L·I / V_decay

A slowly decaying field is not just a loss: if current is still flowing when the ball passes the
coil centre, the coil **pulls the ball back** (suck-back). So the decay should finish well within
one coil pitch:

| Speed | Time per coil pitch (R = 0.125 m, 8 coils, 98 mm pitch) |
|---|---|
| 20 m/s | 4.9 ms |
| 50 m/s | 2.0 ms |
| 85 m/s | 1.2 ms |

Example coil used below (placeholder; ~100 turns of 1 mm wire on the 11 mm bore, Wheeler
estimate): **L ≈ 100 µH, R ≈ 0.1 Ω, I = 20 A → E = 20 mJ per pulse.** Rise time at 22 V:
L·I/V ≈ 90 µs.

Note that with R ≈ 0.1 Ω a 22 V bus would push ~200 A if left on, so coil current must be
**regulated by chopping** (PWM between "on" and a freewheel state) — the driver needs a
freewheel state anyway.

Legend for the schematics: `▲` / `▼` is a diode, conducting in the arrow direction
(anode → cathode). `[Q]` is an N-MOSFET.

### Option A — freewheel diode (near short-circuit)

```
 V+ ───────────┬───────────────┐
               │               │
             Coil L            ▲ D1   (anode: drain, cathode: V+)
               │               │
               ├───────────────┘
               │ drain
  gate ──────►[Q1]   low-side N-MOSFET
               │ source
 GND ──────────┘
```

- Q1 on: coil sees +V_bus. Q1 off: current circulates coil → D1 → coil; coil sees only
  ~V_D + I·R ≈ 0.7 + 2 V.
- Can also be a second MOSFET instead of D1 (synchronous freewheel) — same behaviour, lower loss.
- **This is the slowest decay of all options**: t ≈ (L/R)·ln(1 + R·I/V_D) ≈ **1.35 ms** for the
  example coil — comparable to the 1.2–2 ms pitch time at speed → strong suck-back.
- Stored energy is burned in the coil and diode.
- Verdict: fine for **current hold** (chopping), bad as the **turn-off** path.

### Option B — clamped freewheel (dump into Zener / TVS)

```
 V+ ───────────┬───────────────┐
               │               │
               │          ┌────┴────┐
               │          │ Z1 clamp│  Zener (reverse-biased in this path) or TVS, V_z ≈ 30 V
               │          └────┬────┘
             Coil L            │
               │               ▲ D1   (blocks forward conduction while Q1 is on)
               │               │
               ├───────────────┘
               │ drain
  gate ──────►[Q1]   low-side N-MOSFET, V_DS rating ≥ V_bus + V_z (→ 60–80 V part)
               │ source
 GND ──────────┘
```

- Q1 off: coil sees −(V_z + V_D) ≈ −31 V → t_off ≈ L·I/V_z ≈ **65 µs**. Fast.
- Energy (20 mJ/pulse) becomes heat in Z1: at 50 m/s that is ~10 W total across 8 coils,
  ~17 W at 85 m/s. Z1 needs a heatsink or a resistor-based clamp.
- Chopping: the only freewheel path is the clamp, so current regulation burns energy each
  cycle — use it only if current naturally limits (higher-R coils) or with an extra
  freewheel switch.
- Verdict: **simplest fast option**, one MOSFET per coil, no high-side driver.

### Option C — asymmetric half-bridge (energy back to the bus)

The standard drive for **switched-reluctance motors**, which is effectively what this
accelerator is.

```
 V+ ───────┬─────────────────────────────┬──────
           │                             │
  gate1 ─►[Q1]  high side                ▲ D2   (anode: B, cathode: V+)
           │                             │
           A ─────────── Coil L ──────── B
           │                             │
           ▲ D1  (anode: GND,  gate2 ──►[Q2]  low side
           │      cathode: A)            │
           │                             │
 GND ──────┴─────────────────────────────┴──────
```

| Q1 | Q2 | Coil voltage | Use |
|---|---|---|---|
| on | on | +V_bus | build current |
| on | off | ≈ 0 (Q1 → coil → D2) | freewheel / current hold (chopping) |
| off | on | ≈ 0 (Q2 → D1 → coil) | freewheel / current hold (chopping) |
| off | off | −(V_bus + 2·V_D) via D1, D2 | fast turn-off, **energy returned to bus** |

- t_off ≈ L·I/V_bus ≈ **85 µs** at 22 V. Fast, and gets faster with a higher bus voltage.
- **No stabilizer needed for recuperation.** The returned energy just flows back into the bus
  bulk capacitor and the battery (a short charging pulse, harmless for Li-ion). Example: 20 mJ
  into 2200 µF at 22 V raises the bus by ΔV ≈ E/(C·V) ≈ 0.4 V. At 50–85 m/s this recovers the
  ~10–17 W that option B burns.
- The only extra safety item: if the battery is disconnected (BMS trip, fuse), returned energy has
  nowhere to go → a **bus TVS / brake clamp** is needed anyway.
- Cost: 2 MOSFETs + 2 diodes per coil, and a **high-side gate driver** for Q1 (a bootstrap
  half-bridge driver works if chopping uses the Q2 freewheel state, which keeps node A low and
  refreshes the bootstrap; otherwise an isolated/charge-pump driver).
- Verdict: **recommended** — fast turn-off, built-in current regulation, no wasted turn-off energy.

### Why C turns off faster than A

![Coil turn-off: option A vs option C](resources/coil_turnoff_a_vs_c.png)

([SVG](resources/coil_turnoff_a_vs_c.svg).) Both coils hold the same energy ½·L·I² at
switch-off. In A the current circulates through D1 and the coil has to push only ~2.7 V, so
dI/dt is small and the field lingers while the ball moves on (suck-back). In C both switches open
and the current is forced back into the bus through D1 and D2, so the coil has to push ~25 V:
~10× the voltage, ~10× faster decay, and the energy is recovered.

**General rule.** After switch-off the coil behaves like a current source: it keeps pushing its
current and develops whatever voltage the turn-off loop demands. The current falls at
dI/dt = −V/L, so

  t_off ≈ L·I / V_loop

— the higher the voltage the loop forces the coil to push against, the faster the field dies.
What sets V_loop per option:

| Option | What sets V_loop | V_loop (example) |
|---|---|---|
| A with a MOSFET instead of D1 | only I·R (coil + mΩ of MOSFET) | lower still → slowest |
| A | diode drop (~0.7 V, nearly constant) + coil's own I·R | 2.7 V at switch-off, falling to 0.7 V as I drops → long tail |
| B | Zener/TVS clamp | ~30 V, constant |
| C | bus voltage, held by bus capacitor + battery | ~22 V + 1.4 V, constant |

In A, the 2.7 V is mostly the winding's own resistance (20 A × 0.1 Ω = 2 V), not the diode; of
the 20 mJ, ~7 mJ heats the diode and ~13 mJ the coil.

Cost of a higher V_loop: the switch must withstand it (in B: V_bus + V_clamp; in C only V_bus,
since the diodes clamp to the rails), faster voltage swings (EMI, layout, insulation), and a
faster field change induces somewhat more eddy current in the ball. The same rule applies at
turn-on (rise time ≈ L·I / V_bus), so in C a higher bus voltage speeds up both edges — another
argument for 6S over 3S.

### Comparison (example coil: 100 µH, 0.1 Ω, 20 A, 22 V bus)

| | A: freewheel | B: clamp | C: asymmetric bridge |
|---|---|---|---|
| Parts per coil | 1 MOSFET + 1 diode | 1 MOSFET (60–80 V) + diode + clamp | 2 MOSFETs + 2 diodes + high-side driver |
| Turn-off time | ~1.35 ms (suck-back) | ~65 µs | ~85 µs |
| Turn-off energy | heat in coil/diode | heat in clamp (~10–17 W at speed) | back to the bus |
| Current regulation | yes (slow freewheel) | wasteful | yes (both freewheel states) |
| Complexity | lowest | low | medium |

Not considered for now: resonant (coil + capacitor) drives — more efficient in principle but
harder to time against a changing projectile speed.

Suggested path: model **C** as the baseline and **B** as the simple fallback; compare η in the
circuit/FEMM models before committing hardware.

### Gate drivers

An N-MOSFET turns on when its **gate is ~10 V above its source**.

- **Low side (Q2):** source is on GND, so the gate needs ~10 V relative to ground — a simple
  low-side driver chip. A driver is still needed instead of driving the gate straight from the
  MCU pin: 3.3 V and a few mA would switch the MOSFET slowly and only half-way (it heats up).
- **High side (Q1):** source is node A, which rises to ~V_bus (22 V) once Q1 conducts, so the
  gate must then sit at ~22 + 10 = 32 V — above anything the battery provides. A **high-side gate
  driver** generates a gate voltage that floats on top of the source.

```
 V+ (22 V) ─────┐
                │ drain
     gate ────[Q1]
                │ source  ← node A: ~0 V when off, ~22 V when on
              Coil
```

| Method | How it works | Notes |
|---|---|---|
| **Bootstrap** (most common) | A small capacitor charges to ~12 V while node A is low; when Q1 turns on it rides up with the source, like a 12 V battery sitting on node A | Cheap: one high/low driver IC + capacitor + diode. Can't hold Q1 on indefinitely (capacitor drains), but ms pulses are fine; node A goes low every lap, recharging it |
| **Charge pump** | Built-in voltage booster keeps the gate above V+ continuously | Can stay on indefinitely |
| **Isolated driver** | Isolated supply + signal isolator; whole gate circuit floats | Most flexible, most parts |
| **P-channel MOSFET** for Q1 | Turns on when the gate is pulled ~10 V *below* V+ — easy, no special driver | Simplest at 22 V, but higher on-resistance and cost for the same current |

## Controller and Driver Hardware

### MCU

An Arduino-style **STM32 board** (e.g. Nucleo or "Black Pill", STM32F4-class) is sufficient,
programmed with native timer/peripheral control rather than the Arduino library where timing matters:

- Per coil it outputs two 3.3 V logic signals (Q1 and Q2 gates) → 8 coils = 16 outputs;
  STM32F4 has enough timer channels. TIM1/TIM8 ("advanced" timers) are designed for driving
  MOSFET pairs.
- **Per-lap on/off timing** (ms scale) is slow enough for timer interrupts.
- **Current regulation (chopping)** at ~20–50 kHz must run in hardware: timer PWM, optionally
  combined with the built-in comparator on a current-sense signal for cycle-by-cycle limiting.

### Driver options (from simplest to most custom)

| Option | What it is | Notes |
|---|---|---|
| **Full H-bridge motor-driver module**, one per coil | Board with 4 MOSFETs and drivers, logic inputs | Contains option C: with switches off, the MOSFET body diodes act as D1 and D2; can even apply −V_bus actively. Check rating ≥ 30–40 V and coil current (20–40 A). Simplest for prototyping; 8 modules is bulky |
| **High/low gate-driver IC + 2 MOSFETs** per coil | e.g. IR2110- or UCC27211-class driver (examples, check datasheets) | Must have **independent HIN/LIN inputs** — option C needs both switches on at once. Avoid single-input half-bridge drivers (e.g. IR2104-class) which by design never turn both on |
| **Custom board** | Own MOSFETs, drivers, current sensing | Once the models settle coil current and timing |

Checks for any driver:
1. **3.3 V logic compatible** inputs (STM32 pins are 3.3 V).
2. **Voltage and current margin**: ≥ ~40 V for a 6S bus; above peak coil current.

**First hardware step:** STM32F4 board + an off-the-shelf H-bridge module on one or two coils, to
verify timing and turn-off behaviour before designing a proper board.

## Timing and Sensing

- **Models:** pre-coded timing — a schedule of (coil, t_on, t_off) per lap, or switching
  triggered from the simulated projectile position (an ideal sensor). Good enough to find
  coil and pulse parameters.
- **A fixed schedule is exact but brittle** (simulator finding). Any position-based switching
  can be written as a schedule of times, and replaying one reproduces its run to 6 digits.
  But it fits only the exact conditions it was computed for:
  - A ball that arrives late meets a switch-off that is early relative to it, gets less push,
    and arrives later still. With coils on long before the ball arrives, the error grows ~4×
    per pulse.
  - Same schedule, bus 22.0 → 21.9 V: exit speed 6.3 → 1.7 m/s; rolling resistance +3 %:
    6.3 → 2.6 m/s. With position-triggered switching (sensors): 6.29 and 6.31 m/s.
  - So the real device needs closed-loop timing. In the models, regenerate a schedule after
    every parameter change.
- **Sensor and MCU delays are not critical.** About 10 µs of gate latency is 0.1 mm at
  10 m/s. Each coil acts on a fresh measurement, so small delays do not compound the way a
  fixed schedule's errors do.
- **Real device:** optical gates per coil (LED + photodiode across the tube; the plastic/epoxy
  tube needs a window or slot). The controller computes speed from gate-to-gate time and
  schedules each coil's on/off, like a brushless motor controller.
- The lock release is triggered by the same controller when the exit condition is met.

## Things the Models Need to Answer

- Coil L, R and force vs. position → coil efficiency η vs. geometry, turns and pulse timing.
- Required current per coil (→ pack current, MOSFET and wire sizing).
- Turn-off timing vs. suck-back at each speed (does option C's ~85 µs suffice? does B's
  higher clamp voltage pay off?).
- Eddy-current losses in the steel ball and in any conductive parts near the coils
  (the tube itself should be non-conductive: plastic/epoxy).

## In the simulator

The shot simulator (`coilsim/`) models the pieces above: the abstract source (with state of
charge and a limit on recuperated current), the bus capacitor with an optional TVS or brake
clamp, options A / B / C including their freewheel paths for PWM current regulation, switch
delay, V_f(I), coil heating with the wire material's properties, and a stress check of peaks
against part ratings. The table of parameters, what is left out and a first example run
(`configs/ring8_realistic.json`) are in [femm.md](femm.md), section "Electronics model".

### Findings so far

From the example coil (2.85 Ω, 2.7 mH, 468 turns of 0.5 mm copper) on a 22 V bus, option C:

- **Demand is small at this stage.** Peak coil and battery current is ~7.5 A, and the average
  draw is 5–27 W (8-coil ring: 16 J in 0.6 s). The coil limits its own current through its
  resistance, so PWM is not needed for it. It becomes necessary for the low-resistance coils
  a stronger design needs (e.g. the 0.1 Ω example above). A 5 A limit cost ~20 % of the exit
  speed (10.5 → 8.5 m/s): less current, less force.
- **Recuperated energy is mostly reused by the next coil.** Each turn-off returns ~40 mJ
  (½·L·I²). With a 2.2 mF bus capacitor that raises the bus by only ~0.4 V, and the next coil
  draws it back out. So a battery or BMS that refuses charge is no problem at this pulse rate.
  With only 100 µF and no way back into the battery, one turn-off pushed the bus above 40 V.
  Sizing rule for one pulse's energy E without a return path:
  C ≥ 2·E / (V_max² − V_bus²), e.g. 40 mJ, 22 → 26 V: ≥ 0.42 mF. Otherwise fit a TVS or a
  brake chopper; both were simulated and hold the bus near their threshold.
- **Switch voltages match the analysis.** Off-state MOSFET voltage: A and C ≈ V_bus + V_D
  (22.9 V peak in the runs); B ≈ V_bus + V_z + V_D ≈ 52.7 V → a 60–80 V part, as above.
- **Switch delay** of ~1 µs is negligible. 100 µs makes the PWM current overshoot its band by
  more than 0.1 A.
- **At high current, bus voltage sets the speed limit** (grid search, design.md). A coil needs
  t ≈ L·I/V to build its current. At 40 A and 22 V that is ~0.8 ms for a 245-turn coil, while the
  projectile passes a coil in ~1.2 ms at 35 m/s. Going 22 → 36 V (10S, still below the ~60 V DC
  extra-low-voltage limit) took the best design from 33 to 41.9 m/s. The battery peak stays
  moderate (~24 A at 36 V with PWM at 40 A, one coil at a time). Running two coils at once at
  40 A each exceeded a 40 A battery limit and dragged the 10 mF bus down to ~6 V, so a design
  with overlapping coils needs a stronger source or a much larger buffer.
- **Coil heating.** The example coil holds ~57 g of copper, ~22 J/K. Short pulses warm it by
  ~0.1–0.3 °C per shot; a coil held on for ~1 s (the `*_long` runs) by ~8 °C. The resistance
  follows at +0.39 %/°C. Matters for repeated fire, and for aluminium wire (1.6× the
  resistance, a third of the mass).
