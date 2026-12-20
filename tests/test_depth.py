"""Milestone 2: depth, 2.5D parallax and focus pull. Uses the Depth Anything V2 Small model when it is present."""
from pathlib import Path

import numpy as np
import pytest

from reelkit.engine import camera
from reelkit.engine.depthcam import DepthCamera, DepthMove, soften
from reelkit.prep import depth, models, source

ROOT = Path(__file__).resolve().parents[1]
needs_depth = pytest.mark.skipif(not models.available("depth"), reason="depth model not installed")


def _synthetic():
    """A near square in front of a far background, both textured."""
    rng = np.random.default_rng(0)
    img = (rng.random((400, 300, 3)) * 255).astype(np.uint8)
    d = np.zeros((400, 300), np.float32)
    d[150:260, 100:200] = 1.0
    return img, d


def _map_jumps(cam, m, p):
    """Largest step between neighbouring frame pixels in the sampling map, beyond the plain view's own step."""
    sx, sy, _ = cam.maps(m, p)
    inv = np.linalg.inv(np.vstack([m, [0, 0, 1]]))[:2]
    jx = np.abs(np.diff(sx, axis=1) - inv[0, 0]).max(), np.abs(np.diff(sx, axis=0) - inv[0, 1]).max()
    jy = np.abs(np.diff(sy, axis=1) - inv[1, 0]).max(), np.abs(np.diff(sy, axis=0) - inv[1, 1]).max()
    return max(*jx, *jy)


def test_soften_grows_the_near_side_and_has_no_hard_edge():
    _, d = _synthetic()
    s = soften(d, 8)
    assert s[150:260, 100:200].min() > 0.4                         # the subject itself stays near
    assert s[145, 150] > 0.3                                        # its surroundings move with it a little
    assert np.abs(np.diff(s, axis=1)).max() < 0.2                   # no cliff: the warp cannot tear


def test_parallax_moves_near_more_than_far_and_does_not_tear():
    img, d = _synthetic()
    mv = camera.Move("static", 0.05, margin=0.06)
    cam = DepthCamera(img, d, 300, 400, DepthMove(parallax=0.03))
    m = camera.matrix(mv, 300, 400, 300, 400, 0.5)
    sx0, _, _ = cam.maps(m, 0.0)
    sx1, _, _ = cam.maps(m, 1.0)
    shift = sx1 - sx0
    near, far = abs(shift[205, 150]), abs(shift[20, 20])
    assert near > far + 3                                            # pixels: the subject slides past the wall
    assert _map_jumps(cam, m, 1.0) < 0.6                             # a smooth map has no gaps or folds


def test_parallax_never_samples_outside_the_image():
    img, d = _synthetic()
    for kind in ("push_in", "pan_left", "static"):
        mv = camera.Move(kind, 0.1, margin=2 * 0.04)
        cam = DepthCamera(img, d, 300, 400, DepthMove(parallax=0.04))
        for p in np.linspace(0, 1, 11):
            m = camera.matrix(mv, 300, 400, 300, 400, p)
            sx, sy, _ = cam.maps(m, p)
            assert sx.min() >= -0.5 and sx.max() <= 299.5 and sy.min() >= -0.5 and sy.max() <= 399.5, (kind, p)


def test_focus_pull_moves_sharpness_from_far_to_near():
    img, d = _synthetic()
    cam = DepthCamera(img, d, 300, 400, DepthMove(focus_pull="to_near", focus_blur=0.02))
    m = camera.matrix(camera.Move("static", 0.0), 300, 400, 300, 400, 0)

    def sharp(f, ys, xs):
        g = f[ys, xs].astype(np.float32)
        return np.abs(np.diff(g, axis=1)).mean()
    a, b = cam.render(m, 0.0), cam.render(m, 1.0)
    subject, wall = (slice(170, 240), slice(120, 180)), (slice(20, 100), slice(20, 100))
    assert sharp(a, *wall) > sharp(a, *subject) * 1.5                # starts focused on the background
    assert sharp(b, *subject) > sharp(b, *wall) * 1.5                # ends focused on the subject


@needs_depth
def test_depth_model_finds_the_person_nearer_than_the_wall(tmp_path):
    rgb = source.load_rgb(ROOT / "samples" / "character_wearing_blouse.png")
    d = depth.depth(rgb, tmp_path)
    h, w = d.shape
    assert d.shape == rgb.shape[:2] and 0 <= d.min() and d.max() <= 1
    assert d[int(h * 0.45), w // 2] > d[int(h * 0.35), int(w * 0.92)] + 0.4   # her body vs the far wall, right
    again = depth.depth(rgb, tmp_path)                                         # second call reads the cache
    assert np.abs(again - d).max() < 1e-4


@needs_depth
def test_real_parallax_map_is_smooth(tmp_path):
    rgb = source.load_rgb(ROOT / "samples" / "character_wearing_blouse.png")
    d = depth.depth(rgb, tmp_path)
    mv = camera.Move("push_in", 0.08, margin=0.05)
    cam = DepthCamera(rgb, d, 540, 960, DepthMove(parallax=0.025))
    for p in (0.0, 0.5, 1.0):
        m = camera.matrix(mv, rgb.shape[1], rgb.shape[0], 540, 960, p)
        assert _map_jumps(cam, m, p) < 0.6, p
