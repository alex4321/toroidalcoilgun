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
from .materials import femm_material
from .pair_table import PairTable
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
        "ball": ({"radius": p.radius_mm, "material": femm_material(p.material)} if p.is_sphere else
                 {"radius": p.radius_mm, "length": p.length_mm, "corner": p.corner_radius_mm,
                  "material": femm_material(p.material)})   # a single sphere keeps its old cache key
                | ({"count": p.count, "gap": p.gap_mm} if p.count > 1 else {})
                | ({"spacer": p.spacer_radius_mm} if p.count > 1 and p.spacer_radius_mm else {}),
        "x": [round(-x_max + k * spec.x_step_mm, 6) for k in range(n_x)] + [0.0],
        "i": [round(i_max * k / spec.n_currents, 6) for k in range(spec.n_currents + 1)],
    }


def job_hash(job: dict) -> str:
    return hashlib.sha256(json.dumps(job, sort_keys=True).encode()).hexdigest()[:12]


def settings_stamp() -> dict:
    """What a cached table also depends on besides its job: the FEMM version (the installer
    setup-wine.sh pins) and TABLE_VERSION of the table script, bumped whenever a change to its
    solver precision, mesh or boundary rules alters the numbers."""
    femm = None
    with open(os.path.join(ROOT, "femm", "setup-wine.sh")) as f:
        for line in f:
            if line.startswith("INSTALLER="):
                femm = line.split("=", 1)[1].strip().strip('"')
    version = None
    with open(FEMM_SCRIPT) as f:
        for line in f:
            if line.startswith("TABLE_VERSION"):
                version = int(line.split("=")[1].split("#")[0])
    return {"femm": femm, "table_version": version}


def check_stamp(d: str, log=print) -> None:
    """Warn when a cached table was built with other FEMM settings; a cache from before stamps
    existed adopts the current one. Delete the directory to rebuild."""
    path = os.path.join(d, "stamp.json")
    now = settings_stamp()
    if not os.path.exists(path):
        tmp = f"{path}.{os.getpid()}"           # parallel runs may adopt at once: write atomically
        with open(tmp, "w") as f:
            json.dump(now, f, indent=1)
        os.replace(tmp, path)
        return
    with open(path) as f:
        old = json.load(f)
    if old != now:
        log(f"WARNING: table cache {d} was built with {old}, now {now}; "
            f"delete the directory to rebuild it")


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
    cur = job["group"]["currents"] if "group" in job else [[c] for c in job["i"]]
    n = sum(1 for c in cur if any(c)) * len(job["x"])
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
    check_stamp(d, log)
    return read_table_csv(csv_path)


# -- two-coil (pair) tables --------------------------------------------------------------------
def pair_job(cfg: Config, ct: CoilType, pitch_mm: float) -> dict:
    """FEMM job for two coils of type ct, `pitch_mm` apart along the tube: projectile positions
    from far before coil A up to the midpoint (the rest by mirroring), and current vectors on the
    (σ, s) grid of PairTable, σ up to twice the single-coil table's top current."""
    base = table_job(cfg, ct)
    spec = cfg.table
    dx = spec.x_step_mm
    half = pitch_mm / 2
    n = math.ceil((-base["x"][0] + half) / dx - 1e-9)
    xs = [round(half - (n - k) * dx, 6) for k in range(n + 1)]
    sigma = [round(2 * base["i"][-1] * k / spec.pair_n_sigma, 6) for k in range(spec.pair_n_sigma + 1)]
    share = [round(k / (spec.pair_n_share - 1), 6) for k in range(spec.pair_n_share)]
    currents = [[round(sg * (1 - sh), 6), round(sg * sh, 6)] for sg in sigma for sh in share]
    job = {k: v for k, v in base.items() if k != "i"}
    return job | {"x": xs, "group": {"count": 2, "pitch": pitch_mm, "currents": currents},
                  "grid": {"sigma": sigma, "share": share}}


def _run_chunk(args):
    job, out_dir = args
    return run_femm(job, out_dir, log=lambda *a: None)


def read_pair_csvs(paths: list, job: dict) -> PairTable:
    """Read the chunk CSVs (in x order) of a pair job and mirror the half sweep."""
    sig = np.array(job["grid"]["sigma"])
    sh = np.array(job["grid"]["share"])
    rows = []
    for p in paths:
        with open(p) as f:
            rd = csv.reader(f)
            head = next(rd)
            rows.extend([float(v) for v in r] for r in rd)
    a = np.array(rows)
    nb = len(head) - 6                                  # x, i1, i2, force, flux1, flux2, f1 …
    nx = len(job["x"])
    shape = (nx, len(sig), len(sh))
    if a.shape[0] != nx * len(sig) * len(sh):
        raise RuntimeError(f"pair table: expected {nx * len(sig) * len(sh)} rows, got {a.shape[0]}")
    x = a[:, 0].reshape(shape)[:, 0, 0] / 1000
    F = a[:, 3].reshape(shape)
    la = a[:, 4].reshape(shape)
    lb = a[:, 5].reshape(shape)
    Fb = np.stack([a[:, 6 + k].reshape(shape) for k in range(nb)]) if nb else None
    return PairTable.from_half_sweep(job["group"]["pitch"] / 1000, x, sig, sh, F, la, lb, Fb)


def get_pair_table(cfg: Config, ct: CoilType, pitch_mm: float, cache_dir: str = DEFAULT_CACHE,
                   workers: int | None = None, log=print) -> PairTable:
    """Build (in parallel FEMM instances, one chunk of positions each) or load the pair table."""
    from concurrent.futures import ProcessPoolExecutor
    job = pair_job(cfg, ct, pitch_mm)
    d = os.path.join(cache_dir, "pair-" + job_hash(job))
    done = os.path.join(d, "chunks.json")
    if os.path.exists(done):
        log(f"FEMM: pair table for coil type {ct.name!r} from cache {d}")
        check_stamp(d, log)
        with open(done) as f:
            return read_pair_csvs(json.load(f), job)
    xs = job["x"]
    workers = max(1, min(workers or (os.cpu_count() or 2) - 2, len(xs)))
    bounds = [round(k * len(xs) / workers) for k in range(workers + 1)]
    chunks = [(job | {"x": xs[a:b]}, os.path.join(d, f"chunk{k:02d}"))
              for k, (a, b) in enumerate(zip(bounds, bounds[1:])) if b > a]
    n = len(xs) * sum(1 for c in job["group"]["currents"] if any(c))
    log(f"FEMM: building pair table ({n} solves, {len(chunks)} parallel instances) in {d}")
    t0 = time.time()
    with ProcessPoolExecutor(len(chunks)) as ex:
        paths = list(ex.map(_run_chunk, chunks))
    with open(os.path.join(d, "job.json"), "w") as f:
        json.dump(job, f, indent=1)
    with open(done, "w") as f:
        json.dump(paths, f)
    log(f"FEMM: pair table done in {time.time() - t0:.0f} s")
    check_stamp(d, log)
    return read_pair_csvs(paths, job)


# -- eddy currents in the projectile (AC study) ------------------------------------------------
EDDY_FREQS = [1.0, 100.0, 300.0, 1000.0, 2000.0, 4000.0]


def eddy_job(cfg: Config, ct: CoilType, x_step_mm: float = 2.0) -> dict:
    """AC job: one ball of the projectile (a chain applies it per ball) in coil type ct at a
    coarse grid of positions, the coil carrying a sinusoid of the regulated current's amplitude
    at each of EDDY_FREQS."""
    base = table_job(cfg, ct)
    p = cfg.projectile
    x_max = -base["x"][0]
    n = math.ceil(x_max / x_step_mm - 1e-9)
    i_ref = cfg.electronics.i_limit or base["i"][-1] / 1.25
    ball = {"radius": p.radius_mm, "material": femm_material(p.material)}
    if not p.is_sphere:
        ball |= {"length": p.length_mm, "corner": p.corner_radius_mm}
    return {"coil": base["coil"], "core": base["core"], "ball": ball,
            "x": [round(-n * x_step_mm + k * x_step_mm, 6) for k in range(n)] + [0.0],
            "i": [round(i_ref, 6)], "freqs": EDDY_FREQS}


def read_eddy_csv(path: str) -> dict:
    """{x_mm: [...], f_hz: [...], force[x][f], loss[x][f]} over x ≤ 0 (mirror for x > 0)."""
    rows = []
    with open(path) as f:
        for r in csv.DictReader(f):
            rows.append({k: float(v) for k, v in r.items()})
    xs = sorted({r["x_mm"] for r in rows})
    fs = sorted({r["f_Hz"] for r in rows})
    get = {(r["x_mm"], r["f_Hz"]): r for r in rows}
    return {"x_mm": xs, "f_hz": fs,
            "force": [[get[(x, f)]["force_N"] for f in fs] for x in xs],
            "loss": [[get[(x, f)]["loss_W"] for f in fs] for x in xs]}


def get_eddy_table(cfg: Config, ct: CoilType, cache_dir: str = DEFAULT_CACHE, log=print):
    from .eddy import EddyTable
    job = eddy_job(cfg, ct)
    d = os.path.join(cache_dir, "eddy-" + job_hash(job))
    csv_path = os.path.join(d, "single.csv")
    if not os.path.exists(csv_path):
        run_femm(job, d, log)
    else:
        log(f"FEMM: eddy table for coil type {ct.name!r} from cache {d}")
    check_stamp(d, log)
    return EddyTable.from_sweep(read_eddy_csv(csv_path), job["i"][0])
