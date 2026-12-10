"""Sealed-ring air column (P2), homing (H3) and the uncovered-coupling error bar (P7) in runs."""
import copy
import math

import pytest

from coilsim import config
from coilsim.simulator import Simulator
from coilsim.table import CoilTable
from test_pair_sim import P, pair_cfg, tables

TAB = {"short": CoilTable.synthetic()}


def run(d, tabs=TAB, **kw):
    return Simulator(config.load(copy.deepcopy(d)), tabs, **kw).run()


def test_air_column_costs_more_and_closes_the_ledger(toy_dict):
    toy_dict["ring"]["exit_after_laps"] = 2
    toy_dict["tube"]["inner_radius_mm"] = toy_dict["projectile"]["radius_mm"] + 0.25
    toy_dict["tube"]["outer_radius_mm"] = toy_dict["tube"]["inner_radius_mm"] + 1
    open_ = run(toy_dict).summary
    toy_dict["tube"]["air_model"] = "column"
    col = run(toy_dict).summary
    assert col["energy_J"]["drag"] > 3 * open_["energy_J"]["drag"]
    assert col["v_end"] < open_["v_end"]
    assert col["ledger_error_max"] < open_["ledger_error_max"] + 1e-3
    toy_dict["tube"]["air_pressure_kpa"] = 0.0           # evacuated ring: no air at all
    vac = run(toy_dict).summary
    assert vac["energy_J"]["drag"] == 0.0
    assert vac["v_end"] > open_["v_end"]


def test_air_model_validation(toy_dict):
    toy_dict["tube"]["air_model"] = "sealed"
    with pytest.raises(ValueError, match="air_model"):
        config.load(toy_dict)


def homing_dict(toy_dict, **h):
    toy_dict["controller"]["homing"] = {"coil": 1, "step_ms": 100.0, "hold_ms": 50.0} | h
    toy_dict["run"]["t_max_s"] = 0.6
    return toy_dict


def test_homing_walks_then_hands_off(toy_dict):
    d = homing_dict(toy_dict, settle_ms=20.0)
    res = run(d)
    h = res.summary["homing"]
    n = len(d["coils"])
    assert h["t_s"] == pytest.approx((n * 100 + 50 + 20) / 1000, abs=1e-9)
    assert any(e.kind == "homed" for e in res.events)
    assert all(p["on_ms"] >= h["t_s"] * 1000 - 1e-6 for p in res.pulses)   # shot pulses only
    walk = [e for e in res.events if e.kind == "on" and e.t < h["t_s"]]
    assert [e.coil for e in walk][:n] == [2, 1][:n]                      # after coil 1, ending at it
    assert res.summary["outcome"] != "stalled" or res.summary["t_end_s"] > h["t_s"]


def test_homing_shifts_fixed_timings(toy_dict):
    toy_dict["controller"] = {"mode": "pulses", "pulses": [{"coil": 1, "on_ms": 1.0, "off_ms": 5.0}]}
    plain = run(toy_dict)
    d = homing_dict(copy.deepcopy(toy_dict))
    d["controller"]["pulses"] = toy_dict["controller"]["pulses"]
    d["controller"]["mode"] = "pulses"
    homed = run(d)
    t_h = homed.summary["homing"]["t_s"] * 1000
    assert homed.pulses[0]["on_ms"] == pytest.approx(plain.pulses[0]["on_ms"] + t_h, abs=1e-6)


def test_homing_validation(toy_dict):
    homing_dict(toy_dict, coil=9)
    with pytest.raises(ValueError, match="homing"):
        config.load(toy_dict)


def test_no_homing_summary_is_none(toy_dict):
    assert run(toy_dict).summary["homing"] is None


def three_coils(toy_dict):
    """pair_cfg plus a third neighbour: coils 2 and 3 overlap while the pair (1, 2) is active."""
    cfg_d = toy_dict
    pair_cfg(cfg_d)                                       # mutates the dict too
    c3 = copy.deepcopy(cfg_d["coils"][1])
    c3["angle_deg"] = 90 + math.degrees(2 * P / 0.25)
    c3.update(on_x_mm=-100.0, off_x_mm=-3.0)
    cfg_d["coils"].append(c3)
    return config.load(cfg_d)


def test_coupling_error_bar(toy_dict):
    cfg = three_coils(toy_dict)
    single, pair = tables(M0=1.0e-3, dM=0.5e-3)
    s = Simulator(cfg, single, pair).run().summary
    assert s["flag_time_s"] > 0
    ce = s["coupling_error"]
    assert ce["work_J"] > 0 and ce["dv_m_s"] > 0
    single0, pair0 = tables()                             # no mutual coupling: nothing to miss
    s0 = Simulator(cfg, single0, pair0).run().summary
    assert s0["coupling_error"]["work_J"] < 0.05 * ce["work_J"]
    assert Simulator(cfg, single).run().summary["coupling_error"] is None
