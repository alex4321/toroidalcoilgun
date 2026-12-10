"""Projectile materials beyond FEMM's library.

A config's `projectile.material` is a FEMM library name ("1018 Steel (hot rolled)", the
default) or one of the names below, which table jobs expand to a custom nonlinear material
(FEMM: mi_addmaterial + mi_addbhpoint). Conductivities are for the eddy-current study (AC
tables); the magnetostatic tables ignore them.
"""
from __future__ import annotations

# Library steel's conductivity, for the AC study (FEMM's 1018 entry; bhcurves.md: 16.1 µΩ·cm).
SIGMA_MS = {"1018 Steel (hot rolled)": 6.21}

# Hardened chrome bearing steel (AISI 52100, quenched and tempered, ~60 HRC): what bearing balls
# are made of. Approximate B–H from typical published values for hardened bearing steel
# (initial μ_r ≈ 80, maximum ≈ 120, B ≈ 1.2 T at 10 kA/m, saturation ~1.8 T); resistivity
# ≈ 22 µΩ·cm. A placeholder until a real ball is measured — far harder magnetically than 1018.
HARDENED_52100 = {
    "name": "52100 hardened (approx)",
    "sigma_ms": 4.5,
    "bh": [[0.0, 0.0], [0.10, 1000], [0.25, 2000], [0.60, 4000], [0.90, 6000], [1.20, 10000],
           [1.45, 20000], [1.60, 40000], [1.72, 80000], [1.82, 160000], [2.07, 400000]],
}

CUSTOM = {HARDENED_52100["name"]: HARDENED_52100}


def femm_material(name: str):
    """What a table job sends FEMM: the library name, or the custom material's definition."""
    return CUSTOM.get(name, name)


def conductivity_ms(name: str) -> float:
    if name in CUSTOM:
        return CUSTOM[name]["sigma_ms"]
    return SIGMA_MS.get(name, 6.0)
