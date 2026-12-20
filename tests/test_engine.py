"""Milestone 1: easing, camera moves, compositing. Fast, no images from disk."""
import math

import numpy as np
import pytest

from reelkit.engine import camera, compose, easing


@pytest.mark.parametrize("name", list(easing.CURVES))
def test_every_curve_starts_at_0_and_ends_at_1(name):
    assert easing.ease(name, 0) == pytest.approx(0, abs=1e-9)
    assert easing.ease(name, 1) == pytest.approx(1, abs=1e-9)


@pytest.mark.parametrize("name", easing.MONOTONIC)
def test_camera_curves_never_go_backwards_or_overshoot(name):
    vals = [easing.ease(name, i / 200) for i in range(201)]
    assert all(b >= a - 1e-12 for a, b in zip(vals, vals[1:]))
    assert min(vals) >= -1e-9 and max(vals) <= 1 + 1e-9


def test_there_is_no_linear_curve_and_unknown_names_fail():
    assert "linear" not in easing.CURVES
    with pytest.raises(KeyError):
        easing.ease("linear", 0.5)


def _covers(m, src_w, src_h, out_w, out_h):
    """Every frame pixel centre maps back inside the source image."""
    inv = np.linalg.inv(np.vstack([m, [0, 0, 1]]))[:2]
    corners = np.array([[-0.5, -0.5], [out_w - 0.5, -0.5], [-0.5, out_h - 0.5], [out_w - 0.5, out_h - 0.5]])
    src = corners @ inv[:, :2].T + inv[:, 2]
    return (src[:, 0] >= -0.5 - 1e-6).all() and (src[:, 0] <= src_w - 0.5 + 1e-6).all() and \
        (src[:, 1] >= -0.5 - 1e-6).all() and (src[:, 1] <= src_h - 0.5 + 1e-6).all()


@pytest.mark.parametrize("kind", camera.MOVES)
@pytest.mark.parametrize("src", [(756, 1344), (1200, 1500), (1344, 756)])
@pytest.mark.parametrize("focus", [(0.5, 0.5), (0.0, 0.0), (1.0, 0.9)])
def test_no_move_ever_shows_an_image_edge(kind, src, focus):
    mv = camera.Move(kind, 0.2, focus)
    for i in range(31):
        m = camera.matrix(mv, *src, 1080, 1920, i / 30)
        assert _covers(m, *src, 1080, 1920), (kind, src, focus, i)


def test_push_in_zooms_in_and_pull_out_zooms_out():
    zin = [camera.view(camera.Move("push_in", 0.15), 756, 1344, 1080, 1920, p)[0] for p in (0, 0.5, 1)]
    zout = [camera.view(camera.Move("pull_out", 0.15), 756, 1344, 1080, 1920, p)[0] for p in (0, 0.5, 1)]
    assert zin[0] < zin[1] < zin[2] and zin[2] / zin[0] == pytest.approx(1.15)
    assert zout[0] > zout[1] > zout[2]


def test_pan_left_travels_left_and_tilt_up_travels_up():
    l0, l1 = (camera.view(camera.Move("pan_left", 0.15), 756, 1344, 1080, 1920, p)[1] for p in (0, 1))
    u0, u1 = (camera.view(camera.Move("tilt_up", 0.15), 756, 1344, 1080, 1920, p)[2] for p in (0, 1))
    assert l1 < l0 and u1 < u0


def test_moves_are_smooth_frame_to_frame():
    """Sub-pixel motion with no jumps: per-frame steps change gradually (the zoompan shake would fail this)."""
    mv = camera.Move("push_in", 0.12, (0.6, 0.3))
    n = 90
    xs = [camera.matrix(mv, 756, 1344, 1080, 1920, i / (n - 1))[0, 2] for i in range(n)]
    steps = np.diff(xs)
    assert np.abs(np.diff(steps)).max() < 0.5          # px/frame^2: no sudden change of speed
    assert np.abs(steps).max() < 20


def test_ease_in_out_starts_and_ends_slow():
    mv = camera.Move("push_in", 0.15)
    z = [camera.view(mv, 756, 1344, 1080, 1920, p)[0] for p in np.linspace(0, 1, 61)]
    d = np.diff(z)
    assert d[0] < d[30] / 5 and d[-1] < d[30] / 5


def test_place_is_premultiplied_and_subpixel():
    frame = np.zeros((20, 20, 3), np.float32)
    sprite = np.zeros((5, 5, 4), np.float32)
    sprite[...] = (1.0, 0.5, 0.25, 1.0)
    compose.place(frame, sprite, 10.0, 10.0)
    assert frame[10, 10] == pytest.approx((1.0, 0.5, 0.25))
    a = np.zeros((20, 20, 3), np.float32)
    compose.place(a, sprite, 10.5, 10.0)                       # half a pixel right: the edge is half covered
    assert 0.3 < a[10, 13, 0] < 0.7


def test_screen_never_exceeds_one():
    f = np.full((4, 4, 3), 0.9, np.float32)
    compose.screen(f, np.full((4, 4, 3), 0.9, np.float32))
    assert f.max() <= 1.0 + 1e-6 and f.min() > 0.9


def test_hex_colours():
    assert compose.hex_rgb("#FF8000") == pytest.approx((1.0, 128 / 255, 0.0))
    with pytest.raises(ValueError):
        compose.hex_rgb("orange")
