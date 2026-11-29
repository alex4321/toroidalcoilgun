"""Time-domain shot simulation: circuits, magnetics (from tables) and mechanics in one loop.

State y = [s, v, i_1 … i_n, V_bus, q, T_1 … T_n, energy accumulators…] — q is the charge drawn
from the source, T_k the coil temperatures. FEMM is never called here: coil k's force and flux
linkage come from its type's table at the ball's local x_k = s − s_k.

Per coil:   dλ/dt = V_k − R(T)·i  with λ = λ(x, i)  ⇒  di/dt = (V_k − R·i − ∂λ/∂x·v) / (∂λ/∂i)
            C_th·dT/dt = R(T)·i²
Ball:       m_eff·dv/dt = Σ F_k(x_k, i_k) − F_friction − F_drag
Bus:        C·dV_bus/dt = I_source − Σ I_bus,k − I_clamp,     dq/dt = I_source

Switch states only change between steps (controller, current regulation, delayed commands,
diode cut-off, brake chopper), so each RK4 step integrates a smooth system. The step size adapts:
short while currents change fast, long while coasting, and it lands exactly on every switching
threshold so results do not depend on where steps happen to fall.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .circuit import (DECAY, FREEWHEEL, IDLE, ON, clamp_current, coil_drive, open_circuit_voltage,
                      source_current, switch_off_voltage)
from .config import Config
from .mechanics import drag_force, effective_mass, friction_force, normal_force
from .ring import RingGeometry
from .pair_table import PairTable
from .ring import neighbour_pairs
from .table import CoilTable
from .winding import Winding, winding

# energy accumulators, in order after the coil temperatures
E_NAMES = ("source", "source_r_int", "coil_joule", "switch", "diode_clamp", "bus_clamp",
           "friction", "drag", "ball_contact", "mech_work")
I_EPS = 1e-3          # A: below this a coil counts as carrying no current (active-coil check)
OFF = "off"           # command: open the switches (the coil then decays, or is idle)
CHAIN_TOL = 0.05      # N: pulls smaller than this are friction-level drift (e.g. a rear ball
                      # lagging while coasting), not the coils tearing the chain apart
LAND = 1.001          # step to just past a threshold, so the switch happens right at it


@dataclass
class Coil:
    name: str
    type: str
    s: float            # centre position on the ring, m
    table: CoilTable
    winding: Winding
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
    pulses: list = field(default_factory=list)      # one dict per coil pulse (see Simulator.run)
    events: list = field(default_factory=list)
    summary: dict = field(default_factory=dict)


def pulses_to_schedule(pulses) -> list[tuple[float, set]]:
    """Per-pulse timings → [(t_s, coils on from then)] at every switching moment."""
    edges = sorted([(p.on_ms, 1, p.coil) for p in pulses] + [(p.off_ms, -1, p.coil) for p in pulses])
    count: dict = {}
    out: list = []
    for t_ms, d, coil in edges:
        count[coil] = count.get(coil, 0) + d
        on = {k for k, c in count.items() if c > 0}
        if out and abs(out[-1][0] - t_ms / 1000) < 1e-15:
            out[-1] = (out[-1][0], on)
        else:
            out.append((t_ms / 1000, on))
    return out


class Simulator:
    def __init__(self, cfg: Config, tables: dict[str, CoilTable],
                 pair_tables: dict[str, PairTable] | None = None):
        self.cfg = cfg
        self.ring = RingGeometry(cfg.ring.radius_m)
        self.coils = []
        for k, ci in enumerate(cfg.coils):
            ct = cfg.coil_types[ci.type]
            mm = lambda v: None if v is None else v / 1000  # noqa: E731
            self.coils.append(Coil(f"C{k + 1}", ci.type, self.ring.s_of_angle(ci.angle_deg),
                                   tables[ci.type], winding(ct), mm(ci.on_x_mm), mm(ci.off_x_mm)))
        self.n = n = len(self.coils)
        # neighbouring coils that a pair table covers: (rear, front) at the table's pitch
        self.pair_tables = pair_tables or {}
        self.neighbours = [(a, b) for a, b, pitch in neighbour_pairs(cfg)
                           if cfg.coils[a].type in self.pair_tables
                           and abs(pitch - self.pair_tables[cfg.coils[a].type].pitch) < 5e-4]
        self.active_pair = None
        # planner leads (controller mode "planned"): switch on / off earlier by speed × lead
        el, pl = cfg.electronics, cfg.controller.planner
        self.lead_on, self.lead_off = [], []
        for c in self.coils:
            i_ref = el.i_limit or el.v_oc / c.winding.resistance
            L = c.table.inductance(0.0, i_ref)
            rise = L * i_ref / el.v_oc
            if el.topology == "C":
                fall = L * i_ref / (el.v_oc + 2 * el.v_diode)
            elif el.topology == "B":
                fall = L * i_ref / (el.v_clamp + el.v_diode)
            else:
                R = c.winding.resistance
                fall = L / R * math.log(1 + R * i_ref / el.v_diode)
            self.lead_on.append((pl.on_lead_s if pl.on_lead_s is not None else rise) * pl.on_lead_scale)
            self.lead_off.append((pl.off_lead_s if pl.off_lead_s is not None else fall)
                                 * pl.off_lead_scale)
        self.on_x_min = None if pl.on_x_min_mm is None else pl.on_x_min_mm / 1000
        p = cfg.projectile
        self.m = p.mass_kg
        self.m_cage = self.m - p.balls_mass_kg              # cage: slides, does not spin
        self.m_eff = effective_mass(p.balls_mass_kg, p.rolling) + self.m_cage
        self.rb = p.radius_mm / 1000
        self.mu_wall = cfg.tube.c_rr if p.rolling else cfg.tube.mu_slide
        # chain elements front to back: main balls, spacers in between; their rolling masses,
        # and the friction coefficient at each contact (applied to the push there)
        kinds = [k for k, _ in p.elements]
        self.n_balls = len(kinds)
        self.caged = p.count > 1 and p.contact == "cage"
        spin = 1.4 if p.rolling else 1.0
        n_main = kinds.count("main")
        self.elem_m = [spin * (p.element_mass_kg if k == "main" else p.spacer_mass_kg)
                       + (self.m_cage / n_main if k == "main" else 0.0) for k in kinds]
        self.elem_main = [k == "main" for k in kinds]
        # friction coefficient on a contact's push and on its pull
        if p.spacer_radius_mm:
            mu_push = p.c_rr_contact                    # ball–spacer: rolling
        elif self.caged:
            mu_push = p.mu_cage                         # ball on the pocket web: slides at v
        else:
            mu_push = 2 * p.mu_ball                     # ball–ball: slides at 2·v
        mu_pull = p.mu_cage if self.caged else 0.0      # only a cage can pull
        self.contact_mu = [(mu_push, mu_pull)] * (self.n_balls - 1)
        self.iv_bus = 2 + n
        self.iq = self.iv_bus + 1
        self.iT = self.iq + 1
        self.ie = self.iT + n
        el = cfg.electronics
        self.i_hi = self.i_lo = None
        if el.i_limit is not None:
            self.i_hi = el.i_limit + el.i_band / 2
            self.i_lo = el.i_limit - el.i_band / 2

    def initial_state(self) -> list:
        cfg = self.cfg
        y = [0.0] * (self.ie + len(E_NAMES))
        y[0] = self.ring.s_of_angle(cfg.start.angle_deg)
        y[1] = cfg.start.v
        y[self.iv_bus] = cfg.electronics.v_oc
        for k in range(self.n):
            y[self.iT + k] = cfg.start.coil_temp_c
        return y

    # -- physics ----------------------------------------------------------------------------
    def deriv(self, y, states, brake_on=False) -> list:
        return self._deriv(y, states, brake_on, None)

    def deriv_detail(self, y, states, brake_on=False) -> tuple[list, dict]:
        """Like deriv, plus the forces / currents / voltages behind it (for logging)."""
        aux = {}
        return self._deriv(y, states, brake_on, aux), aux

    def _deriv(self, y, states, brake_on, aux):
        cfg, el = self.cfg, self.cfg.electronics
        detail = aux is not None
        s, v, v_bus = y[0], y[1], y[self.iv_bus]
        dy = [0.0] * len(y)
        f_mag = i_bus = p_joule = p_sw = p_d = 0.0
        coil_info = []
        nb = self.n_balls
        f_balls = [0.0] * nb                         # magnetic force on each ball, front first
        pair = self.active_pair
        if pair is not None:
            # two neighbours carrying current together: coupled circuits through the pair
            # table's 2×2 inductance matrix, the chain pulled by both at once
            a, b = pair
            ca, cb = self.coils[a], self.coils[b]
            pt = self.pair_tables[ca.type]
            x = self.ring.local_x(s, ca.s)
            ia, ib = y[2 + a], y[2 + b]
            F, la, lb, J, la_x, lb_x = pt.eval(x, ia, ib)
            rhs = []
            for k, c, i, lx in ((a, ca, ia, la_x), (b, cb, ib, lb_x)):
                st = states[k]
                temp = y[self.iT + k]
                R = c.winding.resistance_at(temp)
                d = coil_drive(el, st, i, v_bus)
                rhs.append(d.v_coil - R * i - lx * v if st != IDLE else None)
                dy[self.iT + k] = R * i * i / c.winding.heat_capacity
                i_bus += d.i_bus
                p_joule += R * i * i
                p_sw += d.p_switch
                p_d += d.p_diode
                if detail:
                    share = i * i / (ia * ia + ib * ib) if ia or ib else 0.5
                    coil_info.append((k, (st, i, d.v_coil, self.ring.local_x(s, c.s),
                                          F * share, temp)))
            if rhs[0] is not None and rhs[1] is not None:
                det = J[0][0] * J[1][1] - J[0][1] * J[1][0]
                dy[2 + a] = (J[1][1] * rhs[0] - J[0][1] * rhs[1]) / det
                dy[2 + b] = (J[0][0] * rhs[1] - J[1][0] * rhs[0]) / det
            elif rhs[0] is not None:
                dy[2 + a] = rhs[0] / J[0][0]
            elif rhs[1] is not None:
                dy[2 + b] = rhs[1] / J[1][1]
            f_mag += F
            if nb > 1:
                fb = pt.ball_force_list(x, ia, ib) if pt.n_balls == nb else [F / nb] * nb
                for k2 in range(nb):
                    f_balls[k2] += fb[k2]
        for k, c in enumerate(self.coils):
            if pair is not None and k in pair:
                continue
            i = y[2 + k]
            st = states[k]
            x = self.ring.local_x(s, c.s)
            temp = y[self.iT + k]
            if st == IDLE:
                if detail:
                    coil_info.append((k, (st, 0.0, 0.0, x, 0.0, temp)))
                continue
            F, lam, dli, dlx = c.table.eval(x, i)
            if nb > 1:
                fb = c.table.ball_force_list(x, i) if c.table.n_balls == nb else [F / nb] * nb
                for k2 in range(nb):
                    f_balls[k2] += fb[k2]
            R = c.winding.resistance_at(temp)
            d = coil_drive(el, st, i, v_bus)
            dy[2 + k] = (d.v_coil - R * i - dlx * v) / dli
            dy[self.iT + k] = R * i * i / c.winding.heat_capacity
            f_mag += F
            i_bus += d.i_bus
            p_joule += R * i * i
            p_sw += d.p_switch
            p_d += d.p_diode
            if detail:
                coil_info.append((k, (st, i, d.v_coil, x, F, temp)))
        v_oc = open_circuit_voltage(el, y[self.iq])
        i_src = source_current(el, v_bus, v_oc)
        i_cl = clamp_current(el, v_bus, brake_on)
        normal = normal_force(self.m, v, cfg.ring.radius_m, cfg.ring.gravity)
        f_fr = friction_force(self.mu_wall, normal * (1 - self.m_cage / self.m), v)
        if self.m_cage:                                  # the cage slides on the wall
            f_fr += friction_force(cfg.tube.mu_slide, normal * self.m_cage / self.m, v)
        f_dr = drag_force(cfg.tube.air_density, cfg.tube.drag_cd, self.rb, v)
        # chain: push at each contact (front first) for the common acceleration. Wall friction
        # acts on the main balls (spacers hand their load to them), drag on the front element.
        # Free balls only push (a pull would separate them); a cage also pulls.
        contacts = []
        f_bb = 0.0
        if nb > 1:
            a0 = (f_mag - f_fr - f_dr) / self.m_eff
            n_main = sum(self.elem_main)
            push = 0.0
            loss = 0.0
            for k2 in range(nb - 1):
                push += (self.elem_m[k2] * a0 - f_balls[k2]
                         + (f_fr / n_main if self.elem_main[k2] else 0.0)
                         + (f_dr if k2 == 0 else 0.0))
                contacts.append(push)
                mu_push, mu_pull = self.contact_mu[k2]
                loss += mu_push * max(push, 0.0) + mu_pull * max(-push, 0.0)
            # like wall friction, it fades out smoothly at standstill
            f_bb = friction_force(1.0, loss, v)
        dy[0] = v
        dy[1] = (f_mag - f_fr - f_dr - f_bb) / self.m_eff
        dy[self.iv_bus] = (i_src - i_bus - i_cl) / el.c_bus
        dy[self.iq] = i_src
        e = self.ie
        dy[e + 0] = v_oc * i_src
        dy[e + 1] = (v_oc - v_bus) * i_src
        dy[e + 2] = p_joule
        dy[e + 3] = p_sw
        dy[e + 4] = p_d
        dy[e + 5] = v_bus * i_cl
        dy[e + 6] = f_fr * v
        dy[e + 7] = f_dr * v
        dy[e + 8] = f_bb * v
        dy[e + 9] = f_mag * v
        if detail:
            coil_info.sort(key=lambda kv: kv[0])
            aux.update(f_mag=f_mag, f_fric=f_fr, f_drag=f_dr, i_src=i_src, i_bus=i_bus,
                       i_clamp=i_cl, v_oc=v_oc, normal=normal, coils=[ci for _, ci in coil_info],
                       contacts=contacts, f_balls=f_balls)
        return dy

    def busy(self, y, states) -> bool:
        """Something worth watching closely: a coil recuperating, or a powered coil near the ball.

        A coil that is on while the ball is still out of its reach only builds up current and
        heat; that is logged (and animated) at the coasting rate.
        """
        for k, c in enumerate(self.coils):
            if states[k] == DECAY:
                return True
            if states[k] in (ON, FREEWHEEL) and abs(self.ring.local_x(y[0], c.s)) < c.table.x_reach:
                return True
        return False

    def stored_magnetic(self, y, pair="active") -> float:
        pair = self.active_pair if pair == "active" else pair
        w = sum(c.table.stored_energy(self.ring.local_x(y[0], c.s), y[2 + k])
                for k, c in enumerate(self.coils)
                if y[2 + k] > 0 and not (pair is not None and k in pair))
        if pair is not None:
            a, b = pair
            ca = self.coils[a]
            w += self.pair_tables[ca.type].stored_energy(self.ring.local_x(y[0], ca.s),
                                                         y[2 + a], y[2 + b])
        return w

    def select_pair(self, y, states):
        """The neighbouring pair (both carrying current) to model together, or None."""
        cands = [(a, b) for a, b in self.neighbours if states[a] != IDLE and states[b] != IDLE]
        if not cands:
            return None
        return max(cands, key=lambda p: y[2 + p[0]] + y[2 + p[1]])

    def choose_dt(self, y, dy, states, brake_on=False) -> float:
        r, el = self.cfg.run, self.cfg.electronics
        dt = r.dt_max_s
        v = abs(y[1])
        if v > 0:
            dt = min(dt, r.ds_max_mm / 1000 / v)
        i_ref = el.v_oc
        for k, c in enumerate(self.coils):
            st, i, di = states[k], y[2 + k], dy[2 + k]
            if st == IDLE or di == 0:
                continue
            dt = min(dt, r.di_frac * i_ref / c.winding.resistance / abs(di))
            # land just past each switching threshold, so a switch happens at the same point
            # whatever the step history (an open-loop schedule amplifies such differences)
            if st in (DECAY, FREEWHEEL) and di < 0:
                dt = min(dt, LAND * i / -di)                            # diode cut-off at 0 A
            if self.i_hi is not None:
                if st == ON and di > 0 and i < self.i_hi:
                    dt = min(dt, LAND * (self.i_hi - i) / di)
                elif st == FREEWHEEL and di < 0 and i > self.i_lo:
                    dt = min(dt, LAND * (i - self.i_lo) / -di)
        dt = min(dt, el.r_int * el.c_bus)              # keep the bus RC explicit-stable
        bc = el.bus_clamp
        if bc:
            dt = min(dt, bc.r * el.c_bus)
            dv, vb = dy[self.iv_bus], y[self.iv_bus]
            if bc.type == "brake":
                if not brake_on and dv > 0 and vb < bc.v_on:
                    dt = min(dt, LAND * (bc.v_on - vb) / dv)
                elif brake_on and dv < 0 and vb > bc.v_off:
                    dt = min(dt, LAND * (vb - bc.v_off) / -dv)
        return max(dt, r.dt_min_s)

    def rk4(self, y, dt, states, brake_on=False):
        k1 = self.deriv(y, states, brake_on)
        y2 = [a + 0.5 * dt * b for a, b in zip(y, k1)]
        k2 = self.deriv(y2, states, brake_on)
        y3 = [a + 0.5 * dt * b for a, b in zip(y, k2)]
        k3 = self.deriv(y3, states, brake_on)
        y4 = [a + dt * b for a, b in zip(y, k3)]
        k4 = self.deriv(y4, states, brake_on)
        return [a + dt / 6 * (b + 2 * c + 2 * d + e) for a, b, c, d, e in zip(y, k1, k2, k3, k4)]

    # -- run ---------------------------------------------------------------------------------
    def run(self, on_record=None) -> SimResult:
        cfg, ring, el = self.cfg, self.ring, self.cfg.electronics
        res = SimResult()
        y = self.initial_state()
        n = self.n
        states = [IDLE] * n          # what the circuit is doing
        command = [OFF] * n          # what the driver was last told (ON / FREEWHEEL / OFF)
        pending: list[list] = [[] for _ in range(n)]   # delayed commands: [t_apply, command]
        brake_on = False
        t = 0.0
        next_log = 0.0
        passes = ring.lock_passes(y[0])
        ke0 = 0.5 * self.m_eff * y[1] ** 2
        ecap0 = 0.5 * el.c_bus * y[self.iv_bus] ** 2
        e_clip = 0.0
        e_model = 0.0             # stored-energy jumps when the pair model switches on / off
        pair_time = 0.0
        pair_switches = 0
        self.active_pair = None
        on_since = [None] * n
        off_since = [None] * n
        chops = [0] * n
        flagged = False
        flag_time = 0.0
        on_time = 0.0
        v_max = abs(y[1])
        outcome = "timeout"
        steps = 0
        rt = el.ratings
        peaks = {"coil_current_a": 0.0, "source_current_a": 0.0, "source_sink_a": 0.0,
                 "bus_voltage_v": y[self.iv_bus], "bus_voltage_min_v": y[self.iv_bus],
                 "switch_voltage_v": y[self.iv_bus], "coil_temp_c": cfg.start.coil_temp_c,
                 "clamp_power_w": 0.0}
        exceeded: dict[str, float] = {}
        brake_events = 0
        chain_min = None
        tension_time = 0.0
        in_tension = False

        def event(kind, text, coil=None):
            res.events.append(Event(t, kind, text, coil))

        mode = cfg.controller.mode
        if mode == "pulses":
            schedule = pulses_to_schedule(cfg.controller.pulses)
        else:
            schedule = [(e.t_ms / 1000, set(e.on)) for e in cfg.controller.schedule]
        by_schedule = mode in ("schedule", "pulses")
        planned = mode == "planned"
        open_pulse = [None] * n
        sched_i = 0
        sched_on: set = set()

        event("start", f"ball at θ={ring.angle_of_s(y[0]):.1f}°, v={y[1]:.3f} m/s; "
                       f"{n} coils, topology {el.topology}, "
                       f"exit after {cfg.ring.exit_after_laps} laps")

        def record(y, dy, aux, states):
            v = y[1]
            ke = 0.5 * self.m_eff * v * v
            w_mag = self.stored_magnetic(y)
            ecap = 0.5 * el.c_bus * y[self.iv_bus] ** 2
            E = {nm: y[self.ie + j] for j, nm in enumerate(E_NAMES)}
            losses = sum(E[nm] for nm in ("source_r_int", "coil_joule", "switch", "diode_clamp",
                                          "bus_clamp", "friction", "drag", "ball_contact")) \
                + e_clip + e_model
            balance = E["source"] - ((ke - ke0) + w_mag + (ecap - ecap0) + losses)
            scale = max(abs(E["source"]), ke, 1e-9)
            rec = {
                "t": t, "s": y[0], "lap": ring.lock_passes(y[0]) + 1,
                "angle_deg": ring.angle_of_s(y[0]), "v": v, "a": dy[1],
                "f_mag": aux["f_mag"], "f_fric": aux["f_fric"], "f_drag": aux["f_drag"],
                "normal": aux["normal"], "ke": ke, "w_mag": w_mag,
                "v_bus": y[self.iv_bus], "v_oc": aux["v_oc"], "i_src": aux["i_src"],
                "i_bus": aux["i_bus"], "i_clamp": aux["i_clamp"],
                "coils": [{"name": c.name, "state": st, "i": i, "v": vc, "x_mm": x * 1000, "f": F,
                           "temp_c": temp}
                          for c, (st, i, vc, x, F, temp) in zip(self.coils, aux["coils"])],
                "energy": E | {"clip": e_clip, "model_switch": e_model, "ke": ke, "w_mag": w_mag,
                               "cap": ecap - ecap0},
                "ledger_error": balance / scale,
                "flag": flagged,
                "busy": self.busy(y, states),
                "chain_min_contact": min(aux["contacts"]) if aux["contacts"] else None,
            }
            res.records.append(rec)
            if on_record:
                on_record(rec)

        def apply(k, cmd):
            """The switches follow a command (after the driver delay)."""
            if cmd == OFF:
                states[k] = DECAY if y[2 + k] > 0 else IDLE
            else:
                states[k] = cmd

        def issue(k, cmd):
            """The driver is told something new; it reaches the switches switch_delay_s later."""
            command[k] = cmd
            if el.switch_delay_s > 0:
                pending[k].append([t + el.switch_delay_s, cmd])
            else:
                apply(k, cmd)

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
                if by_schedule:
                    want = (k + 1) in sched_on
                elif planned:                    # switch points move with the current speed
                    v = y[1]
                    x_on = c.on_x - v * self.lead_on[k]
                    if self.on_x_min is not None:
                        x_on = max(x_on, self.on_x_min)
                    want = x_on <= x < c.off_x - v * self.lead_off[k]
                else:
                    want = c.on_x <= x < c.off_x
                i = y[2 + k]
                if want and command[k] == OFF:
                    on_since[k] = t
                    event("on", f"{c.name} on at x={x * 1000:+.1f} mm, v={y[1]:.3f} m/s", k + 1)
                    issue(k, FREEWHEEL if self.i_hi is not None and i >= self.i_hi else ON)
                    open_pulse[k] = {"coil": k + 1, "lap": passes + 1, "on_ms": t * 1000,
                                     "x_on_mm": x * 1000, "v_on": y[1]}
                    res.pulses.append(open_pulse[k])
                elif not want and command[k] != OFF:
                    off_since[k] = t
                    event("off", f"{c.name} off at x={x * 1000:+.1f} mm, i={i:.2f} A "
                                 f"(was on {1000 * (t - on_since[k]):.2f} ms)", k + 1)
                    issue(k, OFF)
                    if open_pulse[k] is not None:
                        open_pulse[k].update(off_ms=t * 1000, x_off_mm=x * 1000, v_off=y[1],
                                             i_off=i)
                elif want and self.i_hi is not None:          # current regulation (PWM)
                    if command[k] == ON and i >= self.i_hi:
                        issue(k, FREEWHEEL)
                        chops[k] += 1
                    elif command[k] == FREEWHEEL and i <= self.i_lo:
                        issue(k, ON)
            # delayed commands reach the switches
            for k in range(n):
                while pending[k] and pending[k][0][0] <= t + 1e-12:
                    apply(k, pending[k].pop(0)[1])
            more = by_schedule and sched_i < len(schedule)
            if (all(st == IDLE for st in states) and all(cm == OFF for cm in command)
                    and not any(pending) and abs(y[1]) < 1e-3 and not more):
                outcome = "stalled"
                event("stalled", "ball at rest with no coil active")
                break
            # neighbouring coils both carrying current: model them together (pair table). The
            # two models store slightly different energy (e.g. the neighbour's core); the
            # difference at each switch is booked so the energy ledger stays closed.
            new_pair = self.select_pair(y, states)
            if new_pair != self.active_pair:
                w_old = self.stored_magnetic(y)
                self.active_pair = new_pair
                e_model += w_old - self.stored_magnetic(y)
                pair_switches += 1
            dy, aux = self.deriv_detail(y, states, brake_on)
            if aux["contacts"]:
                cmin = min(aux["contacts"])
                chain_min = cmin if chain_min is None else min(chain_min, cmin)
                if self.caged:
                    cmin = 0.0                    # the cage takes the pull; just record it
                if cmin < -CHAIN_TOL and not in_tension:
                    k_open = aux["contacts"].index(cmin) + 1
                    event("chain", f"elements {k_open} and {k_open + 1} (from the front) would be "
                                   f"pulled apart ({cmin:.2f} N): a free chain separates here, "
                                   f"a linked or caged one holds")
                in_tension = cmin < -CHAIN_TOL
            if t >= next_log:
                record(y, dy, aux, states)
                next_log = t + (cfg.run.log_dt_active_s if self.busy(y, states) else cfg.run.log_dt_s)
            dt = self.choose_dt(y, dy, states, brake_on)
            if more:                                 # land exactly on the next schedule entry
                dt = min(dt, max(schedule[sched_i][0] - t, 1e-12))
            for q in pending:                        # … and on delayed commands
                if q:
                    dt = min(dt, max(q[0][0] - t, 1e-12))
            y = self.rk4(y, dt, states, brake_on)
            if self.active_pair is not None:
                pair_time += dt
            if in_tension:
                tension_time += dt
            if command.count(OFF) < n:
                on_time += dt
            t += dt
            steps += 1
            v_max = max(v_max, abs(y[1]))
            # diode cut-off: a decaying or freewheeling current cannot reverse
            for k, c in enumerate(self.coils):
                if states[k] in (DECAY, FREEWHEEL) and y[2 + k] <= 0:
                    x = ring.local_x(y[0], c.s)
                    e_clip += c.table.stored_energy(x, y[2 + k])
                    y[2 + k] = 0.0
                    if states[k] == DECAY:
                        event("decayed", f"{c.name} current reached 0, "
                                         f"{1000 * (t - off_since[k]):.3f} ms after switch-off; "
                                         f"ball at x={x * 1000:+.1f} mm", k + 1)
                        if open_pulse[k] is not None:
                            open_pulse[k].update(zero_ms=t * 1000, x_zero_mm=x * 1000)
                            open_pulse[k] = None
                    states[k] = IDLE
            # bus clamp: brake chopper hysteresis
            vb = y[self.iv_bus]
            bc = el.bus_clamp
            if bc and bc.type == "brake":
                if not brake_on and vb >= bc.v_on:
                    brake_on = True
                    brake_events += 1
                    if brake_events == 1:
                        event("clamp", f"brake chopper on at {vb:.2f} V (bus over {bc.v_on} V)")
                elif brake_on and vb <= bc.v_off:
                    brake_on = False
            # stress peaks
            i_src = source_current(el, vb, open_circuit_voltage(el, y[self.iq]))
            i_cl = clamp_current(el, vb, brake_on)
            pk = {"coil_current_a": max(y[2:2 + n], default=0.0),
                  "source_current_a": i_src, "source_sink_a": -i_src,
                  "bus_voltage_v": vb, "switch_voltage_v": max(
                      [vb] + [switch_off_voltage(el, vb, y[2 + k]) for k in range(n)
                              if states[k] in (DECAY, FREEWHEEL)]),
                  "coil_temp_c": max(y[self.iT:self.iT + n], default=cfg.start.coil_temp_c),
                  "clamp_power_w": vb * i_cl}
            for key, val in pk.items():
                peaks[key] = max(peaks[key], val)
            peaks["bus_voltage_min_v"] = min(peaks["bus_voltage_min_v"], vb)
            for key in ("coil_current_a", "source_current_a", "bus_voltage_v", "switch_voltage_v",
                        "coil_temp_c"):
                limit = getattr(rt, key)
                val = max(pk[key], pk["source_sink_a"]) if key == "source_current_a" else pk[key]
                if limit is not None and val > limit and key not in exceeded:
                    exceeded[key] = t
                    event("rating", f"{key} = {val:.2f} exceeds the rating {limit}")
            # active-coil check: single-coil tables model one coil acting on the ball at a time,
            # a pair table two neighbours; anything beyond that is flagged
            near = [k for k, c in enumerate(self.coils)
                    if y[2 + k] > I_EPS and abs(ring.local_x(y[0], c.s)) < c.table.x_reach]
            covered = self.active_pair is not None and set(near) <= set(self.active_pair)
            now = len(near) >= 2 and not covered
            if now:
                flag_time += dt
            if now and not flagged:
                names = ", ".join(self.coils[k].name for k in near)
                event("flag", f"{names} carry current within reach of the ball at once: "
                      + ("more than the pair model covers" if self.pair_tables else
                         "mutual coupling is not modelled (single-coil tables)"))
            flagged = now

        dy, aux = self.deriv_detail(y, states, brake_on)
        record(y, dy, aux, states)
        last = res.records[-1]
        E = last["energy"]
        res.summary = {
            "name": cfg.name, "outcome": outcome, "t_end_s": t, "steps": steps,
            "laps": passes, "v_end": y[1], "v_max": v_max,
            "ke_end_J": last["ke"], "ke_translational_J": 0.5 * self.m * y[1] ** 2,
            "energy_J": {k: E[k] for k in ("source", "source_r_int", "coil_joule", "switch",
                                           "diode_clamp", "bus_clamp", "friction", "drag",
                                           "ball_contact", "clip", "model_switch", "cap",
                                           "w_mag", "mech_work")},
            "efficiency": (0.5 * self.m * y[1] ** 2) / E["source"] if E["source"] > 0 else None,
            "ledger_error_max": max(abs(r["ledger_error"]) for r in res.records),
            "flag_time_s": flag_time,           # coupling the model does not cover
            "pair_time_s": pair_time,           # time modelled with a pair table
            "pair_switches": pair_switches,
            "coil_on_fraction": on_time / t if t > 0 else 0.0,   # time with ≥ 1 coil switched on
            "peaks": peaks,
            "ratings_exceeded": {k: getattr(rt, k) for k in exceeded},
            "pwm_chops": sum(chops),
            "brake_activations": brake_events,
            "coil_temp_end_c": [y[self.iT + k] for k in range(n)],
            "charge_drawn_c": y[self.iq],
            "v_oc_end": open_circuit_voltage(el, y[self.iq]),
            "chain_min_contact_N": chain_min,           # < 0: the coils pull the chain apart
                                                        # (caged: the pull the cage carries)
            "chain_tension_time_s": tension_time,
        }
        return res
