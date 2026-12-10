"""Eddy-current estimate (open-questions P1): AC table lookups and the simulator coupling."""
import math

import numpy as np
import pytest

from coilsim import config
from coilsim.eddy import EddyTable, field_gradient_ratio
from coilsim.simulator import Simulator
from coilsim.table import CoilTable

TAB = {"short": CoilTable.synthetic()}


def test_table_lookup_and_limits():
    et = EddyTable.synthetic(p0=2.0, i_ref=10.0, f_c=1000.0)
    assert et.loss_at(0.0, 1000.0, 10.0) == pytest.approx(1.0, rel=1e-6)     # 2·1/(1+1)
    assert et.loss_at(0.0, 1000.0, 5.0) == pytest.approx(0.25, rel=1e-6)     # ∝ i²
    lo = et.loss_at(0.0, 0.5, 10.0)                                          # below the grid: ∝ f²
    assert lo == pytest.approx(et.loss_at(0.0, 1.0, 10.0) * 0.25, rel=1e-6)
    assert et.loss_at(1.0, 1000.0, 10.0) == 0.0                              # out of reach
    assert et.loss_at(0.0, 0.0, 10.0) == 0.0
    assert et.force_factor(0.005, 1000.0) == pytest.approx(0.5, rel=1e-3)
    assert et.force_factor(0.005, 0.5) == 1.0
    # beyond the top frequency: extrapolate along the last log-log slope
    assert et.loss_at(0.0, 20000.0, 10.0) > et.loss_at(0.0, 10000.0, 10.0)


def test_from_sweep_mirrors():
    data = {"x_mm": [-4.0, -2.0, 0.0], "f_hz": [1.0, 1000.0],
            "loss": [[0.0, 1.0], [0.0, 2.0], [0.0, 3.0]],
            "force": [[1.0, 0.5], [2.0, 1.0], [0.0, 0.0]]}
    et = EddyTable.from_sweep(data, 40.0)
    assert list(np.round(et.x * 1000, 6)) == [-4, -2, 0, 2, 4]
    assert et.loss_at(0.004, 1000.0, 40.0) == pytest.approx(1.0)
    assert et.force_factor(0.002, 1000.0) == pytest.approx(0.5)


def test_gradient_ratio_from_inductance():
    """Synthetic coil: ΔL = dL·exp(−(x/w)²) ∝ B² ⇒ B'/B = −x/w²."""
    tab = CoilTable.synthetic(width_m=0.008)
    x, g = field_gradient_ratio(tab, 5.0, r_ball=1e-3)
    k = np.argmin(abs(x + 0.004))
    assert g[k] == pytest.approx(0.004 / 0.008 ** 2, rel=0.05)


def eddy_sim(d, et):
    d["projectile"]["eddy_currents"] = True
    d["ring"]["exit_after_laps"] = 2
    return Simulator(config.load(d), TAB, eddy_tables={"short": et})


def test_eddy_slows_and_ledger_closes(toy_dict):
    toy_dict["ring"]["exit_after_laps"] = 2
    base = Simulator(config.load(toy_dict), TAB).run().summary
    s = eddy_sim(toy_dict, EddyTable.synthetic(p0=2.0, i_ref=1.0, f_c=200.0)).run().summary
    assert s["energy_J"]["eddy"] > 0
    assert s["v_end"] < base["v_end"]
    assert s["ledger_error_max"] < base["ledger_error_max"] + 1e-3


def test_no_eddy_is_unchanged(toy_dict):
    toy_dict["ring"]["exit_after_laps"] = 2
    base = Simulator(config.load(toy_dict), TAB).run().summary
    s = eddy_sim(toy_dict, EddyTable.synthetic(p0=0.0, shield=False)).run().summary
    assert s["v_end"] == pytest.approx(base["v_end"], rel=1e-9)
    assert s["energy_J"]["eddy"] == pytest.approx(0.0, abs=1e-12)


def test_custom_material_jobs(toy_dict):
    from coilsim.femm_tables import eddy_job, job_hash, table_job
    cfg = config.load(toy_dict)
    ct = next(iter(cfg.coil_types.values()))
    base = table_job(cfg, ct)
    assert base["ball"]["material"] == "1018 Steel (hot rolled)"          # cache keys unchanged
    toy_dict["projectile"]["material"] = "52100 hardened (approx)"
    hard = config.load(toy_dict)
    job = table_job(hard, ct)
    assert job["ball"]["material"]["bh"][0] == [0.0, 0.0] and job["ball"]["material"]["sigma_ms"] > 0
    assert job_hash(job) != job_hash(base)
    ej = eddy_job(hard, ct)
    assert ej["x"][-1] == 0.0 and ej["freqs"][0] > 0 and len(ej["i"]) == 1
    assert ej["ball"]["material"] == job["ball"]["material"]
