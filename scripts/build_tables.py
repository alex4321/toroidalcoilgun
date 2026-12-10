"""Build (or confirm cached) the FEMM tables every config needs, optionally for another
projectile material and with the eddy-current (AC) tables.

    .venv/bin/python scripts/build_tables.py [--material NAME] [--eddy] [--workers N] [configs …]

Single-coil tables build in parallel FEMM instances; pair tables use all workers each.
"""
import argparse
import glob
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from coilsim import config  # noqa: E402
from coilsim.femm_tables import get_eddy_table, get_pair_table, get_table  # noqa: E402
from coilsim.ring import common_pitch  # noqa: E402


def load(path, material):
    d = json.load(open(path))
    if material:
        d["projectile"]["material"] = material
    return config.load(d)


def used_types(cfg):
    return [cfg.coil_types[n] for n in sorted({c.type for c in cfg.coils})]


def single(args):
    path, material, eddy = args
    cfg = load(path, material)
    quiet = lambda *a: None  # noqa: E731
    for ct in used_types(cfg):
        get_table(cfg, ct, log=quiet)
        if eddy:
            get_eddy_table(cfg, ct, log=quiet)
    return os.path.basename(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("configs", nargs="*")
    ap.add_argument("--material")
    ap.add_argument("--eddy", action="store_true")
    ap.add_argument("--workers", type=int, default=(os.cpu_count() or 2) - 2)
    a = ap.parse_args()
    paths = a.configs or sorted(glob.glob(os.path.join(ROOT, "configs", "*.json")))
    # one job per distinct table set (configs sharing tables would race on the same cache dir)
    seen, jobs = set(), []
    from coilsim.femm_tables import table_job, job_hash
    for p in paths:
        cfg = load(p, a.material)
        key = tuple(job_hash(table_job(cfg, ct)) for ct in used_types(cfg))
        if key not in seen:
            seen.add(key)
            jobs.append((p, a.material, a.eddy))
    with ProcessPoolExecutor(max(1, a.workers)) as ex:
        for name in ex.map(single, jobs):
            print("single tables ready:", name, flush=True)
    done = set()
    for p in paths:
        cfg = load(p, a.material)
        pitch = common_pitch(cfg)
        if cfg.table.coupling != "pair" or pitch is None:
            continue
        for ct in used_types(cfg):
            from coilsim.femm_tables import pair_job
            h = job_hash(pair_job(cfg, ct, pitch * 1000))
            if h in done:
                continue
            done.add(h)
            get_pair_table(cfg, ct, pitch * 1000, workers=a.workers)
            print("pair table ready:", os.path.basename(p), flush=True)


if __name__ == "__main__":
    main()
