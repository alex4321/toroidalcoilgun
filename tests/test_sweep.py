import json

from coilsim.sweep import axis_options, expand, run_sweep, set_path
from coilsim.table import CoilTable


def test_set_path_dicts_lists_and_wildcard():
    d = {"a": {"b": 1}, "coils": [{"x": 1}, {"x": 2}], "l": [0, 0]}
    set_path(d, "a.b", 5)
    set_path(d, "coils.*.x", 9)
    set_path(d, "coils.1.y", 3)
    set_path(d, "l.*", 7)
    assert d == {"a": {"b": 5}, "coils": [{"x": 9}, {"x": 9, "y": 3}], "l": [7, 7]}


def test_axis_options_plain_and_linked():
    assert axis_options("e.i", [10.0, 20]) == [("10", {"e.i": 10.0}), ("20", {"e.i": 20})]
    opts = axis_options("coil", [{"label": "thin", "w.d": 0.8, "w.i": 0.86}])
    assert opts == [("thin", {"w.d": 0.8, "w.i": 0.86})]


def test_expand_is_a_cartesian_product(toy_dict):
    spec = {"name": "t", "grid": {"electronics.i_limit": [3.0, 5.0],
                                  "coils.*.off_x_mm": [-3, -6, -9]}}
    runs = expand(spec, toy_dict)
    assert len(runs) == 6
    labels, d = runs[-1]
    assert labels == {"electronics.i_limit": "5", "coils.*.off_x_mm": "-9"}
    assert d["electronics"]["i_limit"] == 5.0
    assert all(c["off_x_mm"] == -9 for c in d["coils"])
    assert toy_dict["coils"][0]["off_x_mm"] == -3          # base left untouched
    assert len({d["name"] for _, d in runs}) == 6


def test_run_sweep_ranks_and_writes(toy_dict, tmp_path):
    base = tmp_path / "base.json"
    toy_dict["ring"]["exit_after_laps"] = 1
    base.write_text(json.dumps(toy_dict))
    spec = {"name": "t", "base": str(base), "objective": "v_end",
            "grid": {"electronics.v_oc": [12.0, 22.0],
                     "coil": [{"label": "ok"}, {"label": "too small", "coil_types.0.r_in_mm": 7.0}]}}
    rows = run_sweep(spec, str(tmp_path / "out"), workers=1,
                     tables={"short": CoilTable.synthetic()}, log=lambda *a: None)
    good = [r for r in rows if not r["error"]]
    assert len(rows) == 4 and len(good) == 2
    assert good[0]["electronics.v_oc"] == "22"                 # higher voltage, faster: ranked first
    assert good[0]["v_end"] > good[1]["v_end"]
    assert "too small" in {r["coil"] for r in rows if r["error"]}
    assert (tmp_path / "out" / "results.csv").exists()
    best = json.loads((tmp_path / "out" / "best.json").read_text())
    assert best["electronics"]["v_oc"] == 22.0 and best["name"] == "t_best"


def test_constraints_rank_invalid_runs_last(toy_dict, tmp_path):
    from coilsim.sweep import check_constraints
    assert check_constraints({"a": 5}, {"a": {"min": 1, "max": 9}})
    assert not check_constraints({"a": 5}, {"a": {"max": 4}})
    assert not check_constraints({}, {"a": {"min": 0}})
    base = tmp_path / "base.json"
    toy_dict["ring"]["exit_after_laps"] = 1
    base.write_text(json.dumps(toy_dict))
    spec = {"name": "t", "base": str(base), "objective": "v_end",
            "constraints": {"bus_min_v": {"min": 15.0}},
            "grid": {"electronics.v_oc": [12.0, 22.0]}}
    rows = run_sweep(spec, str(tmp_path / "out"), workers=1,
                     tables={"short": CoilTable.synthetic()}, log=lambda *a: None)
    assert [r["electronics.v_oc"] for r in rows] == ["22", "12"]
    assert [r["valid"] for r in rows] == [True, False]       # 12 V bus breaks bus_min_v ≥ 15
