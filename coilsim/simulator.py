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
from .config import Config, envelope_warnings
from .eddy import EddyTable, field_gradient_ratio
from .mechanics import (air_column, drag_force, effective_mass, friction_force, gravity_along,
                        hertz_pressure, normal_force, normal_force_vertical, rolling_grip)
from .ring import RingGeometry
from .pair_table import PairTable
from .ring import neighbour_pairs
from .table import CoilTable
from .winding import Winding, winding

# energy accumulators, in order after the coil temperatures
E_NAMES = ("source", "source_r_int", "coil_joule", "switch", "diode_clamp", "bus_clamp",
           "friction", "drag", "ball_contact", "mech_work", "eddy")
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
                 pair_tables: dict[str, PairTable] | None = None,
                 eddy_tables: dict[str, EddyTable] | None = None):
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
        # vertical ring: each element's offset along s from the chain centre (front first) and
        # its gravitational mass (the cage's share rides on the main balls)
        self.vertical = cfg.ring.orientation == "vertical"
        self.bottom = math.radians(cfg.ring.bottom_deg)
        sizes = [r / 1000 for _, r in p.elements]
        front = (sum(2 * r for r in sizes) + (len(sizes) - 1) * p.gap_mm / 1000) / 2
        self.elem_off, self.elem_mg = [], []
        for k, (kind, r) in enumerate(zip(kinds, sizes)):
            front -= r
            self.elem_off.append(front)
            front -= r + p.gap_mm / 1000
            self.elem_mg.append((p.element_mass_kg if kind == "main" else p.spacer_mass_kg)
                                + (self.m_cage / n_main if kind == "main" else 0.0))
        # eddy currents (P1): per coil its type's AC table and B'/B along x (from its own
        # table), and per element a loss weight (spacers: smaller balls, by volume)
        self.eddy = None
        if p.eddy_currents:
            if not eddy_tables:
                raise ValueError("projectile.eddy_currents needs eddy tables (femm_tables.get_eddy_table)")
            grads = {}
            for name in {c.type for c in self.coils}:
                i_ref = el.i_limit or eddy_tables[name].i_ref
                gx, gv = field_gradient_ratio(tables[name], i_ref, self.rb)
                grads[name] = (float(gx[0]), float(gx[1] - gx[0]), gv.tolist())
            self.eddy = [(eddy_tables[c.type], grads[c.type]) for c in self.coils]
            self.elem_w = [1.0 if k == "main" else (r / p.radius_mm) ** 3 for k, r in p.elements]
        # air (P2): open-air drag, or a sealed ring's air column; density scaled by the pressure
        t = cfg.tube
        self.rho_air = t.air_density * (1.0 if t.air_pressure_kpa is None
                                        else t.air_pressure_kpa / 101.325)
        self.column = t.air_model == "column"
        self.r_bore = t.inner_radius_mm / 1000
        # homing: walk order (0-based coils), each step's length, and when the shot starts
        h = cfg.controller.homing
        self.home_walk, self.t_shot = [], 0.0
        if h is not None:
            end = h.coil - 1
            self.home_walk = [(end + 1 + j) % n for j in range(n)]
            self.t_walk_end = (n * h.step_ms + h.hold_ms) / 1000
            self.t_shot = self.t_walk_end + h.settle_ms / 1000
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
        p_eddy = f_eddy_drag = 0.0                     # eddy currents (projectile.eddy_currents)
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
            if self.eddy is not None:
                fb_pair = pt.ball_force_list(x, ia, ib) if nb > 1 and pt.n_balls == nb else [F / nb] * nb
                ss = ia * ia + ib * ib
                shield = [0.0] * nb
            rhs = []
            for k, c, i, lx, jj in ((a, ca, ia, la_x, J[0][0]), (b, cb, ib, lb_x, J[1][1])):
                st = states[k]
                temp = y[self.iT + k]
                R = c.winding.resistance_at(temp)
                d = coil_drive(el, st, i, v_bus)
                rhs.append(d.v_coil - R * i - lx * v if st != IDLE else None)
                if self.eddy is not None and st != IDLE and ss > 0:
                    w = i * i / ss
                    fe, pm, ptr = self._eddy(k, self.ring.local_x(s, c.s), i,
                                             rhs[-1] / jj, v, [f * w for f in fb_pair])
                    for k2 in range(nb):
                        shield[k2] += fb_pair[k2] * w - fe[k2]
                    p_eddy += pm + ptr + (sum(fb_pair) * w - sum(fe)) * v
                    f_eddy_drag += pm / v if v else 0.0
                    if i > 0:
                        rhs[-1] -= ptr / i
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
            if self.eddy is not None:                           # shielded pull, per element
                f_mag -= sum(shield)
                for k2 in range(nb):
                    f_balls[k2] -= shield[k2]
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
            R = c.winding.resistance_at(temp)
            d = coil_drive(el, st, i, v_bus)
            if self.eddy is None:
                if nb > 1:
                    fb = c.table.ball_force_list(x, i) if c.table.n_balls == nb else [F / nb] * nb
                    for k2 in range(nb):
                        f_balls[k2] += fb[k2]
                dy[2 + k] = (d.v_coil - R * i - dlx * v) / dli
            else:
                fb = (c.table.ball_force_list(x, i) if nb > 1 and c.table.n_balls == nb
                      else [F / nb] * nb)
                emf = d.v_coil - R * i - dlx * v
                fe, pm, ptr = self._eddy(k, x, i, emf / dli, v, fb)
                for k2 in range(nb):
                    f_balls[k2] += fe[k2]
                p_eddy += pm + ptr + (F - sum(fe)) * v
                f_eddy_drag += pm / v if v else 0.0
                F = sum(fe)
                dy[2 + k] = (emf - (ptr / i if i > 0 else 0.0)) / dli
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
        if self.vertical:
            R, g = cfg.ring.radius_m, cfg.ring.gravity
            phis = [(s + off) / R - self.bottom for off in self.elem_off]
            f_g = [gravity_along(m, g, ph) for m, ph in zip(self.elem_mg, phis)]
            f_grav = sum(f_g)
            normal = sum(normal_force_vertical(m, v, R, g, ph) for m, ph in zip(self.elem_mg, phis))
        else:
            f_g, f_grav = None, 0.0
            normal = normal_force(self.m, v, cfg.ring.radius_m, cfg.ring.gravity)
        f_fr = friction_force(self.mu_wall, normal * (1 - self.m_cage / self.m), v)
        if self.m_cage:                                  # the cage slides on the wall
            f_fr += friction_force(cfg.tube.mu_slide, normal * self.m_cage / self.m, v)
        if self.column:
            f_dr = air_column(v, self.rho_air, self.r_bore, self.rb, cfg.ring.radius_m,
                              n_seals=cfg.projectile.count)[0]
        else:
            f_dr = drag_force(self.rho_air, cfg.tube.drag_cd, self.rb, v)
        f_dr += f_eddy_drag                              # eddy braking acts like a drag
        # chain: push at each contact (front first) for the common acceleration. Wall friction
        # acts on the main balls (spacers hand their load to them), drag on the front element.
        # Free balls only push (a pull would separate them); a cage also pulls.
        contacts = []
        f_bb = 0.0
        if nb > 1:
            a0 = (f_mag + f_grav - f_fr - f_dr) / self.m_eff
            n_main = sum(self.elem_main)
            push = 0.0
            loss = 0.0
            for k2 in range(nb - 1):
                push += (self.elem_m[k2] * a0 - f_balls[k2] - (f_g[k2] if f_g else 0.0)
                         + (f_fr / n_main if self.elem_main[k2] else 0.0)
                         + (f_dr if k2 == 0 else 0.0))
                contacts.append(push)
                mu_push, mu_pull = self.contact_mu[k2]
                loss += mu_push * max(push, 0.0) + mu_pull * max(-push, 0.0)
            # like wall friction, it fades out smoothly at standstill
            f_bb = friction_force(1.0, loss, v)
        dy[0] = v
        dy[1] = ((f_mag + f_grav - f_fr - f_dr - f_bb) if self.vertical
                 else (f_mag - f_fr - f_dr - f_bb)) / self.m_eff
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
        # eddy: the braking part is inside f_dr (booked as drag there): book it here instead
        dy[e + 7] -= f_eddy_drag * v
        dy[e + 10] = p_eddy
        if detail:
            coil_info.sort(key=lambda kv: kv[0])
            aux.update(f_mag=f_mag, f_grav=f_grav, f_fric=f_fr, f_drag=f_dr, i_src=i_src, i_bus=i_bus,
                       i_clamp=i_cl, v_oc=v_oc, normal=normal, coils=[ci for _, ci in coil_info],
                       contacts=contacts, f_balls=f_balls)
        return dy

    def _grad(self, k, x):
        x0, dx, g = self.eddy[k][1]
        u = (x - x0) / dx
        if u < 0 or u > len(g) - 1:
            return 0.0
        j = min(int(u), len(g) - 2)
        a = u - j
        return g[j] * (1 - a) + g[j + 1] * a

    def _eddy(self, k, x, i, di0, v, fb):
        """Eddy currents of coil k's field in the projectile (coilsim/eddy.py). x: the chain
        centre's local x, i: current, di0: di/dt without the eddy term, fb: the coil's pull on
        each element. Returns (each element's pull after shielding, loss braking the projectile
        (W), loss drawn from the coil circuit (W))."""
        et = self.eddy[k][0]
        if i <= 0:
            return list(fb), 0.0, 0.0
        rho_t = abs(di0) / i
        p_m = p_t = 0.0
        f_new = []
        for j, off in enumerate(self.elem_off):
            xj = x + off
            rho_m = v * self._grad(k, xj)
            r2 = rho_m * rho_m + rho_t * rho_t
            if r2 <= 0:
                f_new.append(fb[j])
                continue
            f = math.sqrt(2 * r2) / (2 * math.pi)
            p = et.loss_at(xj, f, i) * self.elem_w[j]
            share = rho_m * rho_m / r2
            p_m += p * share
            p_t += p * (1 - share)
            f_new.append(fb[j] * et.force_factor(xj, f))
        return f_new, p_m, p_t

    def potential(self, s) -> float:
        """Gravitational energy above the ring's lowest point (vertical ring; 0 otherwise)."""
        if not self.vertical:
            return 0.0
        R, g = self.cfg.ring.radius_m, self.cfg.ring.gravity
        return sum(m * g * R * (1 - math.cos((s + off) / R - self.bottom))
                   for m, off in zip(self.elem_mg, self.elem_off))

    def gravity_pull(self, s) -> float:
        """Net gravity along the tube (vertical ring; 0 otherwise)."""
        if not self.vertical:
            return 0.0
        R, g = self.cfg.ring.radius_m, self.cfg.ring.gravity
        return sum(gravity_along(m, g, (s + off) / R - self.bottom)
                   for m, off in zip(self.elem_mg, self.elem_off))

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
        st = self._start(on_record)
        while True:
            if self._lock_and_timeout(st):
                break
            self._control(st)
            for k in range(self.n):                      # delayed commands reach the switches
                while st.pending[k] and st.pending[k][0][0] <= st.t + 1e-12:
                    self._apply(st, k, st.pending[k].pop(0)[1])
            if self._stalled(st):
                break
            self._select_pair(st)
            dy, aux = self.deriv_detail(st.y, st.states, st.brake_on)
            self._chain_check(st, aux)
            if st.t >= st.next_log:
                self._record(st, dy, aux)
                st.next_log = st.t + (self.cfg.run.log_dt_active_s if self.busy(st.y, st.states)
                                      else self.cfg.run.log_dt_s)
            dt = self._step(st, dy)
            self._grip_check(st, aux, dt)
            self._diode_cutoff(st)
            self._brake(st)
            self._peaks(st)
            self._coupling_check(st, dt)
        dy, aux = self.deriv_detail(st.y, st.states, st.brake_on)
        self._record(st, dy, aux)
        st.res.summary = self._summary(st)
        st.res.summary["envelope_warnings"] = envelope_warnings(self.cfg, st.res.summary)
        return st.res

    def _start(self, on_record) -> "_RunState":
        cfg, ring, el = self.cfg, self.ring, self.cfg.electronics
        n = self.n
        y = self.initial_state()
        mode = cfg.controller.mode
        if mode == "pulses":
            schedule = pulses_to_schedule(cfg.controller.pulses)
        else:
            schedule = [(e.t_ms / 1000, set(e.on)) for e in cfg.controller.schedule]
        if self.t_shot:                                  # fixed timings start after homing
            schedule = [(t + self.t_shot, on) for t, on in schedule]
        st = _RunState(
            res=SimResult(), on_record=on_record, y=y,
            states=[IDLE] * n, command=[OFF] * n, pending=[[] for _ in range(n)],
            passes=ring.lock_passes(y[0]),
            ke0=0.5 * self.m_eff * y[1] ** 2, ecap0=0.5 * el.c_bus * y[self.iv_bus] ** 2,
            pe0=self.potential(y[0]),
            on_since=[None] * n, off_since=[None] * n, chops=[0] * n, v_max=abs(y[1]),
            peaks={"coil_current_a": 0.0, "source_current_a": 0.0, "source_sink_a": 0.0,
                   "bus_voltage_v": y[self.iv_bus], "bus_voltage_min_v": y[self.iv_bus],
                   "switch_voltage_v": y[self.iv_bus], "coil_temp_c": cfg.start.coil_temp_c,
                   "clamp_power_w": 0.0},
            schedule=schedule, by_schedule=mode in ("schedule", "pulses"),
            planned=mode == "planned", open_pulse=[None] * n)
        self.active_pair = None
        self._event(st, "start", f"ball at θ={ring.angle_of_s(y[0]):.1f}°, v={y[1]:.3f} m/s; "
                                 f"{n} coils, topology {el.topology}, "
                                 f"exit after {cfg.ring.exit_after_laps} laps")
        return st

    @staticmethod
    def _event(st, kind, text, coil=None):
        st.res.events.append(Event(st.t, kind, text, coil))

    def _record(self, st, dy, aux):
        el, ring, y = self.cfg.electronics, self.ring, st.y
        v = y[1]
        ke = 0.5 * self.m_eff * v * v
        w_mag = self.stored_magnetic(y)
        ecap = 0.5 * el.c_bus * y[self.iv_bus] ** 2
        E = {nm: y[self.ie + j] for j, nm in enumerate(E_NAMES)
             if nm != "eddy" or self.eddy is not None}
        losses = sum(E.get(nm, 0.0) for nm in ("source_r_int", "coil_joule", "switch",
                                               "diode_clamp", "bus_clamp", "friction", "drag",
                                               "ball_contact", "eddy")) \
            + st.e_clip + st.e_model
        pe = self.potential(y[0]) - st.pe0
        balance = E["source"] - ((ke - st.ke0) + pe + w_mag + (ecap - st.ecap0) + losses)
        scale = max(abs(E["source"]), ke, 1e-9)
        rec = {
            "t": st.t, "s": y[0], "lap": ring.lock_passes(y[0]) + 1,
            "angle_deg": ring.angle_of_s(y[0]), "v": v, "a": dy[1],
            "f_mag": aux["f_mag"], "f_fric": aux["f_fric"], "f_drag": aux["f_drag"],
            "normal": aux["normal"], "ke": ke, "w_mag": w_mag,
            "v_bus": y[self.iv_bus], "v_oc": aux["v_oc"], "i_src": aux["i_src"],
            "i_bus": aux["i_bus"], "i_clamp": aux["i_clamp"],
            "coils": [{"name": c.name, "state": s_, "i": i, "v": vc, "x_mm": x * 1000, "f": F,
                       "temp_c": temp}
                      for c, (s_, i, vc, x, F, temp) in zip(self.coils, aux["coils"])],
            "energy": E | {"clip": st.e_clip, "model_switch": st.e_model, "ke": ke,
                           "w_mag": w_mag, "cap": ecap - st.ecap0}
                      | ({"pe": pe} if self.vertical else {}),
            "ledger_error": balance / scale,
            "flag": st.flagged,
            "busy": self.busy(y, st.states),
            "chain_min_contact": min(aux["contacts"]) if aux["contacts"] else None,
        }
        st.res.records.append(rec)
        if st.on_record:
            st.on_record(rec)

    def _apply(self, st, k, cmd):
        """The switches follow a command (after the driver delay)."""
        if cmd == OFF:
            st.states[k] = DECAY if st.y[2 + k] > 0 else IDLE
        else:
            st.states[k] = cmd

    def _issue(self, st, k, cmd):
        """The driver is told something new; it reaches the switches switch_delay_s later."""
        st.command[k] = cmd
        delay = self.cfg.electronics.switch_delay_s
        if delay > 0:
            st.pending[k].append([st.t + delay, cmd])
        else:
            self._apply(st, k, cmd)

    def _lock_and_timeout(self, st) -> bool:
        """Count lock passes; True when the run ends here (exit through the lock, or t_max)."""
        cfg, y = self.cfg, st.y
        p = self.ring.lock_passes(y[0])
        if p > st.passes:
            st.passes = p
            if st.passes >= cfg.ring.exit_after_laps:
                st.outcome = "exit"
                self._event(st, "exit", f"lock opens after {st.passes} laps: ball leaves into the "
                                        f"barrel at v={y[1]:.3f} m/s")
                return True
            self._event(st, "lap", f"lap {st.passes} complete, v={y[1]:.3f} m/s")
        if st.t >= cfg.run.t_max_s:
            self._event(st, "timeout", f"t_max reached, v={y[1]:.3f} m/s, {st.passes} laps")
            return True
        return False

    def _control(self, st):
        """Controller: schedule entries (pre-coded timing) or position windows (ideal sensors)."""
        y, t, s = st.y, st.t, st.y[0]
        homing = t < self.t_shot - 1e-12
        if self.home_walk and not homing and st.home is None:
            self._handoff(st)
        if st.by_schedule:
            while st.sched_i < len(st.schedule) and st.schedule[st.sched_i][0] <= t + 1e-12:
                st.sched_on = st.schedule[st.sched_i][1]
                st.sched_i += 1
        if homing:
            step = self.cfg.controller.homing.step_ms / 1000
            walk_k = (self.home_walk[min(int(t / step + 1e-9), self.n - 1)]
                      if t < self.t_walk_end - 1e-12 else None)
        for k, c in enumerate(self.coils):
            x = self.ring.local_x(s, c.s)
            if homing:
                want = k == walk_k
            elif st.by_schedule:
                want = (k + 1) in st.sched_on
            elif st.planned:                     # switch points move with the current speed
                v = y[1]
                x_on = c.on_x - v * self.lead_on[k]
                if self.on_x_min is not None:
                    x_on = max(x_on, self.on_x_min)
                want = x_on <= x < c.off_x - v * self.lead_off[k]
            else:
                want = c.on_x <= x < c.off_x
            i = y[2 + k]
            if want and st.command[k] == OFF:
                st.on_since[k] = t
                self._event(st, "on", f"{c.name} on at x={x * 1000:+.1f} mm, v={y[1]:.3f} m/s", k + 1)
                self._issue(st, k, FREEWHEEL if self.i_hi is not None and i >= self.i_hi else ON)
                if not homing:                           # the pulse log is the shot's
                    st.open_pulse[k] = {"coil": k + 1, "lap": st.passes + 1, "on_ms": t * 1000,
                                        "x_on_mm": x * 1000, "v_on": y[1]}
                    st.res.pulses.append(st.open_pulse[k])
            elif not want and st.command[k] != OFF:
                st.off_since[k] = t
                self._event(st, "off", f"{c.name} off at x={x * 1000:+.1f} mm, i={i:.2f} A "
                                       f"(was on {1000 * (t - st.on_since[k]):.2f} ms)", k + 1)
                self._issue(st, k, OFF)
                if st.open_pulse[k] is not None:
                    st.open_pulse[k].update(off_ms=t * 1000, x_off_mm=x * 1000, v_off=y[1],
                                            i_off=i)
            elif want and self.i_hi is not None:          # current regulation (PWM)
                if st.command[k] == ON and i >= self.i_hi:
                    self._issue(st, k, FREEWHEEL)
                    st.chops[k] += 1
                elif st.command[k] == FREEWHEEL and i <= self.i_lo:
                    self._issue(st, k, ON)

    def _handoff(self, st):
        """Homing done: where it left the projectile, relative to the homing coil's centre."""
        h = self.cfg.controller.homing
        c = self.coils[h.coil - 1]
        x = self.ring.local_x(st.y[0], c.s)
        st.home = {"t_s": st.t, "coil": h.coil, "x_mm": x * 1000, "v": st.y[1],
                   "angle_deg": self.ring.angle_of_s(st.y[0]), "laps": st.passes}
        self._event(st, "homed", f"homing done: ball at x={x * 1000:+.2f} mm from {c.name}, "
                                 f"v={st.y[1]:+.4f} m/s; the shot starts")

    def _stalled(self, st) -> bool:
        st.more = st.by_schedule and st.sched_i < len(st.schedule)
        if st.t < self.t_shot:
            return False
        if (all(s_ == IDLE for s_ in st.states) and all(cm == OFF for cm in st.command)
                and not any(st.pending) and abs(st.y[1]) < 1e-3 and not st.more
                and abs(self.gravity_pull(st.y[0]))     # a slope the wall friction holds
                <= max(self.mu_wall, 1e-6) * self.m * self.cfg.ring.gravity):
            st.outcome = "stalled"
            self._event(st, "stalled", "ball at rest with no coil active")
            return True
        return False

    def _select_pair(self, st):
        """Neighbouring coils both carrying current: model them together (pair table). The two
        models store slightly different energy (e.g. the neighbour's core); the difference at
        each switch is booked so the energy ledger stays closed."""
        new_pair = self.select_pair(st.y, st.states)
        if new_pair != self.active_pair:
            w_old = self.stored_magnetic(st.y)
            self.active_pair = new_pair
            st.e_model += w_old - self.stored_magnetic(st.y)
            st.pair_switches += 1

    def _chain_check(self, st, aux):
        if not aux["contacts"]:
            return
        cmin = min(aux["contacts"])
        st.chain_min = cmin if st.chain_min is None else min(st.chain_min, cmin)
        if self.caged:
            cmin = 0.0                            # the cage takes the pull; just record it
        if cmin < -CHAIN_TOL and not st.in_tension:
            k_open = aux["contacts"].index(cmin) + 1
            self._event(st, "chain", f"elements {k_open} and {k_open + 1} (from the front) would "
                                     f"be pulled apart ({cmin:.2f} N): a free chain separates "
                                     f"here, a linked or caged one holds")
        st.in_tension = cmin < -CHAIN_TOL

    def _step(self, st, dy) -> float:
        """One RK4 step, landing on schedule entries and delayed commands; returns dt."""
        dt = self.choose_dt(st.y, dy, st.states, st.brake_on)
        if st.more:                                  # land exactly on the next schedule entry
            dt = min(dt, max(st.schedule[st.sched_i][0] - st.t, 1e-12))
        if st.t < self.t_shot:                       # … and on the homing steps
            step = self.cfg.controller.homing.step_ms / 1000
            nxt = min(b for b in (step * (int(st.t / step + 1e-9) + 1), self.t_walk_end,
                                  self.t_shot) if b > st.t + 1e-12)
            dt = min(dt, max(nxt - st.t, 1e-12))
        for q in st.pending:                         # … and on delayed commands
            if q:
                dt = min(dt, max(q[0][0] - st.t, 1e-12))
        st.y = self.rk4(st.y, dt, st.states, st.brake_on)
        if self.active_pair is not None:
            st.pair_time += dt
        if st.in_tension:
            st.tension_time += dt
        if st.command.count(OFF) < self.n:
            st.on_time += dt
        st.t += dt
        st.steps += 1
        st.v_max = max(st.v_max, abs(st.y[1]))
        return dt

    def _diode_cutoff(self, st):
        """A decaying or freewheeling current cannot reverse."""
        y = st.y
        for k, c in enumerate(self.coils):
            if st.states[k] in (DECAY, FREEWHEEL) and y[2 + k] <= 0:
                x = self.ring.local_x(y[0], c.s)
                st.e_clip += c.table.stored_energy(x, y[2 + k])
                y[2 + k] = 0.0
                if st.states[k] == DECAY:
                    self._event(st, "decayed", f"{c.name} current reached 0, "
                                               f"{1000 * (st.t - st.off_since[k]):.3f} ms after "
                                               f"switch-off; ball at x={x * 1000:+.1f} mm", k + 1)
                    if st.open_pulse[k] is not None:
                        st.open_pulse[k].update(zero_ms=st.t * 1000, x_zero_mm=x * 1000)
                        st.open_pulse[k] = None
                st.states[k] = IDLE

    def _brake(self, st):
        """Bus clamp: brake chopper hysteresis."""
        vb = st.y[self.iv_bus]
        bc = self.cfg.electronics.bus_clamp
        if bc and bc.type == "brake":
            if not st.brake_on and vb >= bc.v_on:
                st.brake_on = True
                st.brake_events += 1
                if st.brake_events == 1:
                    self._event(st, "clamp", f"brake chopper on at {vb:.2f} V (bus over {bc.v_on} V)")
            elif st.brake_on and vb <= bc.v_off:
                st.brake_on = False

    def _peaks(self, st):
        """Stress peaks, and the first time each rating is exceeded."""
        el, y, n = self.cfg.electronics, st.y, self.n
        rt = el.ratings
        vb = y[self.iv_bus]
        i_src = source_current(el, vb, open_circuit_voltage(el, y[self.iq]))
        i_cl = clamp_current(el, vb, st.brake_on)
        pk = {"coil_current_a": max(y[2:2 + n], default=0.0),
              "source_current_a": i_src, "source_sink_a": -i_src,
              "bus_voltage_v": vb, "switch_voltage_v": max(
                  [vb] + [switch_off_voltage(el, vb, y[2 + k]) for k in range(n)
                          if st.states[k] in (DECAY, FREEWHEEL)]),
              "coil_temp_c": max(y[self.iT:self.iT + n], default=self.cfg.start.coil_temp_c),
              "clamp_power_w": vb * i_cl}
        for key, val in pk.items():
            st.peaks[key] = max(st.peaks[key], val)
        if st.range_t is None:                    # beyond the FEMM table: extrapolated (F ∝ i²)
            for k, c in enumerate(self.coils):
                if y[2 + k] > c.table.i_top * (1 + 1e-9):
                    st.range_t = st.t
                    self._event(st, "range", f"{c.name} at {y[2 + k]:.2f} A, above its table "
                                             f"({c.table.i_top:.2f} A): extrapolated", k + 1)
                    break
        st.peaks["bus_voltage_min_v"] = min(st.peaks["bus_voltage_min_v"], vb)
        for key in ("coil_current_a", "source_current_a", "bus_voltage_v", "switch_voltage_v",
                    "coil_temp_c"):
            limit = getattr(rt, key)
            val = max(pk[key], pk["source_sink_a"]) if key == "source_current_a" else pk[key]
            if limit is not None and val > limit and key not in st.exceeded:
                st.exceeded[key] = st.t
                self._event(st, "rating", f"{key} = {val:.2f} exceeds the rating {limit}")

    def _coupling_check(self, st, dt):
        """Active-coil check: single-coil tables model one coil acting on the ball at a time, a
        pair table two neighbours; anything beyond that is flagged."""
        y = st.y
        near = [k for k, c in enumerate(self.coils)
                if y[2 + k] > I_EPS and abs(self.ring.local_x(y[0], c.s)) < c.table.x_reach]
        covered = self.active_pair is not None and set(near) <= set(self.active_pair)
        now = len(near) >= 2 and not covered
        if now:
            st.flag_time += dt
            # P7 error bar: the coupling of neighbours the active model leaves out, sized by
            # how much a pair table changes their pull (pair vs. the two single tables)
            nset = set(near)
            for a, b in self.neighbours:
                if a in nset and b in nset and (a, b) != self.active_pair:
                    ca, cb = self.coils[a], self.coils[b]
                    xa = self.ring.local_x(y[0], ca.s)
                    f_pair = self.pair_tables[ca.type].eval(xa, y[2 + a], y[2 + b])[0]
                    f_one = (ca.table.eval(xa, y[2 + a])[0]
                             + cb.table.eval(self.ring.local_x(y[0], cb.s), y[2 + b])[0])
                    st.coupling_err += abs(f_pair - f_one) * abs(y[1]) * dt
        if now and not st.flagged:
            names = ", ".join(self.coils[k].name for k in near)
            self._event(st, "flag", f"{names} carry current within reach of the ball at once: "
                        + ("more than the pair model covers" if self.pair_tables else
                           "mutual coupling is not modelled (single-coil tables)"))
        st.flagged = now

    def _grip_check(self, st, aux, dt):
        """Can the wall keep a pushed ball rolling? Coils pull through the ball's centre, so the
        wall must supply 2/7 of the net push (P3: otherwise the ball skids, and the model's
        no-slip assumption breaks)."""
        if not self.cfg.projectile.rolling:
            return
        n_balls = aux["normal"] * (1 - self.m_cage / self.m)
        need = rolling_grip(aux["f_mag"] + aux["f_grav"] - aux["f_drag"], n_balls)
        st.grip_max = max(st.grip_max, need)
        if need > self.cfg.tube.mu_grip:
            st.skid_time += dt

    def _contact(self, st) -> dict | None:
        """Peak wall load and Hertz pressure per main ball at the top speed (C2). Spacers hand
        their load to the main balls, the cage carries its own."""
        cfg, p = self.cfg, self.cfg.projectile
        if not p.is_sphere:
            return None
        R, g, t = cfg.ring.radius_m, cfg.ring.gravity, cfg.tube
        accel = st.v_max ** 2 / R + g if self.vertical else math.hypot(st.v_max ** 2 / R, g)
        load = (self.m - self.m_cage) / p.count * accel
        r_bore = t.inner_radius_mm / 1000
        pmax = hertz_pressure(load, self.rb, r_bore, R + r_bore, t.wall_e_gpa * 1e9,
                              t.wall_poisson) / 1e6
        return {"load_per_ball_N": load, "p_max_mpa": pmax, "wall_strength_mpa":
                t.wall_strength_mpa, "over_strength": pmax > t.wall_strength_mpa,
                "ball_passes": st.passes * p.count}

    def _skid(self, st) -> dict:
        """P3: grip the wall had to supply, and an upper bound on the skid loss: every pulse's
        speed gain treated as one sudden kick, which loses (1/7)·m·Δv² before rolling resumes."""
        m_balls = self.m - self.m_cage
        bound = sum(m_balls / 7 * (pu["v_off"] - pu["v_on"]) ** 2
                    for pu in st.res.pulses if "v_off" in pu) if self.cfg.projectile.rolling else 0.0
        return {"grip_needed_max": st.grip_max, "mu_grip": self.cfg.tube.mu_grip,
                "skid_time_s": st.skid_time, "impulse_bound_J": bound}

    def _summary(self, st) -> dict:
        cfg, el, y, t, n = self.cfg, self.cfg.electronics, st.y, st.t, self.n
        last = st.res.records[-1]
        E = last["energy"]
        return {
            "name": cfg.name, "outcome": st.outcome, "t_end_s": t, "steps": st.steps,
            "laps": st.passes, "v_end": y[1], "v_max": st.v_max,
            "ke_end_J": last["ke"], "ke_translational_J": 0.5 * self.m * y[1] ** 2,
            "energy_J": {k: E.get(k, 0.0) for k in ("source", "source_r_int", "coil_joule",
                                                    "switch", "diode_clamp", "bus_clamp",
                                                    "friction", "drag", "ball_contact", "eddy",
                                                    "clip", "model_switch", "cap", "w_mag",
                                                    "mech_work")},
            "efficiency": (0.5 * self.m * y[1] ** 2) / E["source"] if E["source"] > 0 else None,
            "ledger_error_max": max(abs(r["ledger_error"]) for r in st.res.records),
            "flag_time_s": st.flag_time,        # coupling the model does not cover
            "pair_time_s": st.pair_time,        # time modelled with a pair table
            "pair_switches": st.pair_switches,
            "coil_on_fraction": st.on_time / t if t > 0 else 0.0,   # time with ≥ 1 coil switched on
            "peaks": st.peaks,
            "ratings_exceeded": {k: getattr(el.ratings, k) for k in st.exceeded},
            "pwm_chops": sum(st.chops),
            "brake_activations": st.brake_events,
            "coil_temp_end_c": [y[self.iT + k] for k in range(n)],
            "charge_drawn_c": y[self.iq],
            "v_oc_end": open_circuit_voltage(el, y[self.iq]),
            "chain_min_contact_N": st.chain_min,        # < 0: the coils pull the chain apart
                                                        # (caged: the pull the cage carries)
            "chain_tension_time_s": st.tension_time,
            "contact": self._contact(st),
            "skid": self._skid(st),
            "table_range": {"i_top_a": min((c.table.i_top for c in self.coils), default=None),
                            "exceeded_at_s": st.range_t},
            # P7: work the uncovered coupling could be off by, as a share of the coils' work on
            # the projectile, and the speed bound it implies (Δv/v ≤ ΔW/W: conservative — at a
            # plateau set by losses growing as v² … v³ it is 2–3× smaller)
            "coupling_error": ({"work_J": st.coupling_err,
                                "work_frac": st.coupling_err / max(E["mech_work"], 1e-12),
                                "dv_m_s": abs(y[1]) * st.coupling_err / max(E["mech_work"], 1e-12)}
                               if self.pair_tables else None),
            "air_model": cfg.tube.air_model,
            "eddy_currents": self.eddy is not None,
            "homing": st.home if self.home_walk else None,
        }


@dataclass
class _RunState:
    """Everything that changes during one run (Simulator.run)."""
    res: SimResult
    on_record: object
    y: list
    states: list                 # what each coil's circuit is doing
    command: list                # what its driver was last told (ON / FREEWHEEL / OFF)
    pending: list                # delayed commands per coil: [t_apply, command]
    passes: int
    ke0: float
    ecap0: float
    pe0: float
    on_since: list
    off_since: list
    chops: list
    v_max: float
    peaks: dict
    schedule: list
    by_schedule: bool
    planned: bool
    open_pulse: list             # the pulse each coil is in (dict in res.pulses), until decayed
    t: float = 0.0
    next_log: float = 0.0
    brake_on: bool = False
    e_clip: float = 0.0
    e_model: float = 0.0         # stored-energy jumps when the pair model switches on / off
    pair_time: float = 0.0
    pair_switches: int = 0
    flagged: bool = False
    flag_time: float = 0.0
    on_time: float = 0.0
    outcome: str = "timeout"
    steps: int = 0
    exceeded: dict = field(default_factory=dict)
    brake_events: int = 0
    chain_min: float | None = None
    tension_time: float = 0.0
    in_tension: bool = False
    sched_i: int = 0
    sched_on: set = field(default_factory=set)
    more: bool = False
    grip_max: float = 0.0
    skid_time: float = 0.0
    range_t: float | None = None
    coupling_err: float = 0.0    # P7: |F_pair − ΣF_single|·|v| over uncovered-coupling time
    home: dict | None = None     # where homing left the projectile
