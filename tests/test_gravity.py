"""Vertical ring: gravity along the tube (−m·g·sin φ) and in the wall load (m·|v²/R + g·cos φ|),
φ measured from the ring's lowest point (ring.bottom_deg)."""
import math

import pytest

from coilsim import config
from coilsim.mechanics import gravity_along, normal_force_vertical
from coilsim.simulator import Simulator
from coilsim.table import CoilTable

TAB = {"short": CoilTable.synthetic()}
G = 9.81


def coast(d, **ring):
    """No coils, no friction, no drag: only gravity acts."""
    d["coils"] = []
    d["tube"].update(c_rr=0.0, drag_cd=0.0)
    d["ring"].update(orientation="vertical", **ring)
    return d


def test_gravity_terms():
    assert gravity_along(2.0, G, 0.0) == 0.0
    assert gravity_along(2.0, G, math.pi / 2) == pytest.approx(-2 * G)     # climbing: pulls back
    assert normal_force_vertical(2.0, 3.0, 1.0, G, 0.0) == pytest.approx(2 * (9 + G))  # bottom
    assert normal_force_vertical(2.0, 4.0, 1.0, G, math.pi) == pytest.approx(2 * (16 - G))  # top
    # too slow at the top: the ball falls onto the inner wall, the load is still |·|
    assert normal_force_vertical(2.0, 1.0, 1.0, G, math.pi) == pytest.approx(2 * (G - 1))


def test_orientation_validated(toy_dict):
    toy_dict["ring"]["orientation"] = "sideways"
    with pytest.raises(ValueError, match="orientation"):
        config.load(toy_dict)


def test_energy_conserved_over_the_top(toy_dict):
    """Rolling ball, frictionless: ½·m_eff·v² + m·g·h is constant; at the top
    v² = v0² − 4·g·R·m/m_eff."""
    d = coast(toy_dict)
    d["start"].update(angle_deg=0.0, v=6.0)
    d["ring"]["exit_after_laps"] = 2
    sim = Simulator(config.load(d), TAB)
    res = sim.run()
    assert res.summary["outcome"] == "exit"
    assert res.summary["ledger_error_max"] < 1e-6
    R = d["ring"]["radius_m"]
    top = min(res.records, key=lambda r: abs(r["angle_deg"] - 180))
    assert abs(top["angle_deg"] - 180) < 2
    h = R * (1 - math.cos(math.radians(top["angle_deg"])))
    v_top = math.sqrt(36 - 2 * G * h * sim.m / sim.m_eff)
    assert top["v"] == pytest.approx(v_top, rel=1e-4)
    assert res.summary["v_end"] == pytest.approx(6.0, rel=1e-6)


def test_small_oscillation_period(toy_dict):
    """Released 5° from the bottom: a rolling ball in a circular track swings with
    T = 2π·√(R·m_eff / (m·g)) (the ring radius stands in for R − r, as in the model)."""
    d = coast(toy_dict)
    d["start"].update(angle_deg=5.0, v=0.0)
    d["run"].update(t_max_s=1.2, log_dt_s=1e-4)
    sim = Simulator(config.load(d), TAB)
    res = sim.run()
    R = d["ring"]["radius_m"]
    T = 2 * math.pi * math.sqrt(R * sim.m_eff / (sim.m * G))
    # first return to the start angle from the far side: a full period
    t_cross = [b["t"] for a, b in zip(res.records, res.records[1:])
               if a["v"] < 0 <= b["v"] or a["v"] > 0 >= b["v"]]
    assert t_cross[1] == pytest.approx(T, rel=2e-3)
    assert res.summary["outcome"] == "timeout"       # it keeps swinging, never stalls


def test_bottom_offset(toy_dict):
    """The lowest point can sit anywhere: released at the bottom it stays put."""
    d = coast(toy_dict, bottom_deg=90.0)
    d["start"].update(angle_deg=90.0, v=0.0)
    d["run"]["t_max_s"] = 0.05
    res = Simulator(config.load(d), TAB).run()
    assert abs(res.summary["v_max"]) < 1e-9


def test_horizontal_default_unchanged(toy_dict):
    toy_dict["ring"]["exit_after_laps"] = 2
    a = Simulator(config.load(toy_dict), TAB).run().summary
    toy_dict["ring"]["orientation"] = "horizontal"
    b = Simulator(config.load(toy_dict), TAB).run().summary
    assert a["v_end"] == b["v_end"] and a["t_end_s"] == b["t_end_s"]


def test_chain_feels_gravity_per_element(toy_dict):
    """A 3-ball chain released at rest a quarter turn up: each ball is pulled by its own
    m·g·sin φ, so the start acceleration is Σ m_k g sin φ_k / m_eff."""
    d = coast(toy_dict)
    d["projectile"].update(count=3, gap_mm=0.05)
    d["start"].update(angle_deg=90.0, v=0.0)
    d["run"]["t_max_s"] = 1e-3
    sim = Simulator(config.load(d), {"short": CoilTable.synthetic()})
    y = sim.initial_state()
    dy = sim.deriv(y, ["idle"] * sim.n)
    R = d["ring"]["radius_m"]
    f = sum(-m * G * math.sin(math.pi / 2 + off / R) for m, off in zip(sim.elem_mg, sim.elem_off))
    assert dy[1] == pytest.approx(f / sim.m_eff)
    assert dy[1] < 0
