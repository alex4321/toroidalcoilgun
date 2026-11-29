"""Simulator with the extended electronics: PWM, heating, state of charge, delays, clamp, ratings.

The ball is parked (huge mass) at a coil centre so the coil is a fixed RL load.
"""
import pytest

from coilsim import config
from coilsim.simulator import Simulator
from coilsim.table import CoilTable

TAB = {"short": CoilTable.synthetic()}


def parked(toy_dict, schedule, t_max, **el):
    """Ball at coil 1's centre, coil 1 driven by a time schedule."""
    toy_dict["projectile"]["mass_g"] = 1e9
    toy_dict["start"]["angle_deg"] = 90
    toy_dict["controller"] = {"mode": "schedule", "schedule": schedule}
    toy_dict["electronics"].update(el)
    toy_dict["run"].update(t_max_s=t_max, log_dt_s=1e-5, log_dt_active_s=1e-5)
    cfg = config.load(toy_dict)
    return Simulator(cfg, TAB), cfg


def currents(res, k=0, t_from=0.0):
    return [(r["t"], r["coils"][k]["i"], r["coils"][k]["state"]) for r in res.records
            if r["t"] >= t_from]


def test_pwm_holds_current_in_band(toy_dict):
    sim, _ = parked(toy_dict, [{"t_ms": 0, "on": [1]}], 0.02, i_limit=3.0, i_band=0.2)
    res = sim.run()
    late = [i for _, i, _ in currents(res, t_from=0.005)]
    assert min(late) >= 2.9 - 0.01 and max(late) <= 3.1 + 0.01
    assert {st for _, _, st in currents(res, t_from=0.005)} == {"on", "freewheel"}
    assert res.summary["pwm_chops"] > 10
    assert res.summary["peaks"]["coil_current_a"] <= 3.1 * 1.002
    assert res.summary["ledger_error_max"] < 1e-3


def test_pwm_chop_rate_matches_analytic(toy_dict):
    """Option C freewheel: coil voltage −(V_d + r_on·i). Period from the two slopes at 3 A."""
    sim, cfg = parked(toy_dict, [{"t_ms": 0, "on": [1]}], 0.04, i_limit=3.0, i_band=0.2)
    res = sim.run()
    el, c = cfg.electronics, sim.coils[0]
    L = c.table.inductance(0.0, 3.0)
    R = c.winding.resistance
    up = (el.v_oc - (R + 2 * el.r_on) * 3.0) / L            # A/s while on
    down = (el.v_diode + (R + el.r_on) * 3.0) / L           # A/s while freewheeling
    period = 0.2 / up + 0.2 / down
    t_rise = 2.9 / up                                       # rough: reaching the band first
    expected = (0.04 - t_rise) / period
    assert res.summary["pwm_chops"] == pytest.approx(expected, rel=0.1)


def test_switch_delay(toy_dict):
    sim, _ = parked(toy_dict, [{"t_ms": 1.0, "on": [1]}, {"t_ms": 3.0, "on": []}], 0.006,
                    switch_delay_s=50e-6)
    res = sim.run()
    on_ev = [e for e in res.events if e.kind == "on"][0]
    assert on_ev.t == pytest.approx(0.001)                  # command time
    def i_at(t_us):            # last logged current at or before t_us
        return [i for t, i, _ in currents(res) if t * 1e6 <= t_us + 1e-6][-1]
    assert i_at(1045) == 0.0                                # switch not yet closed
    assert i_at(1070) > 0.0
    decayed = [e for e in res.events if e.kind == "decayed"][0]
    assert decayed.t > 0.003 + 50e-6                        # turn-off also delayed


def test_delay_overshoots_pwm_band(toy_dict):
    sim, _ = parked(toy_dict, [{"t_ms": 0, "on": [1]}], 0.02, i_limit=3.0, i_band=0.2,
                    switch_delay_s=100e-6)
    res = sim.run()
    assert res.summary["peaks"]["coil_current_a"] > 3.1 + 0.1


def test_coil_heating_equals_copper_loss(toy_dict):
    sim, cfg = parked(toy_dict, [{"t_ms": 0, "on": [1]}], 0.5)
    res = sim.run()
    w = sim.coils[0].winding
    dT = res.summary["coil_temp_end_c"][0] - cfg.start.coil_temp_c
    assert dT > 1
    assert dT * w.heat_capacity == pytest.approx(res.summary["energy_J"]["coil_joule"], rel=1e-6)
    # hot copper: the steady current falls with R(T)
    i_end = res.records[-1]["coils"][0]["i"]
    R_end = w.resistance_at(res.summary["coil_temp_end_c"][0])
    assert i_end == pytest.approx(res.records[-1]["v_bus"] / (R_end + 2 * cfg.electronics.r_on),
                                  rel=1e-3)


def test_state_of_charge(toy_dict):
    sim, _ = parked(toy_dict, [{"t_ms": 0, "on": [1]}], 0.05, capacity_ah=1e-4, v_oc_empty=18.0)
    res = sim.run()
    q = res.summary["charge_drawn_c"]
    assert q > 0
    assert res.summary["v_oc_end"] == pytest.approx(22.0 - 4.0 * q / 0.36)
    assert res.summary["ledger_error_max"] < 1e-3


def recuperation(toy_dict, **el):
    sim, _ = parked(toy_dict, [{"t_ms": 0, "on": [1]}, {"t_ms": 10, "on": []}], 0.02,
                    c_bus=100e-6, **el)
    return sim.run().summary


def test_blocked_recuperation_raises_the_bus(toy_dict):
    free = recuperation(dict(toy_dict) | {"electronics": dict(toy_dict["electronics"])})
    blocked = recuperation(toy_dict, i_sink_max=0.0)
    assert free["peaks"]["bus_voltage_v"] < 22.5
    # ½·L·i² ≈ ½·3.6 mH·(7 A)² ≈ 90 mJ into 100 µF: tens of volts
    assert blocked["peaks"]["bus_voltage_v"] > 40
    assert blocked["ledger_error_max"] < 1e-3


def test_tvs_clamps_the_bus(toy_dict):
    s = recuperation(toy_dict, i_sink_max=0.0, bus_clamp={"type": "tvs", "v_on": 27.0, "r": 0.1})
    assert 27.0 < s["peaks"]["bus_voltage_v"] < 27.0 + 7.5 * 0.1 + 0.2
    assert s["energy_J"]["bus_clamp"] > 0.05
    assert s["ledger_error_max"] < 1e-3


def test_brake_chopper_clamps_the_bus(toy_dict):
    s = recuperation(toy_dict, i_sink_max=0.0,
                     bus_clamp={"type": "brake", "v_on": 27.0, "v_off": 25.0, "r": 2.0})
    assert s["brake_activations"] >= 1
    assert s["peaks"]["bus_voltage_v"] < 28.0
    assert s["energy_J"]["bus_clamp"] > 0.05
    assert s["ledger_error_max"] < 1e-3


def test_ratings_flagged(toy_dict):
    sim, _ = parked(toy_dict, [{"t_ms": 0, "on": [1]}, {"t_ms": 10, "on": []}], 0.02,
                    topology="B", ratings={"coil_current_a": 5.0, "switch_voltage_v": 40.0})
    res = sim.run()
    assert set(res.summary["ratings_exceeded"]) == {"coil_current_a", "switch_voltage_v"}
    assert res.summary["peaks"]["switch_voltage_v"] == pytest.approx(22.0 + 30.0 + 0.7, abs=0.2)
    assert sum(e.kind == "rating" for e in res.events) == 2
