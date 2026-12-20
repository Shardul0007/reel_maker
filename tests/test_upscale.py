"""Milestone 2: Real-ESRGAN tiling. A stand-in 4x model checks the tiling exactly; one real tile checks the model."""
from pathlib import Path

import cv2
import numpy as np
import pytest

from reelkit.prep import models, upscale

ROOT = Path(__file__).resolve().parents[1]


def _nearest4(x):
    """Stand-in model: NCHW in, every pixel repeated 4x4."""
    return x.repeat(4, axis=2).repeat(4, axis=3)


@pytest.mark.parametrize("h,w", [(37, 53), (108, 108), (300, 211), (109, 400)])
def test_tiles_rebuild_the_whole_image_without_seams(h, w):
    rng = np.random.default_rng(1)
    img = (rng.random((h, w, 3)) * 255).astype(np.uint8)
    out = upscale.upscale4(img, run=_nearest4)
    assert out.shape == (h * 4, w * 4, 3)
    assert np.array_equal(out, img.repeat(4, 0).repeat(4, 1))


def test_every_pixel_is_covered_by_a_tile():
    for h, w in ((37, 53), (300, 211), (1344, 756)):
        cover = np.zeros((h, w), bool)
        for y, x in upscale.tiles(h, w):
            cover[y:y + upscale.STEP, x:x + upscale.STEP] = True
        assert cover.all()


def test_cache_is_used_and_checked(tmp_path, monkeypatch):
    img = (np.random.default_rng(2).random((40, 30, 3)) * 255).astype(np.uint8)
    calls = []
    monkeypatch.setattr(upscale, "upscale4", lambda rgb, progress=None: calls.append(1) or rgb.repeat(4, 0).repeat(4, 1))
    a = upscale.upscale(img, tmp_path)
    b = upscale.upscale(img, tmp_path)
    assert a.shape == (80, 60, 3) and np.array_equal(a, b) and len(calls) == 1
    assert upscale.cached(img[:, :29], tmp_path) is None       # a different image never hits this entry


@pytest.mark.skipif(not models.available("esrgan"), reason="Real-ESRGAN model not installed")
def test_real_model_sharpens_without_changing_colours(tmp_path):
    img = cv2.cvtColor(cv2.imread(str(ROOT / "samples" / "blouse_detail_zari.png")), cv2.COLOR_BGR2RGB)
    crop = img[600:708, 300:408]                                  # one tile of zari embroidery
    two = upscale.upscale(crop, tmp_path)
    assert two.shape == (216, 216, 3)
    lanczos = cv2.resize(crop, (216, 216), interpolation=cv2.INTER_LANCZOS4)
    blur = lambda a: cv2.GaussianBlur(a.astype(np.float32), (0, 0), 4)
    bias = (two.astype(float) - lanczos).reshape(-1, 3).mean(0)
    assert np.abs(bias).max() < 1.0                                         # no overall shift (raw model: -6)
    assert np.abs(blur(two) - blur(lanczos)).mean() < 1.5                  # local colour kept (raw model: 6.9)
    sharp = lambda a: cv2.Laplacian(cv2.cvtColor(a, cv2.COLOR_RGB2GRAY), cv2.CV_64F).var()
    assert sharp(two) > sharp(lanczos) * 1.3                                # and still crisper than Lanczos
