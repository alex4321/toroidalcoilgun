"""Shot configuration: plain JSON → dataclasses.

Units in the JSON follow the field names: *_mm, *_m, *_g, *_deg, *_s; volts, amps, ohms, farads
otherwise. Angles on the ring are measured from the lock along the direction of travel.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field, asdict
from typing import Optional

STEEL_DENSITY = 7850.0  # kg/m³


@dataclass
class Wire:
    d_cu_mm: float                  # bare copper diameter
    d_ins_mm: float                 # outer diameter including insulation
    resistivity: float = 1.72e-8    # Ω·m (copper, 20 °C)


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
    on_x_mm: float                  # switch on when the ball's local x reaches this (x = 0 at coil centre)
    off_x_mm: float                 # switch off when it reaches this
    polarity: int = 1               # winding direction; matters only for neighbour coupling


@dataclass
class Projectile:
    radius_mm: float
    material: str = "1018 Steel (hot rolled)"
    mass_g: Optional[float] = None  # default: solid steel sphere
    rolling: bool = True            # rolling ball: +2/5 m of rotational inertia

    @property
    def mass_kg(self) -> float:
        if self.mass_g is not None:
            return self.mass_g / 1000
        return STEEL_DENSITY * 4 / 3 * math.pi * (self.radius_mm / 1000) ** 3


@dataclass
class Tube:
    bore_radius_mm: float
    outer_radius_mm: float
    c_rr: float = 0.003             # rolling-resistance coefficient (design.md: 0.002–0.005)
    drag_cd: float = 0.5            # air drag coefficient of the ball (open-air model)
    air_density: float = 1.2


@dataclass
class Ring:
    radius_m: float
    exit_after_laps: int            # lock opens when the ball reaches it for the n-th time
    gravity: float = 9.81           # horizontal ring: gravity adds to the wall load, not along s


@dataclass
class Electronics:
    topology: str = "C"             # turn-off option from electronics.md: "A", "B" or "C"
    v_oc: float = 22.0
    r_int: float = 0.06
    i_max: float = 40.0
    c_bus: float = 2200e-6
    r_on: float = 0.01              # per MOSFET
    v_diode: float = 0.7
    v_clamp: float = 30.0           # option B Zener/TVS voltage


@dataclass
class Start:
    angle_deg: float                # initial ball position, from the lock along travel
    v: float = 0.0


@dataclass
class TableSpec:
    x_step_mm: float = 1.0
    x_max_mm: Optional[float] = None   # default: length/2 + 3·r_out
    n_currents: int = 6                # non-zero current levels
    i_max: Optional[float] = None      # default: 1.25 · V_oc / R_coil


@dataclass
class RunSpec:
    t_max_s: float = 10.0
    log_dt_s: float = 1e-3          # log interval while all coils are idle
    log_dt_active_s: float = 1e-4   # log interval while any coil carries current
    ds_max_mm: float = 0.2          # max ball travel per integration step
    dt_max_s: float = 2e-4
    dt_min_s: float = 2e-7
    di_frac: float = 0.01           # max current change per step, fraction of V_oc/R
    viz_const_dt_s: float = 0.005   # constant-time animation: simulated time per frame
    viz_dt_s: float = 0.01          # variable-time animation: frame interval while coasting
    viz_dt_active_s: float = 1e-3   # … and while any coil is active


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
    table: TableSpec = field(default_factory=TableSpec)
    run: RunSpec = field(default_factory=RunSpec)

    def validate(self) -> None:
        p, t = self.projectile, self.tube
        if t.bore_radius_mm <= p.radius_mm:
            raise ValueError("tube bore must be larger than the ball")
        if t.outer_radius_mm <= t.bore_radius_mm:
            raise ValueError("tube outer radius must exceed the bore")
        if self.electronics.topology not in ("A", "B", "C"):
            raise ValueError("electronics.topology must be A, B or C")
        for ct in self.coil_types.values():
            if ct.r_in_mm < t.outer_radius_mm:
                raise ValueError(f"coil type {ct.name}: winding cuts into the tube")
            if ct.r_out_mm <= ct.r_in_mm:
                raise ValueError(f"coil type {ct.name}: r_out must exceed r_in")
            oc = ct.outer_core
            if oc and (oc.r_in_mm < ct.r_out_mm or oc.r_out_mm <= oc.r_in_mm
                       or oc.length_mm < ct.length_mm):
                raise ValueError(f"coil type {ct.name}: outer core must enclose the winding")
        for k, c in enumerate(self.coils):
            if c.type not in self.coil_types:
                raise ValueError(f"coil {k + 1}: unknown type {c.type!r}")
            if c.on_x_mm >= c.off_x_mm:
                raise ValueError(f"coil {k + 1}: on_x_mm must be before off_x_mm")
        if self.ring.exit_after_laps < 1:
            raise ValueError("ring.exit_after_laps must be ≥ 1")

    def to_dict(self) -> dict:
        return asdict(self)


def _coil_type(d: dict) -> CoilType:
    d = dict(d)
    d["wire"] = Wire(**d["wire"])
    if d.get("outer_core"):
        d["outer_core"] = OuterCore(**d["outer_core"])
    return CoilType(**d)


def from_dict(d: dict) -> Config:
    types = [_coil_type(t) for t in d["coil_types"]]
    cfg = Config(
        name=d["name"],
        coil_types={t.name: t for t in types},
        coils=[CoilInstance(**c) for c in d["coils"]],
        projectile=Projectile(**d["projectile"]),
        tube=Tube(**d["tube"]),
        ring=Ring(**d["ring"]),
        electronics=Electronics(**d.get("electronics", {})),
        start=Start(**d["start"]),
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
        return from_dict(json.load(f))
