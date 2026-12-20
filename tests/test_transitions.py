"""Every transition starts exactly on a, ends exactly on b, and changes smoothly in between (no jumps)."""
import numpy as np
import pytest

from reelkit.effects.transitions import TRANSITIONS

SMOOTH = [n for n in TRANSITIONS if n != "cut"]


def _frames():
    """Two different, textured frames (a hard case: every pixel changes)."""
    ys, xs = np.mgrid[0:192, 0:108].astype(np.float32)
    a = np.stack([0.5 + 0.4 * np.sin(xs / 7), 0.3 + 0.2 * np.cos(ys / 9), 0.2 + 0.0 * xs], -1)
    b = np.stack([0.2 + 0.0 * xs, 0.6 + 0.3 * np.sin((xs + ys) / 11), 0.7 + 0.2 * np.cos(xs / 5)], -1)
    return a.astype(np.float32), b.astype(np.float32)


@pytest.mark.parametrize("name", list(TRANSITIONS))
def test_starts_on_a_and_ends_on_b(name):
    a, b = _frames()
    assert np.abs(TRANSITIONS[name](a, b, 0.0) - a).mean() < 2e-3
    assert np.abs(TRANSITIONS[name](a, b, 1.0) - b).mean() < 2e-3


@pytest.mark.parametrize("name", SMOOTH)
def test_changes_smoothly(name):
    """At 30 fps a 0.4 s transition has 12 frames; no single step may carry most of the change."""
    a, b = _frames()
    frames = [TRANSITIONS[name](a, b, p) for p in np.linspace(0, 1, 13)]
    steps = [float(np.abs(y - x).mean()) for x, y in zip(frames, frames[1:])]
    total = float(np.abs(b - a).mean())
    assert max(steps) < 0.45 * total + 0.02, [round(s, 3) for s in steps]


@pytest.mark.parametrize("name", list(TRANSITIONS))
def test_output_stays_in_range(name):
    a, b = _frames()
    for p in np.linspace(0, 1, 9):
        f = TRANSITIONS[name](a, b, p)
        assert f.shape == a.shape and f.min() >= -1e-4 and f.max() <= 1 + 1e-4


def test_dip_passes_through_the_brand_colour():
    a, b = _frames()
    mid = TRANSITIONS["dip_to_color"](a, b, 0.5, color=(0.1, 0.2, 0.9))
    assert np.allclose(mid, (0.1, 0.2, 0.9), atol=1e-3)
