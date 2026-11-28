# Design Notes

_Overview of the coilgun design: goals, constraints, key decisions._

## Typical Coilgun Construction

Normally coilgun is a linear accelerator. So we have "barrel", linearly composed set of coils and relatively short time frame to accelerate the projectile.

Which
- Implies the need to spend quite a much energy over short time frame, complicating electronics
- Implies the need to make said transfer highly effective because of time frame

## Toroid Coilgun Idea

Here I think about construction more similar to "normal" non-linear electric motor. Like we have toroidal accelerator, a bunch of coils around it, and make it accelerate the projectile over longer time frame. Maybe like 10-20 turnovers for instance instead of 1 linear.

![Toroidal coilgun layout](resources/toroid_layout.png)

([SVG](resources/toroid_layout.svg).)
The coil count (8) and spacing are schematic — details may change.

**Lock behaviour.** The lock sits over the barrel mouth and is **normally closed**: it completes
the outer wall of the toroid, so the projectile keeps circulating while the coils accelerate it.
When the exit condition is met (e.g. target speed reached, projectile at the right phase),
the lock opens; with the outer wall gone, the projectile continues tangentially into the barrel.

Which intuitively (we will make models to check) imply

**Pros**
- Longer time to accelerate even if with lower efficiency
- Simpler electronics (we don't have to make everything impulse, so we can for instance use like a battery of, for instance 20A / 10V 18650s - just for instance)

**Cons**
- More complicated mechanics
    - Projectile should end up in toroid somehow
    - Lock preventing it from leaving for barrel too early - or need to have enough magnetism in nearby coils to prevent it from leaving unless certain condition
- Less effectiveness - most of the centrifuge acceleation would probably be spent on friction and other reactions against torroid walls.

## Rough Numbers (first-order estimates, to be checked by models)

Assumptions for the examples: horizontal ring (gravity ignored), ring radius R = 0.125 m,
projectile mass m = 5 g. These are placeholders, not decided values.

### Centripetal load on the outer wall

The outer wall has to supply F = m·v²/R continuously:

| v | F = m·v²/R | Lap time |
|---|---|---|
| 5 m/s | 1 N | 157 ms |
| 20 m/s | 16 N | 39 ms |
| 50 m/s | 100 N | 16 ms |

Halving R doubles the wall load at a given speed and halves the lap time (so the coil switching
frequency doubles too).

### Friction loss per turn is independent of ring size

With friction coefficient μ (sliding μ, or rolling-resistance coefficient C_rr for a rolling
ball — both give a drag force μ·N), the work lost per lap is
μ·(m·v²/R)·2πR = 2πμ·m·v², i.e. a fraction **4πμ of the kinetic energy per lap** —
R cancels out, so ring size does not change the per-lap loss.

Typical values for a steel ball (handbook ranges; vary with finish, hardness, speed, ball size):

| μ | Contact | Loss per lap (fraction of KE) |
|---|---|---|
| ~0.5 | steel on steel, dry sliding | ~630 % |
| ~0.1 | sliding on greased steel or PTFE / UHMW-PE | ~126 % |
| ~0.02 | rolling on soft or rough plastic (PTFE, UHMW-PE, 3D-printed layers) | ~25 % |
| ~0.002–0.005 | rolling in a smooth close-fitting bore of epoxy, POM, PC or PEEK (estimate) | ~2.5–6 % |
| ~0.005 | rolling on aluminium / mild steel | ~6 % |
| ~0.0015 | rolling on hardened steel (bearing-like race) | ~2 % |

Friction power is P = μ·m·v³/R, so with a fixed mechanical input power P the speed saturates at
v_max = (P·R / (μ·m))^(1/3) — a smaller ring lowers v_max as R^(1/3)
(R = 0.125 m gives ~0.79× the speed of R = 0.25 m):

| μ | v_max at 50 W | v_max at 100 W |
|---|---|---|
| 0.5 | 14 m/s | 17 m/s |
| 0.1 | 23 m/s | 29 m/s |
| 0.02 | 40 m/s | 50 m/s |
| 0.005 | 63 m/s | 79 m/s |
| 0.0015 | 94 m/s | 119 m/s |

(Air drag and eddy-current losses in the projectile are ignored here; they only lower v_max.)

Takeaway: plain sliding friction on the outer wall is likely the dominant loss and caps the speed
well below what the coils could otherwise give. A **rolling projectile (steel ball)** or a very
low-friction wall is probably required. Note a rolling ball also stores 2/7 of its kinetic energy
as rotation, which does not help the exit velocity.

Steel-ball caveats:
- Coils pull through the ball's centre (no torque), so each pulse makes it skid until friction
  spins it back up; that slip is lost at the sliding μ. Long, gentle pulses (fits the low-current
  idea) keep this small.
- Wall load is 16–100 N at 20–50 m/s on a tiny Hertzian contact; plastic will dent/groove, raising
  C_rr. A metal (ideally hardened) outer race is likely needed.
- Gravity (0.05 N on 5 g) is negligible at speed; the ball rides on the outer wall's equator.

### Can magnetism alone keep the projectile in the toroid?

Probably not as the main mechanism:
- The required force is continuous (see table above), but drive coils are pulsed.
- A ferromagnetic slug is pulled toward stronger field; inside a solenoid the field is usually
  stronger near the windings, so a radially offset slug tends to be pushed further toward the
  wall — radial force from a passive static field is destabilizing, not centring.
- At low current, several newtons of steady lateral force is a lot to ask.

So the working assumption is: **the outer wall carries the centripetal load, coils only drive the
projectile along the ring**, and the lock is mechanical. Magnetic holding at the lock could still
help as a supplement (e.g. a coil just upstream of the mouth that pulls inward), but that needs
quantitative models.

### Modeling notes

- FEMM planar model of a section through one coil, with the projectile swept radially off-centre,
  gives lateral force vs. offset → compare with m·v²/R.
- FEMM axisymmetric models cannot represent a radially offset projectile, and an axisymmetric
  model about the ring axis only describes a uniform toroidal winding, not discrete coils.
  Exact discrete-coil geometry needs 3D tools beyond FEMM.
## Tube Material

### Why not metal

A conductive tube is a **shorted turn** inside every coil: it absorbs pulse energy as eddy-current
heat and opposes the field change in the bore. A ferromagnetic (steel) tube is worse — it also
shunts the flux through the wall instead of the bore. What matters most is a conductor forming a
**closed loop around the bore**; a thin, narrow, segmented strip only on the outer wall is far less
harmful (fallback option: ~0.1–0.2 mm Ti-6Al-4V, ~100× less conductive than copper; avoid 304
stainless, which turns slightly magnetic when cold-worked).

So the working choice is a **non-conductive body: plastic or epoxy**, optionally with an alumina
or glass running strip set into the outer wall where the ball runs.

### Contact stress and rolling resistance

Setup: 5 g steel ball (Ø10.7 mm) in a close-fitting Ø11.1 mm bore, R = 0.125 m. The conforming
bore spreads the contact into a long narrow ellipse across the tube (like a bearing groove),
cutting peak pressure ~2.5× vs. a flat wall.

| Material | Peak Hertz pressure at 20 / 40 m/s | Verdict | C_rr, hysteresis only |
|---|---|---|---|
| Epoxy (cast) | 45 / 72 MPa | OK (compressive strength ~100–130 MPa) | 0.0001–0.0007 |
| Epoxy + ~50 vol% alumina | 96 / 152 MPa | OK, better wear | 0.0001–0.0002 |
| POM (acetal) | 45 / 72 MPa | OK | 0.0001–0.0007 |
| PC | 39 / 62 MPa | OK | 0.0001–0.0004 |
| PEEK | 53 / 85 MPa | OK, best overall (also heat) | ~0.0001–0.0002 |
| PMMA | 48 / 75 MPa | OK, higher damping | 0.0007–0.0023 |
| Nylon | 41 / 65 MPa | Marginal, absorbs moisture | 0.0005–0.0025 |
| UHMW-PE | 20 / 32 MPa | Borderline, creeps/grooves | 0.001–0.0035 |
| PTFE | 15 / 23 MPa | No, grooves | 0.0013–0.004 |

Hysteresis C_rr ≈ (3/16)·α·b/r (Tabor), with loss fraction α ≈ 3·tanδ from ballpark room-temperature
tanδ values — a floor, not a prediction. On top of it:
- **Differential (Heathcote) slip** across the wide contact in a conforming bore: ~0.001–0.003 dry,
  ~¼ of that lubricated.
- Surface roughness, debris, skid after each coil pulse — needs testing.

Realistic estimate for a smooth epoxy / POM / PC / PEEK bore: **C_rr ≈ 0.002–0.005.**

Filled epoxy rules:
- Fillers must be **non-conductive**: alumina, silica, glass microspheres. No carbon fibre,
  graphite or metal powder; avoid SiC (conductivity varies widely).
- Filler adds hardness and wear resistance, not smoothness: cast against a polished mould so the
  ball runs on a smooth resin skin.

### Spin-up with plastic/epoxy bore

Mechanical power P into the ball, thrust capped at 2 N, rolling loss C_rr·m·v²/R, plus air drag:

| P | C_rr | Air column | v_max | Time to ~v_max | Laps |
|---|---|---|---|---|---|
| 50 W | 0.002 | no / yes | 86 / 67 m/s | 2.5 / 1.6 s | 249 / 127 |
| 50 W | 0.005 | no / yes | 63 / 56 m/s | 1.4 / 1.1 s | 103 / 74 |
| 100 W | 0.002 | no / yes | 108 / 85 m/s | 2.1 / 1.4 s | 263 / 139 |
| 100 W | 0.005 | no / yes | 79 / 71 m/s | 1.2 / 1.0 s | 109 / 80 |

Many more laps (~70–250) than the original 10–20 guess, but still a 1–2 s shot.
At 85 m/s the wall load reaches ~290 N; epoxy peak pressure is then ~120 MPa — the limit to watch.

**Air column:** in a closed close-fitting ring the ball can't push air past itself, so it drags the
whole air column around (turbulent pipe-flow loss): ~0.9 W at 20 m/s, ~6 W at 40 m/s — comparable
to rolling friction at speed. Venting or partially evacuating the ring recovers some speed.

### Heating

Rolling loss per shot is ~50–100 J into a ~3 mm wide track. Heat penetrates only ~0.5 mm into
plastic in 1–2 s, so the track surface can rise by tens of K per shot (part goes into the ball).
Fine for single shots; rapid fire approaches the softening point of ordinary epoxies (Tg
~60–120 °C) — use high-Tg epoxy or PEEK if repeat rate matters.

### Lubrication

- Helps mostly in the **skid phases** after each coil pulse (sliding μ ~0.3 → ~0.08).
- **Grease is a problem at speed**: it is flung onto the outer wall — exactly where the ball runs —
  and the ball ploughs through it.
- Better: a very thin oil film, or a self-lubricating material (PTFE-filled POM or PTFE-filled
  epoxy). Avoid graphite or metal-loaded lubricants (conductive).

### Recommendation

Smooth cast epoxy bore (alumina-filled for wear) or a PEEK / POM bore, close-fitting to the ball;
optional alumina or glass running strip on the outer wall. Expect ~55–85 m/s at 50–100 W into the
ball, limited more by air drag and track heating than by friction. Lubrication optional — thin
film at most.

## Electrical Considerations

### Power budget

The spin-up estimates above use **mechanical** power delivered to the projectile
(50–100 W gives roughly 55–85 m/s with a smooth plastic/epoxy bore, C_rr ≈ 0.002–0.005,
including air-column drag; a shot takes ~1–2 s and ~70–250 laps).
Electrical input is that divided by coil efficiency η, which is the main unknown and must
come from the FEMM coil models:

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
buffer (below).

Why 6S rather than 3S: same power at half the current (1 kW ≈ 45 A at 22 V vs. ~90 A at 11 V),
so thinner wiring, cheaper switches, less I²R loss — while staying well under the ~60 V DC
extra-low-voltage limit, consistent with the low-voltage design intent. 6S is also common in
power tools/RC, so chargers, BMS boards and MOSFETs are easy to source.

### Peak-power buffer (option)

A shot lasts only 1–2 s, so a supercapacitor bank charged from a small battery between shots
can supply the peak. Example: a 16 V / 58 F module stores ½·C·V² ≈ 7 kJ (several shots).
The battery then only needs to cover the average power. Worth it if η turns out low.

### Coil drive

- Lap time is 16–40 ms at 20–50 m/s (R = 0.125 m); with 8 coils, each coil fires every lap, so
  pulse widths are on the order of a few ms down to ~1 ms near top speed. Coil inductance
  (L/R time constant) must allow current to rise and fall within that window — a key FEMM output.
- Switching per coil: MOSFET (low-side or half-bridge) with a freewheel/recovery path for the
  coil's stored energy; recovering it back to the bus rather than dumping it in a diode raises η.
- Timing must track projectile position/speed (sensors such as optical gates or Hall/inductive
  pickup per coil, or back-EMF sensing), like a brushless motor controller.
- The lock release is triggered by the same controller when the exit condition is met.

### Things the models need to answer

- Coil efficiency η vs. coil geometry, turns, and pulse timing at each speed.
- Required current per coil (→ pack current, MOSFET and wire sizing).
- Eddy-current losses in the steel ball and in any conductive parts near the coils
  (the tube itself should be non-conductive: plastic/epoxy).
