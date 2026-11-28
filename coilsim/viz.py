"""Plots of a finished shot: a summary figure and a frame-by-frame ring animation."""
from __future__ import annotations

import math
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.animation import FuncAnimation, PillowWriter  # noqa: E402
from matplotlib.patches import Patch, Wedge  # noqa: E402

from .config import Config  # noqa: E402

# idle: no current; on: switches closed; decay: switches open, current still flowing
STATE_COLOR = {"idle": "#c8c8c8", "on": "#1fa01f", "decay": "#d62728"}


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


def _frames_constant(records, dt):
    """The record closest to each multiple of dt: on-screen motion matches real motion."""
    out, k, n = [], 0, len(records)
    t_end = records[-1]["t"]
    j = 0
    while k * dt <= t_end:
        target = k * dt
        while j + 1 < n and abs(records[j + 1]["t"] - target) <= abs(records[j]["t"] - target):
            j += 1
        if not out or out[-1] is not records[j]:
            out.append(records[j])
        k += 1
    if out[-1] is not records[-1]:
        out.append(records[-1])
    return out


def _frames_variable(records, dt, dt_active):
    """One frame per dt while coasting, one per dt_active while any coil is active."""
    out, last = [], -1e9
    for r in records:
        busy = any(c["state"] != "idle" for c in r["coils"])
        if r["t"] >= last + (dt_active if busy else dt) - 1e-9:
            out.append(r)
            last = r["t"]
    if out[-1] is not records[-1]:
        out.append(records[-1])
    return out


def animate(records, cfg: Config, path: str | None, mode: str = "constant",
            frames_dir: str | None = None) -> int:
    """Ring view + time traces with a cursor.

    mode "constant": every frame covers run.viz_const_dt_s of simulated time, so the ball moves
                     on screen as it really does.
    mode "variable": run.viz_dt_active_s per frame while any coil is active, run.viz_dt_s while
                     coasting — slow motion around the pulses (each frame shows its own Δt).
    Writes a GIF to `path` and/or numbered PNGs to `frames_dir`. Returns the frame count.
    """
    run = cfg.run
    if mode == "constant":
        frames = _frames_constant(records, run.viz_const_dt_s)
        title = f"constant time: {run.viz_const_dt_s * 1000:g} ms of simulated time per frame"
    elif mode == "variable":
        frames = _frames_variable(records, run.viz_dt_s, run.viz_dt_active_s)
        title = (f"variable time: {run.viz_dt_active_s * 1000:g} ms per frame while a coil is "
                 f"active, {run.viz_dt_s * 1000:g} ms while coasting (slow motion near coils)")
    else:
        raise ValueError(f"unknown animation mode {mode!r}")
    frame_dt = [b["t"] - a["t"] for a, b in zip(frames, frames[1:])] + [0.0]
    R = cfg.ring.radius_m
    t_all = [r["t"] * 1000 for r in records]
    fig = plt.figure(figsize=(12, 6))
    fig.suptitle(f"{cfg.name} — {title}", fontsize=10)
    ax_r = fig.add_axes([0.02, 0.05, 0.46, 0.9])
    ax_v = fig.add_axes([0.57, 0.56, 0.4, 0.38])
    ax_i = fig.add_axes([0.57, 0.1, 0.4, 0.38], sharex=ax_v)
    ax_v.plot(t_all, [r["v"] for r in records], color="k", lw=1)
    ax_v.set_ylabel("speed, m/s")
    for k in range(len(cfg.coils)):
        ax_i.plot(t_all, [r["coils"][k]["i"] for r in records], lw=1, label=f"C{k + 1}")
    ax_i.set_ylabel("coil current, A")
    ax_i.set_xlabel("time, ms")
    cur_v = ax_v.axvline(0, color="tab:red", lw=1)
    cur_i = ax_i.axvline(0, color="tab:red", lw=1)

    # ring: angle measured from the lock (top) clockwise along travel
    def xy(r, ang):
        a = math.radians(90 - ang)
        return r * math.cos(a), r * math.sin(a)

    ax_r.set_aspect("equal")
    ax_r.axis("off")
    lim = R * 1.35
    ax_r.set_xlim(-lim, lim)
    ax_r.set_ylim(-lim, lim)
    ax_r.add_patch(plt.Circle((0, 0), R, fill=False, color="#999", lw=8, alpha=0.5))
    lx, ly = xy(R, 0)
    ax_r.plot([lx, lx + R * 0.3], [ly, ly], color="#999", lw=8, alpha=0.5)     # barrel
    ax_r.plot([lx - R * 0.08, lx + R * 0.08], [ly + R * 0.05] * 2, color="#c62828", lw=3)
    ax_r.text(lx, ly + R * 0.1, "lock", color="#c62828", ha="center", fontsize=9)
    wedges = []
    for k, c in enumerate(cfg.coils):
        ct = cfg.coil_types[c.type]
        half = math.degrees(ct.length_mm / 2000 / R)
        # Wedge angles are counter-clockwise from +x; ours are clockwise from the top
        w = Wedge((0, 0), R * 1.07, 90 - c.angle_deg - half, 90 - c.angle_deg + half,
                  width=R * 0.14, color=STATE_COLOR["idle"])
        ax_r.add_patch(w)
        wedges.append(w)
        tx, ty = xy(R * 1.2, c.angle_deg)
        ax_r.text(tx, ty, f"C{k + 1}", ha="center", va="center", fontsize=9)
    decay = ("recuperating (current back to bus)" if cfg.electronics.topology == "C"
             else "turning off (current through diode/clamp)")
    ax_r.legend(handles=[Patch(color=STATE_COLOR["idle"], label="no current"),
                         Patch(color=STATE_COLOR["on"], label="on"),
                         Patch(color=STATE_COLOR["decay"], label=decay)],
                loc="lower left", fontsize=8, frameon=False)
    state_word = {"on": "on", "decay": "recuperating" if cfg.electronics.topology == "C"
                  else "turning off"}
    ball, = ax_r.plot([], [], "o", color="#1f3a93", ms=9)
    info = ax_r.text(0, 0, "", ha="center", va="center", fontsize=8.5, family="monospace")

    def draw(n):
        r = frames[n]
        bx, by = xy(R, r["angle_deg"])
        ball.set_data([bx], [by])
        for w, c in zip(wedges, r["coils"]):
            w.set_color(STATE_COLOR[c["state"]])
        active = [c for c in r["coils"] if c["state"] != "idle"]
        lines = [f"t = {r['t'] * 1000:8.2f} ms   lap {r['lap']}/{cfg.ring.exit_after_laps}",
                 f"this frame: {frame_dt[n] * 1000:5.2f} ms",
                 f"v = {r['v']:6.3f} m/s  F = {r['f_mag']:+.3f} N",
                 f"bus {r['v_bus']:5.2f} V  src {r['i_src']:+5.2f} A"]
        lines += [f"{c['name']} {state_word[c['state']]} {c['i']:5.2f} A x={c['x_mm']:+6.1f} mm"
                  for c in active] or ["all coils idle"]
        if r["flag"]:
            lines.append("FLAG: coupled coils")
        info.set_text("\n".join(lines))
        cur_v.set_xdata([r["t"] * 1000] * 2)
        cur_i.set_xdata([r["t"] * 1000] * 2)
        return [ball, info, cur_v, cur_i, *wedges]

    if frames_dir:
        os.makedirs(frames_dir, exist_ok=True)
        for n in range(len(frames)):
            draw(n)
            fig.savefig(os.path.join(frames_dir, f"frame_{n:05d}.png"), dpi=80)
    if path:
        anim = FuncAnimation(fig, draw, frames=len(frames), blit=False)
        anim.save(path, writer=PillowWriter(fps=20), dpi=70)
    plt.close(fig)
    return len(frames)
