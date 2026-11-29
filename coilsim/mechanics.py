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


def friction_force(mu: float, normal: float, v: float) -> float:
    """Wall friction μ·N opposing motion: rolling resistance for a ball, sliding friction for a rod."""
    return mu * normal * math.tanh(v / V_EPS)


def drag_force(rho: float, cd: float, radius: float, v: float) -> float:
    """Quadratic air drag on the ball, opposing motion (open-air model, no air column)."""
    return 0.5 * rho * cd * math.pi * radius * radius * v * abs(v)
