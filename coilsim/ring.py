"""Ring geometry: everything is 1D along the tube centreline.

s is the ball's arc position (m) measured from the lock along the direction of travel; it keeps
growing lap after lap. A coil centred at s_k sees the ball at local x = s − s_k, wrapped into
[−C/2, C/2), so x < 0 means the ball is still approaching it.
"""
from __future__ import annotations

import math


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

    def lock_passes(self, s: float) -> int:
        """How many times the ball has reached the lock (s = n·C, n ≥ 1) by position s."""
        return max(0, math.floor(s / self.circumference))
