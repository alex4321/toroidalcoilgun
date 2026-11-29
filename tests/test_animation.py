import numpy as np
import pytest
from PIL import Image, ImageSequence

from coilsim import config
from coilsim.animation import Scene, animate, frames_constant, frames_variable, select_frames
from coilsim.simulator import Simulator
from coilsim.table import CoilTable


def records(t_end=0.1, active=(0.03, 0.04)):
    """Log-like records: 1 ms apart while coasting, 0.1 ms apart while a coil is active."""
    out, t = [], 0.0
    while t <= t_end + 1e-12:
        busy = active[0] <= t < active[1]
        out.append({"t": t, "coils": [{"state": "on" if busy else "idle"}]})
        t = round(t + (1e-4 if busy else 1e-3), 9)
    return out


def test_constant_frames_are_evenly_spaced_in_time():
    fr = frames_constant(records(), 0.005)
    gaps = [b["t"] - a["t"] for a, b in zip(fr, fr[1:])]
    assert gaps == pytest.approx([0.005] * len(gaps), abs=1e-9)
    assert fr[0]["t"] == 0 and fr[-1]["t"] == pytest.approx(0.1)


def test_variable_frames_are_dense_only_while_a_coil_is_active():
    fr = frames_variable(records(), 0.01, 0.001)
    gaps = [(a["t"], b["t"] - a["t"]) for a, b in zip(fr, fr[1:])]
    active_gaps = [g for t, g in gaps if 0.03 <= t < 0.039]
    coast_gaps = [g for t, g in gaps if t >= 0.045 and t < 0.09]
    assert all(g == pytest.approx(0.001, abs=1e-9) for g in active_gaps) and active_gaps
    assert all(g == pytest.approx(0.01, abs=1e-9) for g in coast_gaps) and coast_gaps


def test_last_record_is_always_a_frame():
    recs = records(t_end=0.0123)
    assert frames_constant(recs, 0.005)[-1] is recs[-1]
    assert frames_variable(recs, 0.01, 0.001)[-1] is recs[-1]


# -- rendering --------------------------------------------------------------------------------
@pytest.fixture
def shot(toy_dict):
    toy_dict["ring"]["exit_after_laps"] = 1
    cfg = config.load(toy_dict)
    return cfg, Simulator(cfg, {"short": CoilTable.synthetic()}).run().records


def test_blitted_frame_matches_full_redraw(shot):
    """Per-frame blitting must look like drawing the whole figure from scratch."""
    cfg, records = shot
    frames, title = select_frames(records, cfg, "variable")
    scene = Scene(records, cfg, frames, title)
    picks = [0, len(frames) // 3, len(frames) // 2, len(frames) - 1]
    blitted = {n: scene.render(n) for n in picks}
    for a in scene.dynamic:
        a.set_animated(False)
    for n in picks:
        scene.update(n)
        scene.fig.canvas.draw()
        full = np.asarray(scene.fig.canvas.buffer_rgba())[..., :3].astype(int)
        off = (np.abs(full - blitted[n]).max(axis=2) > 40).mean()
        assert off < 1e-3, f"frame {n}: {100 * off:.3f} % pixels differ"
    scene.close()


def gif_frames(path):
    return [np.asarray(f.convert("RGB")) for f in ImageSequence.Iterator(Image.open(path))]


def test_parallel_render_equals_serial(shot, tmp_path):
    cfg, records = shot
    n1 = animate(records, cfg, str(tmp_path / "serial.gif"), "variable", workers=1)
    n4 = animate(records, cfg, str(tmp_path / "parallel.gif"), "variable", workers=4)
    a, b = gif_frames(tmp_path / "serial.gif"), gif_frames(tmp_path / "parallel.gif")
    assert n1 == n4 == len(a) == len(b)
    assert all(np.array_equal(x, y) for x, y in zip(a, b))
    assert Image.open(tmp_path / "parallel.gif").info["duration"] == 50


def test_png_frames(shot, tmp_path):
    cfg, records = shot
    n = animate(records, cfg, None, "constant", frames_dir=str(tmp_path / "f"))
    files = sorted((tmp_path / "f").iterdir())
    assert len(files) == n
    assert Image.open(files[0]).size == (960, 480)
