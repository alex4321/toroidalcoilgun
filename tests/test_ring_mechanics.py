import math

import pytest

from coilsim.mechanics import drag_force, effective_mass, friction_force, normal_force
from coilsim.ring import RingGeometry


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
