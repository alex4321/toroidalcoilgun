"""Simulator with a two-coil (pair) table: coupled circuits, consistency with single-coil runs."""
import math
import os

import pytest

from coilsim import config
from coilsim.circuit import ON
from coilsim.pair_table import PairTable
from coilsim.ring import common_pitch, neighbour_pairs
from coilsim.simulator import Simulator
from coilsim.table import CoilTable

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = 0.04                                         # pitch, m
L0, DL, W = 3e-3, 0.6e-3, 0.008


def pair_cfg(toy_dict, on2=-60.0, **run):
    """Two neighbours 40 mm apart; coil 2 switches on while coil 1 still pulls."""
    d = toy_dict
    d["coils"][1]["angle_deg"] = 90 + math.degrees(P / 0.25)
    d["coils"][0].update(on_x_mm=-30.0, off_x_mm=-3.0)
    d["coils"][1].update(on_x_mm=on2, off_x_mm=-3.0)
    d["start"].update(angle_deg=84.0, v=1.0)
    d["run"].update({"t_max_s": 0.08, "log_dt_s": 1e-4} | run)
    return config.load(d)


def tables(M0=0.0, dM=0.0):
    single = {"short": CoilTable.synthetic(L0=L0, dL=DL, width_m=W)}
    pair = {"short": PairTable.synthetic(pitch_m=P, L0=L0, dL=DL, width_m=W, M0=M0, dM=dM)}
    return single, pair


def test_neighbour_pairs_on_the_16_coil_ring():
    cfg = config.load(os.path.join(ROOT, "configs", "ring16_chain3.json"))
    pairs = neighbour_pairs(cfg)
    assert len(pairs) == 16                       # 15 × 20° plus the 60° gap across the lock
    assert sum(abs(p - 0.125 * math.radians(20)) < 1e-9 for _, _, p in pairs) == 15
    assert common_pitch(cfg) == pytest.approx(0.125 * math.radians(20), abs=1e-6)


def test_uncoupled_pair_reproduces_single_coil_run(toy_dict):
    cfg = pair_cfg(toy_dict)
    single, pair = tables()
    ref = Simulator(cfg, single).run()
    res = Simulator(cfg, single, pair).run()
    assert res.summary["pair_time_s"] > 0.002          # the overlap was modelled as a pair
    assert res.summary["v_end"] == pytest.approx(ref.summary["v_end"], rel=2e-3)
    assert res.summary["energy_J"]["source"] == pytest.approx(ref.summary["energy_J"]["source"],
                                                               rel=2e-3)


def test_coupled_currents_start_with_inverse_inductance(toy_dict):
    cfg = pair_cfg(toy_dict)
    single, pair = tables(M0=1.0e-3, dM=0.5e-3)
    sim = Simulator(cfg, single, pair)
    y = sim.initial_state()
    y[0] = sim.coils[0].s + 0.01                       # chain 10 mm past coil 1
    sim.active_pair = (0, 1)
    dy = sim.deriv(y, [ON, ON])
    pt = pair["short"]
    _, _, _, J, _, _ = pt.eval(0.01, 0.0, 0.0)
    V = cfg.electronics.v_oc
    det = J[0][0] * J[1][1] - J[0][1] * J[1][0]
    assert dy[2] == pytest.approx((J[1][1] * V - J[0][1] * V) / det, rel=1e-6)
    assert dy[3] == pytest.approx((J[0][0] * V - J[1][0] * V) / det, rel=1e-6)
    assert dy[2] < V / J[0][0]                         # the neighbour's rising current pushes back


def test_coupled_run_closes_the_ledger_and_is_covered(toy_dict):
    cfg = pair_cfg(toy_dict)
    single, pair = tables(M0=1.0e-3, dM=0.5e-3)
    res = Simulator(cfg, single, pair).run()
    s = res.summary
    assert s["pair_time_s"] > 0.002
    assert s["flag_time_s"] == 0.0                     # overlap covered by the pair model
    assert s["ledger_error_max"] < 2e-3
    assert abs(s["energy_J"]["model_switch"]) < 0.02 * s["energy_J"]["source"]
    without = Simulator(cfg, single).run().summary
    assert without["flag_time_s"] > 0                  # single tables flag the same overlap
