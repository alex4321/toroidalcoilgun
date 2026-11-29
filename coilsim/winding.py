"""Winding electrical parameters from geometry and wire (FEMM only gets the turns count)."""
from __future__ import annotations

import math
from dataclasses import dataclass

from .config import CoilType


@dataclass(frozen=True)
class Winding:
    layers: int
    turns_per_layer: int
    turns: int
    mean_radius_m: float
    wire_length_m: float
    resistance: float               # Ω, DC at 20 °C
    temp_coeff: float               # 1/K
    heat_capacity: float            # J/K of the conductor (insulation and former ignored)

    def resistance_at(self, temp_c: float) -> float:
        return self.resistance * (1 + self.temp_coeff * (temp_c - 20.0))


def winding(ct: CoilType) -> Winding:
    """Layered winding: turns per layer × layers, each from the insulated wire diameter."""
    d = ct.wire.d_ins_mm
    layers = int((ct.r_out_mm - ct.r_in_mm) // d)
    per_layer = int(ct.length_mm // d)
    if layers < 1 or per_layer < 1:
        raise ValueError(f"coil type {ct.name}: wire does not fit the winding window")
    n = layers * per_layer
    r_mean = (ct.r_in_mm + layers * d / 2) / 1000
    length = n * 2 * math.pi * r_mean
    area = math.pi * (ct.wire.d_cu_mm / 1000) ** 2 / 4
    w = ct.wire
    return Winding(layers, per_layer, n, r_mean, length, w.resistivity * length / area,
                   w.temp_coeff, length * area * w.density * w.specific_heat)


def wheeler_inductance(ct: CoilType, w: Winding) -> float:
    """Wheeler's multilayer air-core estimate, H (sanity check for the FEMM value)."""
    r = w.mean_radius_m
    l = ct.length_mm / 1000
    c = (ct.r_out_mm - ct.r_in_mm) / 1000
    return 31.6 * w.turns ** 2 * r ** 2 / (6 * r + 9 * l + 10 * c) * 1e-6
