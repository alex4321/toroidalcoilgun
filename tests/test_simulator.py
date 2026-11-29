"""Simulator behaviour against analytic cases, with a synthetic (energy-consistent) coil table."""
import math

import pytest

from coilsim import config
from coilsim.circuit import DECAY
from coilsim.simulator import Simulator
from coilsim.table import CoilTable

L0, DL = 3e-3, 0.6e-3


def make(toy_dict, tab=None, **changes):
    for path, value in changes.items():
        d = toy_dict
        keys = path.split("__")
        for k in keys[:-1]:
            d = d[int(k)] if k.isdigit() else d[k]
        d[keys[-1]] = value
    cfg = config.load(toy_dict)
    return Simulator(cfg, {"short": tab or CoilTable.synthetic(L0=L0, dL=DL)})


def test_rl_step_response(toy_dict):
    """Ball parked at a coil centre (huge mass): i(t) = V/R·(1 − e^(−t·R/L))."""
    sim = make(toy_dict, projectile__mass_g=1e9, start__angle_deg=90,
               coils__0__on_x_mm=-40, coils__0__off_x_mm=40,
               electronics__r_int=1e-4, electronics__c_bus=1.0, electronics__r_on=0.0,
               run__t_max_s=0.006, run__log_dt_s=1e-4)
    res = sim.run()
    R = sim.coils[0].resistance
    L = L0 + DL
    V = sim.cfg.electronics.v_oc
    for r in res.records[5:]:
        expected = V / R * (1 - math.exp(-r["t"] * R / L))
        assert r["coils"][0]["i"] == pytest.approx(expected, rel=5e-3, abs=1e-3)


@pytest.mark.parametrize("top", ["A", "B", "C"])
def test_turn_off_time(toy_dict, top):
    """Decay from i0 at fixed ball position matches the analytic RL + constant-voltage case."""
    sim = make(toy_dict, projectile__mass_g=1e9, electronics__topology=top,
               electronics__c_bus=10.0)
    el = sim.cfg.electronics
    R, L, i0 = sim.coils[0].resistance, L0, 5.0      # ball far from coil 1 → L = L0
    y = [0.0] * (sim.ie + 8)
    y[0] = sim.ring.s_of_angle(270)
    y[2] = i0
    y[sim.iv_bus] = el.v_oc
    states = [DECAY, "idle"]
    t, dt = 0.0, 1e-6
    while y[2] > 0:
        y = sim.rk4(y, dt, states)
        t += dt
    v_loop = {"A": el.v_diode, "B": el.v_clamp + el.v_diode, "C": el.v_oc + 2 * el.v_diode}[top]
    expected = L / R * math.log(1 + R * i0 / v_loop)
    assert t == pytest.approx(expected, rel=0.01)


def test_turn_off_c_much_faster_than_a(toy_dict):
    times = {}
    for top in ("A", "C"):
        sim = make(dict(toy_dict) | {"electronics": dict(toy_dict["electronics"])},
                   projectile__mass_g=1e9, electronics__topology=top)
        y = [0.0] * (sim.ie + 8)
        y[0] = sim.ring.s_of_angle(270)
        y[2] = 5.0
        y[sim.iv_bus] = sim.cfg.electronics.v_oc
        t = 0.0
        while y[2] > 0:
            y = sim.rk4(y, 1e-6, [DECAY, "idle"])
            t += 1e-6
        times[top] = t
    assert times["A"] > 5 * times["C"]


def test_coasting_drag_only(toy_dict):
    """No coils, no rolling resistance: v(t) = v0 / (1 + k·v0·t)."""
    toy_dict["coils"] = []
    sim = make(toy_dict, tube__c_rr=0.0, start__v=10.0, ring__exit_after_laps=3,
               run__log_dt_s=0.01)
    res = sim.run()
    k = 0.5 * 1.2 * 0.5 * math.pi * sim.rb ** 2 / sim.m_eff
    for r in res.records[1:-1]:
        assert r["v"] == pytest.approx(10.0 / (1 + k * 10.0 * r["t"]), rel=1e-4)


def test_lossless_laps_and_exit(toy_dict):
    toy_dict["coils"] = []
    sim = make(toy_dict, tube__c_rr=0.0, tube__drag_cd=0.0, start__v=4.0, start__angle_deg=0.0,
               ring__exit_after_laps=5)
    res = sim.run()
    assert res.summary["outcome"] == "exit"
    assert res.summary["laps"] == 5
    assert res.summary["t_end_s"] == pytest.approx(5 * sim.ring.circumference / 4.0, rel=1e-3)
    assert [e.kind for e in res.events].count("lap") == 4
    assert res.summary["v_end"] == pytest.approx(4.0)


def test_coil_on_fraction(toy_dict):
    always = make(toy_dict, projectile__mass_g=1e9, start__angle_deg=90,
                  coils__0__on_x_mm=-40, coils__0__off_x_mm=40, run__t_max_s=0.01).run()
    assert always.summary["coil_on_fraction"] == pytest.approx(1.0)
    toy_dict["coils"] = []
    never = make(toy_dict, start__v=4.0, ring__exit_after_laps=1).run()
    assert never.summary["coil_on_fraction"] == 0.0


def test_stalls_without_drive(toy_dict):
    toy_dict["coils"] = []
    res = make(toy_dict).run()
    assert res.summary["outcome"] == "stalled"


def single_pass(toy_dict, top, v0):
    """Ball starts before coil 1 with speed v0; run until just before coil 2."""
    toy_dict["coils"] = toy_dict["coils"][:1]
    sim = make(toy_dict, electronics__topology=top, start__angle_deg=80, start__v=v0,
               tube__c_rr=0.0, tube__drag_cd=0.0, run__t_max_s=0.5 * math.pi * 0.25 / v0,
               run__log_dt_s=1e-4)
    return sim, sim.run()


def test_single_pass_accelerates_and_ledger_closes(toy_dict):
    _, res = single_pass(toy_dict, "C", 2.0)
    assert res.summary["v_end"] > 2.0
    assert res.summary["ledger_error_max"] < 0.01
    kinds = [e.kind for e in res.events]
    assert kinds.index("on") < kinds.index("off") < kinds.index("decayed")


def test_option_c_beats_a_on_a_fast_pass(toy_dict):
    """A's slow decay pulls the ball back after the centre (suck-back)."""
    _, a = single_pass(dict(toy_dict) | {"coils": list(toy_dict["coils"]),
                                        "electronics": dict(toy_dict["electronics"])}, "A", 6.0)
    _, c = single_pass(toy_dict, "C", 6.0)
    assert c.summary["v_end"] > a.summary["v_end"]


def test_energy_ledger_closes_with_option_a(toy_dict):
    _, res = single_pass(toy_dict, "A", 2.0)
    assert res.summary["ledger_error_max"] < 0.01


def test_two_near_coils_are_flagged(toy_dict):
    toy_dict["coils"][1]["angle_deg"] = 92        # 8.7 mm from coil 1: inside its reach
    sim = make(toy_dict, start__angle_deg=85, run__t_max_s=0.2)
    res = sim.run()
    assert any(e.kind == "flag" for e in res.events)
    assert res.summary["flag_time_s"] > 0
