import pytest

from coilsim.viz import _frames_constant, _frames_variable


def records(t_end=0.1, active=(0.03, 0.04)):
    """Log-like records: 1 ms apart while coasting, 0.1 ms apart while a coil is active."""
    out, t = [], 0.0
    while t <= t_end + 1e-12:
        busy = active[0] <= t < active[1]
        out.append({"t": t, "coils": [{"state": "on" if busy else "idle"}]})
        t = round(t + (1e-4 if busy else 1e-3), 9)
    return out


def test_constant_frames_are_evenly_spaced_in_time():
    fr = _frames_constant(records(), 0.005)
    gaps = [b["t"] - a["t"] for a, b in zip(fr, fr[1:])]
    assert gaps == pytest.approx([0.005] * len(gaps), abs=1e-9)
    assert fr[0]["t"] == 0 and fr[-1]["t"] == pytest.approx(0.1)


def test_variable_frames_are_dense_only_while_a_coil_is_active():
    fr = _frames_variable(records(), 0.01, 0.001)
    gaps = [(a["t"], b["t"] - a["t"]) for a, b in zip(fr, fr[1:])]
    active_gaps = [g for t, g in gaps if 0.03 <= t < 0.039]
    coast_gaps = [g for t, g in gaps if t >= 0.045 and t < 0.09]
    assert all(g == pytest.approx(0.001, abs=1e-9) for g in active_gaps) and active_gaps
    assert all(g == pytest.approx(0.01, abs=1e-9) for g in coast_gaps) and coast_gaps


def test_last_record_is_always_a_frame():
    recs = records(t_end=0.0123)
    assert _frames_constant(recs, 0.005)[-1] is recs[-1]
    assert _frames_variable(recs, 0.01, 0.001)[-1] is recs[-1]
