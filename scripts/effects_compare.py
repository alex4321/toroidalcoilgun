"""Re-run every config under the physics added for open-questions P1/P2 (and report P7):

    base     as configured (1018 steel ball, open-air drag, no eddy currents)
    column   sealed ring: the ball drives the air column (tube.air_model = "column")
    eddy     eddy currents in the 1018 ball (AC FEMM tables)
    52100    hardened bearing steel instead of 1018 (its own FEMM tables), no eddy
    all      52100 + eddy currents + sealed air column

    .venv/bin/python scripts/effects_compare.py OUT_DIR [--workers N] [--t-max S] [configs …]

Writes OUT_DIR/results.json and OUT_DIR/table.md. Tables must exist (scripts/build_tables.py
--material … --eddy) or FEMM builds them on the way.
"""
import argparse
import copy
import glob
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from coilsim.api import simulate  # noqa: E402

HARD = "52100 hardened (approx)"
VARIANTS = {
    "base": {},
    "column": {"tube": {"air_model": "column"}},
    "eddy": {"projectile": {"eddy_currents": True}},
    "52100": {"projectile": {"material": HARD}},
    "all": {"projectile": {"material": HARD, "eddy_currents": True},
            "tube": {"air_model": "column"}},
}


def one(args):
    path, var, t_max, mode = args
    d = json.load(open(path))
    if mode == "position" and d.get("controller", {}).get("mode", "position") != "position":
        d["controller"] = {"mode": "position"}         # the coils' own windows: ideal sensors
    for sec, kv in VARIANTS[var].items():
        d[sec] = d[sec] | kv
    if t_max:
        d.setdefault("run", {})["t_max_s"] = min(d.get("run", {}).get("t_max_s", t_max), t_max)
    d["name"] = f"{d['name']}:{var}"
    os.chdir(os.path.dirname(os.path.abspath(path)))      # relative pulses files
    try:
        s = simulate(d, None, visualize=False, verbose=False).summary
    except Exception as e:                                 # noqa: BLE001
        return os.path.basename(path)[:-5], var, {"error": repr(e)}
    E = s["energy_J"]
    return os.path.basename(path)[:-5], var, {
        "v_end": s["v_end"], "v_max": s["v_max"], "t_end_s": s["t_end_s"], "laps": s["laps"],
        "outcome": s["outcome"], "source_J": E["source"], "eddy_J": E["eddy"],
        "drag_J": E["drag"], "friction_J": E["friction"], "mech_work_J": E["mech_work"],
        "ledger": s["ledger_error_max"], "flag_time_s": s["flag_time_s"],
        "coupling_error": s["coupling_error"], "efficiency": s["efficiency"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("configs", nargs="*")
    ap.add_argument("--workers", type=int, default=(os.cpu_count() or 2) - 2)
    ap.add_argument("--t-max", type=float)
    ap.add_argument("--variants", default=",".join(VARIANTS))
    ap.add_argument("--mode", choices=["as-is", "position"], default="as-is",
                    help="position: run fixed-timing configs on their position windows instead")
    a = ap.parse_args()
    paths = [os.path.abspath(p) for p in (a.configs or sorted(glob.glob(os.path.join(ROOT, "configs", "*.json"))))]
    jobs = [(p, v, a.t_max, a.mode) for p in paths for v in a.variants.split(",")]
    # the slow ones first
    jobs.sort(key=lambda j: -json.load(open(j[0])).get("run", {}).get("t_max_s", 1.0))
    os.makedirs(a.out, exist_ok=True)
    res = {}
    with ProcessPoolExecutor(a.workers) as ex:
        for name, var, r in ex.map(one, jobs):
            res.setdefault(name, {})[var] = r
            print(name, var, r.get("v_end", r.get("error")), flush=True)
            json.dump(res, open(os.path.join(a.out, "results.json"), "w"), indent=1)
    write_table(res, a.out, a.variants.split(","))


def write_table(res, out, variants):
    lines = ["| config | t | " + " | ".join(f"v {v}" for v in variants)
             + " | Δ all | eddy J (all) | P7 Δv (base) |",
             "|---|---|" + "---|" * (len(variants) + 3)]
    for name in sorted(res):
        r = res[name]
        b = r.get("base", {})
        cells = []
        for v in variants:
            x = r.get(v, {})
            cells.append(f"{x['v_end']:.2f}" if "v_end" in x else "err")
        al = r.get("all", {})
        d_all = (f"{100 * (al['v_end'] / b['v_end'] - 1):+.0f} %"
                 if "v_end" in al and b.get("v_end") else "–")
        ce = b.get("coupling_error")
        p7 = (f"±{abs(b['v_end']) * ce['work_J'] / max(b['mech_work_J'], 1e-12):.2f}"
              if ce else "–")
        lines.append(f"| {name} | {b.get('t_end_s', 0):.2f} s | " + " | ".join(cells)
                     + f" | {d_all} | {al.get('eddy_J', 0):.2f} | {p7} |")
    open(os.path.join(out, "table.md"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
