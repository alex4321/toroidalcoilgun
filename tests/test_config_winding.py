import math

import pytest

from coilsim import config
from coilsim.winding import winding, wheeler_inductance


def test_toy_config_loads(toy_dict):
    cfg = config.load(toy_dict)
    assert len(cfg.coils) == 2
    assert cfg.coil_types["short"].outer_core is None
    # default mass: solid steel sphere, Ø10.7 mm ≈ 5 g
    assert cfg.projectile.mass_kg == pytest.approx(0.005, rel=0.02)


@pytest.mark.parametrize("path, value, msg", [
    (("tube", "inner_radius_mm"), 5.0, "inner radius must be larger than the ball"),
    (("tube", "outer_radius_mm"), 5.55, "wall thickness"),
    (("electronics", "topology"), "D", "topology"),
    (("coils", 0, "off_x_mm"), -30, "on_x_mm"),
    (("coils", 0, "type"), "nope", "unknown type"),
    (("coil_types", 0, "r_in_mm"), 7.2, "too small for the curved tube"),
])
def test_invalid_configs_rejected(toy_dict, path, value, msg):
    d = toy_dict
    for p in path[:-1]:
        d = d[p]
    d[path[-1]] = value
    with pytest.raises(ValueError, match=msg):
        config.load(toy_dict)


def test_winding_counts_and_resistance(toy_dict):
    ct = config.load(toy_dict).coil_types["short"]
    w = winding(ct)
    assert w.layers == 13                  # floor(7.5 / 0.55)
    assert w.turns_per_layer == 36         # floor(20 / 0.55)
    assert w.turns == 468
    # R = ρ·N·2π·r_mean / A by hand
    r_mean = (7.5 + 13 * 0.55 / 2) / 1000
    expected = 1.72e-8 * 468 * 2 * math.pi * r_mean / (math.pi * 0.0005 ** 2 / 4)
    assert w.resistance == pytest.approx(expected)
    assert 2.5 < w.resistance < 3.5


def test_wheeler_in_expected_range(toy_dict):
    ct = config.load(toy_dict).coil_types["short"]
    assert 2.5e-3 < wheeler_inductance(ct, winding(ct)) < 3.5e-3


def test_wire_too_thick_rejected(toy_dict):
    toy_dict["coil_types"][0]["wire"]["d_ins_mm"] = 9.0
    ct = config.load(toy_dict).coil_types["short"]
    with pytest.raises(ValueError, match="does not fit"):
        winding(ct)
