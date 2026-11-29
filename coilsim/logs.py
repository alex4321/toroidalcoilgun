"""Human-readable log lines: 'at time t the device was in mechanical state … and electrical state …'."""
from __future__ import annotations

import csv


def format_record(rec: dict, exit_after_laps: int) -> str:
    coils = []
    idle = 0
    for c in rec["coils"]:
        if c["state"] == "idle":
            idle += 1
            continue
        coils.append(f"{c['name']} {c['state'].upper()} x={c['x_mm']:+6.1f} mm i={c['i']:5.2f} A "
                     f"V={c['v']:+6.1f} V F={c['f']:+.3f} N T={c['temp_c']:5.1f} °C")
    if idle:
        coils.append(f"{idle} idle")
    flag = "  [FLAG: coupled coils]" if rec["flag"] else ""
    if rec.get("chain_min_contact") is not None:
        flag += f"  [chain: tightest contact {rec['chain_min_contact']:+.3f} N" + (
            ", PULLED APART]" if rec["chain_min_contact"] < 0 else "]")
    return (f"t={rec['t'] * 1000:9.3f} ms | mech: lap {rec['lap']}/{exit_after_laps} "
            f"θ={rec['angle_deg']:6.1f}° v={rec['v']:7.3f} m/s a={rec['a']:+8.1f} m/s² "
            f"F_coils={rec['f_mag']:+.3f} N F_loss={rec['f_fric'] + rec['f_drag']:.4f} N "
            f"| elec: bus {rec['v_bus']:6.2f} V, source {rec['i_src']:+6.2f} A "
            f"(V_oc {rec['v_oc']:.2f} V)"
            + (f", clamp {rec['i_clamp']:.2f} A" if rec["i_clamp"] else "") + " | "
            + "; ".join(coils) + flag)


def format_event(ev) -> str:
    return f"t={ev.t * 1000:9.3f} ms | EVENT {ev.kind:8s} | {ev.text}"


def write_records_csv(records: list, path: str) -> None:
    if not records:
        return
    names = [c["name"] for c in records[0]["coils"]]
    energy_keys = list(records[0]["energy"])
    cols = (["t", "s", "lap", "angle_deg", "v", "a", "f_mag", "f_fric", "f_drag", "normal",
             "ke", "w_mag", "v_bus", "v_oc", "i_src", "i_bus", "i_clamp", "ledger_error", "flag",
             "busy"]
            + [f"{n}_{k}" for n in names for k in ("state", "i", "v", "x_mm", "f", "temp_c")]
            + [f"E_{k}" for k in energy_keys])
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in records:
            row = [r[k] for k in cols[:20]]
            for c in r["coils"]:
                row += [c["state"], c["i"], c["v"], c["x_mm"], c["f"], c["temp_c"]]
            row += [r["energy"][k] for k in energy_keys]
            w.writerow(row)


PULSE_COLS = ("coil", "lap", "on_ms", "x_on_mm", "v_on", "off_ms", "x_off_mm", "v_off", "i_off",
              "zero_ms", "x_zero_mm")


def write_pulses_log(pulses: list, path: str) -> None:
    """Every coil pulse: when it switched on / off and where the projectile was (local x relative
    to that coil's centre, speed), the current at switch-off, and when / where it reached 0."""
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(PULSE_COLS)
        for p in pulses:
            w.writerow([p.get(k, "") for k in PULSE_COLS])
