import os
import shutil

import numpy as np
import pytest

from coilsim import config
from coilsim.api import simulate
from coilsim.femm_tables import FEMM_RUNNER, read_table_csv, run_femm, table_job
from coilsim.table import CoilTable
from coilsim.winding import wheeler_inductance, winding


def test_table_csv_roundtrip(tmp_path):
    """read_table_csv mirrors a FEMM-style half sweep (x in mm, x ≤ 0)."""
    p = tmp_path / "single.csv"
    p.write_text("x_mm,i_A,force_N,flux_Wb\n"
                 "-2,0,0,0\n-2,2,0.1,0.004\n-1,0,0,0\n-1,2,0.3,0.005\n0,0,0,0\n0,2,0,0.006\n")
    t = read_table_csv(str(p))
    assert list(np.round(t.x * 1000, 6)) == [-2, -1, 0, 1, 2]
    assert t.eval(0.001, 2.0)[0] == pytest.approx(-0.3)
    assert t.eval(0.002, 2.0)[1] == pytest.approx(0.004)


def test_table_job_ranges(toy_dict):
    cfg = config.load(toy_dict)
    job = table_job(cfg, cfg.coil_types["short"])
    assert job["x"][0] == -55.0 and job["x"][-1] == 0.0          # length/2 + 3·r_out
    assert len(job["i"]) == 7 and job["i"][0] == 0
    assert job["coil"]["turns"] == 468


def test_simulate_writes_logs_and_plots(toy_dict, tmp_path):
    toy_dict["ring"]["exit_after_laps"] = 1
    toy_dict["run"]["viz_dt_s"] = 0.05
    res = simulate(toy_dict, str(tmp_path), tables={"short": CoilTable.synthetic()},
                   verbose=False)
    assert res.summary["outcome"] == "exit"
    for k in ("log", "records", "summary", "summary_plot", "animation_constant",
              "animation_variable"):
        assert os.path.getsize(res.files[k]) > 0
    text = open(res.files["log"]).read()
    assert "EVENT exit" in text and "mech: lap 1/1" in text and "elec: bus" in text
    # log lines are in time order
    times = [float(l.split("ms")[0].split("=")[1]) for l in res.lines if l.startswith("t=")]
    assert times == sorted(times)


femm_available = os.path.exists(os.path.join(os.path.dirname(FEMM_RUNNER), "femm5")) and \
    shutil.which("wine") is not None


@pytest.mark.femm
@pytest.mark.skipif(not femm_available, reason="FEMM under Wine not installed")
def test_femm_sweep_physics(toy_dict, tmp_path):
    """Small real FEMM sweep: L matches Wheeler, the ball is pulled toward the coil centre."""
    cfg = config.load(toy_dict)
    ct = cfg.coil_types["short"]
    job = table_job(cfg, ct)
    job["x"] = [-40.0, -30.0, -20.0, -10.0, 0.0]
    job["i"] = [0.0, 3.0, 6.0]
    t = read_table_csv(run_femm(job, str(tmp_path), log=lambda *a: None))
    L_far = t.eval(-0.04, 3.0)[1] / 3.0
    assert L_far == pytest.approx(wheeler_inductance(ct, winding(ct)), rel=0.05)
    assert t.eval(0.0, 3.0)[1] > t.eval(-0.04, 3.0)[1]        # iron ball raises L
    assert t.eval(-0.01, 6.0)[0] > 0                          # pulled forward before centre
    assert t.eval(0.01, 6.0)[0] < 0                           # pulled back after it
    assert abs(t.eval(0.0, 6.0)[0]) < 0.05 * t.eval(-0.01, 6.0)[0]


def test_table_job_grid_is_uniform_for_any_coil(toy_dict):
    """The sweep range is rounded up to whole steps (63.4 mm once left a 1.4 mm last step)."""
    toy_dict["coil_types"][0].update(length_mm=41.6, r_in_mm=8.0, r_out_mm=14.2)
    cfg = config.load(toy_dict)
    x = table_job(cfg, cfg.coil_types["short"])["x"]
    steps = np.diff(x)
    assert np.allclose(steps, 1.0) and x[-1] == 0.0 and x[0] <= -63.4
