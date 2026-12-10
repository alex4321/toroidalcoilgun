"""Shot configuration: plain JSON → dataclasses.

Units in the JSON follow the field names: *_mm, *_m, *_g, *_deg, *_s; volts, amps, ohms, farads
otherwise. Angles on the ring are measured from the lock along the direction of travel.
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, field, asdict
from typing import Optional

from .ring import RingGeometry, projectile_fit

STEEL_DENSITY = 7850.0  # kg/m³


# conductor presets: resistivity Ω·m at 20 °C, temperature coefficient 1/K, density kg/m³,
# specific heat J/(kg·K)
CONDUCTORS = {
    "copper": dict(resistivity=1.72e-8, temp_coeff=0.00393, density=8960.0, specific_heat=385.0),
    "aluminium": dict(resistivity=2.82e-8, temp_coeff=0.00403, density=2700.0, specific_heat=897.0),
}


@dataclass
class Wire:
    d_cu_mm: float                  # bare conductor diameter (copper or not)
    d_ins_mm: float                 # outer diameter including insulation
    material: str = "copper"        # a CONDUCTORS preset; the fields below override it
    resistivity: Optional[float] = None     # Ω·m at 20 °C
    temp_coeff: Optional[float] = None      # 1/K: R(T) = R20·(1 + α·(T − 20 °C))
    density: Optional[float] = None         # kg/m³
    specific_heat: Optional[float] = None   # J/(kg·K)

    def __post_init__(self):
        if self.material not in CONDUCTORS and None in (self.resistivity, self.temp_coeff,
                                                        self.density, self.specific_heat):
            raise ValueError(f"wire material {self.material!r} is not a preset "
                             f"({', '.join(CONDUCTORS)}): give all four properties")
        for k, v in CONDUCTORS.get(self.material, {}).items():
            if getattr(self, k) is None:
                setattr(self, k, v)


@dataclass
class OuterCore:
    material: str                   # FEMM library name, e.g. "Pure iron, annealed"
    r_in_mm: float
    r_out_mm: float
    length_mm: float
    cap_mm: float = 0.0             # end-cap thickness; 0 = plain shell


@dataclass
class CoilType:
    name: str
    r_in_mm: float                  # winding inner radius (= tube outer radius)
    r_out_mm: float
    length_mm: float                # along the tube
    wire: Wire
    outer_core: Optional[OuterCore] = None


@dataclass
class CoilInstance:
    type: str                       # CoilType.name
    angle_deg: float                # coil centre, from the lock along travel
    # position controller only: switch on when the ball's local x reaches on_x_mm
    # (x = 0 at the coil centre, negative = still approaching), off when it reaches off_x_mm
    on_x_mm: Optional[float] = None
    off_x_mm: Optional[float] = None
    polarity: int = 1               # winding direction; matters only for neighbour coupling


@dataclass
class ScheduleEntry:
    t_ms: float                     # from this time on …
    on: list[int]                   # … exactly these coils (1-based) are on; others recuperate


@dataclass
class Pulse:
    coil: int                       # 1-based
    on_ms: float                    # switch on …
    off_ms: float                   # … and off (then the current decays); every pulse its own


@dataclass
class Planner:
    """Rough speed-aware switch points (controller mode "planned"). Coil k switches on when the
    projectile's local x reaches on_x_mm − v·on_lead and off at off_x_mm − v·off_lead (v = speed
    at that moment), so every pulse gets its own timing. A lead of None is estimated from the
    coil: the current rise time L·I/V_bus (on) and the turn-off time of the drive topology (off),
    each times its scale."""
    on_lead_s: Optional[float] = None
    off_lead_s: Optional[float] = None
    on_lead_scale: float = 1.0
    off_lead_scale: float = 1.0
    on_x_min_mm: Optional[float] = None     # earliest switch-on (caps how many coils overlap)


@dataclass
class Homing:
    """Before the shot: walk the coils once round the ring, one at a time from the coil after
    `coil` to `coil` itself, each on for step_ms (`coil` for step_ms + hold_ms), then all off for
    settle_ms; wherever the projectile rested, the walk should leave it at `coil`'s centre. The
    shot's controller starts after that (fixed timings shifted by the homing time)."""
    coil: int = 1
    step_ms: float = 300.0
    hold_ms: float = 500.0
    settle_ms: float = 0.0


@dataclass
class Controller:
    mode: str = "position"          # "position": fixed coil on_x/off_x windows (ideal sensors)
                                    # "planned":  speed-dependent windows (Planner), per pulse
                                    # "pulses":   fixed timings, one {coil, on_ms, off_ms} per
                                    #             pulse (inline `pulses` or a CSV `pulses_file`)
                                    # "schedule": fixed timings as time → set of coils on
    schedule: list[ScheduleEntry] = field(default_factory=list)
    pulses: list[Pulse] = field(default_factory=list)
    pulses_file: Optional[str] = None
    planner: Planner = field(default_factory=Planner)
    derived_from: Optional[str] = None  # fixed timings: the mode ("position" / "planned") they
                                        # were computed with, used to recompute them
    homing: Optional[Homing] = None

@dataclass
class Projectile:
    """A rounded rod along the tube: cylinder of radius r and length L whose ends are rounded
    with corner radius c. Defaults give a sphere (L = 2r, c = r); c = r with L > 2r is a capsule,
    c = 0 a plain cylinder.

    Spheres can form a chain of `count` balls in a row, each rolling, moving together:
    - contact "free": balls touch (magnetic gap `gap_mm`); neighbours spin the same way, so
      their surfaces slide at 2·v (μ = mu_ball). The coils may pull the chain apart (flagged).
    - spacer_radius_mm: a smaller steel ball between each pair; it does not reach the wall,
      so it counter-rotates and the contacts roll (rolling coefficient c_rr_contact).
    - contact "cage": a plastic cage holds the balls `gap_mm` apart (its web thickness). It
      pushes and pulls, so the chain cannot separate; balls rub on the pockets at v
      (μ = mu_cage), and the cage itself (cage_mass_g) slides on the tube wall (mu_slide).
    - spacers + cage: the spacers carry the push (rolling), the cage only the pull (pockets)."""
    radius_mm: float
    material: str = "1018 Steel (hot rolled)"
    length_mm: Optional[float] = None         # default 2·radius
    corner_radius_mm: Optional[float] = None  # default radius
    mass_g: Optional[float] = None            # one element; default: solid steel of this shape
    rolling: Optional[bool] = None            # default: a sphere rolls (+2/5 m of spin inertia),
                                              # anything else slides (tube.mu_slide)
    count: int = 1                            # balls in the chain (spheres only)
    gap_mm: float = 0.05                      # magnetic gap between neighbouring elements (FEMM)
    contact: str = "free"                     # "free" or "cage"
    mu_ball: float = 0.1                      # free: sliding friction where balls touch
    spacer_radius_mm: Optional[float] = None  # free: spacer balls between the main balls
    c_rr_contact: float = 0.002               # rolling resistance at ball-spacer contacts
    mu_cage: float = 0.15                     # cage: balls on the pockets (POM on steel)
    cage_mass_g: float = 0.0                  # cage: its own mass, sliding on the wall
    eddy_currents: bool = False               # eddy currents in the balls (AC FEMM tables,
                                              # coilsim/eddy.py): drag, coil loss, weaker pull

    def __post_init__(self):
        if self.length_mm is None:
            self.length_mm = 2 * self.radius_mm
        if self.corner_radius_mm is None:
            self.corner_radius_mm = self.radius_mm
        if self.rolling is None:
            self.rolling = self.is_sphere

    @property
    def is_sphere(self) -> bool:
        r = self.radius_mm
        return math.isclose(self.length_mm, 2 * r) and math.isclose(self.corner_radius_mm, r)

    @property
    def volume_m3(self) -> float:
        """Cylinder minus the material the rounded ends cut away: each end is ∫ π·ρ(z)² dz with
        ρ = (r − c) + √(c² − z²) over the corner height c."""
        r, L, c = self.radius_mm / 1000, self.length_mm / 1000, self.corner_radius_mm / 1000
        a = r - c
        end = math.pi * (a * a * c + math.pi * a * c * c / 2 + 2 * c ** 3 / 3)
        return math.pi * r * r * (L - 2 * c) + 2 * end

    @property
    def element_mass_kg(self) -> float:
        if self.mass_g is not None:
            return self.mass_g / 1000
        return STEEL_DENSITY * self.volume_m3

    @property
    def spacer_mass_kg(self) -> float:
        r = (self.spacer_radius_mm or 0.0) / 1000
        return STEEL_DENSITY * 4 / 3 * math.pi * r ** 3

    @property
    def elements(self) -> list[tuple[str, float]]:
        """The chain front to back as (kind, radius_mm): main balls, with spacers in between."""
        out = []
        for k in range(self.count):
            if k and self.spacer_radius_mm:
                out.append(("spacer", self.spacer_radius_mm))
            out.append(("main", self.radius_mm))
        return out

    @property
    def balls_mass_kg(self) -> float:
        """Everything that rolls: main balls and spacers."""
        return self.count * self.element_mass_kg + (self.count - 1) * self.spacer_mass_kg

    @property
    def mass_kg(self) -> float:
        cage = self.cage_mass_g / 1000 if self.contact == "cage" else 0.0
        return self.balls_mass_kg + cage

    @property
    def chain_length_mm(self) -> float:
        if self.count == 1:
            return self.length_mm
        sizes = [2 * r for _, r in self.elements]
        return sum(sizes) + (len(sizes) - 1) * self.gap_mm


@dataclass
class Tube:
    inner_radius_mm: float          # the bore the ball runs in
    outer_radius_mm: float          # inner + wall thickness
    coil_clearance_mm: float = 0.2  # min. gap between the tube and a coil's winding (former, play)
    c_rr: float = 0.003             # rolling-resistance coefficient (design.md: 0.002–0.005)
    mu_slide: float = 0.1           # sliding friction, for projectiles that cannot roll
    drag_cd: float = 0.5            # air drag coefficient of the ball (open-air model)
    air_density: float = 1.2
    # bore wall material, for the contact-pressure check (defaults: cast epoxy, design.md)
    wall_e_gpa: float = 3.0
    wall_poisson: float = 0.35
    wall_strength_mpa: float = 100.0  # compressive strength to compare peak pressure against
    mu_grip: float = 0.3            # static friction ball–wall: what keeps a pushed ball rolling
    # air: "open" — the ball's own form drag (drag_cd); "column" — a sealed ring, the ball a
    # leaky piston driving the whole air column round (mechanics.air_column)
    air_model: str = "open"
    air_pressure_kpa: Optional[float] = None   # scales air_density (101.325 kPa = as given)


@dataclass
class Ring:
    radius_m: float
    exit_after_laps: int            # lock opens when the ball reaches it for the n-th time
    gravity: float = 9.81
    # "horizontal": gravity is across the ring plane and only adds to the wall load (hypot);
    # "vertical": gravity lies in the ring plane, pulling along the tube (−m·g·sin φ) and
    # pressing on the wall (m·|v²/R + g·cos φ|), φ from the lowest point at bottom_deg
    orientation: str = "horizontal"
    bottom_deg: float = 0.0


@dataclass
class BusClamp:
    """Protection that dumps energy when the bus voltage rises (recuperation it cannot return)."""
    type: str = "tvs"               # "tvs": conducts (V_bus − v_on)/r above v_on
                                    # "brake": resistor r switched across the bus above v_on,
                                    #          released below v_off
    v_on: float = 27.0
    v_off: Optional[float] = None   # brake only
    r: float = 0.05                 # TVS dynamic resistance / brake resistor, Ω


@dataclass
class Ratings:
    """Part limits for the stress check; a peak above one is flagged. None = not checked."""
    coil_current_a: Optional[float] = None
    source_current_a: Optional[float] = None    # either direction
    bus_voltage_v: Optional[float] = None
    switch_voltage_v: Optional[float] = None    # MOSFET drain-source when off
    coil_temp_c: Optional[float] = None


@dataclass
class Electronics:
    topology: str = "C"             # turn-off option from electronics.md: "A", "B" or "C"
    # source: V_oc − R_int·I, current limited to I_max (out) and I_sink_max (back in)
    v_oc: float = 22.0              # open-circuit voltage at the start of the shot
    r_int: float = 0.06
    i_max: float = 40.0
    i_sink_max: Optional[float] = None      # default i_max; 0 = cannot take recuperated energy
    capacity_ah: Optional[float] = None     # charge left at the start; None = V_oc stays fixed
    v_oc_empty: Optional[float] = None      # V_oc when that charge is used up (linear in between)
    c_bus: float = 2200e-6
    bus_clamp: Optional[BusClamp] = None
    # switches
    r_on: float = 0.01              # per MOSFET
    v_diode: float = 0.7            # diode drop: v_diode + r_diode·I
    r_diode: float = 0.0
    v_clamp: float = 30.0           # option B Zener/TVS voltage
    switch_delay_s: float = 0.0     # gate driver + MOSFET: command → switch, for every transition
    # current regulation (PWM chopping): hold the coil current within i_limit ± i_band/2
    i_limit: Optional[float] = None
    i_band: float = 0.2
    ratings: Ratings = field(default_factory=Ratings)


@dataclass
class Start:
    angle_deg: float                # initial ball position, from the lock along travel
    v: float = 0.0
    coil_temp_c: float = 20.0       # all coils, at the start of the shot


@dataclass
class TableSpec:
    x_step_mm: float = 1.0
    x_max_mm: Optional[float] = None   # default: length/2 + 3·r_out
    n_currents: int = 6                # non-zero current levels
    i_max: Optional[float] = None      # default: 1.25 · V_oc / R_coil
    # neighbouring coils: "none" (single-coil tables only) or "pair" (two-coil tables: mutual
    # coupling and both coils' forces when two neighbours carry current together)
    coupling: str = "none"
    pair_n_sigma: int = 6              # current-sum levels, up to 2 · i_max
    pair_n_share: int = 7              # levels of coil B's share of the current (0 … 1)


@dataclass
class RunSpec:
    t_max_s: float = 10.0
    log_dt_s: float = 1e-3          # log interval, normally
    log_dt_active_s: float = 1e-4   # … while busy: a coil recuperating, or on and near the ball
    ds_max_mm: float = 0.2          # max ball travel per integration step
    dt_max_s: float = 2e-4
    dt_min_s: float = 2e-7
    di_frac: float = 0.01           # max current change per step, fraction of V_oc/R
    viz_const_dt_s: float = 0.005   # constant-time animation: simulated time per frame
    viz_dt_s: float = 0.01          # variable-time animation: frame interval while coasting
    viz_dt_active_s: float = 1e-3   # … and while busy (see log_dt_active_s)


@dataclass
class Config:
    name: str
    coil_types: dict[str, CoilType]
    coils: list[CoilInstance]
    projectile: Projectile
    tube: Tube
    ring: Ring
    electronics: Electronics
    start: Start
    controller: Controller = field(default_factory=Controller)
    table: TableSpec = field(default_factory=TableSpec)
    run: RunSpec = field(default_factory=RunSpec)

    def validate(self) -> None:
        p, t = self.projectile, self.tube
        if t.inner_radius_mm <= p.radius_mm:
            raise ValueError("tube inner radius must be larger than the projectile radius")
        if not 0 <= p.corner_radius_mm <= p.radius_mm or p.length_mm < 2 * p.corner_radius_mm:
            raise ValueError("projectile: need 0 ≤ corner_radius ≤ radius and length ≥ 2·corner_radius")
        if p.rolling and not p.is_sphere:
            raise ValueError("projectile: only a sphere can roll; a rod slides (tube.mu_slide)")
        if p.count < 1 or (p.count > 1 and not p.is_sphere):
            raise ValueError("projectile: count ≥ 1, and only spheres form a chain")
        if p.gap_mm <= 0 or min(p.mu_ball, p.mu_cage, p.c_rr_contact, p.cage_mass_g) < 0:
            raise ValueError("projectile: need gap_mm > 0 and non-negative friction / mass")
        if p.contact not in ("free", "cage"):
            raise ValueError("projectile.contact must be 'free' or 'cage'")
        if p.spacer_radius_mm is not None:
            if not 0 < p.spacer_radius_mm < p.radius_mm:
                raise ValueError("projectile: 0 < spacer_radius_mm < radius_mm (a spacer must "
                                 "not reach the wall, or it cannot counter-rotate)")

        if t.outer_radius_mm <= t.inner_radius_mm:
            raise ValueError("tube outer radius must exceed its inner radius (wall thickness > 0)")
        el = self.electronics
        if el.topology not in ("A", "B", "C"):
            raise ValueError("electronics.topology must be A, B or C")
        if (el.capacity_ah is None) != (el.v_oc_empty is None):
            raise ValueError("electronics: give capacity_ah and v_oc_empty together")
        if el.capacity_ah is not None and not (0 < el.v_oc_empty < el.v_oc and el.capacity_ah > 0):
            raise ValueError("electronics: need capacity_ah > 0 and 0 < v_oc_empty < v_oc")
        if el.i_sink_max is not None and el.i_sink_max < 0:
            raise ValueError("electronics.i_sink_max must be ≥ 0")
        if el.i_limit is not None and not 0 < el.i_band < 2 * el.i_limit:
            raise ValueError("electronics: need 0 < i_band < 2·i_limit")
        if el.switch_delay_s < 0:
            raise ValueError("electronics.switch_delay_s must be ≥ 0")
        bc = el.bus_clamp
        if bc:
            if bc.type not in ("tvs", "brake"):
                raise ValueError("electronics.bus_clamp.type must be 'tvs' or 'brake'")
            if bc.v_on <= el.v_oc or bc.r <= 0:
                raise ValueError("electronics.bus_clamp: need v_on > v_oc and r > 0")
            if bc.type == "brake" and (bc.v_off is None or not el.v_oc < bc.v_off < bc.v_on):
                raise ValueError("electronics.bus_clamp: brake needs v_oc < v_off < v_on")
        ring = RingGeometry(self.ring.radius_m)
        if not p.is_sphere:
            pf = projectile_fit(self.ring.radius_m, t.inner_radius_mm / 1000, p.radius_mm / 1000,
                                p.length_mm / 1000, p.corner_radius_mm / 1000)
            if pf.margin < 0:
                raise ValueError(
                    f"projectile: a straight {p.length_mm} mm rod of radius {p.radius_mm} mm does not "
                    f"fit the curved bore (inner radius {t.inner_radius_mm} mm on a "
                    f"{self.ring.radius_m * 1000:g} mm ring); at most {pf.max_length * 1000:.1f} mm")
        for ct in self.coil_types.values():
            # end caps reach down to the coil bore, so with caps the bore is as long as the core
            oc = ct.outer_core
            bore_len = max(ct.length_mm, oc.length_mm) if oc and oc.cap_mm > 0 else ct.length_mm
            fit = ring.coil_fit(t.outer_radius_mm / 1000, bore_len / 1000)
            need = fit.min_bore_radius * 1000 + t.coil_clearance_mm
            if ct.r_in_mm < need:
                raise ValueError(
                    f"coil type {ct.name}: r_in_mm={ct.r_in_mm} is too small for the curved tube — "
                    f"a straight {bore_len} mm bore over a tube of outer radius "
                    f"{t.outer_radius_mm} mm on a {self.ring.radius_m * 1000:g} mm ring needs "
                    f"{fit.min_bore_radius * 1000:.3f} mm + {t.coil_clearance_mm} mm clearance "
                    f"= {need:.3f} mm")
            if ct.r_out_mm <= ct.r_in_mm:
                raise ValueError(f"coil type {ct.name}: r_out must exceed r_in")
            oc = ct.outer_core
            if oc and (oc.r_in_mm < ct.r_out_mm or oc.r_out_mm <= oc.r_in_mm
                       or oc.length_mm < ct.length_mm):
                raise ValueError(f"coil type {ct.name}: outer core must enclose the winding")
        if self.table.coupling not in ("none", "pair"):
            raise ValueError("table.coupling must be 'none' or 'pair'")
        if self.table.pair_n_share < 3 or self.table.pair_n_sigma < 1:
            raise ValueError("table: need pair_n_share ≥ 3 and pair_n_sigma ≥ 1")
        ctl = self.controller
        if ctl.mode not in ("position", "planned", "schedule", "pulses"):
            raise ValueError("controller.mode must be 'position', 'planned', 'schedule' or 'pulses'")
        for k, c in enumerate(self.coils):
            if c.type not in self.coil_types:
                raise ValueError(f"coil {k + 1}: unknown type {c.type!r}")
            if ctl.mode in ("position", "planned") and (c.on_x_mm is None or c.off_x_mm is None
                                                        or c.on_x_mm >= c.off_x_mm):
                raise ValueError(f"coil {k + 1}: {ctl.mode} mode needs on_x_mm < off_x_mm")
        if ctl.mode == "pulses":
            if not ctl.pulses:
                raise ValueError("controller: pulses mode needs pulses (or a pulses_file)")
            for pu in ctl.pulses:
                if not 1 <= pu.coil <= len(self.coils) or not 0 <= pu.on_ms < pu.off_ms:
                    raise ValueError(f"controller.pulses: bad pulse {pu}")
        if ctl.mode == "schedule":
            if not ctl.schedule:
                raise ValueError("controller.schedule is empty")
            times = [e.t_ms for e in ctl.schedule]
            if times[0] < 0 or any(b <= a for a, b in zip(times, times[1:])):
                raise ValueError("controller.schedule times must be ≥ 0 and strictly increasing")
            for e in ctl.schedule:
                if len(set(e.on)) != len(e.on) or any(not 1 <= k <= len(self.coils) for k in e.on):
                    raise ValueError(f"controller.schedule at {e.t_ms} ms: bad coil numbers {e.on}")
        if self.ring.exit_after_laps < 1:
            raise ValueError("ring.exit_after_laps must be ≥ 1")
        if self.ring.orientation not in ("horizontal", "vertical"):
            raise ValueError("ring.orientation must be 'horizontal' or 'vertical'")
        if self.tube.air_model not in ("open", "column"):
            raise ValueError("tube.air_model must be 'open' or 'column'")
        if self.tube.air_pressure_kpa is not None and self.tube.air_pressure_kpa < 0:
            raise ValueError("tube.air_pressure_kpa must be ≥ 0")
        h = self.controller.homing
        if h is not None:
            if not 1 <= h.coil <= len(self.coils):
                raise ValueError(f"controller.homing.coil must be 1 … {len(self.coils)}")
            if h.step_ms <= 0 or h.hold_ms < 0 or h.settle_ms < 0:
                raise ValueError("controller.homing: need step_ms > 0, hold_ms ≥ 0, settle_ms ≥ 0")
        if self.table.i_max is not None and el.i_limit is not None \
                and el.i_limit + el.i_band / 2 > self.table.i_max:
            raise ValueError(f"table.i_max={self.table.i_max} A is below the regulated peak "
                             f"i_limit + i_band/2 = {el.i_limit + el.i_band / 2} A: the run would "
                             f"extrapolate beyond the FEMM table")

    def to_dict(self) -> dict:
        return asdict(self)


def _coil_type(d: dict) -> CoilType:
    d = dict(d)
    d["wire"] = Wire(**d["wire"])
    if d.get("outer_core"):
        d["outer_core"] = OuterCore(**d["outer_core"])
    return CoilType(**d)


def _electronics(d: dict) -> Electronics:
    d = dict(d)
    if d.get("bus_clamp"):
        d["bus_clamp"] = BusClamp(**d["bus_clamp"])
    d["ratings"] = Ratings(**d.get("ratings", {}))
    return Electronics(**d)


def read_pulses_csv(path: str) -> list[Pulse]:
    import csv
    with open(path) as f:
        return [Pulse(int(r["coil"]), float(r["on_ms"]), float(r["off_ms"]))
                for r in csv.DictReader(f)]


def _controller(d: dict, base_dir: Optional[str] = None) -> Controller:
    pulses = [Pulse(**p) for p in d.get("pulses", [])]
    pf = d.get("pulses_file")
    if pf:
        path = pf if os.path.isabs(pf) else os.path.join(base_dir or os.getcwd(), pf)
        pulses = read_pulses_csv(path)
    return Controller(mode=d.get("mode", "position"),
                      schedule=[ScheduleEntry(**e) for e in d.get("schedule", [])],
                      pulses=pulses, pulses_file=pf, planner=Planner(**d.get("planner", {})),
                      derived_from=d.get("derived_from"),
                      homing=Homing(**d["homing"]) if d.get("homing") else None)


def from_dict(d: dict, base_dir: Optional[str] = None) -> Config:
    types = [_coil_type(t) for t in d["coil_types"]]
    cfg = Config(
        name=d["name"],
        coil_types={t.name: t for t in types},
        coils=[CoilInstance(**c) for c in d["coils"]],
        projectile=Projectile(**d["projectile"]),
        tube=Tube(**d["tube"]),
        ring=Ring(**d["ring"]),
        electronics=_electronics(d.get("electronics", {})),
        start=Start(**d["start"]),
        controller=_controller(d.get("controller", {}), base_dir),
        table=TableSpec(**d.get("table", {})),
        run=RunSpec(**d.get("run", {})),
    )
    cfg.validate()
    return cfg


def load(path_or_dict) -> Config:
    if isinstance(path_or_dict, Config):
        path_or_dict.validate()
        return path_or_dict
    if isinstance(path_or_dict, dict):
        return from_dict(path_or_dict)
    with open(path_or_dict) as f:
        return from_dict(json.load(f), os.path.dirname(os.path.abspath(path_or_dict)))


# The design envelope (design.md, "Design Envelope"): extra-low voltage, modest pulse current.
ENVELOPE = {"bus_v": 60.0, "coil_a": 40.0, "shot_energy_j": 2000.0}


def envelope_warnings(cfg: Config, summary: dict | None = None) -> list[str]:
    """Where a config (and, given its summary, a run) leaves the design envelope. Warnings,
    not errors: going outside is allowed with a stated reason."""
    el, env, out = cfg.electronics, ENVELOPE, []
    if el.v_oc > env["bus_v"]:
        out.append(f"bus {el.v_oc:g} V above the {env['bus_v']:g} V extra-low-voltage limit")
    if el.bus_clamp and el.bus_clamp.v_on > env["bus_v"]:
        out.append(f"bus clamp at {el.bus_clamp.v_on:g} V lets the bus exceed {env['bus_v']:g} V")
    if el.i_limit is not None and el.i_limit > env["coil_a"]:
        out.append(f"coil current limit {el.i_limit:g} A above {env['coil_a']:g} A")
    if summary:
        if summary["peaks"]["coil_current_a"] > 1.02 * env["coil_a"]:
            out.append(f"coil current reached {summary['peaks']['coil_current_a']:.1f} A")
        if summary["peaks"]["bus_voltage_v"] > env["bus_v"]:
            out.append(f"bus reached {summary['peaks']['bus_voltage_v']:.1f} V")
        if summary["energy_J"]["source"] > env["shot_energy_j"]:
            out.append(f"shot drew {summary['energy_J']['source']:.0f} J, above "
                       f"{env['shot_energy_j']:g} J")
    return out
