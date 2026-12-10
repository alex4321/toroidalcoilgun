"""Re-run the best timings of a sweep as long shots.

For every (projectile, coil, bus) group of a sweep's results, picks the best fixed-window and the
best `planned` timing (by v_end), rebuilds each config from the sweep spec, runs it for t_max
seconds and prints v(t) and the late acceleration. This produced the 3 s table of the
ring16_timing study (runs/sweeps/ring16_timing/long_3s/).

    .venv/bin/python scripts/timing_long_shots.py configs/sweeps/ring16_timing.json \\
        runs/sweeps/ring16_timing/long_3s/stage3s.json --t-max 3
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
from coilsim.config import load  # noqa: E402
from coilsim.sweep import axis_options, set_path  # noqa: E402

TIMES = (0.25, 0.5, 1.0, 2.0, 3.0)


def build(spec, base, opts, row, t_max):
    d = copy.deepcopy(base)
    for name in spec["grid"]:
        for path, value in opts[name][row[name]].items():
            set_path(d, path, value)
    d["run"].update(t_max_s=t_max, log_dt_s=0.005, log_dt_active_s=0.001)
    return d


def run(args):
    d, row = args
    res = simulate(d, None, visualize=False, verbose=False)
    pts = [(rec["t"], rec["v"]) for rec in res.records]
    at = lambda T: next((v for t, v in pts if t >= T - 1e-9), pts[-1][1])  # noqa: E731
    t_late = pts[-1][0] - 0.3
    t0 = next(t for t, v in pts if t >= t_late)
    s = res.summary
    return {**{k: row[k] for k in ("projectile", "coil", "bus", "timing")},
            "v": {T: at(T) for T in TIMES if T <= pts[-1][0] + 1e-9},
            "late_acc": (pts[-1][1] - at(t_late)) / (pts[-1][0] - t0),
            "laps": s["laps"], "eff": s["efficiency"], "source_J": s["energy_J"]["source"],
            "friction_J": s["energy_J"]["friction"], "uncovered": s["flag_time_s"] / s["t_end_s"],
            "peak_src": s["peaks"]["source_current_a"], "bus_min": s["peaks"]["bus_voltage_min_v"],
            "ledger": s["ledger_error_max"], "pulses": len(res.pulses)}


def main():
    ap = argparse.ArgumentParser(description="Re-run the best timings of a sweep as long shots.")
    ap.add_argument("sweep", help="sweep spec, e.g. configs/sweeps/ring16_timing.json")
    ap.add_argument("out", help="JSON file for the rows")
    ap.add_argument("--results", help="sweep results.json (default: runs/sweeps/<name>/)")
    ap.add_argument("--t-max", type=float, default=3.0)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    a = ap.parse_args()
    with open(a.sweep) as f:
        spec = json.load(f)
    base_path = spec["base"] if os.path.isabs(spec["base"]) else os.path.join(ROOT, spec["base"])
    with open(base_path) as f:
        base = json.load(f)
    name = spec.get("name") or os.path.splitext(os.path.basename(a.sweep))[0]
    with open(a.results or os.path.join(ROOT, "runs", "sweeps", name, "results.json")) as f:
        rows = json.load(f)
    opts = {g: dict(axis_options(g, o)) for g, o in spec["grid"].items()}
    load(build(spec, base, opts, rows[0], a.t_max))         # fail early on a bad spec
    groups = sorted({(r["projectile"], r["coil"], r["bus"]) for r in rows})
    picks = []
    for g in groups:
        for kind in ("fixed", "planned"):
            cand = [r for r in rows if r["valid"] and (r["projectile"], r["coil"], r["bus"]) == g
                    and r["timing"].startswith(kind)]
            if cand:
                picks.append(max(cand, key=lambda r: r["v_end"]))
    print(len(picks), f"runs of {a.t_max:g} s", flush=True)
    with ProcessPoolExecutor(a.workers) as ex:
        out = list(ex.map(run, [(build(spec, base, opts, r, a.t_max), r) for r in picks]))
    with open(a.out, "w") as f:
        json.dump(out, f, indent=1)
    for o in out:
        v = o["v"]
        print(f"{o['projectile']:6s} | {o['coil']:34s} | {o['bus']} | {o['timing'][:48]:48s} | "
              + " ".join(f"{x:5.1f}" for x in v.values())
              + f" | late {o['late_acc']:+6.2f} m/s² | eff {100 * o['eff']:.1f} % | "
                f"uncov {100 * o['uncovered']:.0f} % | src {o['peak_src']:.0f} A")


if __name__ == "__main__":
    main()
