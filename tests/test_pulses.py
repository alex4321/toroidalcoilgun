"""Per-pulse timing: fixed {coil, on, off} pulses, the speed-aware planner, the pulse log."""
import json

import pytest

from coilsim import config
from coilsim.api import simulate
from coilsim.config import Pulse
from coilsim.schedule import derive_pulses, dump_config, pulses_from_events, write_pulses_csv
from coilsim.simulator import Event, Simulator, pulses_to_schedule
from coilsim.table import CoilTable

TAB = {"short": CoilTable.synthetic()}


def test_pulses_to_schedule_with_overlap():
    s = pulses_to_schedule([Pulse(1, 0.0, 3.0), Pulse(2, 2.0, 5.0), Pulse(1, 4.0, 6.0)])
    assert [(round(t * 1000, 9), sorted(on)) for t, on in s] == [
        (0.0, [1]), (2.0, [1, 2]), (3.0, [2]), (4.0, [1, 2]), (5.0, [1]), (6.0, [])]


def test_pulses_from_events():
    ev = [Event(0.001, "on", "", 1), Event(0.002, "on", "", 2), Event(0.003, "off", "", 1),
          Event(0.004, "off", "", 2), Event(0.005, "on", "", 1), Event(0.006, "exit", "")]
    assert pulses_from_events(ev) == [{"coil": 1, "on_ms": 1.0, "off_ms": 3.0},
                                      {"coil": 2, "on_ms": 2.0, "off_ms": 4.0},
                                      {"coil": 1, "on_ms": 5.0, "off_ms": 6.0}]


def planned(d, **planner):
    d["controller"] = {"mode": "planned", "planner": planner}
    d["ring"]["exit_after_laps"] = 2
    return d


def test_zero_lead_planner_equals_fixed_windows(toy_dict):
    toy_dict["ring"]["exit_after_laps"] = 2
    fixed = Simulator(config.load(toy_dict), TAB).run().summary
    p = Simulator(config.load(planned(toy_dict, on_lead_s=0.0, off_lead_s=0.0)), TAB).run().summary
    assert p["v_end"] == fixed["v_end"] and p["t_end_s"] == fixed["t_end_s"]


def test_planner_moves_switch_points_with_speed(toy_dict):
    lead_on, lead_off = 2e-3, 1e-3
    res = Simulator(config.load(planned(toy_dict, on_lead_s=lead_on, off_lead_s=lead_off)), TAB).run()
    on_x, off_x = toy_dict["coils"][0]["on_x_mm"], toy_dict["coils"][0]["off_x_mm"]
    for p in res.pulses[1:]:                               # (pulse 1 starts inside its window)
        assert p["x_on_mm"] == pytest.approx(on_x - 1000 * p["v_on"] * lead_on, abs=0.25)
        assert p["x_off_mm"] == pytest.approx(off_x - 1000 * p["v_off"] * lead_off, abs=0.25)
    assert res.pulses[-1]["x_off_mm"] < res.pulses[1]["x_off_mm"]    # faster → earlier


def test_estimated_leads_scale(toy_dict):
    sim = Simulator(config.load(planned(toy_dict, off_lead_scale=2.0)), TAB)
    base = Simulator(config.load(planned(json.loads(json.dumps(toy_dict)))), TAB)
    assert sim.lead_off[0] == pytest.approx(2 * base.lead_off[0])
    el = sim.cfg.electronics
    c = sim.coils[0]
    i_ref = el.v_oc / c.winding.resistance              # no PWM limit in the toy config
    L = c.table.inductance(0.0, i_ref)
    assert base.lead_on[0] == pytest.approx(L * i_ref / el.v_oc)
    assert base.lead_off[0] == pytest.approx(L * i_ref / (el.v_oc + 2 * el.v_diode))


def test_frozen_pulses_replay_the_planned_run(toy_dict, tmp_path):
    d = planned(toy_dict, off_lead_scale=1.0)
    ref = Simulator(config.load(d), TAB).run()
    pulses = derive_pulses(d, tables=TAB)
    assert len(pulses) == len(ref.pulses) == 4           # 2 coils × 2 laps
    write_pulses_csv(str(tmp_path / "shot.pulses.csv"), pulses)
    d2 = json.loads(json.dumps(d))
    d2["controller"] = {"mode": "pulses", "pulses_file": "shot.pulses.csv", "derived_from": "planned"}
    (tmp_path / "shot.json").write_text(dump_config(d2))
    cfg = config.load(str(tmp_path / "shot.json"))       # relative file resolved next to it
    assert len(cfg.controller.pulses) == 4
    res = Simulator(cfg, TAB).run()
    assert res.summary["v_end"] == pytest.approx(ref.summary["v_end"], rel=1e-9)


def test_pulse_log_written(toy_dict, tmp_path):
    toy_dict["ring"]["exit_after_laps"] = 2
    r = simulate(toy_dict, str(tmp_path), visualize=False, verbose=False, tables=TAB)
    rows = (tmp_path / "pulses.csv").read_text().splitlines()
    assert rows[0].startswith("coil,lap,on_ms,x_on_mm") and len(rows) == 1 + len(r.pulses) == 5
    assert [p["lap"] for p in r.pulses] == [1, 1, 2, 2]
    assert all("zero_ms" in p for p in r.pulses)


@pytest.mark.parametrize("pulses, msg", [([], "needs pulses"),
                                         ([{"coil": 3, "on_ms": 0, "off_ms": 1}], "bad pulse"),
                                         ([{"coil": 1, "on_ms": 2, "off_ms": 1}], "bad pulse")])
def test_bad_pulses_rejected(toy_dict, pulses, msg):
    toy_dict["controller"] = {"mode": "pulses", "pulses": pulses}
    with pytest.raises(ValueError, match=msg):
        config.load(toy_dict)
