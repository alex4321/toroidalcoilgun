import math

import numpy as np
import pytest

from coilsim.mechanics import drag_force, effective_mass, friction_force, normal_force
from coilsim.ring import RingGeometry, ball_offset, coil_fit


@pytest.fixture
def ring():
    return RingGeometry(0.25)


def test_angle_and_arc_roundtrip(ring):
    s = ring.s_of_angle(90)
    assert s == pytest.approx(ring.circumference / 4)
    assert ring.angle_of_s(s) == pytest.approx(90)
    assert ring.angle_of_s(s + 3 * ring.circumference) == pytest.approx(90)


def test_local_x_sign_and_wrap(ring):
    s_coil = ring.s_of_angle(10)
    assert ring.local_x(s_coil - 0.01, s_coil) == pytest.approx(-0.01)   # approaching
    assert ring.local_x(s_coil + 0.01, s_coil) == pytest.approx(0.01)    # past it
    # a lap later the coil sees the ball at the same local x
    assert ring.local_x(s_coil - 0.01 + ring.circumference, s_coil) == pytest.approx(-0.01)
    # coil just after the lock, ball just before it: wraps to a small negative x
    assert ring.local_x(ring.circumference - 0.005, ring.s_of_angle(1)) == pytest.approx(
        -0.005 - ring.s_of_angle(1))
    # always within half a circumference
    for s in (0.0, 0.3, 1.0, 5.0, -2.0):
        assert -ring.circumference / 2 <= ring.local_x(s, 0.7) < ring.circumference / 2


def test_lock_passes(ring):
    c = ring.circumference
    assert ring.lock_passes(0.1) == 0
    assert ring.lock_passes(c - 1e-9) == 0
    assert ring.lock_passes(c + 1e-9) == 1
    assert ring.lock_passes(5 * c + 0.01) == 5


def test_effective_mass():
    assert effective_mass(0.005, True) == pytest.approx(0.007)
    assert effective_mass(0.005, False) == pytest.approx(0.005)


def test_normal_force_limits():
    m, R, g = 0.005, 0.125, 9.81
    assert normal_force(m, 0.0, R, g) == pytest.approx(m * g)          # at rest: just weight
    assert normal_force(m, 20.0, R, g) == pytest.approx(16.0, rel=1e-3)  # design.md: 16 N at 20 m/s


def test_friction_and_drag_oppose_motion():
    assert friction_force(0.003, 1.0, 5.0) == pytest.approx(0.003)
    assert friction_force(0.003, 1.0, -5.0) == pytest.approx(-0.003)
    assert friction_force(0.003, 1.0, 0.0) == 0.0
    assert drag_force(1.2, 0.5, 0.005, 10.0) == pytest.approx(0.5 * 1.2 * 0.5 * math.pi * 25e-6 * 100)
    assert drag_force(1.2, 0.5, 0.005, -10.0) < 0


# -- straight coil over the curved tube -------------------------------------------------------


def test_coil_fit_known_value():
    f = coil_fit(0.25, 0.00705, 0.020)
    assert f.min_bore_radius == pytest.approx(0.007153, abs=1e-6)
    assert f.axis_offset == pytest.approx(0.000103, abs=1e-6)


def test_coil_fit_straight_limit():
    f = coil_fit(1e6, 0.007, 0.02)
    assert f.min_bore_radius == pytest.approx(0.007, rel=1e-6)
    assert f.axis_offset == pytest.approx(0.0, abs=1e-9)


def test_coil_fit_longer_coil_needs_bigger_bore():
    assert coil_fit(0.125, 0.00705, 0.08).min_bore_radius > coil_fit(0.125, 0.00705, 0.02).min_bore_radius


def test_coil_fit_brute_force():
    """Sample the tube surface inside the coil's length: every point lies within the bore, and
    the bore is tight (some point touches it)."""
    R, rt, L = 0.125, 0.00705, 0.03
    f = coil_fit(R, rt, L)
    a = R - f.axis_offset                       # coil axis: the line x = a in the ring plane
    worst = 0.0
    for phi in np.linspace(-0.2, 0.2, 801):     # position along the ring, rad
        for th in np.linspace(0, 2 * math.pi, 73):   # around the tube cross-section
            rho = R + rt * math.cos(th)
            x, z, h = rho * math.cos(phi), rho * math.sin(phi), rt * math.sin(th)
            if abs(z) <= L / 2:
                worst = max(worst, math.hypot(x - a, h))
    assert worst <= f.min_bore_radius * (1 + 1e-9)
    assert worst == pytest.approx(f.min_bore_radius, rel=1e-4)


def test_coil_fit_rejects_impossible_length():
    with pytest.raises(ValueError, match="chord"):
        coil_fit(0.05, 0.007, 0.2)


def test_ball_offset_from_coil_axis():
    f = coil_fit(1e6, 0.007, 0.02)                # straight tube: offset is just the play
    assert ball_offset(1e6, 0.0056, 0.0054, 0.02, f) == pytest.approx(0.0002, abs=1e-9)
    f = coil_fit(0.125, 0.00705, 0.02)
    off = ball_offset(0.125, 0.00555, 0.00535, 0.02, f)
    assert 0.0002 < off < 0.0005                  # play + part of the curvature
