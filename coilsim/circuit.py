"""Drive circuit per coil (turn-off options A / B / C from electronics.md) and the source/bus.

Each coil is in one of three states:
  ON     switches closed: coil sees the bus.
  DECAY  switches open, current still flowing through the turn-off path.
  IDLE   no current (the diodes block reverse current, so it stays at 0).
"""
from __future__ import annotations

from dataclasses import dataclass

from .config import Electronics

IDLE, ON, DECAY = "idle", "on", "decay"


@dataclass(frozen=True)
class CoilDrive:
    """Coil terminal voltage and where the power goes, for one coil at one instant."""
    v_coil: float       # voltage applied across the winding
    i_bus: float        # current drawn from the bus (negative = returned to it)
    p_switch: float     # MOSFET conduction loss
    p_diode: float      # diode / clamp loss


def coil_drive(el: Electronics, state: str, i: float, v_bus: float) -> CoilDrive:
    if state == IDLE or (state == DECAY and i <= 0):
        return CoilDrive(0.0, 0.0, 0.0, 0.0)
    n_sw = 2 if el.topology == "C" else 1      # MOSFETs in the current path when on
    if state == ON:
        return CoilDrive(v_bus - n_sw * el.r_on * i, i, n_sw * el.r_on * i * i, 0.0)
    if el.topology == "A":                     # freewheel through D1
        return CoilDrive(-el.v_diode, 0.0, 0.0, el.v_diode * i)
    if el.topology == "B":                     # freewheel through D1 + Zener clamp
        v = el.v_clamp + el.v_diode
        return CoilDrive(-v, 0.0, 0.0, v * i)
    # C: both switches open, current forced back into the bus through D1 and D2
    return CoilDrive(-(v_bus + 2 * el.v_diode), -i, 0.0, 2 * el.v_diode * i)


def source_current(el: Electronics, v_bus: float) -> float:
    """Current from the abstract source V_oc / R_int into the bus, limited to ±I_max."""
    i = (el.v_oc - v_bus) / el.r_int
    return max(-el.i_max, min(el.i_max, i))
