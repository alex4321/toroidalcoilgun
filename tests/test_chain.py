"""Ball chain ("coil-shotgun"): per-ball forces, contact pushes, separation flag, FEMM."""
import os
import shutil

import numpy as np
import pytest

from coilsim import config
from coilsim.femm_tables import FEMM_RUNNER, read_table_csv, run_femm, table_job
from coilsim.simulator import Simulator
from coilsim.table import CoilTable


def chain_table(share):
    """Synthetic coil whose total force is split over the balls by the fractions in `share`."""
    base = CoilTable.synthetic()
    Fb = np.stack([s * base.force for s in share])
    return CoilTable(base.x, base.i, base.force, base.flux, Fb)


def test_half_sweep_mirrors_ball_order():
    x = np.array([-2.0, -1.0, 0.0]) * 1e-3
    i = np.array([0.0, 1.0])
    front = np.array([[0, 0.3], [0, 0.5], [0, 0.4]])
    back = np.array([[0, 0.1], [0, 0.2], [0, 0.4]])
    t = CoilTable.from_half_sweep(x, i, front + back, np.ones((3, 2)) * 1e-3, [front, back])
    # at +1 mm the front ball's force is minus the back ball's force at −1 mm
    f_front, f_back = t.ball_force_list(0.001, 1.0)
    assert f_front == pytest.approx(-0.2) and f_back == pytest.approx(-0.5)
    assert sum(t.ball_force_list(-0.0015, 1.0)) == pytest.approx(t.eval(-0.0015, 1.0)[0])


def chain_sim(toy_dict, share, mu_ball=0.1):
    toy_dict["projectile"].update(count=len(share), mu_ball=mu_ball)
    toy_dict["coils"] = toy_dict["coils"][:1]
    toy_dict["tube"].update(c_rr=0.0, drag_cd=0.0)
    toy_dict["start"].update(angle_deg=80, v=2.0)
    toy_dict["run"].update(t_max_s=0.02, log_dt_s=1e-4)
    cfg = config.load(toy_dict)
    return Simulator(cfg, {"short": chain_table(share)})


def test_chain_mass_and_validation(toy_dict):
    toy_dict["projectile"]["count"] = 3
    p = config.load(toy_dict).projectile
    assert p.mass_kg == pytest.approx(3 * p.element_mass_kg)
    assert p.chain_length_mm == pytest.approx(3 * 10.7 + 2 * 0.05)
    toy_dict["projectile"].update(length_mm=20.0, corner_radius_mm=1.0, rolling=None, radius_mm=5.0)
    with pytest.raises(ValueError, match="only spheres form a chain"):
        config.load(toy_dict)


def test_front_pull_opens_the_chain(toy_dict):
    """All force on the front ball: it would run away (contact in tension, −F/2)."""
    sim = chain_sim(toy_dict, [1.0, 0.0])
    y = sim.initial_state()
    y[0] = sim.ring.s_of_angle(90) - 0.006        # 6 mm before coil 1's centre
    y[2] = 5.0
    _, aux = sim.deriv_detail(y, ["on", "idle"])
    F = aux["f_mag"]
    assert F > 0
    assert aux["contacts"][0] == pytest.approx(-F / 2)
    res = sim.run()
    assert res.summary["chain_min_contact_N"] < 0
    assert res.summary["chain_tension_time_s"] > 0
    assert any(e.kind == "chain" for e in res.events)


def test_rear_push_keeps_it_together(toy_dict):
    sim = chain_sim(toy_dict, [0.0, 1.0])
    y = sim.initial_state()
    y[0] = sim.ring.s_of_angle(90) - 0.006
    y[2] = 5.0
    _, aux = sim.deriv_detail(y, ["on", "idle"])
    assert aux["contacts"][0] == pytest.approx(aux["f_mag"] / 2)


def test_ball_contact_friction_is_counted(toy_dict):
    res = chain_sim(toy_dict, [0.0, 1.0], mu_ball=0.2).run()
    assert res.summary["energy_J"]["ball_contact"] > 0
    assert res.summary["ledger_error_max"] < 1e-3


femm_available = os.path.exists(os.path.join(os.path.dirname(FEMM_RUNNER), "femm5")) and \
    shutil.which("wine") is not None


@pytest.mark.femm
@pytest.mark.skipif(not femm_available, reason="FEMM under Wine not installed")
def test_femm_chain_forces(toy_dict, tmp_path):
    """The balls magnetise each other: inside the coil the end balls are pulled toward the middle
    (the chain squeezes itself together), and a tighter chain is pulled in harder."""
    toy_dict["projectile"]["count"] = 3
    tables = {}
    for gap in (0.05, 0.5):
        toy_dict["projectile"]["gap_mm"] = gap
        cfg = config.load(toy_dict)
        job = table_job(cfg, cfg.coil_types["short"])
        assert job["ball"]["count"] == 3
        job["x"] = [-60.0, -45.0, -30.0, -15.0, 0.0]
        job["i"] = [0.0, 6.0]
        tables[gap] = read_table_csv(run_femm(job, str(tmp_path / str(gap)), log=lambda *a: None))
    t = tables[0.05]
    assert t.n_balls == 3
    f = t.ball_force_list(-0.015, 6.0)
    assert sum(f) == pytest.approx(t.eval(-0.015, 6.0)[0], rel=1e-6)
    assert sum(f) > 0                                      # pulled into the coil
    f0 = t.ball_force_list(0.0, 6.0)
    assert f0[0] < -1.0 and f0[2] > 1.0                    # ends squeezed toward the middle
    assert abs(sum(f0)) < 0.05 * abs(f0[0])                # … while the net force is ~0
    assert sum(f) > sum(tables[0.5].ball_force_list(-0.015, 6.0))


def test_ball_contact_friction_vanishes_at_rest(toy_dict):
    """Nothing slides between balls at standstill, so the chain can start from rest."""
    sim = chain_sim(toy_dict, [0.0, 1.0], mu_ball=0.5)
    y = sim.initial_state()
    y[0] = sim.ring.s_of_angle(90) - 0.006
    y[1] = 0.0
    y[2] = 5.0
    dy, aux = sim.deriv_detail(y, ["on", "idle"])
    assert aux["contacts"][0] > 0
    assert dy[1] == pytest.approx(aux["f_mag"] / sim.m_eff, rel=1e-3)
