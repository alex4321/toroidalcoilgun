"""Horizontal vs vertical ring: how much does gravity disturb the timing?

For each config, three runs of t_max seconds:
  H        the config as is (horizontal ring);
  V        the same controller on a vertical ring, its lowest point at the start position
           (where a ball at rest would sit): ideal position sensing, so this shows how far the
           pulse *times* move;
  V-replay H's pulse times, frozen, replayed on the vertical ring: fixed open-loop timing.
Writes one JSON row per config and prints a table.

    .venv/bin/python scripts/gravity_twins.py runs/gravity_twins.json configs/ring16_ball_48v.json ...
"""
import argparse
import copy
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from coilsim.api import simulate  # noqa: E402

TIMES = (0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 3.0)


def vertical(d):
    d = copy.deepcopy(d)
    d["ring"].update(orientation="vertical", bottom_deg=d["start"].get("angle_deg", 0.0))
    return d


def shot(d):
    r = simulate(d, None, visualize=False, verbose=False)
    pts = [(rec["t"], rec["v"]) for rec in r.records]
    at = lambda T: next((v for t, v in pts if t >= T - 1e-9), None)  # noqa: E731
    return {"v": {T: at(T) for T in TIMES if T <= d["run"]["t_max_s"] + 1e-9},
            "v_end": r.summary["v_end"], "outcome": r.summary["outcome"],
            "laps": r.summary["laps"], "pulses": r.pulses, "t_end": r.summary["t_end_s"]}


def frozen(pulses, t_end):
    return [{"coil": p["coil"], "on_ms": p["on_ms"], "off_ms": p.get("off_ms", t_end * 1000)}
            for p in pulses if p.get("off_ms", t_end * 1000) > p["on_ms"]]


def shifts(a, b, laps):
    """Pulse-time shift b − a (ms) for the same (coil, lap), over the first `laps` laps."""
    def once(ps):                    # (coil, lap) keys with exactly one pulse (PWM-free match)
        seen = {}
        for p in ps:
            seen.setdefault((p["coil"], p["lap"]), []).append(p)
        return {k: v[0] for k, v in seen.items() if len(v) == 1}
    ia, ib = once(a), once(b)
    out = [ib[k]["on_ms"] - ia[k]["on_ms"] for k in ib if k[1] <= laps and k in ia]
    return max(map(abs, out), default=None)


def twins(args):
    path, t_max = args
    with open(path) as f:
        d = json.load(f)
    d["run"]["t_max_s"] = t_max
    d["ring"]["exit_after_laps"] = 100000
    h = shot(d)
    v = shot(vertical(d))
    rp = vertical(d)
    rp["controller"] = {"mode": "pulses", "pulses": frozen(h["pulses"], h["t_end"]),
                        "derived_from": d.get("controller", {}).get("mode", "position")}
    r = shot(rp)
    return {"config": d["name"], "t_max": t_max,
            "H": {k: h[k] for k in ("v", "v_end", "laps")},
            "V": {k: v[k] for k in ("v", "v_end", "laps")} | {
                "dt_on_max_ms": {n: shifts(h["pulses"], v["pulses"], n) for n in (1, 3, 10, 10 ** 6)}},
            "V_replay": {k: r[k] for k in ("v", "v_end", "laps", "outcome")}}


def main():
    ap = argparse.ArgumentParser(description="Horizontal vs vertical ring twin runs.")
    ap.add_argument("out")
    ap.add_argument("configs", nargs="+")
    ap.add_argument("--t-max", type=float, default=1.0)
    a = ap.parse_args()
    with ProcessPoolExecutor(len(a.configs)) as ex:
        rows = list(ex.map(twins, [(c, a.t_max) for c in a.configs]))
    with open(a.out, "w") as f:
        json.dump(rows, f, indent=1)
    for row in rows:
        print(f"\n{row['config']} ({row['t_max']:g} s); v at " + " / ".join(
            f"{T:g}" for T in row["H"]["v"]) + " s")
        for k in ("H", "V", "V_replay"):
            v = row[k]["v"]
            print(f"  {k:9s} " + " ".join("  —  " if x is None else f"{x:5.1f}" for x in v.values())
                  + f"  | {row[k]['laps']} laps" + (f", {row[k]['outcome']}" if k == "V_replay" else ""))
        s = row["V"]["dt_on_max_ms"]
        print("  pulse-time shift V − H, max |Δt_on|: " + ", ".join(
            f"laps ≤ {n if n < 10 ** 6 else 'all'}: " + ("—" if x is None else f"{x:.2f} ms")
            for n, x in s.items()))


if __name__ == "__main__":
    main()
