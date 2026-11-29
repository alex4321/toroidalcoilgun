"""Pre-coded timing: derive a coil schedule from a position-controlled run, write it into a config.

    python -m coilsim.schedule configs/toy2.json

runs the config with its position windows (on_x_mm / off_x_mm, i.e. ideal sensors), records when
each coil switched, and stores that as controller.schedule (mode "schedule") in the same file.
The schedule is a list of {"t_ms": …, "on": [coil numbers]}: from that time on exactly those coils
are on and every other coil that was on switches off and recuperates.
"""
from __future__ import annotations

import argparse
import copy
import json
import os

from . import config as config_mod
from .api import simulate


def schedule_from_events(events, decimals: int | None = None) -> list[dict]:
    """On/off events → schedule entries; times in ms, unrounded unless `decimals` is given.

    A replayed schedule is open-loop, so any timing difference grows pulse by pulse (with long
    on-windows ~4× per pulse). Even rounding to 1e-12 s shifts the integrator's step pattern
    enough to show after ten pulses, so by default the exact float times are kept: the replay
    then takes the same steps as the run it came from.
    """
    on: set = set()
    out: list[dict] = []
    for e in sorted((e for e in events if e.kind in ("on", "off")), key=lambda e: e.t):
        (on.add if e.kind == "on" else on.discard)(e.coil)
        t_ms = e.t * 1000 if decimals is None else round(e.t * 1000, decimals)
        if out and out[-1]["t_ms"] == t_ms:
            out[-1]["on"] = sorted(on)
        else:
            out.append({"t_ms": t_ms, "on": sorted(on)})
    return out


def planning_mode(cfg_dict: dict) -> str:
    """The switching mode fixed timings are computed with: the config's own if it is one
    ("position" / "planned"), else the one they were derived from, else "position"."""
    ctl = cfg_dict.get("controller", {})
    mode = ctl.get("mode", "position")
    return mode if mode in ("position", "planned") else ctl.get("derived_from") or "position"


def planning_run(cfg_dict: dict, **simulate_kw):
    d = copy.deepcopy(cfg_dict)
    ctl = d.get("controller", {})
    d["controller"] = {"mode": planning_mode(cfg_dict), "planner": ctl.get("planner", {})}
    return simulate(d, None, visualize=False, verbose=False, **simulate_kw)


def derive_schedule(cfg_dict: dict, **simulate_kw) -> list[dict]:
    """Run the config's planning mode (no outputs) and return its switching as a schedule."""
    return schedule_from_events(planning_run(cfg_dict, **simulate_kw).events)


def pulses_from_events(events) -> list[dict]:
    """On/off events → one {coil, on_ms, off_ms} per pulse (exact times). A pulse still on at
    the end of the run ends at the last event."""
    t_end = max((e.t for e in events), default=0.0) * 1000
    on: dict = {}
    out: list[dict] = []
    for e in sorted((e for e in events if e.kind in ("on", "off")), key=lambda e: e.t):
        if e.kind == "on":
            on[e.coil] = e.t * 1000
        elif e.coil in on:
            out.append({"coil": e.coil, "on_ms": on.pop(e.coil), "off_ms": e.t * 1000})
    out += [{"coil": c, "on_ms": t, "off_ms": max(t_end, t + 1e-6)} for c, t in on.items()]
    return sorted(out, key=lambda p: (p["on_ms"], p["coil"]))


def derive_pulses(cfg_dict: dict, **simulate_kw) -> list[dict]:
    """Run the config's planning mode and return every pulse with its own on / off time."""
    return pulses_from_events(planning_run(cfg_dict, **simulate_kw).events)


def write_pulses_csv(path: str, pulses: list[dict]) -> None:
    with open(path, "w") as f:
        f.write("coil,on_ms,off_ms\n")
        for p in pulses:
            f.write(f"{p['coil']},{p['on_ms']!r},{p['off_ms']!r}\n")


def dump_config(d, indent: int = 0) -> str:
    """JSON with one line per coil / schedule entry instead of one line per field."""
    pad = " " * indent
    if isinstance(d, dict):
        items = [f'{pad}  {json.dumps(k)}: {dump_config(v, indent + 2).lstrip()}' for k, v in d.items()]
        return pad + "{\n" + ",\n".join(items) + "\n" + pad + "}"
    if isinstance(d, list) and d and all(isinstance(e, dict) for e in d):
        flat = all(not isinstance(v, (dict, list)) or (isinstance(v, list) and
                   all(not isinstance(x, (dict, list)) for x in v)) for e in d for v in e.values())
        if flat:
            return (pad + "[\n" + ",\n".join(f"{pad}  {json.dumps(e, ensure_ascii=False)}" for e in d)
                    + "\n" + pad + "]")
        return pad + "[\n" + ",\n".join(dump_config(e, indent + 2) for e in d) + "\n" + pad + "]"
    return pad + json.dumps(d, ensure_ascii=False)


def main():
    ap = argparse.ArgumentParser(prog="coilsim.schedule",
                                 description="freeze a config's switching into fixed timings")
    ap.add_argument("config")
    ap.add_argument("--pulses", action="store_true",
                    help="one {coil, on_ms, off_ms} per pulse, in <config>.pulses.csv "
                         "(default: time → set of coils on, inline)")
    ap.add_argument("--dry-run", action="store_true", help="print the schedule, do not write")
    a = ap.parse_args()
    with open(a.config) as f:
        d = json.load(f)
    planner = d.get("controller", {}).get("planner")
    mode = planning_mode(d)
    if a.pulses:
        pulses = derive_pulses(d)
        csv_path = os.path.splitext(a.config)[0] + ".pulses.csv"
        if a.dry_run:
            print(f"{len(pulses)} pulses, first: {pulses[:3]}")
            return
        write_pulses_csv(csv_path, pulses)
        d["controller"] = {"mode": "pulses", "pulses_file": os.path.basename(csv_path),
                           "derived_from": mode} | ({"planner": planner} if planner else {})
        config_mod.from_dict(d, os.path.dirname(os.path.abspath(a.config)))
        with open(a.config, "w") as f:
            f.write(dump_config(d) + "\n")
        print(f"{a.config}: {len(pulses)} pulses → {csv_path}")
        return
    sched = derive_schedule(d)
    d["controller"] = {"mode": "schedule", "schedule": sched} | (
        {"derived_from": mode, "planner": planner} if mode == "planned" else {})
    config_mod.from_dict(d)                       # validate before writing
    if a.dry_run:
        print(dump_config(d["controller"]))
        return
    with open(a.config, "w") as f:
        f.write(dump_config(d) + "\n")
    print(f"{a.config}: wrote {len(sched)} schedule entries")


if __name__ == "__main__":
    main()
