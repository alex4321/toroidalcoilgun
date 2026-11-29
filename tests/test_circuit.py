import pytest

from coilsim.circuit import (DECAY, FREEWHEEL, IDLE, ON, clamp_current, coil_drive, diode_drop,
                             open_circuit_voltage, source_current, switch_off_voltage)
from coilsim.config import BusClamp, Electronics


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


# -- freewheel (PWM off phase), diode V_f(I), switch stress ------------------------------------


def test_freewheel_voltages():
    i = 5.0
    assert coil_drive(el("A"), FREEWHEEL, i, 22.0).v_coil == pytest.approx(-0.7)
    assert coil_drive(el("B"), FREEWHEEL, i, 22.0).v_coil == pytest.approx(-30.7)   # via the clamp
    c = coil_drive(el("C"), FREEWHEEL, i, 22.0)
    assert c.v_coil == pytest.approx(-(0.7 + 0.01 * i))           # Q1 + D2: almost zero
    assert c.i_bus == 0                                           # nothing to or from the bus


@pytest.mark.parametrize("top", ["A", "B", "C"])
def test_freewheel_power_balance(top):
    i = 5.0
    d = coil_drive(el(top), FREEWHEEL, i, 22.0)
    assert -d.v_coil * i == pytest.approx(d.p_diode + d.p_switch - 22.0 * d.i_bus)


def test_diode_drop_grows_with_current():
    e = Electronics(v_diode=0.6, r_diode=0.02)
    assert diode_drop(e, 0.0) == pytest.approx(0.6)
    assert diode_drop(e, 10.0) == pytest.approx(0.8)
    assert coil_drive(e, DECAY, 10.0, 22.0).v_coil == pytest.approx(-(22.0 + 1.6))


def test_switch_off_voltage():
    assert switch_off_voltage(el("A"), 22.0, 5.0) == pytest.approx(22.7)
    assert switch_off_voltage(el("B"), 22.0, 5.0) == pytest.approx(52.7)   # needs a 60–80 V part
    assert switch_off_voltage(el("C"), 22.0, 5.0) == pytest.approx(22.7)


# -- source: state of charge, recuperation limit; bus clamp ------------------------------------
def test_open_circuit_voltage_linear_in_charge():
    e = Electronics(v_oc=25.2, capacity_ah=1.0, v_oc_empty=18.0)
    assert open_circuit_voltage(e, 0.0) == pytest.approx(25.2)
    assert open_circuit_voltage(e, 1800.0) == pytest.approx(21.6)        # half of 1 Ah
    assert open_circuit_voltage(Electronics(v_oc=22.0), 1e6) == 22.0     # no capacity: fixed


def test_sink_limit():
    e = Electronics(v_oc=22, r_int=0.05, i_max=40, i_sink_max=2.0)
    assert source_current(e, 21.0) == pytest.approx(20.0)                # drawing: unaffected
    assert source_current(e, 23.0) == pytest.approx(-2.0)                # taking back: limited
    assert source_current(Electronics(i_sink_max=0.0), 30.0) == 0.0      # BMS blocks charging


def test_tvs_clamp():
    e = Electronics(bus_clamp=BusClamp(type="tvs", v_on=27.0, r=0.1))
    assert clamp_current(e, 26.0, False) == 0.0
    assert clamp_current(e, 28.0, False) == pytest.approx(10.0)


def test_brake_clamp():
    e = Electronics(bus_clamp=BusClamp(type="brake", v_on=27.0, v_off=25.0, r=5.0))
    assert clamp_current(e, 28.0, False) == 0.0                          # switch state decides
    assert clamp_current(e, 28.0, True) == pytest.approx(5.6)
    assert clamp_current(Electronics(), 50.0, True) == 0.0               # no clamp fitted
