"""Drive circuit per coil (turn-off options A / B / C from electronics.md), source and bus.

Each coil is in one of four states:
  ON         switches closed: coil sees the bus.
  FREEWHEEL  current regulation (PWM) "off" phase: current circulates without the bus —
             A: through D1; B: through D1 + clamp (same path as turn-off, so wasteful);
             C: through Q1 + D2 (coil voltage ≈ 0).
  DECAY      switches open, current still flowing through the turn-off path.
  IDLE       no current (the diodes block reverse current, so it stays at 0).
"""
from __future__ import annotations

from dataclasses import dataclass

from .config import Electronics

IDLE, ON, FREEWHEEL, DECAY = "idle", "on", "freewheel", "decay"
CONDUCTING = (ON, FREEWHEEL, DECAY)


@dataclass(frozen=True)
class CoilDrive:
    """Coil terminal voltage and where the power goes, for one coil at one instant."""
    v_coil: float       # voltage applied across the winding
    i_bus: float        # current drawn from the bus (negative = returned to it)
    p_switch: float     # MOSFET conduction loss
    p_diode: float      # diode / clamp loss


def diode_drop(el: Electronics, i: float) -> float:
    return el.v_diode + el.r_diode * i


def coil_drive(el: Electronics, state: str, i: float, v_bus: float) -> CoilDrive:
    if state == IDLE or (state != ON and i <= 0):
        return CoilDrive(0.0, 0.0, 0.0, 0.0)
    n_sw = 2 if el.topology == "C" else 1      # MOSFETs in the current path when on
    if state == ON:
        return CoilDrive(v_bus - n_sw * el.r_on * i, i, n_sw * el.r_on * i * i, 0.0)
    vd = diode_drop(el, i)
    if el.topology == "A":                     # freewheel / turn-off through D1
        return CoilDrive(-vd, 0.0, 0.0, vd * i)
    if el.topology == "B":                     # freewheel / turn-off through D1 + Zener clamp
        v = el.v_clamp + vd
        return CoilDrive(-v, 0.0, 0.0, v * i)
    if state == FREEWHEEL:                     # C: Q1 stays on, current returns through D2
        return CoilDrive(-(vd + el.r_on * i), 0.0, el.r_on * i * i, vd * i)
    # C turn-off: both switches open, current forced back into the bus through D1 and D2
    return CoilDrive(-(v_bus + 2 * vd), -i, 0.0, 2 * vd * i)


def switch_off_voltage(el: Electronics, v_bus: float, i: float) -> float:
    """Drain-source voltage across an open MOSFET while its coil's current decays."""
    vd = diode_drop(el, i)
    if el.topology == "B":
        return v_bus + el.v_clamp + vd
    return v_bus + vd                          # A: D1 clamps to V+; C: D1/D2 clamp to the rails


def open_circuit_voltage(el: Electronics, charge_drawn: float) -> float:
    """V_oc after `charge_drawn` coulombs; linear down to v_oc_empty over capacity_ah."""
    if el.capacity_ah is None:
        return el.v_oc
    return el.v_oc - (el.v_oc - el.v_oc_empty) * charge_drawn / (el.capacity_ah * 3600)


def source_current(el: Electronics, v_bus: float, v_oc: float | None = None) -> float:
    """Current from the source into the bus: limited to I_max out and I_sink_max back in."""
    v_oc = el.v_oc if v_oc is None else v_oc
    i = (v_oc - v_bus) / el.r_int
    sink = el.i_max if el.i_sink_max is None else el.i_sink_max
    return max(-sink, min(el.i_max, i))


def clamp_current(el: Electronics, v_bus: float, brake_on: bool) -> float:
    """Current the bus clamp draws from the bus."""
    bc = el.bus_clamp
    if bc is None:
        return 0.0
    if bc.type == "tvs":
        return max(0.0, v_bus - bc.v_on) / bc.r
    return v_bus / bc.r if brake_on else 0.0
