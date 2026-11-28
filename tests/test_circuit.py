import pytest

from coilsim.circuit import DECAY, IDLE, ON, coil_drive, source_current
from coilsim.config import Electronics


def el(topology):
    return Electronics(topology=topology, v_oc=22, r_int=0.05, i_max=40, r_on=0.01,
                       v_diode=0.7, v_clamp=30)


@pytest.mark.parametrize("top, n_sw", [("A", 1), ("B", 1), ("C", 2)])
def test_on_state_sees_bus_minus_switch_drop(top, n_sw):
    d = coil_drive(el(top), ON, 5.0, 22.0)
    assert d.v_coil == pytest.approx(22.0 - n_sw * 0.01 * 5.0)
    assert d.i_bus == 5.0
    assert d.p_switch == pytest.approx(n_sw * 0.01 * 25)
    # energy balance at the terminals: bus power = coil power + switch loss
    assert 22.0 * d.i_bus == pytest.approx(d.v_coil * 5.0 + d.p_switch)


def test_decay_voltages_follow_electronics_md():
    assert coil_drive(el("A"), DECAY, 5.0, 22.0).v_coil == pytest.approx(-0.7)
    assert coil_drive(el("B"), DECAY, 5.0, 22.0).v_coil == pytest.approx(-30.7)
    c = coil_drive(el("C"), DECAY, 5.0, 22.0)
    assert c.v_coil == pytest.approx(-23.4)
    assert c.i_bus == -5.0                       # current returned to the bus


@pytest.mark.parametrize("top", ["A", "B", "C"])
def test_decay_power_balance(top):
    """Power leaving the coil = diode/clamp loss + power returned to the bus."""
    i, vb = 5.0, 22.0
    d = coil_drive(el(top), DECAY, i, vb)
    assert -d.v_coil * i == pytest.approx(d.p_diode - vb * d.i_bus)


def test_idle_and_zero_current_do_nothing():
    for st, i in ((IDLE, 3.0), (DECAY, 0.0)):
        d = coil_drive(el("C"), st, i, 22.0)
        assert (d.v_coil, d.i_bus, d.p_switch, d.p_diode) == (0, 0, 0, 0)


def test_source_current_limits():
    e = el("C")
    assert source_current(e, 22.0) == 0
    assert source_current(e, 21.0) == pytest.approx(20.0)
    assert source_current(e, 10.0) == 40.0       # limited to I_max
    assert source_current(e, 30.0) == -40.0      # charging, also limited
