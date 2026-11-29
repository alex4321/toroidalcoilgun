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
    (("tube", "inner_radius_mm"), 5.0, "larger than the projectile radius"),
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


def test_wire_material_presets_and_overrides(toy_dict):
    w = toy_dict["coil_types"][0]["wire"]
    cu = config.load(toy_dict).coil_types["short"]
    w["material"] = "aluminium"
    al = config.load(toy_dict).coil_types["short"]
    assert winding(al).resistance == pytest.approx(winding(cu).resistance * 2.82 / 1.72)
    # aluminium: lighter but higher specific heat → heat capacity ratio 2700·897 / (8960·385)
    assert winding(al).heat_capacity == pytest.approx(
        winding(cu).heat_capacity * 2700 * 897 / (8960 * 385))
    w["material"] = "unobtainium"
    with pytest.raises(ValueError, match="not a preset"):
        config.load(toy_dict)
    w.update(resistivity=1e-8, temp_coeff=0.004, density=5000.0, specific_heat=500.0)
    assert winding(config.load(toy_dict).coil_types["short"]).temp_coeff == 0.004


def test_resistance_rises_with_temperature(toy_dict):
    w = winding(config.load(toy_dict).coil_types["short"])
    assert w.resistance_at(20.0) == pytest.approx(w.resistance)
    assert w.resistance_at(70.0) == pytest.approx(w.resistance * (1 + 0.00393 * 50))


@pytest.mark.parametrize("change, msg", [
    ({"capacity_ah": 1.0}, "together"),
    ({"capacity_ah": 1.0, "v_oc_empty": 30.0}, "v_oc_empty < v_oc"),
    ({"i_sink_max": -1.0}, "i_sink_max"),
    ({"i_limit": 0.1, "i_band": 0.5}, "i_band"),
    ({"bus_clamp": {"type": "brake", "v_on": 27.0}}, "v_off"),
    ({"bus_clamp": {"type": "tvs", "v_on": 20.0}}, "v_on > v_oc"),
    ({"bus_clamp": {"type": "spark gap"}}, "tvs"),
])
def test_invalid_electronics_rejected(toy_dict, change, msg):
    toy_dict["electronics"].update(change)
    with pytest.raises(ValueError, match=msg):
        config.load(toy_dict)


def test_end_caps_lengthen_the_bore_for_the_fit_check(toy_dict):
    """Caps reach down to the coil bore, so the curved tube must clear the core's length."""
    toy_dict["ring"]["radius_m"] = 0.125
    toy_dict["coil_types"][0]["r_in_mm"] = 7.5           # enough for a 20 mm bore here
    core = {"material": "Pure iron, annealed", "r_in_mm": 15.0, "r_out_mm": 17.0, "length_mm": 60.0}
    toy_dict["coil_types"][0]["outer_core"] = core | {"cap_mm": 0.0}
    config.load(toy_dict)                                # plain shell: far from the tube
    toy_dict["coil_types"][0]["outer_core"] = core | {"cap_mm": 2.0}
    with pytest.raises(ValueError, match="60.0 mm bore"):
        config.load(toy_dict)
