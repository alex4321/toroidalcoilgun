"""Time-domain shot simulation: circuits, magnetics (from tables) and mechanics in one loop.

State y = [s, v, i_1 … i_n, V_bus, energy accumulators…]. FEMM is never called here: coil k's
force and flux linkage come from its type's table at the ball's local x_k = s − s_k.

Per coil:   dλ/dt = V_k − R·i   with λ = λ(x, i)   ⇒   di/dt = (V_k − R·i − ∂λ/∂x·v) / (∂λ/∂i)
Ball:       m_eff·dv/dt = Σ F_k(x_k, i_k) − F_friction − F_drag
Bus:        C·dV_bus/dt = I_source − Σ I_bus,k

Switch states only change between steps (controller, diode cut-off), so each RK4 step integrates
a smooth system. The step size adapts: short while currents change fast, long while coasting.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .circuit import DECAY, IDLE, ON, coil_drive, source_current
from .config import Config
from .mechanics import drag_force, effective_mass, friction_force, normal_force
from .ring import RingGeometry
from .table import CoilTable
from .winding import winding

# energy accumulators, in order after V_bus
E_NAMES = ("source", "source_r_int", "coil_joule", "switch", "diode_clamp", "friction", "drag",
           "mech_work")
I_EPS = 1e-3          # A: below this a coil counts as carrying no current (active-coil check)


@dataclass
class Coil:
    name: str
    s: float            # centre position on the ring, m
    table: CoilTable
    resistance: float
    on_x: float | None  # m, position controller only
    off_x: float | None


@dataclass
class Event:
    t: float
    kind: str
    text: str
    coil: int | None = None     # 1-based coil number for on / off / decayed events


@dataclass
class SimResult:
    records: list = field(default_factory=list)
    events: list = field(default_factory=list)
    summary: dict = field(default_factory=dict)


class Simulator:
    def __init__(self, cfg: Config, tables: dict[str, CoilTable]):
        self.cfg = cfg
        self.ring = RingGeometry(cfg.ring.radius_m)
        self.coils = []
        for k, ci in enumerate(cfg.coils):
            ct = cfg.coil_types[ci.type]
            mm = lambda v: None if v is None else v / 1000  # noqa: E731
            self.coils.append(Coil(f"C{k + 1}", self.ring.s_of_angle(ci.angle_deg), tables[ci.type],
                                   winding(ct).resistance, mm(ci.on_x_mm), mm(ci.off_x_mm)))
        self.n = len(self.coils)
        p, t = cfg.projectile, cfg.tube
        self.m = p.mass_kg
        self.m_eff = effective_mass(self.m, p.rolling)
        self.rb = p.radius_mm / 1000
        self.iv_bus = 2 + self.n
        self.ie = self.iv_bus + 1

    # -- physics ----------------------------------------------------------------------------
    def deriv(self, y, states) -> list:
        return self._deriv(y, states, None)

    def deriv_detail(self, y, states) -> tuple[list, dict]:
        """Like deriv, plus the forces / currents / voltages behind it (for logging)."""
        aux = {}
        return self._deriv(y, states, aux), aux

    def _deriv(self, y, states, aux):
        cfg, el = self.cfg, self.cfg.electronics
        detail = aux is not None
        s, v, v_bus = y[0], y[1], y[self.iv_bus]
        dy = [0.0] * len(y)
        f_mag = i_bus = p_joule = p_sw = p_d = 0.0
        coil_info = []
        for k, c in enumerate(self.coils):
            i = y[2 + k]
            st = states[k]
            x = self.ring.local_x(s, c.s)
            if st == IDLE:
                if detail:
                    coil_info.append((st, 0.0, 0.0, x, 0.0))
                continue
            F, lam, dli, dlx = c.table.eval(x, i)
            d = coil_drive(el, st, i, v_bus)
            dy[2 + k] = (d.v_coil - c.resistance * i - dlx * v) / dli
            f_mag += F
            i_bus += d.i_bus
            p_joule += c.resistance * i * i
            p_sw += d.p_switch
            p_d += d.p_diode
            if detail:
                coil_info.append((st, i, d.v_coil, x, F))
        i_src = source_current(el, v_bus)
        normal = normal_force(self.m, v, cfg.ring.radius_m, cfg.ring.gravity)
        f_fr = friction_force(cfg.tube.c_rr, normal, v)
        f_dr = drag_force(cfg.tube.air_density, cfg.tube.drag_cd, self.rb, v)
        dy[0] = v
        dy[1] = (f_mag - f_fr - f_dr) / self.m_eff
        dy[self.iv_bus] = (i_src - i_bus) / el.c_bus
        e = self.ie
        dy[e + 0] = el.v_oc * i_src
        dy[e + 1] = (el.v_oc - v_bus) * i_src
        dy[e + 2] = p_joule
        dy[e + 3] = p_sw
        dy[e + 4] = p_d
        dy[e + 5] = f_fr * v
        dy[e + 6] = f_dr * v
        dy[e + 7] = f_mag * v
        if detail:
            aux.update(f_mag=f_mag, f_fric=f_fr, f_drag=f_dr, i_src=i_src, i_bus=i_bus,
                       normal=normal, coils=coil_info)
        return dy

    def busy(self, y, states) -> bool:
        """Something worth watching closely: a coil recuperating, or an on coil near the ball.

        A coil that is on while the ball is still out of its reach only builds up current and
        heat; that is logged (and animated) at the coasting rate.
        """
        for k, c in enumerate(self.coils):
            if states[k] == DECAY:
                return True
            if states[k] == ON and abs(self.ring.local_x(y[0], c.s)) < c.table.x_reach:
                return True
        return False

    def stored_magnetic(self, y) -> float:
        return sum(c.table.stored_energy(self.ring.local_x(y[0], c.s), y[2 + k])
                   for k, c in enumerate(self.coils) if y[2 + k] > 0)

    def choose_dt(self, y, dy, states) -> float:
        r = self.cfg.run
        dt = r.dt_max_s
        v = abs(y[1])
        if v > 0:
            dt = min(dt, r.ds_max_mm / 1000 / v)
        i_ref = self.cfg.electronics.v_oc
        for k, c in enumerate(self.coils):
            if states[k] != IDLE and dy[2 + k] != 0:
                dt = min(dt, r.di_frac * i_ref / c.resistance / abs(dy[2 + k]))
            if states[k] == DECAY and dy[2 + k] < 0:
                # land just past the zero crossing, so the diode cut-off happens at the same point
                # whatever the step history (an open-loop schedule amplifies such differences)
                dt = min(dt, 1.001 * y[2 + k] / -dy[2 + k])
        el = self.cfg.electronics
        dt = min(dt, el.r_int * el.c_bus)          # keep the bus RC explicit-stable
        return max(dt, r.dt_min_s)

    def rk4(self, y, dt, states):
        k1 = self.deriv(y, states)
        y2 = [a + 0.5 * dt * b for a, b in zip(y, k1)]
        k2 = self.deriv(y2, states)
        y3 = [a + 0.5 * dt * b for a, b in zip(y, k2)]
        k3 = self.deriv(y3, states)
        y4 = [a + dt * b for a, b in zip(y, k3)]
        k4 = self.deriv(y4, states)
        return [a + dt / 6 * (b + 2 * c + 2 * d + e) for a, b, c, d, e in zip(y, k1, k2, k3, k4)]

    # -- run ---------------------------------------------------------------------------------
    def run(self, on_record=None) -> SimResult:
        cfg, ring = self.cfg, self.ring
        res = SimResult()
        y = [0.0] * (self.ie + len(E_NAMES))
        y[0] = ring.s_of_angle(cfg.start.angle_deg)
        y[1] = cfg.start.v
        y[self.iv_bus] = cfg.electronics.v_oc
        states = [IDLE] * self.n
        t = 0.0
        next_log = 0.0
        passes = ring.lock_passes(y[0])
        ke0 = 0.5 * self.m_eff * y[1] ** 2
        ecap0 = 0.5 * cfg.electronics.c_bus * y[self.iv_bus] ** 2
        e_clip = 0.0
        on_since = [None] * self.n
        off_since = [None] * self.n
        flagged = False
        flag_time = 0.0
        on_time = 0.0
        v_max = abs(y[1])
        outcome = "timeout"
        steps = 0

        def event(kind, text, coil=None):
            res.events.append(Event(t, kind, text, coil))

        schedule = [(e.t_ms / 1000, set(e.on)) for e in cfg.controller.schedule]
        by_schedule = cfg.controller.mode == "schedule"
        sched_i = 0
        sched_on: set = set()

        event("start", f"ball at θ={ring.angle_of_s(y[0]):.1f}°, v={y[1]:.3f} m/s; "
                       f"{self.n} coils, topology {cfg.electronics.topology}, "
                       f"exit after {cfg.ring.exit_after_laps} laps")

        def record(y, dy, aux, states):
            v = y[1]
            ke = 0.5 * self.m_eff * v * v
            w_mag = self.stored_magnetic(y)
            ecap = 0.5 * cfg.electronics.c_bus * y[self.iv_bus] ** 2
            E = {n: y[self.ie + j] for j, n in enumerate(E_NAMES)}
            losses = sum(E[n] for n in ("source_r_int", "coil_joule", "switch", "diode_clamp",
                                        "friction", "drag")) + e_clip
            balance = E["source"] - ((ke - ke0) + w_mag + (ecap - ecap0) + losses)
            scale = max(abs(E["source"]), ke, 1e-9)
            rec = {
                "t": t, "s": y[0], "lap": ring.lock_passes(y[0]) + 1,
                "angle_deg": ring.angle_of_s(y[0]), "v": v, "a": dy[1],
                "f_mag": aux["f_mag"], "f_fric": aux["f_fric"], "f_drag": aux["f_drag"],
                "normal": aux["normal"], "ke": ke, "w_mag": w_mag,
                "v_bus": y[self.iv_bus], "i_src": aux["i_src"], "i_bus": aux["i_bus"],
                "coils": [{"name": c.name, "state": st, "i": i, "v": vc, "x_mm": x * 1000, "f": F}
                          for c, (st, i, vc, x, F) in zip(self.coils, aux["coils"])],
                "energy": E | {"clip": e_clip, "ke": ke, "w_mag": w_mag, "cap": ecap - ecap0},
                "ledger_error": balance / scale,
                "flag": flagged,
                "busy": self.busy(y, states),
            }
            res.records.append(rec)
            if on_record:
                on_record(rec)

        while True:
            s = y[0]
            # lock / laps
            p = ring.lock_passes(s)
            if p > passes:
                passes = p
                if passes >= cfg.ring.exit_after_laps:
                    outcome = "exit"
                    event("exit", f"lock opens after {passes} laps: ball leaves into the barrel "
                                  f"at v={y[1]:.3f} m/s")
                    break
                event("lap", f"lap {passes} complete, v={y[1]:.3f} m/s")
            if t >= cfg.run.t_max_s:
                event("timeout", f"t_max reached, v={y[1]:.3f} m/s, {passes} laps")
                break
            # controller: schedule entries (pre-coded timing) or position windows (ideal sensors)
            if by_schedule:
                while sched_i < len(schedule) and schedule[sched_i][0] <= t + 1e-12:
                    sched_on = schedule[sched_i][1]
                    sched_i += 1
            for k, c in enumerate(self.coils):
                x = ring.local_x(s, c.s)
                want = (k + 1) in sched_on if by_schedule else c.on_x <= x < c.off_x
                if want and states[k] != ON:
                    states[k] = ON
                    on_since[k] = t
                    event("on", f"{c.name} on at x={x * 1000:+.1f} mm, v={y[1]:.3f} m/s", k + 1)
                elif not want and states[k] == ON:
                    states[k] = DECAY
                    off_since[k] = t
                    event("off", f"{c.name} off at x={x * 1000:+.1f} mm, i={y[2 + k]:.2f} A "
                                 f"(was on {1000 * (t - on_since[k]):.2f} ms)", k + 1)
            more = by_schedule and sched_i < len(schedule)
            if all(st == IDLE for st in states) and abs(y[1]) < 1e-3 and not more:
                outcome = "stalled"
                event("stalled", "ball at rest with no coil active")
                break
            dy, aux = self.deriv_detail(y, states)
            if t >= next_log:
                record(y, dy, aux, states)
                next_log = t + (cfg.run.log_dt_active_s if self.busy(y, states) else cfg.run.log_dt_s)
            dt = self.choose_dt(y, dy, states)
            if more:                                 # land exactly on the next schedule entry
                dt = min(dt, max(schedule[sched_i][0] - t, 1e-12))
            y = self.rk4(y, dt, states)
            if ON in states:
                on_time += dt
            t += dt
            steps += 1
            v_max = max(v_max, abs(y[1]))
            # diode cut-off: decaying current cannot reverse
            for k, c in enumerate(self.coils):
                if states[k] == DECAY and y[2 + k] <= 0:
                    x = ring.local_x(y[0], c.s)
                    e_clip += c.table.stored_energy(x, y[2 + k])
                    y[2 + k] = 0.0
                    states[k] = IDLE
                    event("decayed", f"{c.name} current reached 0, {1000 * (t - off_since[k]):.3f} ms "
                                     f"after switch-off; ball at x={x * 1000:+.1f} mm", k + 1)
            # active-coil check: the tables model one coil acting on the ball at a time
            near = [c.name for k, c in enumerate(self.coils)
                    if y[2 + k] > I_EPS and abs(ring.local_x(y[0], c.s)) < c.table.x_reach]
            now = len(near) >= 2
            if now:
                flag_time += dt
            if now and not flagged:
                event("flag", f"{', '.join(near)} carry current within reach of the ball at once: "
                              f"mutual coupling is not modelled (single-coil tables)")
            flagged = now

        dy, aux = self.deriv_detail(y, states)
        record(y, dy, aux, states)
        last = res.records[-1]
        E = last["energy"]
        res.summary = {
            "name": cfg.name, "outcome": outcome, "t_end_s": t, "steps": steps,
            "laps": passes, "v_end": y[1], "v_max": v_max,
            "ke_end_J": last["ke"], "ke_translational_J": 0.5 * self.m * y[1] ** 2,
            "energy_J": {k: E[k] for k in ("source", "source_r_int", "coil_joule", "switch",
                                           "diode_clamp", "friction", "drag", "clip", "cap",
                                           "w_mag", "mech_work")},
            "efficiency": (0.5 * self.m * y[1] ** 2) / E["source"] if E["source"] > 0 else None,
            "ledger_error_max": max(abs(r["ledger_error"]) for r in res.records),
            "flag_time_s": flag_time,
            "coil_on_fraction": on_time / t if t > 0 else 0.0,   # time with ≥ 1 coil switched on
        }
        return res
