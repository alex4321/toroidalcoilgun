# Open Questions

_Full-project review, 2026-12-10, with a **Response** under each entry (same day): what was
done, refuted or queued._

_Original review: Every weakness and open question found while reviewing the
repo (docs, `coilsim/`, `femm/`, configs, tests, git history, repo hygiene), described in full.
Nothing here is fixed yet — each entry ends with how it could be answered or closed._

Scope reviewed: `README.md`, `AGENTS.md`, `docs/` (design, electronics, femm), the whole
`coilsim/` package, `femm/coil_table.py` and the Wine/FEMM setup, `configs/` (incl. sweeps),
the test suite (157 pass, 5 FEMM tests deselected, ~28 s), committed result snapshots, and git
history/hygiene. The model is in good shape overall — the energy ledger, the active-coil flag,
the config validation and the tests are genuinely strong — so this document is about the gaps,
not a verdict on the work.

## How to read

Each entry is a question, followed by:

- **Found** — what the review found, with file references;
- **Why it matters** — quantified where possible;
- **To close it** — a concrete way to answer or resolve the question.

Severity is my judgment of impact on *"can we build a device that reaches the claimed numbers"*:
**high** = blocks confidence in the headline results or the build; **medium** = material error
or risk; **low** = hygiene, drift, or small error.

## Summary

| ID | Question | Severity |
|---|---|---|
| [C1](#c1-the-lock-and-barrel-exit-are-entirely-unmodeled) | What does the lock do mechanically, and what does the ball actually experience leaving the ring? | high |
| [C2](#c2-do-the-best-runs-exceed-the-tubes-own-material-limits) | Can the bore survive ~560 N at ~145–150 MPa peak over hundreds of laps? (load is ~183 N per ball; pressure confirmed: 127–143 MPa) | high |
| [C3](#c3-does-the-many-laps-premise-survive-at-speed) | What does the ring actually buy vs a linear gun of the same stroke? | medium |
| [C4](#c4-is-the-projectile-a-design-or-a-stack-of-patches) | Is ball-chain + spacers + cage the right projectile? | medium |
| [C5](#c5-where-does-the-low-current-low-voltage-intent-end) | What is the explicit voltage/current envelope? | low |
| [C6](#c6-what-prior-art-exists) | Which toroidal/circular coilgun work exists? | low |
| [P1](#p1-eddy-currents-in-the-ball--no-femm-does-not-compute-them-for-us) | Do eddy currents in the ball change the force? (Estimated: −5…−6 % for the 3 s ball, ≤ 3 % elsewhere) | medium |
| [P2](#p2-the-air-column-in-the-closed-ring-is-not-modelled) | How much does the trapped air column cost at speed? (−24 % for the 3 s ball; a ~10 kPa vacuum recovers it) | high |
| [P3](#p3-skid-after-pulses-is-not-modelled) | How much does each pulse's skid cost, energetically and mechanically? (bounded: < 0.01 %) | low |
| [P4](#p4-ring-curvature-and-the-off-axis-ball) | How big is the straight-coil / on-axis approximation error? | medium |
| [P5](#p5-hysteresis-and-remanence-are-absent) | Does hysteresis/remanence matter? | low |
| [P6](#p6-gravity-and-the-vertical-ring) | What changes on a vertical ring? | low |
| [P7](#p7-third-coil-coupling-is-flagged-but-not-modelled) | Are the flagged three-coil moments significant? (error bar ±0.2…3.5 m/s) | low |
| [P8](#p8-coil-and-track-heating-between-shots) | What limits rapid fire? | low |
| [P9](#p9-table-extrapolation-is-silent--there-is-no-range-check) | Is the sim ever running outside the tables, and would we know? | low |
| [H1](#h1-closed-loop-timing-is-unsolved--the-bridge-from-sim-to-hardware) | What controller makes the 90+ m/s numbers survive real hardware? | high |
| [H2](#h2-sensor-and-actuator-layout-is-a-sketch) | Where do 16 optical gates and the lock actuator physically go? | medium |
| [H3](#h3-projectile-loading-and-homing) | How does the projectile get into the ring, from anywhere? (sensorless homing cannot park it; insertion open) | medium |
| [R1](#r1-simulatorrun-is-a-300-line-monolith) | Can `run()` stay extendable? | medium |
| [R2](#r2-the-pair-model-switch-is-a-force-discontinuity-absorbed-by-accounting) | Is the pair-switch discontinuity bounded? | low |
| [R3](#r3-ad-hoc-scripts-live-in-a-generated-directory-with-hardcoded-paths) | Is the timing-study staging script reproducible? | low |
| [R4](#r4-the-vendored-femm5-tree-is-tracked-in-git) | Should the extracted FEMM tree be in git? | low |
| [R5](#r5-structureodg-is-an-orphan) | What is `structure.odg` for? | low |
| [R6](#r6-notebooks-is-empty-although-jupyter-is-a-dependency) | Is the notebooks story real? | low |
| [R7](#r7-no-ci-no-linter-config) | What runs the tests automatically? | low |
| [R8](#r8-coilsschedule-rewrites-configs-in-place) | Is the in-place config rewrite acceptable? | low |
| [R9](#r9-the-table-cache-hash-does-not-pin-solver-settings) | Can a cached table go stale silently? | low |
| [R10](#r10-docdrift-minor) | Which docs contradict the code? | low |

---

## Concept and mechanics

### C1. The lock and barrel exit are entirely unmodeled

> **Response (2026-12-10):** Accepted. The simulator stops at the lock passage, so "exit speed" now reads **ring speed at the lock** in the README, design.md and femm.md, and the README says muzzle speed is not modelled. The lock mechanism and the ring-to-barrel transition remain open design work (no change in severity).

**Question:** What does the lock do mechanically, and what does the ball actually experience
leaving the ring?

**Found.** The whole concept (README.md, lines 3–6): a ball circulates in a closed ring and
*"when it is fast enough, a lock opens and the ball leaves tangentially into a barrel."* None of
that exists in the model:

- The simulator ends a run by counting lock passes (`coilsim/ring.py:34-36` →
  `coilsim/simulator.py:481-489`): when `passes >= exit_after_laps` the run stops and reports
  `v_end`. There is no barrel geometry anywhere in `configs/` or `coilsim/`.
- So every "exit speed" in the README tables is really **ring speed at the lock passage**.
  Muzzle velocity is never simulated: the tangential transition, any gap or corner at the mouth,
  and collision losses are all unknown.
- While closed, the lock is part of the outer wall and carries the centripetal load:
  m·v²/R ≈ 100–560 N over the operating range (design.md "Centripetal load"). A gate that holds
  that load and then opens — at the right lap, the right phase, within the ball's ~8 ms passage —
  is a non-trivial mechanism, and design.md itself concludes magnetic holding is not viable as
  the main mechanism (design.md lines 129–141: *"the lock is mechanical … that needs quantitative
  models"*).
- No actuator model, no opening-time model, no failure modes (opens early → ball leaves at low
  speed; opens late → overshoot; partial opening → collision).
- Related: projectile loading into the ring is also open (see H3).

**Why it matters.** This is the most novel mechanical element of the design and the least
studied one. It sits between the simulated number (ring speed) and the goal (a projectile at
some muzzle speed), and it is a single-point-of-failure: if the lock can't hold 560 N and open
cleanly at 95 m/s, nothing else matters.

**To close it.**
1. A mechanical concept note: gate geometry, actuator (solenoid? servo? centrifugal?), hold
   force margin at max speed, opening time budget vs the ~8 ms lap time.
2. A transition model — at minimum an energy bound: what fraction of KE is lost crossing the
   mouth in a worst case (corner impact, partial obstruction)?
3. Then extend the simulator (or a separate stage) so "exit speed" becomes "barrel muzzle speed".

### C2. Do the best runs exceed the tube's own material limits?

> **Response (2026-12-10):** **Confirmed — the conclusion stands, the mechanism was off.** The 562 N is the whole chain's load on one contact; each ball carries its own. In the model's own load sharing (spacers rest on the main balls, the cage slides on its own) a main ball carries ~183 N at 93.7 m/s, not 562 N. But a proper elliptical Hertz model (new `mechanics.hertz_pressure`, checked against design.md's 45 / 72 MPa) for the actual Ø7.5 ball in the Ø8 bore — much less conforming than design.md's Ø10.7-in-Ø11.1 example — gives **143 MPa per main ball (chain3, 93.7 m/s) and 127 MPa for the single ball (95.7 m/s)**: both over cast epoxy's ~100 MPa, and PEEK is worse (stiffer: 150–169 MPa). Every run now reports this (`summary.contact`: load per ball, peak pressure, wall strength, over-strength flag, ball passes). Mitigation found: a closer bore — Ø7.6 instead of Ø8 gives 90 MPa (ball) / 102 MPa (chain3) on epoxy — at the price of a tighter air seal (P2). Severity stays **high**.

**Question:** Can the bore survive ~560 N of wall load at ~145–150 MPa peak contact pressure,
hundreds of times per shot?

**Found.** design.md's own Hertz table (lines 166–188) gives peak pressures for a 5 g ball at
20/40 m/s, and the numbers are internally consistent with Hertz scaling p ∝ F^⅓
(45 → 72 MPa for 16 → 64 N; ratio 1.6 ≈ 4^⅓). The docs flag 290 N (5 g @ 85 m/s) → ~120 MPa as
*"the limit to watch"* (design.md line 208) — already at the top of the epoxy range (100–130 MPa).
But the headline runs are heavier and faster:

| Run | Projectile | Speed | Wall load m·v²/R | Peak pressure (same scaling) |
|---|---|---|---|---|
| 5 g ball @ 85 m/s (documented) | 5.0 g | 85 m/s | 289 N | ~120 MPa |
| `ring16_ball_48v` | 1.7 g | 95.7 m/s | ~125 N | ~89 MPa (epoxy) |
| `ring16_chain3_48v_planned` | 8.0 g | 93.7 m/s | **~562 N** | **~147 MPa** |
| same, PEEK-scaled | 8.0 g | 93.7 m/s | ~562 N | ~175 MPa |

Chain mass check: 3× Ø7.5 (1.73 g) + 2× Ø6.8 spacers (1.29 g) + 0.2 g cage ≈ 8.0 g
(`configs/ring16_chain3_48v_planned.json`). At 562 N the pressure is above **every** material in
the design.md table, including PEEK ("best overall", ~100 MPa-class compressive strength). And
this is peak pressure per pass, repeated: a 3 s shot is ~270 laps, each lap the ball runs the
full circumference on a ~3 mm wide track, at ~4 kHz rolling hysteresis cycling in the contact
volume. Nothing models wear, grooving, or the resulting rise in C_rr — and design.md's own
conclusion is that friction is the speed limiter (*"less friction beats more power"*, line 78).

Caveats: this uses the docs' own contact model and scaling; a proper check is contact FEA plus
fatigue/wear reasoning, not handbook strength alone. The single-ball runs are much safer on this
axis (~89 MPa, marginal but plausible) — the *best-energy* configs are the ones with the
mechanical problem.

**Why it matters.** The 3 s headline results (chain3 at ~94 m/s, 35 J) may be unreachable not
because of the magnetics but because the running track would groove, heat and wear within the
first shots — which raises C_rr, which caps speed, which is the very limit the design fights.

**To close it.**
1. Recompute peak contact pressure for every candidate run (mass × speed × material) and add it
   to the summary as a check, next to the ratings.
2. Decide the mitigation: larger R for heavy chains (load ∝ 1/R at fixed v), lighter projectile,
   or the hardened-metal outer race design.md already hints at (line 126).
3. Coupon tests: ball vs candidate bore materials at representative load/speed, measure groove
   formation and C_rr drift over N laps.

### C3. Does the "many laps" premise survive at speed?

> **Response (2026-12-10):** Partly refuted: the README does **not** mix the two kinds of run — the 3 s runs have their own table under "3 s shots, best timings" (the headline table is all 5-lap runs, as its first line says). The plateau critique and the ring-vs-linear comparison are accepted and queued.

**Question:** What does the ring actually buy versus a linear gun of the same total stroke?

**Found.** The original pitch (design.md lines 13–15): accelerate over 10–20 turnovers instead
of one barrel-length burst, for longer time and simpler electronics. The timing study found the
speed **plateaus within ~0.75 s** — 93–100 % of the final speed (README lines 75–77, design.md
lines 491–505). At R = 125 mm (circumference 0.785 m) that is already ~90 laps; a 3 s shot is
~270 laps. At the plateau:

- drive per pass falls as ~1/v (current capped, pass shorter);
- wall friction and drag grow as ~v³ in power;
- efficiency at the plateau is **0.3–1.7 %** — nearly all battery energy becomes friction and
  drag (design.md lines 497–499);
- a 3 s shot draws ~1.5 kJ, ~0.5 kJ of it in the first 0.75 s.

So the "many laps" advantage is real only in the first second; beyond that the machine is an
electric motor fighting its own bearings. Meanwhile the claimed electronics simplicity has
eroded: 40 A PWM on 16 channels, 10 mF bus buffer, brake chopper, ratings checks, and — per the
project's own findings — closed-loop sensing is required (H1). The docs acknowledge the power
side (design.md lines 551–564) but the *comparison* to a linear gun of the same stroke was never
made explicit.

Also note the results reporting mixes two end semantics: the README headline table puts
5-lap runs (`exit_after_laps: 5`, e.g. `ring16_chain3_36v_early`) and 3 s timeout runs
(`exit_after_laps: 100000`, `t_max_s: 3.0`) in one table without a marker.

**Why it matters.** The concept justification needs to be stated honestly at the operating point
the model actually reaches, or the design should be re-aimed (e.g. fewer laps, bigger R, or a
hybrid ring→barrel where the ring is only a booster).

**To close it.** A one-page side-by-side at the target speed: ring vs linear barrel of equal
stroke/energy — peak electrical power, energy, channel count, mechanical complexity, failure
modes. The ring's genuine advantage is likely *lower peak power for the same speed* (energy is
spread in time); quantify it or drop the premise. Also mark end-semantics in the README table.

### C4. Is the projectile a design, or a stack of patches?

> **Response (2026-12-10):** Accepted; queued (roller-chain link and rod-on-rollers alternatives on the same ledger).

**Question:** Is ball-chain + spacers + cage the right answer, or three fixes for two problems?

**Found.** The projectile history (design.md lines 332–405) is a sequence of patches:

1. single ball → too little ΔL (6.6 % inductance rise), weak;
2. rod → magnetically best (285 mJ/pass vs 103 mJ for chain3) but **slides** on plastic
   (μ ≈ 0.1 wipes the gain out: 8.6 m/s);
3. free chain → balls magnetise each other (~18 N squeeze), surfaces slide at 2·v under it,
   rubbing loss exceeds the chain's final KE; a free chain also gets **pulled apart**
   (−0.07…−1.2 N for 20–150 ms);
4. spacer balls → contacts roll instead of rub (loss ~30× down) but do nothing against
   separation;
5. plastic cage → stops separation but slides at v (μ ≈ 0.15), adds mass; its sliding is
   **about half of chain3's wall friction** (design.md line 544);
6. spacers + light cage → the current answer: 6.1–8.1 % efficiency, ~2.3× the ball's exit
   energy.

The roller-chain-style link is mentioned as *"not simulated"* (line 403), as are rods on wheels
or captive balls (line 350). Every step added a loss mechanism; the cage's slide is now a first-
order term in the best config.

**Why it matters.** The exit-energy leader (chain3, ~35 J at ~94 m/s) pays for its energy in
mass and contact friction; at the plateau efficiency it is back down to 0.4–1.5 %. The projectile
is the least mature subsystem, and its losses are exactly the ones C2/P3 say dominate.

**To close it.** Model the two un-simulated alternatives (roller-chain link; rod on rolling
elements) on the existing ring16 geometry and compare against spacers+cage on the same ledger.
The cage's contribution is already separable in the energy ledger (`friction` vs `ball_contact`
columns) — start by reading those numbers out of the committed snapshots.

### C5. Where does the "low current, low voltage" intent end?

> **Response (2026-12-10):** Accepted and done: design.md "Design Envelope" states bus ≤ 60 V, coil current limit ≤ 40 A, ≤ 2 kJ per shot; `coilsim.config.ENVELOPE` / `envelope_warnings` flag any config or run outside it (summary and log). Current best configs are inside, except that the 3 s chain3 shots draw 2.0–2.5 kJ.

**Question:** What is the explicit voltage/current envelope of the design?

**Found.** AGENTS.md sets the ground rule: *"deliberately operated at low current and low
voltage … do not introduce high-voltage/high-current assumptions without a stated reason."*
The trajectory so far: 22 V → 36 V → 48 V buses, 40 A PWM limits, and the docs' own
*"the next step up is voltage again"* (design.md line 433). Above ~60 V DC the system stops
being extra-low-voltage, which the docs flag as breaking the design intent (lines 562–564).
There is no stated ceiling: `ratings` in configs check per-run peaks, but nothing encodes the
policy itself.

**Why it matters.** The envelope constrains part choice (MOSFET voltage class, insulation,
connectors), safety handling and the whole "simpler electronics" story. Drift should be a
decision, not a default that accumulates per sweep.

**To close it.** State the envelope (max bus V, max coil A, max per-shot energy) in design.md;
add a config-validation rule (or a sweep constraint) that flags configs outside it.

### C6. What prior art exists?

> **Response (2026-12-10):** Accepted; open (references.md is still empty).

**Question:** Which toroidal/circular coilgun and related launcher work exists?

**Found.** `docs/references.md` is literally *"(TODO: to be filled in)"*. Circular coilgun /
switched-reluctance launcher concepts exist in patents and hobby builds (including "coil
shotgun"-style projects), and linear coilgun efficiency benchmarks are cited in passing
(design.md line 61: *"typical hobby coilguns are 1–5 %"*).

**Why it matters.** Without a survey it is unclear whether the toroidal approach is novel, and
known failure modes (lock designs, bore wear, timing schemes) may be getting rediscovered. Prior
art is also a source of the friction/wear data C2 needs.

**To close it.** Fill references.md: patents, hobby toroidal builds, SRM launcher papers,
linear-gun benchmarks; note for each what was tried and what failed.

---

## Physics model gaps

### P1. Eddy currents in the ball — no, FEMM does not compute them for us

> **Response (2026-12-10):** Accepted, high. One more point in the same direction: the tables model the ball as **1018 hot-rolled steel**, while real bearing balls are hardened chrome steel (52100), with lower μ_r and higher resistivity — the DC tables overestimate force on both counts. The time-harmonic study should include a hardened-steel B–H curve. Queued as the next physics item.
>
> **Done (2026-12-10), as an estimate:** AC FEMM tables (loss and pull vs position × frequency) applied at the equivalent frequency of the ball's field change (motion + switching), with braking, coil loss and shielded pull booked in the ledger (`coilsim/eddy.py`); an approximate hardened-52100 material. Effect (design.md, "Eddy Currents, Ball Material and Air"): eddy currents −5…−6 % for the 3 s ball, ≤ 3 % elsewhere (rods −10 %); 52100 −0.5…−2 % for a single ball (the sphere's demagnetising factor caps its magnetisation anyway), −3…−5 % for chains. Smaller than feared; still an estimate (±50 %), not a transient solve. A bench check of the ball's B–H and an eddy-brake measurement would firm it up.

**Question:** *"Doesn't FEMM itself work with [eddy currents] when computing forces?"* — No.
Full picture:

**Found.**

1. **The table solver is pure magnetostatics (DC).** `femm/coil_table.py:45` calls
   `mi_probdef(0, "millimeters", "axi", 1e-8, 0, 30)` — the first argument is frequency, set to
   **0 Hz** (per the converted manual, `femm/docs/manual.md:2342`). Every solve is one frozen
   snapshot: fixed geometry, fixed current, no time anywhere. Force is the stress-tensor integral
   of that static field (`mo_blockintegral(19)`); flux linkage is static.
2. **Conductivity is not used in this problem type.** The manual is explicit
   (`manual.md:840`): the σ box *"is generally only used in time-harmonic (eddy current)
   problems"*. Eddy currents require a time-varying field (`manual.md:219`). So when the table
   builder does `mi_getmaterial("1018 Steel (hot rolled)")`, the ball's σ is loaded but ignored.
   The tables are DC **by construction**, cached and reused across every config — no frequency
   or speed information can enter them.
3. **FEMM does have an eddy-current solver, but not one that fits.** FEMM 5's time-harmonic
   (AC) solver — `mi_probdef(frequency, …)` with f > 0 — solves sinusoidal steady-state fields
   with σ and μ, including a nonlinear formulation that folds hysteresis/lamination effects into
   an effective permeability (`manual.md` §1.3.2, Appendix A.4). But it is **single-frequency,
   steady-state, with no motion and no transients**, and FEMM 5 has no magnetic
   transient-with-motion solver at all (capability list, `manual.md:65`: magnetostatic /
   time-harmonic / electrostatic / heat flow / current flow).
4. **The real excitation is none of those.** In the device the ball sees: coil current ramping
   in ~0.4–0.9 ms (L·I/V: 494 µH × 40 A ≈ 0.9 ms at 22 V, 0.55 ms at 36 V, 0.41 ms at 48 V),
   a coil passage of ~0.5 ms at 95 m/s over a 49 mm pitch, switch-off collapse
   (~0.1–0.9 ms depending on topology), and PWM chopping on top. Two distinct EMF sources act on
   the ball: *transformer* EMF (dB/dt from switching, even when the ball is momentarily still
   relative to the field pattern) and *motional* EMF (the ball moving through a spatial field
   gradient at up to 95 m/s).
5. **Skin depth says the fast components don't even reach the ball's centre.**
   δ = √(2ρ / (ω·μ₀·μ_r)). For hot-rolled steel (ρ ≈ 1.5·10⁻⁷ Ω·m) at μ_r ≈ 100–500 and
   f ≈ 1–2 kHz (≈ v/pitch), δ ≈ **0.2–0.5 mm** — well under the 3.75 mm ball radius. The fast
   field components induce circulating currents in a skin instead of magnetising the bulk.
6. **The project already knows.** femm.md's gap table (line 286): *"Eddy currents in the steel
   ball — drag and heating, more at high speed — estimate with a time-harmonic FEMM run at the
   equivalent pass frequency; later add a velocity-dependent drag term."* The estimate has not
   been done.

**Why it matters.** If unmodelled, the error direction is systematically optimistic: the DC
tables overestimate force (the ball's magnetisation lags and is shielded for the fast components,
so ΔL — the thing that produces push — is effectively smaller), and they omit two loss channels
(ball ohmic heating; Lenz-law braking) plus a third subtle one (eddy currents oppose the
switch-off field collapse, stretching the suck-back tail). The effect grows with speed and with
switching speed — worst in exactly the 48 V / 40 A / early-switch-on configs the project is
converging on. At the early 5–10 m/s runs it genuinely was negligible, which is why it never bit.

**To close it.**
1. FEMM time-harmonic runs: ball (σ, realistic μ_r(B)) inside the coil at a few representative
   positions x and an equivalent frequency f ≈ v/pitch; extract the force reduction and the
   dissipated power vs f and x. Sweep μ_r over its plausible range — the estimate is only as good
   as the steel's μ_r and σ.
2. Fit the results to (a) a force multiplier/phase term and (b) a velocity-dependent drag term;
   add both to `coilsim` (the drag term belongs in `mechanics.py` next to `drag_force`).
3. Sanity-check the magnitude against a known eddy-current brake measurement before trusting it.
4. Note the honest limitation: a single-frequency harmonic solve cannot capture the pulse shape
   or the motional term separately; treat the result as a bound, not a prediction.

### P2. The air column in the closed ring is not modelled

> **Response (2026-12-10):** Accepted, medium–high: the bore is Ø8 mm for a Ø7.5 mm ball (0.25 mm radial gap), a near-piston fit. Note the trade-off with C2: a closer bore lowers the contact pressure but seals the air column tighter. Queued.
>
> **Done (2026-12-10):** `tube.air_model: "column"` (leaky piston, pipe flow + orifice leak, chain balls in series) and `air_pressure_kpa`. It is the largest of the new effects for the fast ball: −24 % at 3 s (95.7 → 72.7 m/s), chain −3…−5 %. Evacuating to ~10 kPa more than recovers it (ball 98.7 m/s, chain 94.2). Recommendation: design the ring to be pumped down to a rough vacuum (design.md).

**Question:** How much does the trapped air column cost at speed?

**Found.** The drag model is open-air only: `coilsim/mechanics.py:24-26` —
*"Quadratic air drag on the ball, opposing motion (open-air model, no air column)"*. design.md
(lines 210–212) says the opposite is true for this geometry: in a closed close-fitting ring the
ball cannot push air past itself, so it drags the whole air column around — turbulent pipe-flow
loss of ~0.9 W at 20 m/s and ~6 W at 40 m/s, *"comparable to rolling friction at speed"* — and
venting or partial evacuation recovers some speed. femm.md line 370 lists air column under
*"Not yet"*.

**Why it matters.** Pipe-flow loss grows roughly as v²–v³; the documented estimate at 40 m/s is
already friction-comparable, and the plateau runs are at 95 m/s. Extrapolated, the air column is
one of the top-two losses exactly where the speed plateaus — so the current drag term
underestimates losses at the high-speed end, the same region C3 identifies as the problem.

**To close it.** Add a pipe-flow drag term for the annular bore with the ball as a bluff blockage
(Darcy–Weisbach or an empirical fit) to `mechanics.py`; re-run the best configs sealed vs
vented; then decide whether the device needs venting/evacuation as a design feature.

### P3. Skid after pulses is not modelled

> **Response (2026-12-10):** Accepted and bounded. Every run now reports the grip the wall must supply to keep the ball rolling (2/7 of the net push through the centre) and an impulse upper bound Σ(1/7)·m·Δv² per pulse (`summary.skid`). For the four best 3 s runs: the bound is 0.03–0.15 J against 1.5–2.5 kJ drawn (< 0.01 %), so energetically negligible. The grip check does show skid at the start (needed μ up to 15–23 at near-zero wall load vs ~0.3 available), for 17–24 ms per shot — the first pulses from rest. Severity → low; the wear side stays with C2.

**Question:** How much does each pulse's skid cost — energetically and mechanically?

**Found.** The mechanism (design.md lines 121–124): *"Coils pull through the ball's centre (no
torque), so each pulse makes it skid until friction spins it back up; that slip is lost at the
sliding μ."* femm.md defers it twice (line 256: *"Skid after pulses comes later as a
refinement"*; line 370: *"Not yet: … skid after pulses"*).

The model has **no spin state at all**: the state vector is `[s, v, i₁…iₙ, V_bus, q, T₁…Tₙ, …]`
with no ω; the ball is assumed to roll without slip at every instant — `effective_mass = 1.4·m`
always (`mechanics.py:9-11`) and wall friction is always `c_rr·N` (`mechanics.py:19-21`).

**The physics, quantified.** A pulse adds Δv to the translation without changing ω (no magnetic
torque about the ball's centre). The contact then slips at v − ωr until friction restores
rolling. During the skid, angular momentum about the contact line is conserved:

- m·dv/dt = −μN,  I·dω/dt = μN·r,  I = (2/5)m·r²
- rolling resumes at v_f = v + (5/7)·Δv, after t_skid = 2·Δv·m / (7·μ·N)
- the dissipated energy is exactly **E_skid = (1/7)·m·Δv² per pulse** — independent of μ
  (μ sets only the skid *duration*, not the total).

Numbers for this project:

| Regime | Δv per pulse | N (wall load) | t_skid | Loss per pulse |
|---|---|---|---|---|
| chain3, lap 1 (avg) | ~1.4 m/s | 1.6–26 N @ 5–20 m/s | 1–5 ms ≈ pulse length | ~2.3 mJ (~36 mJ/lap) |
| chain3, at speed | ~0.3 m/s | ~560 N @ 94 m/s | ~10 µs | ~0.1 mJ |
| over a 3 s shot | — | — | — | tens of mJ vs ~1.5 kJ in (<0.01 %) |

So for the current gentle-pulse designs the *energetic* effect is small — consistent with
design.md's own *"long, gentle pulses … keep this small"*. But:

1. **It was never quantified.** No measurement or bound exists in the repo; the numbers above are
   derivable from the docs' premises but nobody computed them.
2. **It scales as Δv²**, and the documented direction of travel (40 A, early switch-on, higher
   voltage, fewer turns) makes every pulse more impulsive — the omission grows along the
   optimization path.
3. **The rolling assumption is weakest where most speed is gained.** At speed the huge
   centripetal normal force ends the skid in ~10 µs (negligible vs the ~0.5–1 ms pulse). In lap 1
   at 5–20 m/s, N is only 1.6–26 N, so the skid lasts ~1–5 ms — comparable to the pulse — exactly
   when Δv per pulse is largest (lap 1 delivers 22.6 of the 49.6 m/s in the best 5-lap run).
4. **The practical consequence is probably mechanical:** each pulse is a micro-slip of a heavily
   loaded Hertzian contact (100–560 N) on a plastic bore → wear, grooving, local track heating,
   all feeding back into the c_rr that C2/C3 identify as the limiter. That wear is not modelled
   either — the same unmodelled-contact problem as C2, from a second direction.
5. **Impulse-response subtlety:** during the first ~t_skid of a pulse the ball effectively
   responds with translational mass m, not the rolling 1.4·m (friction hasn't spun it up yet),
   so per-pulse Δv is slightly larger than the model's quasi-static rolling treatment implies.

**Why it matters.** Energy: probably small today, growing with pulse aggressiveness. Mechanics:
unknown, and coupled to the dominant speed limiter. Model integrity: the "always rolling, always
1.4 m" assumption is an unquantified approximation in the regime that sets the headline number.

**To close it.**
1. Cheap upper bound from existing data: `pulses.csv` already logs v at every switch-on/off —
   compute Δv per pulse and Σ(1/7)mΔv² per shot for the committed snapshots. If it stays <0.1 %,
   document that and stop.
2. If it matters (or for the wear question): add a spin degree of freedom to the chain (one ω
   for the whole chain is enough while contacts roll) with a rolling/sliding switch in
   `mechanics.py`; the energy ledger will show the skid loss as a new term.
3. Coupon test for the wear side (same coupons as C2): count pulses, measure groove depth.

### P4. Ring curvature and the off-axis ball

> **Response (2026-12-10):** Accepted; queued (planar off-axis study).

**Question:** How big is the straight-coil / ball-on-axis approximation error?

**Found.** The FEMM tables are axisymmetric with the ball on the coil axis (femm.md item 6,
lines 60–84). In reality:

- the ball rides the tube's outer wall at speed, so it runs up to 0.30–0.41 mm off a 20 mm
  coil's axis (femm.md lines 80–82), and up to ~1.2 mm in `ring16_cover` (design.md line 304);
- a straight coil must fit over the *curved* tube: the bore must span the wall bulge,
  `r_in ≥ [(R + r_t) − √((R − r_t)² − (L/2)²)]/2` (`coilsim/ring.py:45-59`, enforced by config
  validation). For the 42 mm coils on R = 125 mm the chord sag is ~1.7 mm — the middle of the
  tube sits ~1.7 mm off the coil's straight axis;
- design.md's own verdict (line 304): *"the axisymmetric FEMM model is rougher here."*

**Why it matters.** Per-coil forces are 0.4–2 N, and dL/dx varies fastest near the coil ends —
exactly where the ball is when it gets pushed. A fraction-of-a-millimetre position error is a
few percent of force, with no sign control (it could partly cancel or compound). The docs know;
the bound was never measured.

**To close it.** Do the planned planar side-study (design.md lines 145–149): planar model of one
coil, sweep the ball radially off-centre → axial force and lateral force vs offset; compare the
axial-force error against the actual offsets logged by each run (`ball_offset` is already
computed and logged, `coilsim/api.py`). If the error is significant for the chosen coil, add an
offset parameter to the table build (or correct F(x) empirically).

### P5. Hysteresis and remanence are absent

> **Response (2026-12-10):** Accepted as stated (bench check first).

**Question:** Does hysteresis/remanence matter?

**Found.** FEMM's magnetostatic solve uses a single-valued B–H curve — no hysteresis, no
remanence (femm.md lines 41–46). The projectile is hardened-ish chrome/1018 steel and could keep
some magnetisation, which might help the first pulses or cause a residual pull-back; the outer
core choice (soft iron vs ferrite) is already motivated by this (femm.md lines 41–46). The
FEMM harmonic solver *can* fold hysteresis loss into an effective permeability
(`manual.md` A.4) if a loss estimate is ever needed. design.md's homing TODO (lines 578–580)
notes the remanence question for the first pulses.

**Why it matters.** Low at speed (hysteresis loss per cycle is small next to eddy currents and
friction); relevant to first-pulse behaviour, homing (H3), and material choice. Known gap,
correctly classified as *"check on the bench"*.

**To close it.** Choose magnetically soft core material (already done — ferrite); bench-check
residual pull on the projectile after a shot; only if it shows up, estimate with the harmonic
solver's hysteresis option.

### P6. Gravity and the vertical ring

> **Response (2026-12-10):** Corrected, then done. The model was right for its stated assumption: on a horizontal ring gravity is across the ring plane and only adds to the wall load (`hypot`), with no component along the tube. "Wrong in two ways" applied only to a vertical ring, which did not exist yet. Now it does: `ring.orientation: "vertical"` with `bottom_deg` adds −m·g·sin φ along the tube per chain element, uses the in-plane wall load m·|v²/R + g·cos φ|, and puts potential energy in the ledger. Tests cover energy over the top, the small-oscillation period and per-element forces on a chain; horizontal runs are bit-identical. **Twin runs** (`scripts/gravity_twins.py`, 1 s, lowest point at the start position; `runs/gravity_twins/`) for the four best configs:
>
> | Config | horizontal, v at 0.1 / 1 s | vertical, position sensing | max pulse-time shift | horizontal pulse times replayed on the vertical ring |
> |---|---|---|---|---|
> | ring16_ball_48v | 16.6 / 94.0 | 16.3 / 94.0 | 0.96 ms in lap 1, 1.13 ms overall | 6.0 / **5.3 m/s** |
> | ring16_ball_36v_planned | 21.0 / 90.1 | 20.7 / 90.1 | 0.49 / 0.66 ms | 15.1 / **9.9 m/s** |
> | ring16_chain3_48v | 33.2 / 88.6 | 33.1 / 88.6 | 0.24 / 0.38 ms | 15.8 / **9.8 m/s** |
> | ring16_chain3_48v_planned | 34.9 / 93.6 | 34.7 / 93.6 | 0.20 / 0.29 ms | 17.7 / **10.9 m/s** |
>
> With position-triggered switching gravity costs nothing measurable (≤ 0.3 m/s early, identical by 0.5 s). But it moves every pulse by 0.2–1.1 ms, and a fixed time schedule computed for the horizontal ring collapses on the vertical one (5–11 m/s instead of 88–94). So **fixed open-loop timing is not robust even to orientation** — the answer to "no optical sensors?" is no, at least not without some feedback. One hopeful detail: the shift builds up almost entirely in lap 1 and then stays nearly constant, so a single re-sync per lap (one gate at the lock) might be enough; untested (H1).

**Question:** What changes on a vertical ring?

**Found.** The model assumes a horizontal ring. Gravity is wired in **only through the wall
load**: `coilsim/config.py:225` — *"gravity: float = 9.81 — horizontal ring: gravity adds to the
wall load, not along s"* — and `normal_force = m·hypot(v²/R, g)` (`mechanics.py:14-16`). There
is **no tangential gravity component** (m·g·sin θ along the tube) anywhere in the equations of
motion (`simulator.py:277`: dv/dt = (f_mag − f_friction − f_drag − f_bb)/m_eff). design.md's
TODO (lines 568–574) plans twin runs with gravity in the ring plane; expectation: gravity matters
only at low speed (a 0.25 m drop ≈ 2.2 m/s, vs ~7400 g centripetal at speed) — so the first few
laps are what to check.

**Why it matters.** A real device is unlikely to be perfectly horizontal, and the first laps
(low speed, largest Δv per pulse, skid regime of P3) are where a tangential gravity term would
show. Note the current code would give *wrong* vertical-ring results in two ways at once: no
tangential term, and gravity inflating the friction normal force as if the ring were horizontal.

**To close it.** Add the tangential term (it is a two-line change in `_deriv`), run the planned
twins, compare `pulses.csv` timings; if the shift is small next to the timing margin, the
fixed-schedule question (H1) gets easier.

### P7. Third-coil coupling is flagged but not modelled

> **Response (2026-12-10):** Accepted, with one correction: the 20 % figure belongs to `ring16_chain3_48v_planned`; the fixed-window `ring16_chain3_48v` run is at 9 %. Queued (error bar from pair vs sum-of-singles in the flagged windows).
>
> **Done (2026-12-10), option (c):** `summary.coupling_error` integrates |F_pair − ΣF_single|·|v| over the flagged time for the uncovered neighbour pairs and reports it as a share of the coils' work and a conservative speed bound. 3 s runs: ±0.38 m/s (ball 48 V), ±0.24 (chain3 48 V), ±1.28 (chain3 48 V planned), ±3.45 (ball 36 V planned). It does not change a ranking.

**Question:** Are the flagged three-coil moments significant?

**Found.** The model covers one coil (single tables) or two adjacent neighbours (pair tables);
an active-coil check flags any moment when a third coil carries current within reach of the ball
(`simulator.py:629-640`). Measured coupling: mutual inductance is 0.4 % of L (2 µH of 494 µH)
with the chain far away, ~5 % (17–34 µH) with the chain bridging the coils; forces with both
coils on are within ~10 % of the single-coil sum (femm.md lines 234–240). But the committed
snapshot notes that **20 % of the `ring16_chain3_48v` 3 s run had a third coil near the chain**
(5–14 % in the other 3 s runs) — *"treat that number as rough"* (design.md lines 489–490).

**Why it matters.** The flagged moments are inside the headline 3 s results. The flag tells you
*when* the model is invalid; it does not bound *how much*. Early switch-on (the winning strategy)
systematically increases coil overlap, so this gap grows along the optimization path.

**To close it.** Either (a) a three-coil table (cost: the current grid grows from (σ, s) to a
2-current simplex — roughly K²× more solves), (b) restrict timing so a third coil is never near
(`on_x_min_mm` exists for exactly this), or (c) bound the error empirically: in the flagged
windows, compare pair-table forces against the sum of singles and report the spread as an error
bar on the headline numbers.

### P8. Coil and track heating between shots

> **Response (2026-12-10):** Accepted as stated.

**Question:** What limits rapid fire?

**Found.** Per-coil temperature is modelled within a shot (R(T), one temperature per coil,
**no cooling during a shot** — femm.md gap table line 290). design.md (lines 214–219) notes the
track side: rolling loss per shot is ~50–100 J into a ~3 mm wide track; heat penetrates ~0.5 mm
into plastic in 1–2 s, so the surface can rise tens of K per shot; rapid fire approaches the
softening point of ordinary epoxies (Tg ~60–120 °C). Committed runs show coil ΔT of ~0.1 °C per
shot for pulsed coils, ~8 °C for coils held on ~1 s (`*_long`).

**Why it matters.** Single shots are fine; a repeat-rate spec (shots/min) is undefined. Track
heating also couples back into C2 (wear) and into C_rr stability.

**To close it.** Define a duty cycle; add inter-shot cooling (or at least a start-temperature
parameter per shot sequence); material choice follows (high-Tg epoxy or PEEK — already
recommended in design.md).

### P9. Table extrapolation is silent — there is no range check

> **Response (2026-12-10):** Accepted and done: `validate()` rejects `i_limit + i_band/2 > table.i_max`; a run logs a `range` event and `summary.table_range.exceeded_at_s` when any coil current passes its table top (the pair table's σ top is twice that, so the same check covers it). None of the committed runs exceed their tables.

**Question:** Is the sim ever running outside the tables, and would we know?

**Found.** `CoilTable.eval` (`coilsim/table.py:101-123`): beyond the top current level it holds
F/i² constant (F ∝ i² — an *over*estimate once the coil saturates) and extends λ linearly;
beyond the x range it returns F = 0, λ = λ(edge) (reasonable). None of this is flagged during a
run. `config.validate()` (`config.py:321-421`) does **not** cross-check `table.i_max` against
the current the run can reach (`i_limit + i_band/2`, or V_oc/R when unregulated), and
femm.md's planned outputs (line 275) list a *"table range exceeded"* check flag that was never
implemented. Current configs are safe by hand — e.g. `ring16_ball_48v` has table i_max = 45 A
vs i_limit = 40 A — but a future config with i_limit above the table top would silently
extrapolate, and the peak-force/inductance log lines in `api.py` quote the table top without
warning about proximity.

**Why it matters.** Small today, but it is exactly the class of quiet error the rest of the
project is built to avoid (ledger, active-coil flag, ratings). The pair table has the same issue
in σ (top = 2× single top, `pair_table.py`).

**To close it.** (1) A summary check: peak coil current vs `table.i_top` (and σ_top for pairs),
reported next to `ratings_exceeded`. (2) A validate() rule: i_limit + i_band/2 ≤ table.i_max.
(3) Optionally a run-time event when i exceeds i_top, like the rating events.

---

## Control and hardware path

### H1. Closed-loop timing is unsolved — the bridge from sim to hardware

> **Response (2026-12-10):** Accepted — the largest gap to hardware. The vertical-ring twins (P6) are a first robustness probe of fixed timing; a sensor model is queued.

**Question:** What controller makes the 90+ m/s numbers survive real hardware?

**Found.** The project proved its own schedules are brittle: a fixed time schedule reproduces a
run to 6 digits but *"fits only the exact conditions it was computed for"* — bus 22.0 → 21.9 V
took `toy2_long` from 6.32 to 1.66 m/s; rolling resistance +3 % took it to 2.55 m/s, while
position-triggered switching held 6.29/6.31 (design.md lines 495–509; electronics.md lines
329–338). With long windows a timing error grows ~4× per pulse. The `planned` mode is an
open-loop lead compensation (switch points moved by v × rise/turn-off time) with only three lead
scales tried (design.md line 500). The hardware plan (electronics.md lines 324–345): optical
gates per coil, STM32 computing speed from gate-to-gate times, hardware PWM/chopping at
20–50 kHz. None of this is designed beyond notes; no simulation of sensor noise/latency exists.

**Why it matters.** Every 90+ m/s number assumes ideal (position) or planned-open-loop timing.
On hardware, sensor jitter, ball-to-ball variation, battery sag (V_oc falls with state of
charge — modelled in the sim, but its interaction with timing is not) and temperature all shift
switching points, and the error compounds. This is the largest single gap between the simulated
results and a buildable device.

**To close it.**
1. Add a sensor model to the sim: gate latency (µs), jitter, position quantisation, dropped
   detections — on top of the `planned` controller; measure the exit-speed distribution.
2. Choose the control architecture (per-coil gate + interpolated speed + per-pulse planner) and
   define the timing margin it needs.
3. Re-run the headline configs through the sensor model; the resulting speed loss *is* the
   realistic headline number.

### H2. Sensor and actuator layout is a sketch

> **Response (2026-12-10):** Accepted; open.

**Question:** Where do 16 optical gates and the lock actuator physically go?

**Found.** electronics.md lines 342–345: *"optical gates per coil (LED + photodiode across the
tube; the plastic/epoxy tube needs a window or slot)"*. No layout, no gate count beyond "per
coil", no optics, no lock actuator design anywhere. Open questions: windows/slots through a
close-fitting bore that a ball (and a caged chain) passes at 95 m/s; occlusion by the cage;
dust/debris from bore wear (C2/P3) on the optics; cabling and power for 16 gates around a
spinning ring structure; the lock actuator's force/speed vs the 560 N hold load (C1).

**Why it matters.** It is the implementation half of H1, and it constrains the tube mechanics
(windows weaken the bore exactly where the ball runs).

**To close it.** A layout note with one gate's optical bench test (LED/photodiode across the
actual tube material), then the full ring layout with cable/power routing and the lock mechanism.

### H3. Projectile loading and homing

> **Response (2026-12-10):** Accepted; queued as the next simulator feature (homing sequence from many rest positions, then the normal pulses).
>
> **Done (2026-12-10):** `controller.homing` (coil walk, hold, settle, hand-off; fixed timings shifted) and `scripts/homing_study.py`. Result (design.md, "Homing"): a sensorless walk cannot park the ball — each fall into a coil gives it ~4.6 m/s and nothing damps it — so hand-off states scatter round the ring at 0–5.6 m/s. With position sensing the shot works from any of them (86–94 m/s at 1 s); a replayed fixed schedule fails from all of them, even from 2.6 mm off at rest. Parking needs a sensor (one-sensor brake), a detent or track damping. Insertion port: still open.

**Question:** How does the projectile get into the ring, from anywhere?

**Found.** design.md TODO (lines 575–580): the projectile currently starts at a fixed
configured position at rest; a real device needs a pre-shot coil sequence that pulls the
projectile from wherever it rests to the start position — and the same pass magnetises it, with
remanence unmodelled (P5). Also open: how the projectile is *inserted* into the closed ring in
the first place (design.md line 62: *"Projectile should end up in toroid somehow"*).

**Why it matters.** Without homing, the first pulses start from an uncontrolled state; without
an insertion concept, the device is not assembleable/reloadable.

**To close it.** Simulate a homing sequence (weak, early-timed pulses) from several rest
positions; define the start condition it guarantees; design the insertion port.

---

## Implementation and repo

### R1. `Simulator.run()` is a ~300-line monolith

> **Response (2026-12-10):** Done: `run()` is now a short loop over phase methods (`_control`, `_step`, `_diode_cutoff`, `_brake`, `_peaks`, `_coupling_check`, …) with a `_RunState`. Records, pulses, events and summaries are bit-identical to before on six configs.

**Found.** `coilsim/simulator.py:374-671`: one function with nested closures (`record`,
`apply`, `issue`, `event`) and a dozen mutable state lists (`states`, `command`, `pending`,
`open_pulse`, `on_since`, `off_since`, `chops`, …). It works and is tested, but every planned
feature (gravity twins, barrel stage, homing sequence, skid state, sensor model) lands in this
one function.

**Why it matters.** Maintainability risk compounds with the TODO list; the function is already
at the edge of comfortable review size.

**To close it.** Before adding features: extract a run-state object and split the loop into
phases (controller → circuits → mechanics → checks → logging), keeping behaviour identical
(the test suite + ledger make this safe to refactor).

### R2. The pair-model switch is a force discontinuity absorbed by accounting

> **Response (2026-12-10):** Accepted: `model_switch` is now printed next to the ledger error in the run log. Bounding the force jump is left with P7.

**Found.** When the active pair changes (`simulator.py:323-328`, selected each step as the
neighbouring pair carrying the most current), the force on the ball jumps between the pair-table
model and the sum of singles; the stored-energy difference is booked as `model_switch` so the
ledger stays closed (≤ 0.6 % of input, femm.md lines 226–229). The *energy* books balance; the
*force* jump is not bounded anywhere. Measured coupling is small today (M = 0.4–5 % of L; forces
within ~10 % of the single-coil sum), but early switch-on increases overlap and thus pair
switches.

**Why it matters.** A hidden error sink: the ledger's job is to catch model inconsistency, and
this term is the one place inconsistency is *accounted for* instead of *prevented*.

**To close it.** Report `model_switch` magnitude (it is already in the summary) alongside
`ledger_error_max`; if pair switches grow with future timings, bound the force jump by comparing
pair vs single forces at the switch instants.

### R3. Ad-hoc scripts live in a generated directory with hardcoded paths

> **Response (2026-12-10):** Done: the script is now `scripts/timing_long_shots.py` (relative paths, arguments, a tracked `scripts/` folder); the machine-specific copy was removed from `runs/`.

**Found.** `runs/sweeps/ring16_timing/long_3s/stage3s.py` — committed as a result snapshot —
starts with `sys.path.insert(0, "/home/alex4321/Documents/coilgun")` and writes to a
`/tmp/claude-…/scratchpad` path. It is inside `runs/`, which `.gitignore` excludes and which the
README calls *"generated, not tracked"*; nobody else can run it, and tooling won't find it.

**Why it matters.** Reproducibility trap: the 3 s timing-study staging step is part of how the
headline numbers were produced, but it is machine-specific and buried in an ignored directory.

**To close it.** Move one-off analysis scripts to a tracked `scripts/` area with relative paths
(or inline the few lines into `coilsim.sweep`), and keep `runs/` purely for outputs.

### R4. The vendored FEMM5 tree is tracked in git

> **Response (2026-12-10):** Done: `femm/femm5/` is untracked and ignored; `femm/setup-wine.sh` already extracts it there. History keeps the old copy (no rewrite).

**Found.** 880 of 1112 tracked files are `femm/femm5/` — the extracted FEMM 5 Windows install
(exes, DLLs, Qt, PDFs); `.git` is 38 MB packed and pushed to GitHub. The installer itself is
handled better: untracked (`femm/*.exe`), fetched manually, SHA-256 verified
(`femm/README.md`). GPL is satisfied — license files are bundled in `femm5/bin/`.

**Why it matters.** Clone weight, upgrade friction (a FEMM update means a huge diff), and
mixing vendored binaries with source obscures what is actually authored here.

**To close it.** Same treatment as the installer: untrack `femm5/`, have `setup-wine.sh` extract
it from the checksummed installer (it already installs into the prefix and copies out). Keep a
version stamp file so table caches (R9) can detect the change.

### R5. `structure.odg` is an orphan

> **Response (2026-12-10):** Kept by decision (the owner's structure drawing).

**Found.** `structure.odg` (25 KB, OpenDocument Drawing) is tracked in the repo root but
referenced from no Markdown file (grep over all docs finds nothing).

**To close it.** Either link it from the docs with a one-line description of what it shows, or
delete it.

### R6. `notebooks/` is empty, although jupyter is a dependency

> **Response (2026-12-10):** Done: `jupyter` dropped from requirements.txt; AGENTS.md / README point analysis to `coilsim/viz.py`, `coilsim/animation.py` and `scripts/`; `notebooks/` stays as an optional place.

**Found.** `notebooks/` contains only `.gitkeep`, although AGENTS.md and the README describe it
as the place for analysis/visualisation notebooks; `requirements.txt` pulls in `jupyter` for
nothing. (The viz that exists lives in `coilsim/viz.py`/`animation.py` and is fine.)

**To close it.** Either seed one real notebook (e.g. a sweep-results explorer over
`runs/sweeps/*/results.csv`) or drop `jupyter` from requirements and adjust the docs.

### R7. No CI, no linter config

> **Response (2026-12-10):** Done: `.github/workflows/tests.yml` runs `pytest -m "not femm"` on push and pull requests (verified locally without the table cache). No linter config yet.

**Found.** The test suite is good (157 pass; analytic synthetic cases, ledger closure, pair
reciprocity checks; one real-FEMM test deselected without Wine) but nothing runs it
automatically — no `.github/workflows`, no ruff/mypy config (although `.gitignore` anticipates
`.ruff_cache`/`.mypy_cache`).

**To close it.** A GitHub Actions workflow running `pytest -m "not femm"` plus a ruff pass;
optionally a scheduled job with Wine for the FEMM test.

### R8. `coilsim.schedule` rewrites configs in place

> **Response (2026-12-10):** Refuted as a defect: the in-place rewrite is intended, the git diff is the review point, `--dry-run` prints without writing, and `--pulses` writes a sibling CSV. Kept.

**Found.** `python -m coilsim.schedule configs/<name>.json` rewrites the config's schedule in
place (README lines 156–162), with `derived_from` bookkeeping; `--dry-run` only prints.

**Why it matters.** Works, but an in-place mutation of a source-of-truth file is a surprising
side effect (accidental commits of regenerated schedules; no diff review point).

**To close it.** Keep it, but make the rewrite announce itself loudly (it writes what changed),
or default to writing a sibling `.schedule.json` that the runner merges.

### R9. The table cache hash does not pin solver settings

> **Response (2026-12-10):** Done, without forcing rebuilds: each cache directory gets a `stamp.json` (FEMM installer version from setup-wine.sh + a hash of `femm/coil_table.py`); a cache from before adopts the current stamp, a mismatch logs a WARNING with how to rebuild.

**Found.** `femm_tables.py:57-58` hashes only the job JSON (geometry, turns, wire, ball, sweep
grid). Not included: FEMM version, solver precision (`1e-8`), min-angle (30), the ABC-domain rule
(`coil_table.py:42`), mesh parameters (ball mesh `min(rb, hl)/10`, coil auto), and material
library data. Since the FEMM binaries are pinned in-repo (R4) the risk is low today — but a
FEMM upgrade or a mesh tweak would silently reuse stale tables.

**To close it.** Stamp the cache with a settings hash (FEMM version + precision + mesh/ABC
parameters, or simply the femm5 tree's version file) and refuse to load (or rebuild) on mismatch.

### R10. Doc drift (minor)

> **Response (2026-12-10):** Done: femm.md no longer mentions scipy and describes the range flag as it now exists; README's layout and AGENTS.md say which snapshot files are committed. The last bullet is partly refuted: "records" meant `records.csv` (excluded), not `pulses.csv` / `results.csv` (intended snapshots) — now spelled out.

**Found.** Small contradictions between docs and code:

- femm.md's pipeline diagram (line 150) says *"Python + numpy/scipy"*; scipy is not a dependency
  (requirements.txt: jupyter, numpy, matplotlib, pytest).
- femm.md line 275 lists a *"table range exceeded"* output flag that does not exist (see P9).
- README's layout table says `runs/` is *"generated, not tracked"*, but selected snapshots are
  force-added (AGENTS.md documents this correctly; the README doesn't mention it).
- AGENTS.md says GIFs and records are excluded from tracked snapshots, but
  `runs/sweeps/ring16_timing/results.csv` and `pulses.csv` files are tracked — worth one
  clarifying sentence about which snapshot files are intentional.

**To close it.** One pass reconciling README/femm.md with the code; these are five-minute fixes.