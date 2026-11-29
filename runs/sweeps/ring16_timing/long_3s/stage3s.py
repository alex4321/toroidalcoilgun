"""3 s shots: best fixed-window and best planned timing per (projectile, design, bus) from the
ring16_timing sweep. Prints v(t) and the late acceleration; saves rows to stage3s.json."""
import copy
import json
import sys
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, "/home/alex4321/Documents/coilgun")
from coilsim.api import simulate  # noqa: E402
from coilsim.sweep import axis_options, set_path  # noqa: E402

ROOT = "/home/alex4321/Documents/coilgun"
OUT = "/tmp/claude-1000/-home-alex4321-Documents-coilgun/dff22d3b-8d39-4061-900f-d5dbdd98dc3d/scratchpad/stage3s.json"
spec = json.load(open(f"{ROOT}/configs/sweeps/ring16_timing.json"))
base = json.load(open(f"{ROOT}/configs/ring16_chain3.json"))
rows = json.load(open(f"{ROOT}/runs/sweeps/ring16_timing/results.json"))
opts = {name: dict(axis_options(name, o)) for name, o in spec["grid"].items()}


def build(r):
    d = copy.deepcopy(base)
    for name in spec["grid"]:
        for path, value in opts[name][r[name]].items():
            set_path(d, path, value)
    d["run"].update(t_max_s=3.0, log_dt_s=0.005, log_dt_active_s=0.001)
    return d


def run(r):
    d = build(r)
    res = simulate(d, None, visualize=False, verbose=False)
    pts = [(rec["t"], rec["v"]) for rec in res.records]
    at = lambda T: next((v for t, v in pts if t >= T - 1e-9), pts[-1][1])  # noqa: E731
    t27 = next(t for t, v in pts if t >= 2.7)
    late = (pts[-1][1] - at(2.7)) / (pts[-1][0] - t27)
    s = res.summary
    return {**{k: r[k] for k in ("projectile", "coil", "bus", "timing")},
            "v": {T: at(T) for T in (0.25, 0.5, 1.0, 2.0, 3.0)}, "late_acc": late,
            "laps": s["laps"], "eff": s["efficiency"], "source_J": s["energy_J"]["source"],
            "friction_J": s["energy_J"]["friction"], "uncovered": s["flag_time_s"] / s["t_end_s"],
            "peak_src": s["peaks"]["source_current_a"], "bus_min": s["peaks"]["bus_voltage_min_v"],
            "ledger": s["ledger_error_max"], "pulses": len(res.pulses)}


if __name__ == "__main__":
    picks = []
    for proj in ("ball", "chain3"):
        for coil in [c["label"] for c in spec["grid"]["coil"]]:
            for bus in ("36 V", "48 V"):
                for kind in ("fixed", "planned"):
                    cand = [r for r in rows if r["valid"] and r["projectile"] == proj and r["coil"] == coil
                            and r["bus"] == bus and r["timing"].startswith(kind)]
                    if cand:
                        picks.append(max(cand, key=lambda r: r["v_end"]))
    print(len(picks), "3 s runs", flush=True)
    with ProcessPoolExecutor(14) as ex:
        out = list(ex.map(run, picks))
    json.dump(out, open(OUT, "w"), indent=1)
    for o in out:
        v = o["v"]
        print(f"{o['projectile']:6s} | {o['coil']:34s} | {o['bus']} | {o['timing'][:48]:48s} | "
              + " ".join(f"{v[T]:5.1f}" for T in (0.25, 0.5, 1.0, 2.0, 3.0))
              + f" | late {o['late_acc']:+6.2f} m/s² | eff {100*o['eff']:.1f} % | uncov {100*o['uncovered']:.0f} % | src {o['peak_src']:.0f} A")
