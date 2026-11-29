"""Projectile shape: a rounded rod (sphere, capsule, cylinder) — volume, rolling vs sliding,
fit in the curved bore, sliding mechanics, FEMM table."""
import math
import os
import shutil

import pytest

from coilsim import config
from coilsim.config import Projectile
from coilsim.femm_tables import FEMM_RUNNER, read_table_csv, run_femm, table_job
from coilsim.ring import projectile_fit
from coilsim.simulator import Simulator
from coilsim.table import CoilTable


def test_default_is_a_rolling_sphere():
    p = Projectile(radius_mm=5.0)
    assert p.is_sphere and p.rolling
    assert p.volume_m3 == pytest.approx(4 / 3 * math.pi * 0.005 ** 3)


@pytest.mark.parametrize("length, corner, expected", [
    (30.0, 0.0, math.pi * 0.005 ** 2 * 0.030),                                   # cylinder
    (30.0, 5.0, math.pi * 0.005 ** 2 * 0.020 + 4 / 3 * math.pi * 0.005 ** 3),    # capsule
])
def test_rod_volume(length, corner, expected):
    p = Projectile(radius_mm=5.0, length_mm=length, corner_radius_mm=corner)
    assert not p.is_sphere and not p.rolling
    assert p.volume_m3 == pytest.approx(expected)


def test_rounded_corner_volume_between_cylinder_and_capsule():
    v = [Projectile(radius_mm=5.0, length_mm=30.0, corner_radius_mm=c).volume_m3
         for c in (0.0, 1.0, 2.5, 5.0)]
    assert v == sorted(v, reverse=True)


def test_projectile_validation(toy_dict):
    p = toy_dict["projectile"]
    p.update(radius_mm=5.0, length_mm=20.0, corner_radius_mm=6.0)
    with pytest.raises(ValueError, match="corner_radius"):
        config.load(toy_dict)
    p.update(corner_radius_mm=1.0, rolling=True)
    with pytest.raises(ValueError, match="only a sphere can roll"):
        config.load(toy_dict)
    p.update(rolling=None, length_mm=200.0)
    with pytest.raises(ValueError, match="does not fit the curved bore"):
        config.load(toy_dict)


def test_projectile_fit():
    # nearly straight tube: any reasonable length fits
    assert projectile_fit(1e3, 0.0055, 0.005, 0.1, 0.005).margin > 0
    f = projectile_fit(0.125, 0.00555, 0.005, 0.02, 0.005)
    assert f.margin > 0 and f.max_length > 0.02
    assert projectile_fit(0.125, 0.00555, 0.005, f.max_length * 1.02, 0.005).margin < 0
    # thinner rods or rounder ends can be longer
    assert projectile_fit(0.125, 0.00555, 0.0045, 0.02, 0.0045).max_length > f.max_length
    assert projectile_fit(0.125, 0.00555, 0.005, 0.02, 0.001).max_length < f.max_length


def test_sliding_rod_coasting(toy_dict):
    """No coils, no drag, sliding μ: m·dv/dt = −μ·m·v²/R (gravity negligible at speed)."""
    toy_dict["coils"] = []
    toy_dict["projectile"].update(radius_mm=5.0, length_mm=20.0, corner_radius_mm=5.0, rolling=None)
    toy_dict["tube"].update(drag_cd=0.0, mu_slide=0.05)
    toy_dict["start"]["v"] = 20.0
    toy_dict["ring"]["exit_after_laps"] = 2
    toy_dict["run"]["log_dt_s"] = 0.01
    sim = Simulator(config.load(toy_dict), {"short": CoilTable.synthetic()})
    assert sim.m_eff == pytest.approx(sim.m)                 # no spin inertia
    res = sim.run()
    R = 0.25
    for r in res.records[1:-1]:
        assert r["v"] == pytest.approx(20.0 / (1 + 0.05 * 20.0 * r["t"] / R), rel=2e-3)


def test_table_job_shape(toy_dict):
    cfg = config.load(toy_dict)
    job = table_job(cfg, cfg.coil_types["short"])
    assert set(job["ball"]) == {"radius", "material"}       # spheres keep their cache keys
    toy_dict["projectile"].update(radius_mm=5.0, length_mm=30.0, corner_radius_mm=5.0, rolling=None)
    cfg = config.load(toy_dict)
    job = table_job(cfg, cfg.coil_types["short"])
    assert job["ball"]["length"] == 30.0
    assert job["x"][0] <= -(10 + 3 * 15 + 10)               # sweep reaches 10 mm further out


femm_available = os.path.exists(os.path.join(os.path.dirname(FEMM_RUNNER), "femm5")) and \
    shutil.which("wine") is not None


@pytest.mark.femm
@pytest.mark.skipif(not femm_available, reason="FEMM under Wine not installed")
def test_femm_capsule_changes_the_coil_more_than_a_ball(toy_dict, tmp_path):
    def swing(proj, sub):
        toy_dict["projectile"].update(proj, rolling=None)
        cfg = config.load(toy_dict)
        job = table_job(cfg, cfg.coil_types["short"])
        job["x"] = [-60.0, -40.0, -20.0, 0.0]
        job["i"] = [0.0, 5.0]
        t = read_table_csv(run_femm(job, str(tmp_path / sub), log=lambda *a: None))
        return t.inductance(0.0, 5.0) - t.inductance(-0.06, 5.0), t
    d_ball, _ = swing({"radius_mm": 5.35}, "ball")
    d_caps, t = swing({"radius_mm": 5.0, "length_mm": 20.0, "corner_radius_mm": 5.0}, "capsule")
    assert d_caps > 1.5 * d_ball
    assert t.eval(-0.02, 5.0)[0] > 0                        # still pulled toward the centre
