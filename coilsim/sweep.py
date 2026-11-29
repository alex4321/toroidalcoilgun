"""Grid search: run every combination of parameter options on top of a base config.

    python -m coilsim.sweep configs/sweeps/ring16_chain3.json [--top 15] [--workers 14]

Sweep spec (JSON):

    {
      "name": "ring16_chain3",
      "base": "configs/ring16_chain3.json",
      "objective": "v_end",                         # summary key to maximise
      "constraints": {"bus_min_v": {"min": 18},     # runs breaking one are ranked after all
                      "coupled_frac": {"max": 0.15}},  # valid ones (column "valid")
      "grid": {
        "electronics.i_limit": [10, 20, 40],        # path → plain values
        "coil": [                                   # named axis → linked settings
          {"label": "1.0 mm", "coil_types.0.wire.d_cu_mm": 1.0, "coil_types.0.wire.d_ins_mm": 1.06},
          {"label": "0.8 mm", "coil_types.0.wire.d_cu_mm": 0.8, "coil_types.0.wire.d_ins_mm": 0.86}
        ],
        "coils.*.on_x_mm": [-20, -42.6, -65]        # "*" = every element of a list
      }
    }

Paths are dot-separated; integers index lists. Every combination of the axes is one run.
The coil tables they need are built first, in parallel FEMM instances, then the runs go in
parallel processes (no plots). Results: <out>/results.csv and results.json, ranked; the best
combination is written as a runnable config to <out>/best.json.
"""
from __future__ import annotations

import argparse
import copy
import csv
import itertools
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor

from . import config as config_mod
from .api import simulate
from .femm_tables import get_pair_table, get_table, job_hash, pair_job, table_job
from .ring import common_pitch
from .schedule import dump_config

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def set_path(d, path: str, value) -> None:
    """Set d[a][b]… for path "a.b…"; integer parts index lists, "*" means every element."""
    keys = path.split(".")
    targets = [d]
    for k in keys[:-1]:
        nxt = []
        for t in targets:
            if k == "*":
                nxt.extend(t)
            else:
                nxt.append(t[int(k)] if isinstance(t, list) else t[k])
        targets = nxt
    last = keys[-1]
    for t in targets:
        if last == "*":
            for i in range(len(t)):
                t[i] = copy.deepcopy(value)
        elif isinstance(t, list):
            t[int(last)] = copy.deepcopy(value)
        else:
            t[last] = copy.deepcopy(value)


def axis_options(name: str, options: list) -> list[tuple[str, dict]]:
    """An axis → [(label, {path: value})]."""
    out = []
    for o in options:
        if isinstance(o, dict):
            o = dict(o)
            label = str(o.pop("label", ", ".join(f"{k}={v}" for k, v in o.items())))
            out.append((label, o))
        else:
            out.append((f"{o:g}" if isinstance(o, float) else str(o), {name: o}))
    return out


def expand(spec: dict, base: dict) -> list[tuple[dict, dict]]:
    """All combinations → [(labels {axis: label}, config dict)]."""
    axes = list(spec["grid"].items())
    choices = [axis_options(name, opts) for name, opts in axes]
    runs = []
    for k, combo in enumerate(itertools.product(*choices)):
        d = copy.deepcopy(base)
        labels = {}
        for (name, _), (label, sets) in zip(axes, combo):
            labels[name] = label
            for path, value in sets.items():
                set_path(d, path, value)
        d["name"] = f"{spec.get('name', base['name'])}_{k:04d}"
        runs.append((labels, d))
    return runs


def check_constraints(row: dict, constraints: dict) -> bool:
    """{"key": {"min": a, "max": b}} on result columns; a missing key fails."""
    for key, lim in constraints.items():
        v = row.get(key)
        if v is None or ("min" in lim and v < lim["min"]) or ("max" in lim and v > lim["max"]):
            return False
    return True


def _build_table(args):
    d, type_name = args
    cfg = config_mod.load(d)
    get_table(cfg, cfg.coil_types[type_name], log=lambda *a: None)
    return type_name


def build_tables(runs, workers: int, log=print) -> None:
    """Build every distinct coil table the runs need (cached ones are skipped), in parallel."""
    jobs, seen = [], set()
    for _, d in runs:
        try:
            cfg = config_mod.load(d)
        except ValueError:
            continue                                  # reported when the run is attempted
        for name in {c.type for c in cfg.coils}:
            h = job_hash(table_job(cfg, cfg.coil_types[name]))
            if h not in seen:
                seen.add(h)
                jobs.append((d, name))
    if not jobs:
        return
    log(f"sweep: {len(jobs)} distinct coil table(s) to check / build")
    t0 = time.time()
    with ProcessPoolExecutor(min(workers, len(jobs))) as ex:
        list(ex.map(_build_table, jobs))
    # pair tables: one at a time here, each split across parallel FEMM instances itself
    seen_pairs = set()
    for _, d in runs:
        try:
            cfg = config_mod.load(d)
        except ValueError:
            continue
        pitch = common_pitch(cfg)
        if cfg.table.coupling != "pair" or pitch is None:
            continue
        for name in {c.type for c in cfg.coils}:
            h = job_hash(pair_job(cfg, cfg.coil_types[name], pitch * 1000))
            if h not in seen_pairs:
                seen_pairs.add(h)
                get_pair_table(cfg, cfg.coil_types[name], pitch * 1000, workers=workers, log=log)
    log(f"sweep: tables ready in {time.time() - t0:.0f} s")


def _run_one(args):
    labels, d, tables = args
    row = dict(labels)
    try:
        s = simulate(d, None, visualize=False, verbose=False, tables=tables).summary
    except Exception as e:                         # invalid geometry, numerical trouble …
        return row | {"error": f"{type(e).__name__}: {e}"}
    pk = s["peaks"]
    return row | {
        "v_end": s["v_end"], "efficiency": s["efficiency"] or 0.0,
        "ke_J": s["ke_translational_J"], "source_J": s["energy_J"]["source"],
        "outcome": s["outcome"], "laps": s["laps"], "t_end_s": s["t_end_s"],
        "coil_on_fraction": s["coil_on_fraction"], "coupled_s": s["flag_time_s"],
        "pair_s": s["pair_time_s"],
        "coupled_frac": s["flag_time_s"] / s["t_end_s"] if s["t_end_s"] else 0.0,
        "chain_apart_s": s.get("chain_tension_time_s", 0.0),
        "peak_coil_a": pk["coil_current_a"], "peak_source_a": pk["source_current_a"],
        "bus_min_v": pk["bus_voltage_min_v"], "bus_max_v": pk["bus_voltage_v"],
        "coil_temp_c": pk["coil_temp_c"], "ratings_exceeded": ",".join(s["ratings_exceeded"]),
        "error": "",
    }


def run_sweep(spec: dict, out_dir: str | None = None, workers: int | None = None,
              tables=None, log=print) -> list[dict]:
    """Run the sweep; returns rows ranked by the objective (best first)."""
    base_path = spec["base"]
    if not os.path.isabs(base_path):
        base_path = os.path.join(ROOT, base_path)
    with open(base_path) as f:
        base = json.load(f)
    runs = expand(spec, base)
    workers = workers or spec.get("workers") or max(1, (os.cpu_count() or 2) - 2)
    log(f"sweep {spec.get('name', base['name'])}: {len(runs)} runs, {workers} workers")
    if tables is None:
        build_tables(runs, workers, log)
    t0 = time.time()
    args = [(labels, d, tables) for labels, d in runs]
    if workers == 1:
        rows = [_run_one(a) for a in args]
    else:
        with ProcessPoolExecutor(workers) as ex:
            rows = list(ex.map(_run_one, args, chunksize=1))
    log(f"sweep: runs done in {time.time() - t0:.0f} s")
    for row, (_, d) in zip(rows, runs):
        row["_config"] = d
    obj = spec.get("objective", "v_end")
    for row in rows:
        row["valid"] = not row.get("error") and check_constraints(row, spec.get("constraints", {}))
    rows.sort(key=lambda r: (r["valid"], r.get("error") == "", r.get(obj, float("-inf"))),
              reverse=True)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        cols = list(spec["grid"]) + [k for k in rows[0] if k not in spec["grid"] and k != "_config"]
        with open(os.path.join(out_dir, "results.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
        with open(os.path.join(out_dir, "results.json"), "w") as f:
            json.dump([{k: v for k, v in r.items() if k != "_config"} for r in rows], f, indent=1)
        best = next((r for r in rows if r["valid"]), None)
        if best:
            d: dict = copy.deepcopy(best["_config"])
            d["name"] = f"{spec.get('name', base['name'])}_best"
            d["_comment"] = ("Best of the sweep " + spec.get("name", "") + " by " + obj + ": "
                             + "; ".join(f"{k} = {best[k]}" for k in spec["grid"]))
            with open(os.path.join(out_dir, "best.json"), "w") as f:
                f.write(dump_config(d) + "\n")
    return rows


def format_table(rows: list[dict], axes: list[str], top: int) -> str:
    head = axes + ["valid", "v_end", "eff %", "KE J", "coil on", "coupled %", "apart ms",
                   "peak src A", "bus min V", "error"]
    lines = [" | ".join(head)]
    for r in rows[:top]:
        if r.get("error"):
            lines.append(" | ".join([str(r.get(a, "")) for a in axes] + [""] * 9 + [r["error"][:60]]))
            continue
        lines.append(" | ".join(
            [str(r[a]) for a in axes]
            + ["yes" if r["valid"] else "no", f"{r['v_end']:.2f}", f"{100 * r['efficiency']:.2f}",
               f"{r['ke_J']:.3f}", f"{100 * r['coil_on_fraction']:.0f} %",
               f"{100 * r['coupled_frac']:.0f}", f"{1000 * r['chain_apart_s']:.0f}",
               f"{r['peak_source_a']:.1f}", f"{r['bus_min_v']:.1f}", ""]))
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(prog="coilsim.sweep", description="grid search over a base config")
    ap.add_argument("spec")
    ap.add_argument("--out", help="output directory (default runs/sweeps/<name>)")
    ap.add_argument("--workers", type=int)
    ap.add_argument("--top", type=int, default=15)
    a = ap.parse_args()
    with open(a.spec) as f:
        spec = json.load(f)
    out = a.out or os.path.join("runs", "sweeps", spec.get("name", "sweep"))
    rows = run_sweep(spec, out, a.workers)
    print(format_table(rows, list(spec["grid"]), a.top))
    print(f"→ {out}/results.csv, best config {out}/best.json")


if __name__ == "__main__":
    main()
