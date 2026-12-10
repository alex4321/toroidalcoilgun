"""Forces on the ball along the tube (everything except the coils)."""
from __future__ import annotations

import math

V_EPS = 1e-3  # m/s, smoothing of sign(v) so friction is continuous through v = 0


def effective_mass(m: float, rolling: bool) -> float:
    """Translational + rotational inertia of a solid sphere rolling without slip."""
    return m * (1.4 if rolling else 1.0)


def normal_force(m: float, v: float, radius: float, g: float) -> float:
    """Wall load: centripetal m·v²/R in the ring plane plus gravity across it."""
    return m * math.hypot(v * v / radius, g)


def normal_force_vertical(m: float, v: float, radius: float, g: float, phi: float) -> float:
    """Wall load on a vertical ring, φ from the lowest point: centripetal plus gravity's radial
    part, both in the ring plane. Below zero the ball rides the inner wall instead."""
    return m * abs(v * v / radius + g * math.cos(phi))


def gravity_along(m: float, g: float, phi: float) -> float:
    """Gravity along the tube on a vertical ring (positive = forward), φ from the lowest point."""
    return -m * g * math.sin(phi)


def friction_force(mu: float, normal: float, v: float) -> float:
    """Wall friction μ·N opposing motion: rolling resistance for a ball, sliding friction for a rod."""
    return mu * normal * math.tanh(v / V_EPS)


def drag_force(rho: float, cd: float, radius: float, v: float) -> float:
    """Quadratic air drag on the ball, opposing motion (open-air model, no air column)."""
    return 0.5 * rho * cd * math.pi * radius * radius * v * abs(v)


STEEL_E, STEEL_NU = 210e9, 0.30   # the balls


def hertz_pressure(force: float, r_ball: float, r_bore: float, r_track: float,
                   e_wall: float, nu_wall: float) -> float:
    """Peak Hertz pressure (Pa) of a steel ball pressed by `force` onto the outer wall of the
    curved bore: a conforming groove of radius r_bore across the tube, curved with radius
    r_track (≈ ring radius + bore radius) along it. Elliptical contact, Hamrock–Brewe fits."""
    rx = 1 / (1 / r_ball - 1 / r_track)          # along the track
    ry = 1 / (1 / r_ball - 1 / r_bore)           # across the tube (close conformity: large)
    if ry < rx:
        rx, ry = ry, rx
    k = 1.0339 * (ry / rx) ** 0.636              # ellipticity a/b
    eps = 1.0003 + 0.5968 * rx / ry              # elliptic integral of the second kind
    r_eq = 1 / (1 / rx + 1 / ry)
    e_eq = 2 / ((1 - nu_wall ** 2) / e_wall + (1 - STEEL_NU ** 2) / STEEL_E)
    a = (6 * k * k * eps * force * r_eq / (math.pi * e_eq)) ** (1 / 3)
    b = (6 * eps * force * r_eq / (math.pi * k * e_eq)) ** (1 / 3)
    return 3 * force / (2 * math.pi * a * b)


def rolling_grip(f_centre: float, normal: float) -> float:
    """Friction coefficient a solid sphere needs to keep rolling while `f_centre` acts through
    its centre (coils pull through the centre, no torque): the wall must supply 2/7 of it."""
    return 2 / 7 * abs(f_centre) / normal if normal > 0 else math.inf


MU_AIR = 1.8e-5        # Pa·s, dynamic viscosity of air near room temperature


def pipe_friction(re: float) -> float:
    """Darcy friction factor: laminar 64/Re, turbulent Blasius 0.316·Re^−¼ (the larger: smooth)."""
    if re <= 0:
        return math.inf
    return max(64 / re, 0.316 * re ** -0.25)


def air_column(v: float, rho: float, r_bore: float, r_ball: float, ring_radius: float,
               n_seals: int = 1, cd_gap: float = 0.6) -> tuple[float, float]:
    """Sealed ring (open-questions P2): the ball is a leaky piston driving the ring's air column.

    The column circulates at u, set where the pipe-flow pressure drop around the ring equals the
    drop of the air leaking back through the gap(s) around the ball(s), each an orifice:
        ½ρ·f(Re_u)·(C/D)·u² = n·½ρ·((|v| − u)·A / (C_d·A_gap))²
    The ball then pushes against that pressure difference over the bore: F = Δp·A.
    Returns (force opposing motion in N, column speed u in m/s)."""
    if v == 0 or rho <= 0:
        return 0.0, 0.0
    w = abs(v)
    A = math.pi * r_bore ** 2
    a_gap = math.pi * (r_bore ** 2 - r_ball ** 2)
    D, C = 2 * r_bore, 2 * math.pi * ring_radius
    a = math.sqrt(n_seals) * A / (cd_gap * a_gap)
    # g(u) = √(f(u)·C/D)·u − a·(w − u) rises with u: bisect for its root in (0, w)
    lo, hi = 0.0, w
    for _ in range(40):
        u = 0.5 * (lo + hi)
        if math.sqrt(pipe_friction(rho * u * D / MU_AIR) * C / D) * u > a * (w - u):
            hi = u
        else:
            lo = u
    u = 0.5 * (lo + hi)
    dp = 0.5 * rho * pipe_friction(rho * u * D / MU_AIR) * C / D * u * u
    return math.copysign(dp * A, v), math.copysign(u, v)
