"""Time-schedule controller ("pre-coded timing")."""
import json

import pytest

from coilsim import config
from coilsim.circuit import DECAY, IDLE, ON
from coilsim.schedule import derive_schedule, dump_config, schedule_from_events
from coilsim.simulator import Event, Simulator
from coilsim.table import CoilTable

TAB = {"short": CoilTable.synthetic()}


def with_schedule(d, entries, **run):
    d["controller"] = {"mode": "schedule", "schedule": entries}
    for c in d["coils"]:
        del c["on_x_mm"], c["off_x_mm"]               # windows are not needed in schedule mode
    d["run"].update(run)
    return config.load(d)


@pytest.mark.parametrize("entries, msg", [
    ([], "empty"),
    ([{"t_ms": 5, "on": [1]}, {"t_ms": 5, "on": []}], "strictly increasing"),
    ([{"t_ms": -1, "on": [1]}], "≥ 0"),
    ([{"t_ms": 0, "on": [3]}], "bad coil numbers"),
    ([{"t_ms": 0, "on": [1, 1]}], "bad coil numbers"),
])
def test_bad_schedules_rejected(toy_dict, entries, msg):
    with pytest.raises(ValueError, match=msg):
        with_schedule(toy_dict, entries)


def test_position_mode_needs_windows(toy_dict):
    del toy_dict["coils"][0]["on_x_mm"]
    with pytest.raises(ValueError, match="position mode"):
        config.load(toy_dict)


def test_switching_happens_exactly_at_schedule_times(toy_dict):
    toy_dict["projectile"]["mass_g"] = 1e9                 # parked ball
    cfg = with_schedule(toy_dict, [{"t_ms": 1.0, "on": [1]}, {"t_ms": 3.0, "on": [2]},
                                   {"t_ms": 4.5, "on": []}], t_max_s=0.01)
    res = Simulator(cfg, TAB).run()
    sw = [(e.kind, e.coil, round(e.t * 1000, 9)) for e in res.events if e.kind in ("on", "off")]
    assert sw == [("on", 1, 1.0), ("off", 1, 3.0), ("on", 2, 3.0), ("off", 2, 4.5)]
    def states(t_ms):          # last logged record at or before t_ms
        r = [r for r in res.records if r["t"] * 1000 <= t_ms + 1e-9][-1]
        return [c["state"] for c in r["coils"]]
    assert states(0.5) == [IDLE, IDLE]
    assert states(2.0) == [ON, IDLE]
    assert states(3.1) == [DECAY, ON]                     # C1 recuperating while C2 is on
    assert states(9.0) == [IDLE, IDLE]


def test_waits_for_a_late_first_entry(toy_dict):
    """Ball at rest, nothing on yet: must not stop as 'stalled' before the first entry."""
    cfg = with_schedule(toy_dict, [{"t_ms": 50, "on": [1]}, {"t_ms": 80, "on": []}],
                        t_max_s=0.2)
    res = Simulator(cfg, TAB).run()
    assert any(e.kind == "on" for e in res.events)
    assert res.summary["v_end"] > 0


def test_schedule_from_events():
    ev = [Event(0.001, "on", "", 1), Event(0.003, "off", "", 1), Event(0.003, "on", "", 2),
          Event(0.0031, "decayed", "", 1), Event(0.005, "off", "", 2)]
    assert schedule_from_events(ev) == [{"t_ms": 1.0, "on": [1]}, {"t_ms": 3.0, "on": [2]},
                                        {"t_ms": 5.0, "on": []}]


def test_derived_schedule_reproduces_position_run(toy_dict):
    """Over the first two pulses. Open-loop timing amplifies tiny differences pulse after pulse
    (the ball reaches later coils slightly early or late), so long runs drift apart."""
    toy_dict["ring"]["exit_after_laps"] = 1
    pos = Simulator(config.load(toy_dict), TAB).run()
    sched = derive_schedule(toy_dict, tables=TAB)
    res = Simulator(with_schedule(toy_dict, sched), TAB).run()
    assert res.summary["outcome"] == "exit"
    assert res.summary["v_end"] == pytest.approx(pos.summary["v_end"], rel=1e-3)
    assert res.summary["t_end_s"] == pytest.approx(pos.summary["t_end_s"], rel=1e-3)


def test_dump_config_roundtrip_and_compact(toy_dict):
    toy_dict["controller"] = {"mode": "schedule", "schedule": [{"t_ms": 0.0, "on": [1]},
                                                               {"t_ms": 2.5, "on": []}]}
    text = dump_config(toy_dict)
    assert json.loads(text) == toy_dict
    assert '{"t_ms": 2.5, "on": []}' in text                  # one line per entry
    assert '{"type": "short", "angle_deg": 90' in text        # one line per coil


def test_long_window_schedule_replays_over_five_laps(toy_dict):
    """Long on-windows amplify timing errors ~4x per pulse, so the schedule must keep full
    precision (0.1 µs rounding once turned a 6.3 m/s run into 5.3 m/s)."""
    for c in toy_dict["coils"]:
        c["on_x_mm"] = -784.4
    pos = Simulator(config.load(toy_dict), TAB).run()
    sched = derive_schedule(toy_dict, tables=TAB)
    res = Simulator(with_schedule(toy_dict, sched), TAB).run()
    assert res.summary["v_end"] == pytest.approx(pos.summary["v_end"], rel=1e-4)
