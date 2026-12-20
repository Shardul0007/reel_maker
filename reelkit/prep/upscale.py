"""2x sharper sources with Real-ESRGAN x4plus (BSD-3), so 1K stills stay crisp through 1.3x camera zooms.

The model is slow on a CPU: about 4 s per 128 px tile, about 6 minutes for a 756x1344 image on 2 cores. So it is a
preparation step, run once per image when the image arrives (`reelkit prep`), cached by the image's hash, and every
render after that reuses it. A render never runs it unless asked (`upscale="esrgan"`); with no cached result it uses
Lanczos and says so in the render report.

The model's 4x output is reduced to 2x with area averaging: 2x covers the largest zoom the schema allows (1.35x at
1080 px wide from a 756 px source needs 1.93x), and averaging four upscaled pixels removes most invented texture.
Product cut-outs are never upscaled: their pixels stay the photo's own.

The raw model darkens (about 6 levels per channel on the zari sample) and shifts local colour. So only its fine
detail is kept: the result's low frequencies are replaced by the source's own (Lanczos-enlarged), so colours,
including the product's, stay what the photo had.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Callable, Optional

import cv2
import numpy as np

from . import models

TILE = 128                # the export's fixed input size
PAD = 10                  # context around each tile, cut away after (Real-ESRGAN's own default tile padding)
STEP = TILE - 2 * PAD
SCALE = 4
KEEP = 2                  # the cached result is 2x the source


def _key(rgb_u8: np.ndarray) -> str:
    return hashlib.sha256(rgb_u8.tobytes() + str(rgb_u8.shape).encode() + b"esrgan-x4plus-colour-v1").hexdigest()[:20]


def cache_path(rgb_u8: np.ndarray, cache_dir: Path) -> Path:
    return cache_dir / f"{_key(rgb_u8)}.png"


def cached(rgb_u8: np.ndarray, cache_dir: Path) -> Optional[np.ndarray]:
    """The 2x image if this exact image was upscaled before, else None."""
    p = cache_path(rgb_u8, cache_dir)
    if not p.exists():
        return None
    img = cv2.imread(str(p), cv2.IMREAD_COLOR)
    if img is None or img.shape[:2] != (rgb_u8.shape[0] * KEEP, rgb_u8.shape[1] * KEEP):
        return None
    return cv2.cvtColor(img, cv2.COLOR_BGR2RGB)


def tiles(h: int, w: int) -> list[tuple[int, int]]:
    """Top-left corners (in the padded image) of the tiles that cover an h x w image."""
    ys = list(range(0, max(h - STEP, 0) + 1, STEP)) or [0]
    xs = list(range(0, max(w - STEP, 0) + 1, STEP)) or [0]
    if ys[-1] + STEP < h:
        ys.append(h - STEP)
    if xs[-1] + STEP < w:
        xs.append(w - STEP)
    return [(y, x) for y in ys for x in xs]


def upscale4(rgb_u8: np.ndarray, run: Optional[Callable[[np.ndarray], np.ndarray]] = None,
             progress: Optional[Callable[[int, int], None]] = None) -> np.ndarray:
    """4x image, tile by tile. run(tile) takes and returns NCHW float32 in [0, 1]; it is the model unless a test
    passes something else."""
    if run is None:
        sess = models.session("esrgan")
        name = sess.get_inputs()[0].name

        def run(x):
            return sess.run(None, {name: x})[0]
    h, w = rgb_u8.shape[:2]
    padded = cv2.copyMakeBorder(rgb_u8, PAD, PAD + STEP, PAD, PAD + STEP, cv2.BORDER_REFLECT_101)
    src = padded.astype(np.float32) / 255
    out = np.zeros((h * SCALE, w * SCALE, 3), np.float32)
    corners = tiles(h, w)
    for i, (y, x) in enumerate(corners):
        tile = src[y:y + TILE, x:x + TILE].transpose(2, 0, 1)[None]
        up = run(np.ascontiguousarray(tile))[0].transpose(1, 2, 0)
        core = up[PAD * SCALE:(PAD + STEP) * SCALE, PAD * SCALE:(PAD + STEP) * SCALE]
        hh, ww = min(STEP, h - y) * SCALE, min(STEP, w - x) * SCALE
        out[y * SCALE:y * SCALE + hh, x * SCALE:x * SCALE + ww] = core[:hh, :ww]
        if progress:
            progress(i + 1, len(corners))
    return (out.clip(0, 1) * 255 + 0.5).astype(np.uint8)


COLOUR_SIGMA = 3.0       # at 2x: detail finer than about 6 px comes from the model, colour from the source


def restore_colour(two: np.ndarray, rgb_u8: np.ndarray) -> np.ndarray:
    """Model detail on the source's colour: two - blur(two) + blur(lanczos(source))."""
    h, w = two.shape[:2]
    base = cv2.resize(rgb_u8, (w, h), interpolation=cv2.INTER_LANCZOS4).astype(np.float32)
    up = two.astype(np.float32)
    out = up - cv2.GaussianBlur(up, (0, 0), COLOUR_SIGMA) + cv2.GaussianBlur(base, (0, 0), COLOUR_SIGMA)
    return (out.clip(0, 255) + 0.5).astype(np.uint8)


def upscale(rgb_u8: np.ndarray, cache_dir: Path, progress=None) -> np.ndarray:
    """2x image through Real-ESRGAN x4plus, cached."""
    hit = cached(rgb_u8, cache_dir)
    if hit is not None:
        return hit
    big = upscale4(rgb_u8, progress=progress)
    h, w = rgb_u8.shape[:2]
    two = restore_colour(cv2.resize(big, (w * KEEP, h * KEEP), interpolation=cv2.INTER_AREA), rgb_u8)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(cache_path(rgb_u8, cache_dir)), cv2.cvtColor(two, cv2.COLOR_RGB2BGR))
    return two
