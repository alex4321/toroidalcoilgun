"""Ball chain ("coil-shotgun"): per-ball forces, contact pushes, separation flag, FEMM."""
import json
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


# -- spacer balls and cage -----------------------------------------------------------------------
def test_spacer_chain_elements_and_mass(toy_dict):
    toy_dict["projectile"].update(count=3, spacer_radius_mm=3.0)
    p = config.load(toy_dict).projectile
    assert [k for k, _ in p.elements] == ["main", "spacer", "main", "spacer", "main"]
    assert p.mass_kg == pytest.approx(3 * p.element_mass_kg + 2 * p.spacer_mass_kg)
    assert p.chain_length_mm == pytest.approx(3 * 10.7 + 2 * 6.0 + 4 * 0.05)


@pytest.mark.parametrize("change, msg", [
    ({"spacer_radius_mm": 5.35}, "must not reach the wall"),
    ({"contact": "glue"}, "'free' or 'cage'"),
])
def test_chain_option_validation(toy_dict, change, msg):
    toy_dict["projectile"].update(count=3, **change)
    with pytest.raises(ValueError, match=msg):
        config.load(toy_dict)


def test_cage_takes_the_pull(toy_dict):
    """Front-pull case: a cage holds the chain (no 'chain' event), its pull is recorded, and the
    balls rub on the pockets whichever way the cage loads them."""
    toy_dict["projectile"].update(contact="cage", mu_cage=0.15, cage_mass_g=0.5)
    sim = chain_sim(toy_dict, [1.0, 0.0])
    y = sim.initial_state()
    y[0] = sim.ring.s_of_angle(90) - 0.006
    y[2] = 5.0
    dy, aux = sim.deriv_detail(y, ["on", "idle"])
    assert aux["contacts"][0] < 0                         # the cage is pulled
    expected_loss = 0.15 * abs(aux["contacts"][0])
    a_without = (aux["f_mag"] - aux["f_fric"] - aux["f_drag"]) / sim.m_eff
    assert dy[1] == pytest.approx(a_without - expected_loss / sim.m_eff, rel=1e-3)
    res = sim.run()
    assert not any(e.kind == "chain" for e in res.events)
    assert res.summary["chain_tension_time_s"] == 0
    assert res.summary["chain_min_contact_N"] < 0
    assert res.summary["ledger_error_max"] < 1e-3


def test_caged_chain_coasting(toy_dict):
    """No coils: balls roll (c_rr), the cage slides (mu_slide); m_eff = 1.4·balls + cage."""
    toy_dict["coils"] = []
    toy_dict["projectile"].update(count=2, contact="cage", cage_mass_g=2.0)
    toy_dict["tube"].update(drag_cd=0.0, c_rr=0.003, mu_slide=0.1)
    toy_dict["start"]["v"] = 10.0
    toy_dict["ring"]["exit_after_laps"] = 2
    cfg = config.load(toy_dict)
    sim = Simulator(cfg, {"short": CoilTable.synthetic()})
    balls = cfg.projectile.balls_mass_kg
    assert sim.m_eff == pytest.approx(1.4 * balls + 0.002)
    y = sim.initial_state()
    dy = sim.deriv(y, ["idle", "idle"])
    v, R, g = 10.0, 0.25, 9.81
    load_per_kg = ((v * v / R) ** 2 + g * g) ** 0.5          # wall load per kg: centripetal + weight
    expected = -(0.003 * balls + 0.1 * 0.002) * load_per_kg / sim.m_eff
    assert dy[1] == pytest.approx(expected, rel=1e-6)


def test_spacers_roll_instead_of_rubbing(toy_dict):
    """Same push, rolling contacts: the contact loss shrinks by c_rr_contact / (2·mu_ball)."""
    out = {}
    for sp in (None, 2.0):
        d = json.loads(json.dumps(toy_dict))
        d["projectile"].update(count=2, spacer_radius_mm=sp, mu_ball=0.1, c_rr_contact=0.002)
        cfg = config.load(d)
        n_el = len(cfg.projectile.elements)
        base = CoilTable.synthetic()
        share = [0.0] * (n_el - 1) + [1.0]                # all force on the rear ball
        tab = CoilTable(base.x, base.i, base.force, base.flux,
                        np.stack([s * base.force for s in share]))
        sim = Simulator(cfg, {"short": tab})
        y = sim.initial_state()
        y[0] = sim.ring.s_of_angle(90) - 0.006
        y[1] = 5.0
        y[2] = 5.0
        dy, aux = sim.deriv_detail(y, ["on", "idle"])
        a_without = (aux["f_mag"] - aux["f_fric"] - aux["f_drag"]) / sim.m_eff
        out[sp] = (a_without - dy[1]) * sim.m_eff         # contact loss force
    assert out[None] > 0 and out[2.0] > 0
    assert out[2.0] < out[None] / 20


@pytest.mark.femm
@pytest.mark.skipif(not femm_available, reason="FEMM under Wine not installed")
def test_femm_spacer_chain(toy_dict, tmp_path):
    toy_dict["projectile"].update(count=2, spacer_radius_mm=3.0)
    cfg = config.load(toy_dict)
    job = table_job(cfg, cfg.coil_types["short"])
    assert job["ball"]["spacer"] == 3.0
    job["x"] = [-60.0, -40.0, -20.0, 0.0]
    job["i"] = [0.0, 6.0]
    t = read_table_csv(run_femm(job, str(tmp_path), log=lambda *a: None))
    assert t.n_balls == 3                                  # main, spacer, main
    f = t.ball_force_list(-0.02, 6.0)
    assert sum(f) == pytest.approx(t.eval(-0.02, 6.0)[0], rel=1e-6)
    assert sum(f) > 0


def test_spacers_push_cage_pulls(toy_dict):
    """Spacers + cage: a push costs rolling resistance, a pull costs pocket friction."""
    out = {}
    for share in ([0.0, 0.0, 1.0], [1.0, 0.0, 0.0]):           # rear-push / front-pull
        d = json.loads(json.dumps(toy_dict))
        d["projectile"].update(count=2, spacer_radius_mm=2.0, contact="cage", mu_cage=0.15,
                               c_rr_contact=0.002)
        cfg = config.load(d)
        base = CoilTable.synthetic()
        tab = CoilTable(base.x, base.i, base.force, base.flux, np.stack([s * base.force for s in share]))
        sim = Simulator(cfg, {"short": tab})
        y = sim.initial_state()
        y[0] = sim.ring.s_of_angle(90) - 0.006
        y[1] = 5.0
        y[2] = 5.0
        dy, aux = sim.deriv_detail(y, ["on", "idle"])
        a_without = (aux["f_mag"] - aux["f_fric"] - aux["f_drag"]) / sim.m_eff
        loss = (a_without - dy[1]) * sim.m_eff
        c = aux["contacts"]
        expected = sum(0.002 * max(p, 0) + 0.15 * max(-p, 0) for p in c)
        assert loss == pytest.approx(expected, rel=1e-3)
        out[share[0]] = c
    assert min(out[0.0]) >= 0 and min(out[1.0]) < 0
