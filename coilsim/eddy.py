"""Eddy currents in the projectile, from an AC (time-harmonic) FEMM sweep (open-questions P1).

FEMM's AC solver gives, for one ball at axial position x in a coil whose current is a sinusoid
of amplitude I_ref at frequency f: the ohmic loss in the ball P(x, f) and the time-averaged pull
F(x, f). The moving ball in a pulsed coil sees no sinusoid, but its field changes at a rate

    ρ = (dB/dt) / B = v·B'(x)/B(x) + (di/dt)/i        (motion through the field + switching)

and a sinusoid of the same rms rate has ω = √2·|ρ|. So the model takes the AC results at that
equivalent frequency, scaled by (i/I_ref)². This is an estimate, not a transient solve: it keeps
the skin effect (the AC solve has it) but treats every change as locally sinusoidal.

B'/B along the axis comes from the coil's own table: for a small soft ball the inductance rise
is ΔL(x) ∝ B(x)², so B'/B = ½·ΔL'/ΔL.

The loss splits in proportion to the two parts of ρ²: the motional part brakes the ball
(drag P_m/v), the switching part loads the coil (an extra resistance P_t/i²). The AC solve also
shows the shielded ball pulled less, F(x, f)/F(x, f_min); that factor scales the coil's pull,
and the work it removes is booked with the eddy loss so the energy ledger stays closed.
"""
from __future__ import annotations

import bisect
import math

import numpy as np


class EddyTable:
    def __init__(self, x_m, f_hz, loss_w, force_n, i_ref: float):
        """x_m over the whole coil (mirrored), f_hz ascending; loss / force: [x][f] at i_ref."""
        self.x = np.asarray(x_m, float)
        self.f = np.asarray(f_hz, float)
        self.logf = np.log(self.f)
        self.loss = np.maximum(np.asarray(loss_w, float), 0.0)
        force = np.asarray(force_n, float)
        ref = force[:, :1]
        with np.errstate(divide="ignore", invalid="ignore"):
            k = np.where(np.abs(ref) > 1e-3 * np.abs(ref).max(), force / ref, 1.0)
        self.k_force = np.clip(k, 0.0, 1.0)
        self.i_ref = i_ref
        # plain lists for fast scalar lookups (the x grid is uniform)
        self._x0, self._dx, self._nx = float(self.x[0]), float(self.x[1] - self.x[0]), len(self.x)
        self._lf = [float(v) for v in self.logf]
        self._loss = self.loss.tolist()
        self._kf = self.k_force.tolist()

    @classmethod
    def from_sweep(cls, data: dict, i_ref: float) -> "EddyTable":
        """From read_eddy_csv (x ≤ 0 in mm): mirror to x > 0 (loss even, force odd → ratio even)."""
        x = list(data["x_mm"])
        if x[-1] != 0:
            raise ValueError("eddy sweep must end at x = 0")
        loss, force = list(data["loss"]), list(data["force"])
        x_all = np.array(x + [-v for v in reversed(x[:-1])]) / 1000
        loss_all = loss + loss[-2::-1]
        force_all = force + [[-v for v in row] for row in force[-2::-1]]
        return cls(x_all, data["f_hz"], loss_all, force_all, i_ref)

    @classmethod
    def synthetic(cls, p0=1.0, width_m=0.01, x_max_m=0.05, i_ref=10.0, f_c=1000.0,
                  shield=True) -> "EddyTable":
        """Loss p0·(f/f_c)² / (1 + (f/f_c)) near the coil centre, pull falling as 1/(1 + f/f_c)."""
        x = np.linspace(-x_max_m, x_max_m, 41)
        f = np.array([1.0, 100.0, 300.0, 1000.0, 3000.0, 10000.0])
        shape = np.exp(-(x / width_m) ** 2)[:, None]
        loss = p0 * shape * (f / f_c) ** 2 / (1 + f / f_c)
        force = -x[:, None] * shape / ((1 + f / f_c) if shield else np.ones_like(f))
        return cls(x, f, loss, force, i_ref)

    def _at(self, grid, x: float, f: float, log: bool):
        u = (x - self._x0) / self._dx
        if u < 0 or u > self._nx - 1:
            return None
        j = min(int(u), self._nx - 2)
        a = u - j
        lf, lfs = math.log(f), self._lf
        m = len(lfs) - 1
        r0, r1 = grid[j], grid[j + 1]
        if lf <= lfs[0]:
            return r0[0] * (1 - a) + r1[0] * a
        if lf >= lfs[m]:
            v0 = r0[m] * (1 - a) + r1[m] * a
            v1 = r0[m - 1] * (1 - a) + r1[m - 1] * a
            if not log or v0 <= 0 or v1 <= 0:
                return v0
            # beyond the sweep: the last log-log slope, at most ½ (skin effect: P ∝ √f)
            slope = min((math.log(v0) - math.log(v1)) / (lfs[m] - lfs[m - 1]), 0.5)
            return v0 * math.exp(slope * (min(lf, lfs[m] + 5.0) - lfs[m]))
        k = bisect.bisect_right(lfs, lf) - 1
        b = (lf - lfs[k]) / (lfs[k + 1] - lfs[k])
        out = 0.0
        for row, wa in ((r0, 1 - a), (r1, a)):
            v0, v1 = row[k], row[k + 1]
            if log and v0 > 0 and v1 > 0:
                v = math.exp(math.log(v0) * (1 - b) + math.log(v1) * b)
            else:
                v = v0 * (1 - b) + v1 * b
            out += wa * v
        return out

    def loss_at(self, x: float, f: float, i: float) -> float:
        """Ball loss (W) at position x, equivalent frequency f, coil current i."""
        if f <= 0 or i == 0:
            return 0.0
        f0 = float(self.f[0])
        p = self._at(self._loss, x, max(f, f0), log=True)
        if p is None:
            return 0.0
        if f < f0:
            p *= (f / f0) ** 2                       # low-frequency limit: P ∝ f²
        return p * (i / self.i_ref) ** 2

    def force_factor(self, x: float, f: float) -> float:
        if f <= self.f[0]:
            return 1.0
        k = self._at(self._kf, x, f, log=False)
        return 1.0 if k is None else float(min(max(k, 0.0), 1.0))


def field_gradient_ratio(table, i_ref: float, r_ball: float) -> tuple[np.ndarray, np.ndarray]:
    """B'(x)/B(x) on the coil table's x grid, from ΔL(x) ∝ B², capped at 2/r_ball (beyond that
    the ball spans the change anyway)."""
    x = np.asarray(table.x, float)
    L = np.array([table.inductance(v, i_ref) for v in x])
    dL = L - min(L[0], L[-1])
    peak = max(dL.max(), 1e-15)
    g = 0.5 * np.gradient(dL, x) / np.maximum(dL, 1e-3 * peak)
    return x, np.clip(g, -2 / r_ball, 2 / r_ball)
