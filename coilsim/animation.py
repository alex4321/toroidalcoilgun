"""Frame-by-frame ring animation of a finished shot (GIF and/or PNG frames).

Rendering is the slow part of a run, so it is done as cheaply as matplotlib allows:
- the static picture (traces, ring, labels, legend) is drawn once and cached; each frame only
  restores that background and draws the few artists that change (ball, coil colours, state
  text, time cursors) — matplotlib "blitting";
- frames are rendered and colour-quantised in parallel worker processes, each with its own copy
  of the figure; the GIF is assembled once at the end.
"""
from __future__ import annotations

import math
import multiprocessing as mp
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Patch, Wedge  # noqa: E402
from PIL import Image  # noqa: E402

from .config import Config  # noqa: E402

# idle: no current; on: switches closed; decay: switches open, current still flowing
STATE_COLOR = {"idle": "#c8c8c8", "on": "#1fa01f", "freewheel": "#8fd68f", "decay": "#d62728"}
DPI = 70            # 12 × 6 in → 840 × 420 px
FPS = 20
PNG_DPI = 80        # frames_dir PNGs: 960 × 480 px


# -- which records become frames --------------------------------------------------------------
def frames_constant(records, dt):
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


def frames_variable(records, dt, dt_active):
    """One frame per dt_active while busy (a coil recuperating or acting on the ball), else per dt."""
    out, last = [], -1e9
    for r in records:
        busy = r.get("busy", any(c["state"] != "idle" for c in r["coils"]))
        if r["t"] >= last + (dt_active if busy else dt) - 1e-9:
            out.append(r)
            last = r["t"]
    if out[-1] is not records[-1]:
        out.append(records[-1])
    return out


def select_frames(records, cfg: Config, mode: str):
    run = cfg.run
    if mode == "constant":
        return (frames_constant(records, run.viz_const_dt_s),
                f"constant time: {run.viz_const_dt_s * 1000:g} ms of simulated time per frame")
    if mode == "variable":
        return (frames_variable(records, run.viz_dt_s, run.viz_dt_active_s),
                f"variable time: {run.viz_dt_active_s * 1000:g} ms per frame while a coil acts on "
                f"the ball or recuperates, {run.viz_dt_s * 1000:g} ms otherwise (slow motion near coils)")
    raise ValueError(f"unknown animation mode {mode!r}")


# -- the picture ------------------------------------------------------------------------------
class Scene:
    """The animation figure: static background drawn once, dynamic artists updated per frame."""

    def __init__(self, records, cfg: Config, frames, title: str, dpi: int = DPI):
        self.cfg, self.frames = cfg, frames
        self.frame_dt = [b["t"] - a["t"] for a, b in zip(frames, frames[1:])] + [0.0]
        R = self.R = cfg.ring.radius_m
        t_all = [r["t"] * 1000 for r in records]
        fig = self.fig = plt.figure(figsize=(12, 6), dpi=dpi)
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
        self.cur_v = ax_v.axvline(0, color="tab:red", lw=1, animated=True)
        self.cur_i = ax_i.axvline(0, color="tab:red", lw=1, animated=True)

        ax_r.set_aspect("equal")
        ax_r.axis("off")
        lim = R * 1.35
        ax_r.set_xlim(-lim, lim)
        ax_r.set_ylim(-lim, lim)
        ax_r.add_patch(plt.Circle((0, 0), R, fill=False, color="#999", lw=8, alpha=0.5))
        lx, ly = self.xy(R, 0)
        ax_r.plot([lx, lx + R * 0.3], [ly, ly], color="#999", lw=8, alpha=0.5)     # barrel
        ax_r.plot([lx - R * 0.08, lx + R * 0.08], [ly + R * 0.05] * 2, color="#c62828", lw=3)
        ax_r.text(lx, ly + R * 0.1, "lock", color="#c62828", ha="center", fontsize=9)
        self.wedges = []
        for k, c in enumerate(cfg.coils):
            half = math.degrees(cfg.coil_types[c.type].length_mm / 2000 / R)
            # Wedge angles are counter-clockwise from +x; ours are clockwise from the top
            w = Wedge((0, 0), R * 1.07, 90 - c.angle_deg - half, 90 - c.angle_deg + half,
                      width=R * 0.14, color=STATE_COLOR["idle"], animated=True)
            ax_r.add_patch(w)
            self.wedges.append(w)
            tx, ty = self.xy(R * 1.2, c.angle_deg)
            ax_r.text(tx, ty, f"C{k + 1}", ha="center", va="center", fontsize=9)
        c_topology = cfg.electronics.topology == "C"
        decay = ("recuperating (current back to bus)" if c_topology
                 else "turning off (current through diode/clamp)")
        handles = [Patch(color=STATE_COLOR["idle"], label="no current"),
                   Patch(color=STATE_COLOR["on"], label="on")]
        if cfg.electronics.i_limit is not None:
            handles.append(Patch(color=STATE_COLOR["freewheel"],
                                 label="on, freewheeling (current regulation)"))
        handles.append(Patch(color=STATE_COLOR["decay"], label=decay))
        ax_r.legend(handles=handles, loc="lower left", fontsize=8, frameon=False)
        self.state_word = {"on": "on", "freewheel": "freewheel",
                           "decay": "recuperating" if c_topology else "turning off"}
        self.ball, = ax_r.plot([], [], "o", color="#1f3a93", ms=9, animated=True)
        self.info = ax_r.text(0, 0, "", ha="center", va="center", fontsize=8.5,
                              family="monospace", animated=True)
        # drawing order of the dynamic artists = their order in the full (non-blitted) figure
        self.dynamic = [self.cur_v, self.cur_i, *self.wedges, self.ball, self.info]
        fig.canvas.draw()
        self.background = fig.canvas.copy_from_bbox(fig.bbox)

    @staticmethod
    def xy(r, ang):
        """Ring angle (clockwise from the lock at the top) → plot coordinates."""
        a = math.radians(90 - ang)
        return r * math.cos(a), r * math.sin(a)

    def update(self, n: int) -> None:
        r, cfg = self.frames[n], self.cfg
        p = cfg.projectile
        pitch = math.degrees((p.length_mm + p.gap_mm) / 1000 / self.R)   # chain: one dot per ball
        pts = [self.xy(self.R, r["angle_deg"] + ((p.count - 1) / 2 - k) * pitch)
               for k in range(p.count)]
        self.ball.set_data([q[0] for q in pts], [q[1] for q in pts])
        for w, c in zip(self.wedges, r["coils"]):
            w.set_color(STATE_COLOR[c["state"]])
        active = [c for c in r["coils"] if c["state"] != "idle"]
        lines = [f"t = {r['t'] * 1000:8.2f} ms   lap {r['lap']}/{cfg.ring.exit_after_laps}",
                 f"this frame: {self.frame_dt[n] * 1000:5.2f} ms",
                 f"v = {r['v']:6.3f} m/s  F = {r['f_mag']:+.3f} N",
                 f"bus {r['v_bus']:5.2f} V  src {r['i_src']:+5.2f} A"]
        lines += [f"{c['name']} {self.state_word[c['state']]} {c['i']:5.2f} A "
                  f"x={c['x_mm']:+6.1f} mm" for c in active] or ["all coils idle"]
        if r["flag"]:
            lines.append("FLAG: coupled coils")
        self.info.set_text("\n".join(lines))
        self.cur_v.set_xdata([r["t"] * 1000] * 2)
        self.cur_i.set_xdata([r["t"] * 1000] * 2)

    def render(self, n: int) -> np.ndarray:
        """Frame n as an RGB array."""
        self.update(n)
        canvas = self.fig.canvas
        canvas.restore_region(self.background)
        for a in self.dynamic:
            a.axes.draw_artist(a)
        return np.asarray(canvas.buffer_rgba())[..., :3].copy()

    def close(self) -> None:
        plt.close(self.fig)


# -- parallel rendering -----------------------------------------------------------------------
_JOB: dict = {}     # set by the parent before forking; read by the workers


def _render_chunk(chunk: tuple[int, int]) -> list:
    lo, hi = chunk
    j = _JOB
    out = []
    gif = png = None
    if j["gif"]:
        gif = Scene(j["records"], j["cfg"], j["frames"], j["title"], DPI)
    if j["frames_dir"]:
        png = Scene(j["records"], j["cfg"], j["frames"], j["title"], PNG_DPI)
    for n in range(lo, hi):
        if png:
            Image.fromarray(png.render(n)).save(os.path.join(j["frames_dir"], f"frame_{n:05d}.png"))
        if gif:
            out.append(Image.fromarray(gif.render(n)).convert("P", palette=Image.Palette.ADAPTIVE))
    for s in (gif, png):
        if s:
            s.close()
    return out


def animate(records, cfg: Config, path: str | None, mode: str = "constant",
            frames_dir: str | None = None, workers: int | None = None) -> int:
    """Ring view + time traces with a cursor.

    mode "constant": every frame covers run.viz_const_dt_s of simulated time, so the ball moves
                     on screen as it really does.
    mode "variable": run.viz_dt_active_s per frame while a coil acts on the ball or recuperates,
                     run.viz_dt_s otherwise — slow motion around the pulses (each frame shows
                     its own Δt).
    Writes a GIF to `path` and/or numbered PNGs to `frames_dir`. Returns the frame count.
    workers: processes to render with (default: all CPUs, at most one per 8 frames).
    """
    frames, title = select_frames(records, cfg, mode)
    if frames_dir:
        os.makedirs(frames_dir, exist_ok=True)
    n = len(frames)
    workers = max(1, min(workers or os.cpu_count() or 1, n // 8))
    bounds = [round(k * n / workers) for k in range(workers + 1)]
    chunks = list(zip(bounds, bounds[1:]))
    _JOB.update(records=records, cfg=cfg, frames=frames, title=title, gif=bool(path),
                frames_dir=frames_dir)
    try:
        if workers == 1 or "fork" not in mp.get_all_start_methods():
            parts = [_render_chunk(c) for c in chunks]
        else:
            with mp.get_context("fork").Pool(workers) as pool:
                parts = pool.map(_render_chunk, chunks)
    finally:
        _JOB.clear()
    if path:
        images = [im for part in parts for im in part]
        images[0].save(path, save_all=True, append_images=images[1:],
                       duration=int(1000 / FPS), loop=0)
    return n
