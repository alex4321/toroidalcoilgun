"""Ring geometry: everything is 1D along the tube centreline.

s is the ball's arc position (m) measured from the lock along the direction of travel; it keeps
growing lap after lap. A coil centred at s_k sees the ball at local x = s − s_k, wrapped into
[−C/2, C/2), so x < 0 means the ball is still approaching it.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


class RingGeometry:
    def __init__(self, radius_m: float):
        self.radius = radius_m
        self.circumference = 2 * math.pi * radius_m

    def s_of_angle(self, angle_deg: float) -> float:
        return math.radians(angle_deg) * self.radius

    def angle_of_s(self, s: float) -> float:
        return math.degrees((s % self.circumference) / self.radius)

    def local_x(self, s: float, s_coil: float) -> float:
        c = self.circumference
        return (s - s_coil + c / 2) % c - c / 2

    def coil_fit(self, tube_outer_radius: float, coil_length: float) -> "CoilFit":
        """How a straight coil of this length fits over the curved tube (all lengths in m)."""
        return coil_fit(self.radius, tube_outer_radius, coil_length)

    def lock_passes(self, s: float) -> int:
        """How many times the ball has reached the lock (s = n·C, n ≥ 1) by position s."""
        return max(0, math.floor(s / self.circumference))


@dataclass(frozen=True)
class CoilFit:
    min_bore_radius: float      # smallest coil inner radius the curved tube passes through
    axis_offset: float          # best coil axis position: this far inside the tube centreline


def coil_fit(ring_radius: float, tube_outer_radius: float, coil_length: float) -> CoilFit:
    """A straight coil (axis in the ring plane) over a curved tube of major radius R.

    Along the coil, the tube's outer wall bulges outward most at the coil's middle (R + r_t from
    the ring centre) and its inner wall curves inward most at the coil's ends
    (√((R − r_t)² − (L/2)²)). The bore must span both, so the best axis sits midway between them
    and the bore radius must be at least half that span. Out of the ring plane the tube only
    needs r_t, which is always smaller.
    """
    R, rt, h = ring_radius, tube_outer_radius, coil_length / 2
    if h >= R - rt:
        raise ValueError("coil longer than the ring's inner chord")
    x_out = R + rt
    x_in = math.sqrt((R - rt) ** 2 - h * h)
    return CoilFit((x_out - x_in) / 2, R - (x_out + x_in) / 2)


def ball_offset(ring_radius: float, tube_inner_radius: float, ball_radius: float,
                coil_length: float, fit: CoilFit) -> float:
    """Largest distance of the ball centre from the coil axis while inside the coil.

    At speed the ball rides the tube's outer wall, so its centre runs on a circle of radius
    R + (r_inner − r_ball); the coil axis is a straight line `fit.axis_offset` inside the tube
    centreline. The FEMM model puts the ball on the axis — this is how far off that is.
    """
    rb_path = ring_radius + (tube_inner_radius - ball_radius)
    a = ring_radius - fit.axis_offset
    h = coil_length / 2
    return max(abs(rb_path - a), abs(math.sqrt(rb_path ** 2 - h * h) - a))


@dataclass(frozen=True)
class ProjectileFit:
    margin: float           # m: how far the tightest point stays inside the bore (< 0: no fit)
    max_length: float       # m: longest rod of this radius and corner radius that fits


def _rod_margin(R, ri, rp, L, c, nz=241, nphi=48):
    """Clearance of a straight rounded rod in the curved bore, its axis a chord of the ring.

    The rod is pressed against the bore's inner side at its middle (its axis at R − r_i + r_p
    from the ring centre); from there its ends swing outward with the curve. Every surface point
    must stay within r_i of the tube centreline circle.
    """
    a = R - ri + rp
    z = np.linspace(-L / 2, L / 2, nz)
    e = np.maximum(np.abs(z) - (L / 2 - c), 0.0)                 # depth into a rounded end
    w = (rp - c) + np.sqrt(np.maximum(c * c - e * e, 0.0))       # profile radius at z
    phi = np.linspace(0, 2 * np.pi, nphi, endpoint=False)
    x = a + w[:, None] * np.cos(phi)[None, :]
    h = w[:, None] * np.sin(phi)[None, :]
    d = np.sqrt((np.hypot(x, z[:, None]) - R) ** 2 + h ** 2)
    return ri - float(d.max())


def projectile_fit(R: float, ri: float, rp: float, L: float, c: float) -> ProjectileFit:
    margin = _rod_margin(R, ri, rp, L, c)
    lo, hi = 2 * c, 2 * c
    if _rod_margin(R, ri, rp, lo, c) < 0:
        return ProjectileFit(margin, 0.0)
    while _rod_margin(R, ri, rp, hi, c) >= 0 and hi < R:
        hi = 2 * hi + 1e-3
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if _rod_margin(R, ri, rp, mid, c) >= 0 else (lo, mid)
    return ProjectileFit(margin, lo)


def neighbour_pairs(cfg) -> list[tuple[int, int, float]]:
    """Coils of the same type directly following one another along the ring: (rear index,
    front index, arc pitch in m), for every coil whose next coil (in travel direction) is of the
    same type."""
    ring = RingGeometry(cfg.ring.radius_m)
    order = sorted(range(len(cfg.coils)), key=lambda k: cfg.coils[k].angle_deg % 360)
    out = []
    for j, a in enumerate(order):
        b = order[(j + 1) % len(order)]
        if a == b or cfg.coils[a].type != cfg.coils[b].type:
            continue
        gap = (cfg.coils[b].angle_deg - cfg.coils[a].angle_deg) % 360
        out.append((a, b, ring.s_of_angle(gap)))
    return out


def common_pitch(cfg) -> float | None:
    """The most frequent neighbour pitch (m, rounded to 1 µm), or None without neighbours."""
    pitches = [round(p, 6) for _, _, p in neighbour_pairs(cfg)]
    return max(set(pitches), key=pitches.count) if pitches else None
