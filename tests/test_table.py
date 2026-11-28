import numpy as np
import pytest

from coilsim.table import CoilTable


@pytest.fixture
def tab():
    return CoilTable.synthetic(L0=3e-3, dL=0.6e-3, width_m=0.008, x_max_m=0.05, dx_m=0.0005)


def L_exact(x, L0=3e-3, dL=0.6e-3, w=0.008):
    return L0 + dL * np.exp(-(x / w) ** 2)


def test_linear_coil_values(tab):
    for x in (-0.03, -0.01, -0.0042, 0.0, 0.007):
        for i in (0.3, 2.0, 7.7):
            F, lam, dli, dlx = tab.eval(x, i)
            assert lam == pytest.approx(L_exact(x) * i, rel=2e-3)
            assert dli == pytest.approx(L_exact(x), rel=2e-3)   # unsaturated: ∂λ/∂i = L


def test_force_sign_pulls_ball_to_centre(tab):
    assert tab.eval(-0.006, 5.0)[0] > 0      # before the centre: pulled forward
    assert tab.eval(0.006, 5.0)[0] < 0       # past the centre: pulled back (suck-back)
    assert tab.eval(0.0, 5.0)[0] == pytest.approx(0.0, abs=1e-6)


def test_force_scales_with_current_squared(tab):
    f1 = tab.eval(-0.005, 1.0)[0]
    f3 = tab.eval(-0.005, 3.0)[0]
    assert f3 == pytest.approx(9 * f1, rel=1e-9)


def test_dlam_dx_matches_finite_difference(tab):
    x, i, h = -0.0061, 4.0, 1e-6
    num = (tab.eval(x + h, i)[1] - tab.eval(x - h, i)[1]) / (2 * h)
    assert tab.eval(x, i)[3] == pytest.approx(num, rel=1e-3)


def test_outside_range_ball_is_far(tab):
    F, lam, dli, dlx = tab.eval(0.2, 4.0)
    assert F == 0 and dlx == 0
    assert lam == pytest.approx(tab.eval(tab.x1, 4.0)[1])


def test_above_table_current_extrapolates_linearly(tab):
    lam_top = tab.eval(-0.01, tab.i_top)[1]
    assert tab.eval(-0.01, 2 * tab.i_top)[1] == pytest.approx(2 * lam_top)


def test_coenergy_and_stored_energy(tab):
    x, i = -0.004, 6.0
    L = L_exact(x)
    assert tab.coenergy(x, i) == pytest.approx(0.5 * L * i * i, rel=2e-3)
    assert tab.stored_energy(x, i) == pytest.approx(0.5 * L * i * i, rel=2e-3)


def test_force_consistent_with_coenergy(tab):
    """F = ∂W'/∂x at constant current — the basis of the energy ledger."""
    x, i, h = -0.005, 5.0, 1e-5
    dW = (tab.coenergy(x + h, i) - tab.coenergy(x - h, i)) / (2 * h)
    assert tab.eval(x, i)[0] == pytest.approx(dW, rel=5e-3)


def test_half_sweep_mirrors():
    x = np.array([-2.0, -1.0, 0.0]) * 1e-3
    i = np.array([0.0, 1.0, 2.0])
    F = np.array([[0, 0.1, 0.4], [0, 0.2, 0.8], [0, 0, 0]])
    lam = np.array([[0, 1.0, 2.0], [0, 1.5, 3.0], [0, 2.0, 4.0]]) * 1e-3
    t = CoilTable.from_half_sweep(x, i, F, lam)
    assert list(t.x * 1e3) == pytest.approx([-2, -1, 0, 1, 2])
    assert t.eval(0.001, 2.0)[0] == pytest.approx(-0.8)
    assert t.eval(0.002, 1.0)[1] == pytest.approx(1e-3)


def test_rejects_non_uniform_grid():
    with pytest.raises(ValueError, match="uniform"):
        CoilTable([0, 1, 3], [0, 1], np.zeros((3, 2)), np.zeros((3, 2)))
