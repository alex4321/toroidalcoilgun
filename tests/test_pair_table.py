"""Two-coil table: values, inductance matrix, mirror symmetry, energy consistency."""
import math

import numpy as np
import pytest

from coilsim.pair_table import PairTable

P, L0, DL, W, M0, DM = 0.04, 3e-3, 0.6e-3, 0.008, 0.2e-3, 0.1e-3


def exact(x, ia, ib):
    g = lambda u: math.exp(-(u / W) ** 2)                     # noqa: E731
    dg = lambda u: g(u) * (-2 * u / W ** 2)                   # noqa: E731
    LA, LB, M = L0 + DL * g(x), L0 + DL * g(x - P), M0 + DM * g(x - P / 2)
    F = 0.5 * DL * dg(x) * ia ** 2 + 0.5 * DL * dg(x - P) * ib ** 2 + DM * dg(x - P / 2) * ia * ib
    return F, LA * ia + M * ib, M * ia + LB * ib, ((LA, M), (M, LB))


@pytest.fixture(scope="module")
def tab():
    return PairTable.synthetic(pitch_m=P, L0=L0, dL=DL, width_m=W, M0=M0, dM=DM)


@pytest.mark.parametrize("x, ia, ib", [(-0.01, 5.0, 0.0), (0.005, 0.0, 6.0), (0.02, 4.0, 3.0),
                                       (0.033, 1.0, 9.0), (0.045, 7.0, 7.0)])
def test_values_and_inductance_matrix(tab, x, ia, ib):
    F, la, lb, J, _, _ = tab.eval(x, ia, ib)
    Fe, lae, lbe, Je = exact(x, ia, ib)
    assert la == pytest.approx(lae, rel=5e-3)
    assert lb == pytest.approx(lbe, rel=5e-3)
    for r in range(2):
        for c in range(2):
            assert J[r][c] == pytest.approx(Je[r][c], rel=1e-2, abs=2e-6)
    assert F == pytest.approx(Fe, rel=5e-3, abs=1e-4)


def test_small_current_limit_is_the_inductance_matrix(tab):
    _, _, _, J, _, _ = tab.eval(0.012, 0.0, 0.0)
    Je = exact(0.012, 0, 0)[3]
    assert J[0][0] == pytest.approx(Je[0][0], rel=1e-2)
    assert J[1][1] == pytest.approx(Je[1][1], rel=1e-2)
    assert J[0][1] == pytest.approx(Je[0][1], rel=1e-2)


def test_dlam_dx_matches_finite_difference(tab):
    x, ia, ib, h = 0.0123, 4.0, 2.0, 1e-6
    _, _, _, _, la_x, lb_x = tab.eval(x, ia, ib)
    up, dn = tab.eval(x + h, ia, ib), tab.eval(x - h, ia, ib)
    assert la_x == pytest.approx((up[1] - dn[1]) / (2 * h), rel=1e-3)
    assert lb_x == pytest.approx((up[2] - dn[2]) / (2 * h), rel=1e-3)


def test_force_is_coenergy_gradient(tab):
    x, ia, ib, h = 0.031, 5.0, 4.0, 2e-5
    dW = (tab.coenergy(x + h, ia, ib) - tab.coenergy(x - h, ia, ib)) / (2 * h)
    assert tab.eval(x, ia, ib)[0] == pytest.approx(dW, rel=5e-3)


def test_stored_energy(tab):
    x, ia, ib = 0.01, 6.0, 2.0
    (LA, M), (_, LB) = exact(x, 0, 0)[3]
    expected = 0.5 * LA * ia ** 2 + M * ia * ib + 0.5 * LB * ib ** 2
    assert tab.stored_energy(x, ia, ib) == pytest.approx(expected, rel=5e-3)


def test_half_sweep_mirrors(tab):
    """Rebuild from the half x ≤ p/2 and compare with the full synthetic table."""
    k = int(np.argmin(np.abs(tab.x - P / 2)))
    assert abs(tab.x[k] - P / 2) < 1e-12
    half = PairTable.from_half_sweep(P, tab.x[:k + 1], tab.sigma, tab.share, tab.force[:k + 1],
                                     tab.flux_a[:k + 1], tab.flux_b[:k + 1])
    for x, ia, ib in ((0.03, 3.0, 5.0), (0.07, 6.0, 1.0)):
        a, b = half.eval(x, ia, ib), tab.eval(x, ia, ib)
        assert a[0] == pytest.approx(b[0], rel=1e-6, abs=1e-9)
        assert a[1] == pytest.approx(b[1], rel=1e-6)
        assert a[2] == pytest.approx(b[2], rel=1e-6)


def test_outside_range_and_above_table(tab):
    F, la, *_ = tab.eval(0.5, 3.0, 0.0)
    assert F == 0.0 and la == pytest.approx(tab.eval(tab.x1, 3.0, 0.0)[1])
    lo = tab.eval(0.0, tab.sigma_top, 0.0)[1]
    assert tab.eval(0.0, 2 * tab.sigma_top, 0.0)[1] == pytest.approx(2 * lo)


# -- real FEMM pair sweep ------------------------------------------------------------------------
import os                                                     # noqa: E402
import shutil                                                 # noqa: E402

from coilsim import config                                    # noqa: E402
from coilsim.femm_tables import (FEMM_RUNNER, pair_job, read_pair_csvs, read_table_csv,  # noqa: E402
                                 run_femm, table_job)

femm_available = os.path.exists(os.path.join(os.path.dirname(FEMM_RUNNER), "femm5")) and \
    shutil.which("wine") is not None


@pytest.mark.femm
@pytest.mark.skipif(not femm_available, reason="FEMM under Wine not installed")
def test_femm_pair(toy_dict, tmp_path):
    toy_dict["table"].update(pair_n_sigma=2, pair_n_share=3)
    cfg = config.load(toy_dict)
    ct = cfg.coil_types["short"]
    job = pair_job(cfg, ct, 30.0)
    assert job["x"][-1] == 15.0 and np.allclose(np.diff(job["x"]), 1.0)
    job["x"] = [-25.0, -5.0, 15.0]                      # 20 mm steps, still ending at pitch/2
    pt = read_pair_csvs([run_femm(job, str(tmp_path / "pair"), log=lambda *a: None)], job)
    single = table_job(cfg, ct)
    single["x"], single["i"] = [-15.0, -10.0, -5.0, 0.0], [0.0, 6.0]
    st = read_table_csv(run_femm(single, str(tmp_path / "single"), log=lambda *a: None))
    i = 6.0
    # B unpowered and air-cored: A on its own behaves like the single coil
    assert pt.eval(-0.005, i, 0.0)[1] == pytest.approx(st.eval(-0.005, i)[1], rel=0.02)
    _, _, _, J, _, _ = pt.eval(-0.005, i, 0.0)
    assert J[0][1] > 0 and J[1][0] == pytest.approx(J[0][1], rel=0.05)   # reciprocal mutual
    assert pt.eval(0.015, i, i)[0] > 0                  # chain between them: pulled toward B
    lam_a_both = pt.eval(0.015, i, i)[1]
    assert lam_a_both > pt.eval(0.015, i, 0.0)[1]       # B's current adds flux through A
