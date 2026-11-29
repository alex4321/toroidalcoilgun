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


def derive_schedule(cfg_dict: dict, **simulate_kw) -> list[dict]:
    """Run the config in position mode (no outputs) and return its switching as a schedule."""
    d = copy.deepcopy(cfg_dict)
    d["controller"] = {"mode": "position"}
    res = simulate(d, None, visualize=False, verbose=False, **simulate_kw)
    return schedule_from_events(res.events)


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
                                 description="derive a coil schedule from a position-controlled run")
    ap.add_argument("config")
    ap.add_argument("--dry-run", action="store_true", help="print the schedule, do not write")
    a = ap.parse_args()
    with open(a.config) as f:
        d = json.load(f)
    sched = derive_schedule(d)
    d["controller"] = {"mode": "schedule", "schedule": sched}
    config_mod.from_dict(d)                       # validate before writing
    if a.dry_run:
        print(dump_config(d["controller"]))
        return
    with open(a.config, "w") as f:
        f.write(dump_config(d) + "\n")
    print(f"{a.config}: wrote {len(sched)} schedule entries")


if __name__ == "__main__":
    main()
