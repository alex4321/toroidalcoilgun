"""Summary plot of a finished shot (the ring animation is in animation.py)."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from .config import Config  # noqa: E402


def _series(records, key):
    return [r[key] for r in records]


def summary_plot(records, events, cfg: Config, path: str) -> None:
    t = [r["t"] * 1000 for r in records]
    fig, ax = plt.subplots(5, 1, figsize=(11, 13), sharex=True)
    ax[0].plot(t, _series(records, "v"), color="k")
    ax[0].set_ylabel("speed, m/s")
    for e in events:
        if e.kind in ("lap", "exit", "flag"):
            for a in ax:
                a.axvline(e.t * 1000, color="#999", lw=0.6, ls=":")
    for k, c in enumerate(cfg.coils):
        ax[1].plot(t, [r["coils"][k]["i"] for r in records], label=f"C{k + 1}")
        ax[2].plot(t, [r["coils"][k]["f"] for r in records], label=f"C{k + 1}")
    ax[1].set_ylabel("coil current, A")
    ax[2].set_ylabel("force on ball, N")
    ax[2].axhline(0, color="#999", lw=0.5)
    if len(cfg.coils) <= 8:
        ax[1].legend(loc="upper right", ncol=4, fontsize=8)
    ax[3].plot(t, _series(records, "v_bus"), color="tab:red")
    ax[3].set_ylabel("bus voltage, V")
    E = {k: [r["energy"][k] for r in records] for k in records[0]["energy"]}
    for k in ("source", "coil_joule", "diode_clamp", "switch", "source_r_int"):
        ax[4].plot(t, E[k], label=k)
    ax[4].set_ylabel("electrical energy, J")
    ax_k = ax[4].twinx()
    for k, st in (("ke", "-"), ("friction", "--"), ("drag", ":")):
        ax_k.plot(t, E[k], color="k", ls=st, lw=1, label=f"{k} (right)")
    ax_k.set_ylabel("ball energy / mech. losses, J")
    ax_k.legend(loc="center left", fontsize=8)
    ax[4].set_xlabel("time, ms")
    ax[4].legend(loc="upper left", fontsize=8, ncol=2)
    fig.suptitle(f"{cfg.name}: topology {cfg.electronics.topology}, "
                 f"{len(cfg.coils)} coils, R = {cfg.ring.radius_m} m")
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
