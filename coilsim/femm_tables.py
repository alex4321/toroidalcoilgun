"""Build (via FEMM) or load (from cache) the force / flux-linkage table of a coil type.

The table depends only on the coil type, the projectile and the sweep settings, so it is cached
under data/tables/<hash>/ and reused by every run and every coil instance of that type.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import subprocess
import time

import numpy as np

from .config import Config, CoilType
from .table import CoilTable
from .winding import winding

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CACHE = os.path.join(ROOT, "data", "tables")
FEMM_RUNNER = os.path.join(ROOT, "femm", "run-py.py")
FEMM_SCRIPT = os.path.join(ROOT, "femm", "coil_table.py")


def table_job(cfg: Config, ct: CoilType) -> dict:
    """The FEMM job for one coil type: geometry, turns and the (x ≤ 0, i) sweep. Lengths in mm."""
    w = winding(ct)
    spec = cfg.table
    oc = ct.outer_core
    core = {"material": oc.material, "r_in": oc.r_in_mm, "r_out": oc.r_out_mm,
            "length": oc.length_mm, "cap": oc.cap_mm} if oc else None
    half = max(ct.length_mm, ct.outer_core.length_mm if ct.outer_core else 0) / 2
    r_out = ct.outer_core.r_out_mm if ct.outer_core else ct.r_out_mm
    p = cfg.projectile
    x_max = spec.x_max_mm or half + 3 * r_out + (p.chain_length_mm / 2 - p.radius_mm)
    n_x = math.ceil(x_max / spec.x_step_mm - 1e-9)    # whole steps, so the grid stays uniform
    x_max = n_x * spec.x_step_mm
    i_max = spec.i_max or 1.25 * cfg.electronics.v_oc / w.resistance
    return {
        "coil": {"r_in": ct.r_in_mm, "r_out": ct.r_out_mm, "length": ct.length_mm,
                 "turns": w.turns, "wire_d": ct.wire.d_cu_mm},
        "core": core,
        "ball": ({"radius": p.radius_mm, "material": p.material} if p.is_sphere else
                 {"radius": p.radius_mm, "length": p.length_mm, "corner": p.corner_radius_mm,
                  "material": p.material})          # a single sphere keeps its old cache key
                | ({"count": p.count, "gap": p.gap_mm} if p.count > 1 else {})
                | ({"spacer": p.spacer_radius_mm} if p.count > 1 and p.spacer_radius_mm else {}),
        "x": [round(-x_max + k * spec.x_step_mm, 6) for k in range(n_x)] + [0.0],
        "i": [round(i_max * k / spec.n_currents, 6) for k in range(spec.n_currents + 1)],
    }


def job_hash(job: dict) -> str:
    return hashlib.sha256(json.dumps(job, sort_keys=True).encode()).hexdigest()[:12]


def read_table_csv(path: str) -> CoilTable:
    """Read the FEMM sweep CSV (x_mm, i_A, force_N, flux_Wb [, f1_N …] over x ≤ 0) and mirror it."""
    with open(path) as f:
        rd = csv.DictReader(f)
        balls = sorted((c for c in rd.fieldnames if c.startswith("f") and c.endswith("_N")
                        and c[1:-2].isdigit()), key=lambda c: int(c[1:-2]))
        rows = [(float(r["x_mm"]), float(r["i_A"]), float(r["force_N"]), float(r["flux_Wb"]),
                 [float(r[c]) for c in balls]) for r in rd]
    xs = sorted({r[0] for r in rows})
    cs = sorted({r[1] for r in rows})
    F = np.zeros((len(xs), len(cs)))
    lam = np.zeros_like(F)
    Fb = np.zeros((len(balls), len(xs), len(cs)))
    ix = {x: k for k, x in enumerate(xs)}
    jc = {c: k for k, c in enumerate(cs)}
    for x, c, fz, fl, fb in rows:
        F[ix[x], jc[c]] = fz
        lam[ix[x], jc[c]] = fl
        for k, v in enumerate(fb):
            Fb[k, ix[x], jc[c]] = v
    return CoilTable.from_half_sweep(np.array(xs) / 1000, cs, F, lam, Fb if balls else None)


def run_femm(job: dict, out_dir: str, log=print) -> str:
    """Run the FEMM sweep for a job; returns the CSV path."""
    os.makedirs(out_dir, exist_ok=True)
    csv_path = os.path.join(out_dir, "single.csv")
    job_path = os.path.join(out_dir, "job.json")
    with open(job_path, "w") as f:
        json.dump(job | {"out": csv_path}, f, indent=1)
    n = sum(1 for c in job["i"] if c) * len(job["x"])
    log(f"FEMM: building table ({n} solves) in {out_dir}")
    t0 = time.time()
    # each FEMM instance opens an IPC port: a per-process one lets tables build in parallel
    port = str(49000 + os.getpid() % 10000)
    proc = subprocess.run([FEMM_RUNNER, "-p", port, FEMM_SCRIPT, job_path],
                          capture_output=True, text=True)
    out = proc.stdout + proc.stderr
    with open(os.path.join(out_dir, "femm.log"), "w") as f:
        f.write(out)
    if proc.returncode != 0 or not os.path.exists(csv_path):
        tail = "\n".join(l for l in out.splitlines() if "fixme" not in l)[-2000:]
        raise RuntimeError(f"FEMM table build failed (exit {proc.returncode}):\n{tail}")
    log(f"FEMM: done in {time.time() - t0:.0f} s")
    return csv_path


def get_table(cfg: Config, ct: CoilType, cache_dir: str = DEFAULT_CACHE, log=print) -> CoilTable:
    job = table_job(cfg, ct)
    d = os.path.join(cache_dir, job_hash(job))
    csv_path = os.path.join(d, "single.csv")
    if not os.path.exists(csv_path):
        run_femm(job, d, log)
    else:
        log(f"FEMM: table for coil type {ct.name!r} from cache {d}")
    return read_table_csv(csv_path)
