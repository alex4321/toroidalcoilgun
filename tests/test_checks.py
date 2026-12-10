"""Run checks reported in the summary: table range, design envelope, wall contact, rolling grip."""
import pytest

from coilsim import config
from coilsim.config import envelope_warnings
from coilsim.mechanics import hertz_pressure
from coilsim.simulator import Simulator
from coilsim.table import CoilTable

TAB = {"short": CoilTable.synthetic()}          # i_top = 10 A


def run(d, tables=TAB):
    d["ring"]["exit_after_laps"] = 2
    return Simulator(config.load(d), tables).run()


def test_table_range_rule_in_validate(toy_dict):
    toy_dict.setdefault("table", {})["i_max"] = 5.0
    toy_dict["electronics"].update(i_limit=5.0, i_band=0.4)
    with pytest.raises(ValueError, match="extrapolate"):
        config.load(toy_dict)


def test_table_range_flagged_when_current_exceeds_table(toy_dict):
    res = run(toy_dict, {"short": CoilTable.synthetic(i_max=0.5)})
    assert res.summary["peaks"]["coil_current_a"] > 0.5
    assert res.summary["table_range"]["exceeded_at_s"] is not None
    assert any(e.kind == "range" for e in res.events)


def test_table_range_clear_inside_table(toy_dict):
    res = run(toy_dict)
    assert res.summary["peaks"]["coil_current_a"] < 10
    assert res.summary["table_range"]["exceeded_at_s"] is None


def test_envelope_warnings(toy_dict):
    assert envelope_warnings(config.load(toy_dict)) == []
    toy_dict["electronics"].update(v_oc=72.0, i_limit=60.0)
    w = envelope_warnings(config.load(toy_dict))
    assert any("72 V" in x for x in w) and any("60 A" in x for x in w)


def test_contact_and_skid_summary(toy_dict):
    s = run(toy_dict).summary
    c, p = s["contact"], config.load(toy_dict).projectile
    R = toy_dict["ring"]["radius_m"]
    load = p.mass_kg * (s["v_max"] ** 4 / R ** 2 + 9.81 ** 2) ** 0.5
    assert c["load_per_ball_N"] == pytest.approx(load)
    r_bore = toy_dict["tube"]["inner_radius_mm"] / 1000
    assert c["p_max_mpa"] == pytest.approx(
        hertz_pressure(load, p.radius_mm / 1000, r_bore, R + r_bore, 3e9, 0.35) / 1e6)
    sk = s["skid"]
    assert sk["grip_needed_max"] > 0 and sk["impulse_bound_J"] >= 0
    # a ball pushed from rest on a horizontal ring needs more grip than steel on plastic gives
    assert sk["skid_time_s"] > 0


def test_table_cache_stamp(tmp_path, monkeypatch):
    from coilsim import femm_tables as ft
    logs = []
    ft.check_stamp(str(tmp_path), logs.append)                 # adopted, silently
    assert (tmp_path / "stamp.json").exists() and logs == []
    ft.check_stamp(str(tmp_path), logs.append)
    assert logs == []
    monkeypatch.setattr(ft, "settings_stamp", lambda: {"femm": "other", "table_version": 0})
    ft.check_stamp(str(tmp_path), logs.append)
    assert len(logs) == 1 and "WARNING" in logs[0]
