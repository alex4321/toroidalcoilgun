"""Homing study (open-questions H3): does one walk of the coils round the ring bring the
projectile to the same state, wherever it rested?

For each start position (every coil centre and every midpoint, or --starts), run the config with
controller.homing ending on coil 1 and report where the walk left the projectile (offset from
coil 1's centre, speed). Then two shots follow from that hand-off:

  sensors   the config's own position-based controller (ideal sensors)
  replay    fixed timings: the pulses of a reference shot that started at rest exactly at
            coil 1's centre, shifted by the homing time — what a sensorless gun would do

    .venv/bin/python scripts/homing_study.py CONFIG OUT_DIR [--step-ms 300] [--hold-ms 500]
        [--settle-ms 0] [--shot-s 1.0] [--starts deg,deg,…] [--workers N]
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


def v_at(records, t):
    best = min(records, key=lambda r: abs(r["t"] - t))
    return best["v"]


def run(d):
    r = simulate(d, None, visualize=False, verbose=False)
    return r


def job(args):
    base, ang, a, ref_pulses, kind = args
    d = copy.deepcopy(base)
    n = len(d["coils"])
    t_home = (n * a.step_ms + a.hold_ms + a.settle_ms) / 1000
    d["start"] = {"angle_deg": ang, "v": 0.0}
    d["controller"]["homing"] = {"coil": 1, "step_ms": a.step_ms, "hold_ms": a.hold_ms,
                                 "settle_ms": a.settle_ms}
    if kind == "replay":
        d["controller"] = {"mode": "pulses", "pulses": ref_pulses,
                           "homing": d["controller"]["homing"]}
    d["run"]["t_max_s"] = t_home + a.shot_s
    d["ring"]["exit_after_laps"] = 10 ** 6
    r = run(d)
    h = r.summary["homing"] or {}
    t0 = h.get("t_s", t_home)
    return ang, kind, {"x_mm": h.get("x_mm"), "v_handoff": h.get("v"),
                       "v_half": v_at(r.records, t0 + a.shot_s / 2),
                       "v_end": r.summary["v_end"], "outcome": r.summary["outcome"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("out")
    ap.add_argument("--step-ms", type=float, default=300.0)
    ap.add_argument("--hold-ms", type=float, default=500.0)
    ap.add_argument("--settle-ms", type=float, default=0.0)
    ap.add_argument("--shot-s", type=float, default=1.0)
    ap.add_argument("--starts")
    ap.add_argument("--workers", type=int, default=(os.cpu_count() or 2) - 2)
    a = ap.parse_args()
    base = json.load(open(a.config))
    angles = [c["angle_deg"] for c in base["coils"]]
    if a.starts:
        starts = [float(v) for v in a.starts.split(",")]
    else:
        mids = [(x + y) / 2 for x, y in zip(angles, angles[1:])]
        starts = sorted(angles + mids)
    # reference: at rest exactly at coil 1's centre, the config's controller, no homing
    ref = copy.deepcopy(base)
    ref["start"] = {"angle_deg": angles[0], "v": 0.0}
    ref["run"]["t_max_s"] = a.shot_s
    ref["ring"]["exit_after_laps"] = 10 ** 6
    rr = run(ref)
    pulses = [{"coil": p["coil"], "on_ms": p["on_ms"], "off_ms": p["off_ms"]}
              for p in rr.pulses if "off_ms" in p]
    ref_row = {"v_half": v_at(rr.records, a.shot_s / 2), "v_end": rr.summary["v_end"],
               "pulses": len(pulses)}
    # nominal: the config's own start, no homing
    nom = copy.deepcopy(base)
    nom["run"]["t_max_s"] = a.shot_s
    nom["ring"]["exit_after_laps"] = 10 ** 6
    nr = run(nom)
    nom_row = {"angle_deg": base["start"]["angle_deg"], "v_half": v_at(nr.records, a.shot_s / 2),
               "v_end": nr.summary["v_end"]}
    jobs = [(base, ang, a, pulses, kind) for ang in starts for kind in ("sensors", "replay")]
    res = {}
    with ProcessPoolExecutor(min(a.workers, len(jobs))) as ex:
        for ang, kind, r in ex.map(job, jobs):
            res.setdefault(ang, {})[kind] = r
            print(ang, kind, r, flush=True)
    os.makedirs(a.out, exist_ok=True)
    out = {"config": os.path.basename(a.config), "homing": {"coil": 1, "step_ms": a.step_ms,
           "hold_ms": a.hold_ms, "settle_ms": a.settle_ms}, "shot_s": a.shot_s,
           "reference_at_coil1": ref_row, "nominal_start": nom_row,
           "runs": {str(k): v for k, v in sorted(res.items())}}
    json.dump(out, open(os.path.join(a.out, "homing.json"), "w"), indent=1)
    lines = [f"{out['config']}: homing step {a.step_ms:g} ms, hold {a.hold_ms:g} ms, "
             f"settle {a.settle_ms:g} ms; shot {a.shot_s:g} s after hand-off",
             f"nominal start {nom_row['angle_deg']:g}° (no homing): v {nom_row['v_half']:.2f} / "
             f"{nom_row['v_end']:.2f} m/s; reference at rest on coil 1: v {ref_row['v_half']:.2f}"
             f" / {ref_row['v_end']:.2f} m/s ({ref_row['pulses']} pulses)",
             "",
             "| start | hand-off x (mm) | hand-off v (m/s) | sensors v half / end | replay v half / end |",
             "|---|---|---|---|---|"]
    for ang, r in sorted(res.items()):
        s, p = r["sensors"], r["replay"]
        lines.append(f"| {ang:g}° | {s['x_mm']:+.2f} | {s['v_handoff']:+.3f} | "
                     f"{s['v_half']:.2f} / {s['v_end']:.2f} | {p['v_half']:.2f} / {p['v_end']:.2f} |")
    open(os.path.join(a.out, "table.md"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
