"""Single-coil lookup table: force F(x, i) and flux linkage λ(x, i) on uniform grids.

Interpolation is bilinear in the normalised quantities k_F = F/i² and k_λ = λ/i, which are
nearly constant in i (exactly constant for an unsaturated coil), so a handful of current levels
is enough. Outside the x range the ball is treated as far away: F = 0, λ = λ(edge).
"""
from __future__ import annotations

import numpy as np
from numpy.typing import ArrayLike


def _uniform_step(v: np.ndarray, what: str) -> float:
    d = np.diff(v)
    if len(v) < 2 or np.any(d <= 0) or not np.allclose(d, d[0], rtol=1e-3, atol=1e-12):
        raise ValueError(f"{what} grid must be ascending and uniform")
    return float(d[0])


class CoilTable:
    def __init__(self, x_m: ArrayLike, i_a: ArrayLike, force: ArrayLike, flux: ArrayLike,
                 ball_forces: ArrayLike | None = None):
        """ball_forces: optional (n_balls, len(x), len(i)) force on each ball of a chain, front
        ball first (they sum to `force`)."""
        x = np.asarray(x_m, float)
        i = np.asarray(i_a, float)
        F = np.asarray(force, float)
        lam = np.asarray(flux, float)
        if F.shape != (len(x), len(i)) or lam.shape != F.shape:
            raise ValueError("force/flux must have shape (len(x), len(i))")
        if i[0] != 0 or len(i) < 2:
            raise ValueError("current grid must start at 0 and have a non-zero level")
        self.dx = _uniform_step(x, "x")
        self.di = _uniform_step(i, "current")
        self.x0, self.x1 = float(x[0]), float(x[-1])
        self.i_top = float(i[-1])
        self.nx, self.ni = len(x), len(i)
        kF = np.empty_like(F)
        kL = np.empty_like(lam)
        kF[:, 1:] = F[:, 1:] / i[1:] ** 2
        kL[:, 1:] = lam[:, 1:] / i[1:]
        kF[:, 0] = kF[:, 1]
        kL[:, 0] = kL[:, 1]
        self.x, self.i, self.force, self.flux = x, i, F, lam
        self._kF = kF.tolist()        # plain lists: scalar lookups are much faster than numpy
        self._kL = kL.tolist()
        self.ball_forces = None
        self._kFb = []
        if ball_forces is not None:
            Fb = np.asarray(ball_forces, float)
            if Fb.shape[1:] != F.shape:
                raise ValueError("ball_forces must have shape (n_balls, len(x), len(i))")
            self.ball_forces = Fb
            for f in Fb:
                k = np.empty_like(f)
                k[:, 1:] = f[:, 1:] / i[1:] ** 2
                k[:, 0] = k[:, 1]
                self._kFb.append(k.tolist())

    @property
    def n_balls(self) -> int:
        return len(self._kFb) or 1

    # -- construction helpers ---------------------------------------------------------------
    @classmethod
    def from_half_sweep(cls, x_m, i_a, force, flux, ball_forces=None) -> "CoilTable":
        """Mirror a sweep over x ≤ 0 (ending at 0): F is odd in x, λ is even. Mirroring a chain
        swaps its ends, so ball k at −x is ball n−1−k at +x: F_k(−x) = −F_(n−1−k)(x)."""
        x = np.asarray(x_m, float)
        F = np.asarray(force, float)
        lam = np.asarray(flux, float)
        if abs(x[-1]) > 1e-12:
            raise ValueError("half sweep must end at x = 0")
        xf = np.concatenate([x, -x[-2::-1]])
        Ff = np.concatenate([F, -F[-2::-1]])
        Lf = np.concatenate([lam, lam[-2::-1]])
        Fbf = None
        if ball_forces is not None:
            Fb = np.asarray(ball_forces, float)
            Fbf = np.stack([np.concatenate([Fb[k], -Fb[len(Fb) - 1 - k][-2::-1]])
                            for k in range(len(Fb))])
        return cls(xf, i_a, Ff, Lf, Fbf)

    @classmethod
    def synthetic(cls, L0=3e-3, dL=0.6e-3, width_m=0.008, x_max_m=0.05, dx_m=0.0005,
                  i_max=10.0, n_i=5) -> "CoilTable":
        """Unsaturated coil with L(x) = L0 + dL·exp(−(x/w)²); F = ½·i²·dL/dx (energy-consistent)."""
        x = np.arange(-x_max_m, x_max_m + dx_m / 2, dx_m)
        i = np.linspace(0, i_max, n_i + 1)
        g = np.exp(-(x / width_m) ** 2)
        L = L0 + dL * g
        dLdx = dL * g * (-2 * x / width_m ** 2)
        return cls(x, i, 0.5 * np.outer(dLdx, i ** 2), np.outer(L, i))

    # -- evaluation -------------------------------------------------------------------------
    @property
    def x_reach(self) -> float:
        """Half-width of the tabulated x range: beyond it the coil does not act on the ball."""
        return min(-self.x0, self.x1)

    def eval(self, x: float, i: float):
        """(F, λ, ∂λ/∂i, ∂λ/∂x) at ball position x (m, local) and coil current i (A)."""
        inside = self.x0 <= x <= self.x1
        u = (min(max(x, self.x0), self.x1) - self.x0) / self.dx
        ix = min(int(u), self.nx - 2)
        fx = u - ix
        a = abs(i)
        w = a / self.di
        j = min(int(w), self.ni - 2)
        fi = min(w - j, 1.0)          # above the table: hold k constant (linear λ, quadratic F)
        kF, kL = self._kF, self._kL
        r0F, r1F, r0L, r1L = kF[ix], kF[ix + 1], kL[ix], kL[ix + 1]
        f00, f01, f10, f11 = r0F[j], r0F[j + 1], r1F[j], r1F[j + 1]
        l00, l01, l10, l11 = r0L[j], r0L[j + 1], r1L[j], r1L[j + 1]
        kf = (f00 * (1 - fi) + f01 * fi) * (1 - fx) + (f10 * (1 - fi) + f11 * fi) * fx
        kl = (l00 * (1 - fi) + l01 * fi) * (1 - fx) + (l10 * (1 - fi) + l11 * fi) * fx
        dkl_di = 0.0 if w - j > 1.0 else ((l01 - l00) * (1 - fx) + (l11 - l10) * fx) / self.di
        dkl_dx = ((l10 * (1 - fi) + l11 * fi) - (l00 * (1 - fi) + l01 * fi)) / self.dx
        F = kf * i * i if inside else 0.0
        lam = kl * i
        dlam_di = kl + a * dkl_di
        dlam_dx = i * dkl_dx if inside else 0.0
        return F, lam, dlam_di, dlam_dx

    def ball_force_list(self, x: float, i: float) -> list:
        """Force on each ball of a chain (front first) at chain position x and current i."""
        if not self._kFb:
            return [self.eval(x, i)[0]]
        if not self.x0 <= x <= self.x1:
            return [0.0] * len(self._kFb)
        u = (x - self.x0) / self.dx
        ix = min(int(u), self.nx - 2)
        fx = u - ix
        w = abs(i) / self.di
        j = min(int(w), self.ni - 2)
        fi = min(w - j, 1.0)
        out = []
        for k in self._kFb:
            r0, r1 = k[ix], k[ix + 1]
            kf = ((r0[j] * (1 - fi) + r0[j + 1] * fi) * (1 - fx)
                  + (r1[j] * (1 - fi) + r1[j + 1] * fi) * fx)
            out.append(kf * i * i)
        return out

    def coenergy(self, x: float, i: float, n: int = 32) -> float:
        """W' = ∫₀^i λ(x, i') di' (midpoint rule)."""
        h = i / n
        return sum(self.eval(x, (k + 0.5) * h)[1] for k in range(n)) * h

    def stored_energy(self, x: float, i: float) -> float:
        """Magnetic field energy W = i·λ − W'."""
        return i * self.eval(x, i)[1] - self.coenergy(x, i)

    def inductance(self, x: float, i: float) -> float:
        """Secant inductance λ/i (or the small-current limit at i = 0)."""
        return self.eval(x, i if i else self.di * 1e-3)[1] / (i if i else self.di * 1e-3)

    def to_csv(self, path: str) -> None:
        with open(path, "w") as f:
            f.write("x_m,i_A,force_N,flux_Wb\n")
            for a, xv in enumerate(self.x):
                for b, iv in enumerate(self.i):
                    f.write(f"{xv:.9g},{iv:.9g},{self.force[a, b]:.9g},{self.flux[a, b]:.9g}\n")
