"""Two-coil (pair) table: two identical neighbouring coils A (at x = 0) and B (at x = pitch, ahead
in the direction of travel), with the projectile at x (its centre, relative to A).

Stores the total force F, both flux linkages λ_A, λ_B and the per-ball forces of a chain over
(x, σ, s): the current sum σ = i_A + i_B and B's share s = i_B / σ, so (i_A, i_B) =
σ·(1 − s, s). Normalised by σ (flux) and σ² (force) the values barely depend on σ, and for an
unsaturated pair λ_A/σ = L_A·(1 − s) + M·s is exactly linear in s, and F/σ² is exactly
quadratic in s. So a coarse current grid recovers the inductance matrix, mutual term included.
Interpolation: flux trilinear in the normalised values (∂λ/∂i then follows from the
interpolant's partial derivatives by the chain rule); force bilinear in (x, σ) and quadratic in s.
"""
from __future__ import annotations

import numpy as np

from .table import _uniform_step


def _norm(v: np.ndarray, sig: np.ndarray, power: int) -> np.ndarray:
    """v / σ^power along axis 1, with the σ = 0 level copied from the first non-zero one."""
    out = np.empty_like(v)
    out[:, 1:] = v[:, 1:] / sig[1:, None] ** power
    out[:, 0] = out[:, 1]
    return out


class PairTable:
    def __init__(self, pitch_m, x_m, sigma_a, share, force, flux_a, flux_b, ball_forces=None):
        x = np.asarray(x_m, float)
        sig = np.asarray(sigma_a, float)
        sh = np.asarray(share, float)
        F = np.asarray(force, float)
        shape = (len(x), len(sig), len(sh))
        for name, arr in (("force", F), ("flux_a", np.asarray(flux_a)), ("flux_b", np.asarray(flux_b))):
            if arr.shape != shape:
                raise ValueError(f"{name} must have shape (len(x), len(sigma), len(share))")
        if sig[0] != 0 or abs(sh[0]) > 1e-12 or abs(sh[-1] - 1) > 1e-9:
            raise ValueError("sigma grid must start at 0, share must span 0 … 1")
        self.pitch = float(pitch_m)
        self.dx = _uniform_step(x, "x")
        self.dr = _uniform_step(sig, "sigma")
        self.dt = _uniform_step(sh, "share")
        self.x0, self.x1 = float(x[0]), float(x[-1])
        self.nx, self.nr, self.nt = shape
        self.sigma_top = float(sig[-1])
        self.x, self.sigma, self.share = x, sig, sh
        self.force, self.flux_a, self.flux_b = F, np.asarray(flux_a, float), np.asarray(flux_b, float)
        self._gF = _norm(F, sig, 2).tolist()
        self._gA = _norm(self.flux_a, sig, 1).tolist()
        self._gB = _norm(self.flux_b, sig, 1).tolist()
        self.ball_forces = None
        self._gFb = []
        if ball_forces is not None:
            Fb = np.asarray(ball_forces, float)
            if Fb.shape[1:] != shape:
                raise ValueError("ball_forces must have shape (n_balls, len(x), len(sigma), len(share))")
            self.ball_forces = Fb
            self._gFb = [_norm(f, sig, 2).tolist() for f in Fb]

    @property
    def n_balls(self) -> int:
        return len(self._gFb) or 1

    @property
    def x_reach(self) -> float:
        return min(-self.x0, self.x1 - self.pitch)

    # -- construction -------------------------------------------------------------------------
    @classmethod
    def from_half_sweep(cls, pitch_m, x_m, sigma_a, share, force, flux_a, flux_b,
                        ball_forces=None) -> "PairTable":
        """Mirror a sweep over x ≤ pitch/2 (ending there). The pair is symmetric about pitch/2:
        at x' = pitch − x with the currents swapped (s' = 1 − s) the force reverses, λ_A and
        λ_B swap, and a chain's balls swap ends."""
        x = np.asarray(x_m, float)
        if abs(x[-1] - pitch_m / 2) > 1e-9:
            raise ValueError("half sweep must end at x = pitch/2")
        F = np.asarray(force, float)
        A = np.asarray(flux_a, float)
        B = np.asarray(flux_b, float)
        xr = pitch_m - x[-2::-1]
        flip = lambda v: v[-2::-1, :, ::-1]  # noqa: E731   x → pitch − x, s → 1 − s
        Ff = np.concatenate([F, -flip(F)])
        Af = np.concatenate([A, flip(B)])
        Bf = np.concatenate([B, flip(A)])
        Fbf = None
        if ball_forces is not None:
            Fb = np.asarray(ball_forces, float)
            n = len(Fb)
            Fbf = np.stack([np.concatenate([Fb[k], -flip(Fb[n - 1 - k])]) for k in range(n)])
        return cls(pitch_m, np.concatenate([x, xr]), sigma_a, share, Ff, Af, Bf, Fbf)

    @classmethod
    def synthetic(cls, pitch_m=0.04, L0=3e-3, dL=0.6e-3, width_m=0.008, M0=0.2e-3, dM=0.1e-3,
                  x_max_m=0.05, dx_m=0.0005, sigma_max=20.0, n_sigma=4, n_share=7) -> "PairTable":
        """Unsaturated pair: λ_A = L_A·i_A + M·i_B, λ_B = M·i_A + L_B·i_B with
        L_A = L0 + dL·g(x), L_B = L0 + dL·g(x − p), M = M0 + dM·g(x − p/2), g = exp(−(x/w)²),
        and F = ½·L_A'·i_A² + ½·L_B'·i_B² + M'·i_A·i_B (energy-consistent)."""
        p = pitch_m
        x = np.arange(-x_max_m, p + x_max_m + dx_m / 2, dx_m)
        sig = np.linspace(0, sigma_max, n_sigma + 1)
        sh = np.linspace(0, 1, n_share)
        g = lambda u: np.exp(-(u / width_m) ** 2)            # noqa: E731
        dg = lambda u: g(u) * (-2 * u / width_m ** 2)          # noqa: E731
        LA, LB, M = L0 + dL * g(x), L0 + dL * g(x - p), M0 + dM * g(x - p / 2)
        dLA, dLB, dMx = dL * dg(x), dL * dg(x - p), dM * dg(x - p / 2)
        iA = sig[:, None] * (1 - sh)[None, :]
        iB = sig[:, None] * sh[None, :]
        X = lambda v: v[:, None, None]                          # noqa: E731
        lam_a = X(LA) * iA + X(M) * iB
        lam_b = X(M) * iA + X(LB) * iB
        F = 0.5 * X(dLA) * iA ** 2 + 0.5 * X(dLB) * iB ** 2 + X(dMx) * iA * iB
        return cls(p, x, sig, sh, F, lam_a, lam_b)

    # -- evaluation ---------------------------------------------------------------------------
    def _cell(self, x, ia, ib):
        ia, ib = max(ia, 0.0), max(ib, 0.0)
        rho = ia + ib                   # σ
        th = ib / rho if rho > 0 else 0.0   # s
        inside = self.x0 <= x <= self.x1
        u = (min(max(x, self.x0), self.x1) - self.x0) / self.dx
        ix = min(int(u), self.nx - 2)
        fx = u - ix
        w = rho / self.dr
        ir = min(int(w), self.nr - 2)
        fr = w - ir
        above = fr > 1.0
        fr = min(fr, 1.0)               # above the table: hold the normalised values constant
        v = th / self.dt
        it = min(int(v), self.nt - 2)
        ft = v - it
        return rho, th, inside, ix, fx, ir, fr, above, it, ft

    @staticmethod
    def _tri(g, ix, fx, ir, fr, it, ft):
        """Trilinear value and its partials per grid step (∂/∂x, ∂/∂σ, ∂/∂s)."""
        a0, a1 = g[ix], g[ix + 1]
        c000, c001 = a0[ir][it], a0[ir][it + 1]
        c010, c011 = a0[ir + 1][it], a0[ir + 1][it + 1]
        c100, c101 = a1[ir][it], a1[ir][it + 1]
        c110, c111 = a1[ir + 1][it], a1[ir + 1][it + 1]
        # along θ
        c00 = c000 + (c001 - c000) * ft
        c01 = c010 + (c011 - c010) * ft
        c10 = c100 + (c101 - c100) * ft
        c11 = c110 + (c111 - c110) * ft
        # along ρ
        c0 = c00 + (c01 - c00) * fr
        c1 = c10 + (c11 - c10) * fr
        val = c0 + (c1 - c0) * fx
        d_x = c1 - c0
        d_r = (c01 - c00) * (1 - fx) + (c11 - c10) * fx
        t0 = (c001 - c000) * (1 - fr) + (c011 - c010) * fr
        t1 = (c101 - c100) * (1 - fr) + (c111 - c110) * fr
        d_t = t0 * (1 - fx) + t1 * fx
        return val, d_x, d_r, d_t

    def _quad(self, g, ix, fx, ir, fr, s_cells):
        """Bilinear in (x, σ), quadratic (3-point Lagrange) in s."""
        j0 = min(max(int(round(s_cells)) - 1, 0), self.nt - 3)
        u = s_cells - j0
        w0, w1, w2 = (u - 1) * (u - 2) / 2, -u * (u - 2), u * (u - 1) / 2
        def q(row):
            return w0 * row[j0] + w1 * row[j0 + 1] + w2 * row[j0 + 2]
        a0, a1 = g[ix], g[ix + 1]
        c0 = q(a0[ir]) + (q(a0[ir + 1]) - q(a0[ir])) * fr
        c1 = q(a1[ir]) + (q(a1[ir + 1]) - q(a1[ir])) * fr
        return c0 + (c1 - c0) * fx

    def eval(self, x: float, ia: float, ib: float):
        """(F, λ_A, λ_B, J, ∂λ_A/∂x, ∂λ_B/∂x) at chain position x (m, relative to coil A) and
        currents i_A, i_B (A). J = ((∂λA/∂iA, ∂λA/∂iB), (∂λB/∂iA, ∂λB/∂iB))."""
        sig, s, inside, ix, fx, ir, fr, above, it, ft = self._cell(x, ia, ib)
        gF = self._quad(self._gF, ix, fx, ir, fr, s / self.dt)
        out = []
        for g in (self._gA, self._gB):
            val, d_x, d_r, d_t = self._tri(g, ix, fx, ir, fr, it, ft)
            d_r = 0.0 if above else d_r / self.dr
            d_t /= self.dt
            radial = val + sig * d_r                    # ∂(σ·g)/∂σ
            # σ = iA + iB, s = iB/σ: ∂s/∂iA = −s/σ, ∂s/∂iB = (1 − s)/σ
            out.append((sig * val, radial - d_t * s, radial + d_t * (1 - s),
                        sig * d_x / self.dx if inside else 0.0))
        (la, a_ia, a_ib, la_x), (lb, b_ia, b_ib, lb_x) = out
        F = gF * sig * sig if inside else 0.0
        return F, la, lb, ((a_ia, a_ib), (b_ia, b_ib)), la_x, lb_x

    def ball_force_list(self, x: float, ia: float, ib: float) -> list:
        if not self._gFb:
            return [self.eval(x, ia, ib)[0]]
        sig, s, inside, ix, fx, ir, fr, _, _, _ = self._cell(x, ia, ib)
        if not inside:
            return [0.0] * len(self._gFb)
        return [self._quad(g, ix, fx, ir, fr, s / self.dt) * sig * sig for g in self._gFb]

    def coenergy(self, x: float, ia: float, ib: float, n: int = 32) -> float:
        """W' = ∫ λ·di along the straight path from 0 to (i_A, i_B)."""
        if ia <= 0 and ib <= 0:
            return 0.0
        total = 0.0
        for k in range(n):
            f = (k + 0.5) / n
            _, la, lb, *_ = self.eval(x, f * ia, f * ib)
            total += la * ia + lb * ib
        return total / n

    def stored_energy(self, x: float, ia: float, ib: float) -> float:
        _, la, lb, *_ = self.eval(x, ia, ib)
        return ia * la + ib * lb - self.coenergy(x, ia, ib)
