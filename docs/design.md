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

**Dense variant.** The same 8 coils, but each one long (~36° of arc, ~80 mm along the tube
centreline), so together they cover the whole ring except the lock zone. Neighbouring coils sit
~3° apart and their fields overlap, so the models need the two-coil table (see [femm.md](femm.md))
rather than single-coil forces added together.

![Toroidal coilgun layout, dense variant](resources/toroid_layout_dense.png)

([SVG](resources/toroid_layout_dense.svg).)

Caveat, to be checked with the FEMM force table: covering the ring does not by itself mean pushing
all the time. The force on a ferromagnetic ball is F = ½·i²·dL/dx, which is non-zero only where the
field changes along the tube. That is near a coil's **ends**, roughly within one coil radius of
them. Deep inside a long coil the field is uniform, so the ball coasts.
- **Longer coils** give the same number of push zones: one entry per coil, 8 per lap. They also
  have higher L, so more stored energy to handle at each switch-off, and more copper resistance.
- **Their upside:** each coil can be switched off anywhere in its uniform middle, before the ball
  nears its far end. That gives far more time for turn-off than short coils, so the turn-off
  speed matters much less.
- **To push for most of the lap,** the ring needs **more push zones**: many shorter coils at a
  pitch of ~2–3 ball diameters, ~25–30 mm, which means roughly 25–30 coils on this ring.
- **A straight long coil needs a much wider bore.** The curved tube has to pass through it: an
  80 mm straight coil on R = 125 mm needs an inner radius of ~10.5 mm (+ clearance) around a tube
  of outer radius 7.05 mm, against ~7.3 mm for a 20 mm coil (formula in
  [femm.md](femm.md), item 6). A wider bore means a weaker field on the ball. The way around it
  is to wind the long coil directly onto the curved tube, as a segment of a toroidal winding;
  the straight FEMM model then only approximates it.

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

## Coils on the Curved Tube

The tube has a real wall: inner radius (the bore the ball runs in) and outer radius. The
simulator's example uses 5.55 / 7.05 mm for the 10.7 mm ball. A straight coil has to fit over
this *curved* tube. Along the coil, the tube's outer wall bulges outward most at the coil's
middle, and its inner wall curves inward most at the coil's ends. The coil bore must span both:

  r_bore ≥ [ (R + r_t) − √((R − r_t)² − (L/2)²) ] / 2 + clearance

with R the ring radius, r_t the tube's outer radius and L the coil length. The coil axis then
sits slightly inside the tube centreline.

| Coil length | R = 250 mm | R = 125 mm |
|---|---|---|
| 20 mm | 7.15 mm | 7.26 mm |
| 80 mm (dense layout above) | — | 10.5 mm |

(r_t = 7.05 mm, before clearance; the simulator adds 0.2 mm for the former and play.)

- Short coils lose almost nothing: 0.1–0.2 mm on top of the tube.
- Long straight coils need a much wider bore and so give a weaker field on the ball. A long coil
  should instead be wound directly on the curved tube, as a segment of a toroidal winding.
- The ball rides the outer wall, so it runs up to 0.3–0.4 mm off a 20 mm coil's axis. The FEMM
  model puts it on the axis.

## Simulation Results (first runs, 2026-11-29)

From the shot simulator (`coilsim/`, details in [femm.md](femm.md)). All runs use one deliberately
simple, untuned coil: 20 mm long, 468 turns of 0.5 mm copper, 2.85 Ω, 2.7 mH, no outer core. Other
settings: 22 V, option C, 5 g steel ball from rest, 5 laps, coils on only while the ball is near
(−25 … −3 mm from the coil centre).

| Config | Ring | Coils | Exit speed | Time | Efficiency |
|---|---|---|---|---|---|
| `toy2` | R = 250 mm | 2 | 5.8 m/s | 2.0 s | 0.9 % |
| `ring4` | R = 250 mm | 4 | 7.9 m/s | 1.6 s | 1.2 % |
| `ring8` | R = 125 mm | 8 | 10.5 m/s | 0.6 s | 1.7 % |

What this says about the design:
- **The air-core coils tested so far are far too weak for the target.** The ball receives only
  ~0.05–0.5 W of mechanical
  power, against the 50–100 W assumed in "Spin-up" above. Hence 6–12 m/s instead of 55–85 m/s.
  Peak force is ~1.4 N at the ~7.5 A these runs reach, and only within about ±10 mm of each
  coil's entry. The next design
  step is a stronger coil (more ampere-turns, lower resistance, an outer core) together with a
  higher current, which needs PWM current regulation.
- **More coils, more speed.** Each coil gives one push per lap, and each pulse adds less speed as
  the ball gets faster, because it spends less time in the coil.
- **Almost all energy is copper heat.** The coil's L/R ≈ 1 ms, comparable to a whole pulse, so
  most of the current flows while the force is small. Faster coils (lower L/R) or a higher
  voltage would help.
- **Keeping a coil on while the ball is far away is waste.** Windows covering almost the whole
  lap (`*_long` configs) give +4–17 % speed for 5–33× the energy. Power coils only near the ball.
- **The switch-off point needs to move with speed.** A fixed −3 mm switch-off leaves current
  flowing 1–4 mm past the centre at higher speeds, so suck-back starts.
- **Covering the ring helps** (`ring16_cover`): R = 125 mm; tube 10 mm OD (8 mm bore) with a
  7.5 mm, 1.7 g ball; 16 coils of 1.0 mm wire (42 mm long, 0.37 Ω) over 8/9 of the ring with a
  40° gap at the lock; PWM at 20 A; 10 mF bus. Result: **18.6 m/s in 0.41 s** (vs 10.5 m/s for
  `ring8`), still gaining ~2 m/s per lap.
  - Mechanical power 0.74 W; efficiency 0.54 % (56 J in, 48 J of it copper heat).
  - The bus never rises: each coil's turn-off current flows straight into the next coil,
    already on.
  - Battery peak only 8.4 A: PWM duty is ~34 % and the 10 mF capacitor covers the ripple.
  - Peak force is only ~0.4 N at 20 A. The small ball fills little of the 12.4 mm coil bore,
    which the curve forces on a 42 mm coil.
  - Turn-off takes ~0.35 ms, ~6.5 mm at 18 m/s, so the last pulses' current dies 3.7 mm past
    the centre: suck-back again.
  - Neighbours carry current together for 1 % of the time (coupling not modelled). The ball
    runs up to 1.2 mm off the coil axis, so the axisymmetric FEMM model is rougher here.
- **What sets the push: work per pass, W = ½·I²·ΔL.** At constant current, one coil can give
  the projectile at most ½·I² times ΔL, the rise of the coil's inductance as the projectile
  moves in. ΔL is how much the projectile changes the coil, and peak force alone does not
  predict it. The ball changes the coil little:
  - ΔL/L = 22 % in `ring8` (ball radius 0.7 of the coil bore);
  - only 6.6 % in `ring16_cover` (0.6 of the bore, and a long 42 mm coil).
  To push harder: more current (W ∝ I²), and a projectile that fills more of the coil.
- **Outer cores** (`ring8_core`, `ring16_cover_core`, `ring16_cover_ferrite`): shell plus 2 mm
  end caps down to the coil bore.

  | | Peak force, same current | ΔL/L | Exit speed | Efficiency |
  |---|---|---|---|---|
  | `ring8` → `ring8_core` (iron) | ×2.6 | 22 → 27 % | 10.5 → 11.8 m/s | 1.7 → 3.5 % |
  | `ring16_cover` → `_core` (iron) | ×2.0 | 6.6 → 7.9 % | 18.6 → 20.4 m/s | 0.54 → 0.75 % |
  | `ring16_cover` → `_ferrite` | ×2.0 | 6.6 → 7.7 % | 18.6 → 20.3 m/s | 0.54 → 0.74 % |

  - The core roughly doubles the force, but speed gains only 10–12 % at the original timing.
    In `ring16_cover` the ball's share of the inductance hardly grows, so work per pass rises
    only 32 %. In `ring8` the work per pass doubles, but the core's higher inductance (L/R
    1.8 ms vs 1.1 ms) leaves the current short of full when the ball arrives.
  - Switching on earlier fixes that: at −45 / −60 mm `ring8_core` reaches 14.5 / 15.3 m/s, vs
    12.0 / 12.2 m/s for the air-core coil (+25 %). The best switch-off point stays at −1 to −3 mm.
  - **Ferrite ≈ iron here.** It stays below its ~0.35–0.4 T saturation at 20 A in a 2 mm shell,
    and it does not conduct, so it has none of the eddy-current penalty a solid iron core
    would have (not modelled). That makes ferrite the practical choice.
  - Costs: higher inductance means slower turn-off (0.66 → 0.89 ms in `ring8`), so the current
    dies up to 6.8 mm past the coil centre. End caps need room between neighbouring coils.
- **Projectile shape: a rod fills the coil, but it slides.** On the `ring8_core` coils (switch-on
  at −45 mm, best switch-off per shape), steel rods of Ø10 mm instead of the Ø10.7 mm ball:

  | Shape | Mass | Work per pass at 7 A | μ = 0.1 (sliding, plastic) | μ = 0.01 | μ = 0.003 |
  |---|---|---|---|---|---|
  | ball Ø10.7 (rolls, c_rr 0.003) | 5.0 g | 26 mJ | — | — | 14.5 m/s, 2.6 % |
  | capsule Ø10×20 | 10.3 g | 106 mJ | 8.6 m/s, 1.7 % | 16.1 m/s, 10.5 % | 17.8 m/s, 13.4 % |
  | capsule Ø10×30 | 16.4 g | 241 mJ | 8.4 m/s, 2.9 % | 15.6 m/s, 17.5 % | 17.2 m/s, 22.4 % |
  | cylinder Ø10×20 (1 mm corners) | 12.2 g | 156 mJ | 8.7 m/s, 2.2 % | 16.3 m/s, 13.4 % | 17.9 m/s, 17.1 % |
  | cylinder Ø10×30 (1 mm corners) | 18.4 g | 285 mJ | 8.3 m/s, 3.3 % | 15.4 m/s, 19.6 % | 16.9 m/s, 25.0 % |

  - Magnetically a rod is far better. It fills the coil (the longest raises the coil's
    inductance 3.3× when centred, the ball 1.3×), so work per pass is 4–11× the ball's.
    Efficiency is 5–10× and exit energy ~5×: the Ø10×30 cylinder leaves with 2.6 J against the
    ball's 0.53 J. Exit speed rises less (+15–23 %) because the rod is 2–4× heavier.
  - **Sliding friction wipes that out.** At μ = 0.1 every rod ends near 8.5 m/s, below the
    ball. The wall load m·v²/R grows with speed, and a rod also has more mass.
  - So the shape only pays off with rolling-like support on the wall: small wheels or captive
    balls on the rod, or a chain of balls (below).
  - A straight rod must fit the curved bore: in the 11.1 mm bore on R = 125 mm, a Ø10 mm
    capsule can be up to 43 mm long, a Ø10 mm cylinder with 1 mm corners 36 mm, a Ø9 mm
    capsule 55 mm.
  - Rods want an earlier switch-off (−6 mm instead of −3 mm): a long rod's force profile is wider.
  - Reproducible: `ring8_core_rod` (μ 0.1) and `ring8_core_rod_lowfric` (μ 0.01).
- **Ball chain ("coil-shotgun")**: N Ø10.7 mm balls in a row (0.05 mm magnetic gap), each
  rolling, on the `ring8_core` coils. FEMM gives the force on each ball. The simulator moves
  the chain as one body, computes the push at each ball-to-ball contact, and flags any contact
  that would be pulled apart.

  | Projectile | Work per pass at 7 A | μ between balls 0.1 (steel on steel) | μ ≈ 0 (rolling contacts) |
  |---|---|---|---|
  | 1 ball | 26 mJ | 14.5 m/s, 2.6 %, 0.53 J | — |
  | 2 balls (10 g) | 74 mJ | 10.3 m/s, 2.1 % | 15.1 m/s, 6.8 %, 1.15 J |
  | 3 balls (15 g) | 103 mJ | 7.4 m/s, 1.2 % | 13.9 m/s, 8.1 %, 1.45 J |
  | 4 balls (20 g) | — | jams at the start | 12.3 m/s, 7.4 %, 1.52 J |

  - **The balls squeeze each other.** In a coil they magnetise each other: at the coil centre
    the end balls of a 3-ball chain are pulled toward the middle with ~18 N, while the net
    force on the chain is ~0. This depends strongly on the gap: ~7 N at 0.5 mm.
  - **Rubbing between balls kills a plain chain.** Neighbouring balls spin the same way, so
    their surfaces slide past each other at 2·v under that squeeze. At μ = 0.1 this loss
    (0.6–1.8 J) exceeds the chain's final kinetic energy, and a 4-ball chain jams.
  - **With rolling contacts a chain is ~3× better than one ball**: 6.8–8.1 % efficiency, 2–3×
    the exit energy, a similar speed (it is heavier). The gaps between balls weaken the
    magnetic path, so it stays below a solid rod (285 mJ per pass for Ø10×30).
  - **A free chain gets pulled apart at times** despite the squeeze: down to −0.07 … −1.2 N,
    for 20–150 ms per shot. That happens when the front ball is in a coil's strong pull while
    the rest are still outside. So the balls must be held together.
  - **Practical construction.** A string through drilled holes does *not* work: a rolling ball
    spins about the axis perpendicular to the ring, so a hole along the direction of travel
    turns and winds the string up. Simulated alternatives, 3 main balls:

    | 3-ball chain | Exit speed | Efficiency | Exit energy | Contact / wall loss | Pulled apart |
    |---|---|---|---|---|---|
    | single ball (reference) | 14.5 m/s | 2.6 % | 0.53 J | — / 0.06 J | — |
    | free, steel on steel | 7.4 m/s | 1.2 % | 0.41 J | 1.75 / 0.05 J | 92 ms |
    | spacer balls Ø6 / Ø8 / Ø10 | 11.5 / 11.3 / 10.8 m/s | 5.6 / 6.4 / 6.9 % | 1.11 / 1.23 / 1.37 J | ~0.05 / ~0.13 J | 127–140 ms |
    | plastic cage, 0.5 / 1.0 mm web | 9.8 m/s | 3.0–3.1 % | 0.77 J | 0.37–0.55 / 0.25 J | never |
    | spacers Ø10 + cage 1 g | 10.0 m/s | 5.6 % | 1.22 J | 0.22 / 0.32 J | never |
    | **spacers Ø10 + light cage 0.3 g** | 10.4 m/s | 6.1 % | 1.27 J | 0.21 / 0.20 J | never |

    - **Spacer balls** (smaller steel balls between the main ones, not touching the wall)
      counter-rotate, so the push between balls rolls: contact loss drops ~30×. Bigger spacers
      add iron (more work per pass) and mass. They do nothing against separation.
    - **A cage** (plastic, pre-curved to the ring radius) stops separation. Alone it is poor:
      the magnetic squeeze (up to ~18 N) presses the balls into its pocket walls, which rub
      (μ ≈ 0.15), and the cage's own mass slides on the wall.
    - **Spacers + a light cage** is the practical combination: the spacers carry the push
      (rolling), and the cage only catches the occasional pull (up to ~1.6 N). It holds
      together at ~2.3× the ball's efficiency and ~2.4× its exit energy (`ring8_core_chain3_cage`).
      The lighter and slipperier the cage, the better.
    - Not simulated: a roller-chain style link (balls on pins along their spin axis, link
      plates above and below; needs smaller balls to leave room for the plates).
    - Chains want an earlier switch-off than a single ball: −10 mm instead of −3 mm.
- **Grid search: chain + 16 covering coils, up to 40 A** (`configs/sweeps/ring16_chain3.json`,
  768 runs). Setup: `ring16_cover` geometry, a chain of three Ø7.5 mm balls with Ø6.8 mm spacer
  balls and a light cage. Grid:
  - 12 coil designs: wire 0.8 / 1.0 / 1.25 mm × winding build 4 / 8 mm × ferrite shell or none;
  - PWM limit 10 / 20 / 30 / 40 A;
  - switch-on −20 / −42.6 / −65 / −87 mm (−42.6 mm: one coil at a time; −65 / −87 mm: two
    overlap);
  - switch-off −3 … −15 mm.

  A run counts as *valid* only if the bus stays ≥ 18 V and neighbouring coils carry current
  near the chain together < 15 % of the time; their coupling is not modelled, see femm.md 1b.
  Results:

  | Config | Coil | Bus | Exit speed | Efficiency | Exit energy | Battery peak |
  |---|---|---|---|---|---|---|
  | `ring16_cover` (old, 1 ball, air core, 20 A) | 1.0 mm, 8 mm build | 22 V | 18.6 m/s | 0.54 % | 0.30 J | 8 A |
  | `ring16_chain3_fast` | 0.8 mm, 4 mm build, ferrite | 22 V | 36.4 m/s | 6.2 % | 5.3 J | 31 A |
  | `ring16_chain3_efficient` | 1.25 mm, 8 mm build, ferrite | 22 V | 35.1 m/s | 9.3 % | 4.9 J | 21 A |
  | **`ring16_chain3_36v`** | 1.0 mm, 8 mm build, ferrite | 36 V | **41.9 m/s** | **10.4 %** | 7.0 J | 24 A |

  All three use 40 A and one coil at a time (on −42.6, off −5 … −6 mm). They reach about 2×
  the speed, 20× the efficiency and 20× the exit energy of the old single-ball ring.
  - **What limits at speed is how fast the current builds.** A coil needs about L·I/V to reach
    its current, ~0.8 ms for the 245-turn coil at 40 A and 22 V. At 35 m/s the chain passes a
    coil in ~1.2 ms. So at 22 V the many-turn coil stops gaining above 30 A, and the low-turn
    designs win. At 36 V (a 10S pack, still extra-low voltage) the many-turn coil wins: 33 →
    41.9 m/s. The low-turn designs gain only ~1.5 m/s from 36 V. Even at 36 V, the current in
    the last lap reaches only ~35 A before switch-off, so the next step up is voltage again.
  - **Ferrite shells help every design** (+2–3 m/s, +2–3 points of efficiency).
  - **Thin builds with thick wire lose badly** (84–117 turns: 18–25 m/s): too few ampere-turns
    at 40 A. Thick builds with thin wire cannot reach 30–40 A at 22 V (0.84–0.94 Ω).
  - **Two coils at a time** reached up to 41 m/s at 22 V in the model, but not credibly. The
    battery's 40 A limit drains the bus to ~6 V, and neighbouring coils overlap 50–85 % of the
    time, where their coupling is unmodelled. Running two coils together needs the pair table
    first.
  - **Timing barely matters near the optimum.** A finer sweep of switch-on (−30 … −48 mm) and
    switch-off (−1 … −7 mm) moved results by ±1 m/s.
  - No run exceeded a rating, and the cage was never pulled apart.
- **Switching on early, with neighbouring coils modelled together** (`configs/sweeps/
  ring16_chain3_pair.json`, 180 runs). If a high-inductance coil switches on while the
  previous one still pulls, its current is already built up when the chain arrives. Two coils
  then carry current together, so this sweep uses two-coil FEMM tables (mutual coupling and
  both coils' pull on the chain; femm.md 1b). The model covered everything: at most 2 % of any
  run had a third coil near the chain.

  | Design | Bus | On at −42.6 mm (one at a time) | −55 mm | −65 mm |
  |---|---|---|---|---|
  | 1.0 mm wire, 8 mm build, ferrite | 36 V | 42.1 m/s, 10.6 % | 47.8 m/s, 10.0 % | **49.6 m/s, 8.8 %** |
  | 1.0 mm wire, 8 mm build, ferrite | 22 V | 33.2 m/s, 9.0 % | 38.5 m/s, 8.8 % | **38.8 m/s, 7.6 %** |
  | 1.25 mm wire, 8 mm build, ferrite | 22 / 36 V | 35.2 / 36.5 m/s | 36.9 / 37.1 m/s | 36.9 / 37.2 m/s |
  | 0.8 mm wire, 4 mm build, ferrite | 22 / 36 V | 36.6 / 37.9 m/s | 35.1 / 38.2 m/s | 29.7 / 38.2 m/s |

  - **Early switch-on lifts exactly the coil whose current builds too slowly** (high
    inductance): +18 % at 36 V, +17 % at 22 V. That makes it the best design at 22 V too. The
    low-inductance designs gain 0–1 m/s.
  - **Neighbouring coils barely couple.** The ferrite shells keep each coil's flux to itself:
    the mutual inductance is 0.4 % of L with the chain far away, ~5 % with the chain bridging
    the coils. The coupled model came out 0.2–1.4 m/s *faster* than the uncoupled estimate,
    so the earlier single-coil numbers were slightly pessimistic.
  - **Cost:** efficiency drops from 10.6 % to 8.8 %, and the battery now peaks at its 40 A
    limit (the bus stays ≥ 33.5 V). −55 mm is the balanced choice: 47.8 m/s at 10.0 %.
  - **A three-coil table is not needed:** no third coil carries current near the chain at
    −55 … −65 mm. Only at −87 mm, which is no faster.
  - Best: `ring16_chain3_36v_early`, **49.6 m/s at 8.8 %**, exit energy 9.8 J.
- **Speed vs. laps (it levels off).** `ring16_chain3_36v` gains 22.6 m/s in lap 1, then +8.1,
  +5.1, +3.5, +2.6 m/s. Run longer, it reaches 50.8 m/s after 12 laps and 55.4 m/s after 25
  (+0.2 m/s per lap by then, efficiency 8.6 %). Wall friction grows with v², and current rise
  and suck-back worsen with speed. In the model the lock can usefully open after ~10–12 laps.
- **Long shots with per-pulse timing** (`configs/sweeps/ring16_timing.json`: 540 runs of 1 s,
  then 3 s re-runs of the best fixed-window and best `planned` timing per projectile × design
  × bus; two-coil tables, 40 A). `planned` gives every pulse its own switch-on and switch-off
  time. Each point moves earlier by speed × (rise or turn-off time) × scale. A single Ø7.5 mm
  ball (`ring16_ball`) is compared against chain3 + cage + spacers.

  | Projectile | Design | Bus | Fixed windows, v at 0.5 / 1 / 3 s | Planned, v at 0.5 / 1 / 3 s |
  |---|---|---|---|---|
  | ball | 1.0 mm, 8 mm build | 36 V | 74.0 / 82.7 / 82.9 | 77.0 / 90.1 / **90.7** |
  | ball | 1.0 mm, 8 mm build | 48 V | 74.9 / 94.0 / **95.7** | 77.6 / 93.6 / 95.4 |
  | ball | 0.8 mm, 4 mm / 1.25 mm, 8 mm | 36–48 V | 47 / 65 / 71; 45 / 63 / 69 | same ±0.3 |
  | chain3 | 1.0 mm, 8 mm build | 36 V | 74.9 / 76.0 / 75.9 | 76.3 / 78.1 / **78.0** |
  | chain3 | 1.0 mm, 8 mm build | 48 V | 87.2 / 88.6 / 88.4 | 89.1 / 93.6 / **93.7**¹ |
  | chain3 | 0.8 mm, 4 mm / 1.25 mm, 8 mm | 36–48 V | 69 / 79 / 79.5; 66 / 76 / 77 | 1–2 m/s lower |

  ¹ 20 % of that 3 s run had a third coil near the chain, which the pair model does not
  cover (5–14 % in the others). Treat that number as rough.
  - **Every run levels off by 1–2 s.** Between 2.7 and 3 s the speed changes by under
    ±0.5 m/s². Shots of 2–3 s gain nothing over 1 s.
  - **Planned timing helps only where current builds too slowly**: +8 m/s (ball, 36 V) and
    +5 m/s (chain3, 48 V) with the many-turn coil. The low-turn designs reach their 40 A
    within a pulse at either voltage, so 36 → 48 V and the planner change nothing there. Their
    limit is ampere-turns at 40 A.
  - **The light ball (~1.7 g) is faster but carries far less energy**: 7.6 J at 94 m/s against
    35 J for chain3 at 93.6 m/s. Efficiency at the plateau is 0.3–1.7 %, because nearly all
    the energy now goes into friction and drag.
  - Only three lead scales were tried. Tuning each pulse individually is the next step.
  - **Most of the speed comes in the first 0.75 s.** By then every run is at 93–100 % of its
    final speed. The ball reaches 95 % at 0.7–0.8 s, chain3 at 0.4–0.5 s: three balls take
    more pull per coil, so the chain gains faster. After that, drive and losses balance.
    The drive per pass falls as ~1/v, because the current is capped and each pass is
    shorter. Wall friction (m·v²/R) and drag grow with v².
  - Configs for the best runs: `ring16_ball_48v`, `ring16_ball_36v_planned`,
    `ring16_chain3_48v`, `ring16_chain3_48v_planned`.
  - Outputs, tracked as a snapshot:
    - the sweep: `runs/sweeps/ring16_timing/` (`results.csv`, `sweep.log`);
    - the 3 s stage: `runs/sweeps/ring16_timing/long_3s/` (`table.txt`, `stage3s.json`, and
      the `stage3s.py` that produced them);
    - each best run: `runs/<config>/` (`summary.png`, `summary.json`, `pulses.csv`).
    
    The GIFs and full records are regenerated by running the config.
- **Timing must come from sensors on the real device.** A pre-coded time schedule reproduces
  a run exactly, but it is brittle. With long windows a timing error grows ~4× per pulse, and a
  0.1 V lower battery took one run from 6.3 to 1.7 m/s. See [electronics.md](electronics.md),
  "Timing and Sensing".

## Where More Speed Could Come From (future, not simulated yet)

These are first-order scaling arguments, to be checked by sweeps. They assume a fixed bus
voltage V, a current limit I and a fixed coil pitch p (49 mm on the R = 125 mm, 16-coil ring).

- **Coil parameters alone can only reach a power-set optimum.**
  - A coil with N turns pulls with a force ∝ N·I, but its inductance is L ∝ N². Its current
    therefore needs t_rise ≈ L·I/V ∝ N²·I/V to build.
  - The useful time is the transit time, p/v (≈ 0.5 ms at 95 m/s). The best N makes
    t_rise ≈ p/v. That gives N·I ∝ √(V·I·p/v): the force at the optimum is set by the power
    per coil (V·I), not by the winding.
  - The sweeps show both sides of that optimum. The low-turn designs (0.8 mm/4 mm and
    1.25 mm/8 mm) reach 40 A within a pulse and are capped by N·I: 36 → 48 V changes nothing.
    The many-turn 1.0 mm/8 mm coil is rise-limited: it gains from 48 V, early switch-on and
    planned timing.
  - A finer sweep of turns between them at 48 V is cheap to run. Expect single-digit percent
    from it, not a jump.
- **More power gives diminishing returns.**
  - At the plateau, the drive power F·v balances losses that grow as ~v³ (wall friction
    m·v²/R·μ times v, plus drag). With F ∝ √(V·I/v), that gives v ∝ (V·I)^0.2: doubling V·I
    gives ~15 %.
  - The ball runs fit that (36 → 48 V: predicted +5.9 %, simulated +5.5 %). Chain3 gained more
    (+20 %), partly from coupling the model does not cover.
  - The same estimate gives v ∝ (loss coefficient)^−0.4: **halving friction gives ~30 %**,
    more than doubling the power. About half of chain3's wall friction is the sliding cage.
- **Coil-side ideas that do not need more input power:**
  - Faster turn-off: a higher clamp voltage, used only during turn-off (option B with a 60 V
    clamp: +3.6 %).
  - Two windings per coil, switched from series at low speed to parallel at high speed.
    That halves the inductance seen by the bus once rise time limits.
  - Per-pulse timing tuned individually, rather than the three planner scales tried so far.
- **Input supply: energy is not the problem; voltage and peak current are.**
  - A 3 s shot draws ~1.5 kJ, with ~0.5 kJ of it in the first 0.75 s. A 12S 1 Ah LiPo holds
    ~160 kJ and supplies 40 A, so a battery covers many shots.
  - A capacitor bank sized for one burst needs C = 2·ΔE / (V₁² − V₂²):

    | Burst | Sag | C | As 2.7 V supercaps |
    |---|---|---|---|
    | 1 kJ | 48 → 40 V | 2.8 F | 18 cells × 50 F |
    | 1 kJ | 100 → 80 V | 0.56 F | 38 cells × ~21 F |

    Both are modest. Electrolytic capacitors would be impractical: 2.8 F is ~280 × 10 mF.
  - The catch: the bus sags during the shot, so late laps run at lower voltage.
  - Above ~60 V DC the system is no longer extra-low voltage. That breaks the low-voltage
    design intent and needs a stated reason, insulation and handling care.

## TODO

- **Vertical ring (gravity).** The model ignores gravity, i.e. it assumes a horizontal ring.
  - For each run, add a twin run with gravity in the ring plane (vertical ring).
  - Compare the pulse timings (`pulses.csv`: times and positions) between the twins. If the
    shift is small next to the timing margin, a fixed pre-computed schedule might work
    without optical sensors.
  - Expectation: gravity matters only at low speed. A 0.25 m drop is worth ~2.2 m/s, while at
    95 m/s the centripetal acceleration is ~7400 g. So the first few laps are what to check.
- **Homing the projectile from anywhere.** At present the projectile starts at a fixed place.
  - Add a pre-shot coil sequence that pulls the projectile from wherever it rests to the
    configured start position, and simulate it.
  - The same pass magnetises the projectile. Hardened chrome steel keeps some remanence,
    which might help the first pulses. FEMM's magnetostatic solve has no hysteresis, so that
    part needs a separate estimate (or measurement).

## Electrical Considerations

Moved to [electronics.md](electronics.md): power source model and battery, power budget,
coil switching options (with schematics), timing and sensing.
