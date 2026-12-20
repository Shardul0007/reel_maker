"""Cut the product out of the owner's photo with BiRefNet (MIT licence; the lite model by default).

The product's own pixels are kept: only an alpha mask is computed (hard rule 4 of the build plan). Results are cached
by a hash of the photo, so a re-render never runs the model again. Never use RMBG-2.0 (CC-BY-NC).
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import cv2
import numpy as np

from . import models

SIZE = 1024
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)


def model_path() -> Path:
    return models.path("birefnet")


def _session():
    return models.session("birefnet")


def mask(rgb_u8: np.ndarray) -> np.ndarray:
    """Alpha in [0, 1], same size as the image."""
    h, w = rgb_u8.shape[:2]
    x = cv2.resize(rgb_u8, (SIZE, SIZE), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
    x = ((x - MEAN) / STD).transpose(2, 0, 1)[None]
    s = _session()
    out = s.run(None, {s.get_inputs()[0].name: x})[0][0, 0]
    a = 1.0 / (1.0 + np.exp(-out)) if out.min() < 0 or out.max() > 1 else out
    return np.clip(cv2.resize(a.astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC), 0, 1)


def _key(rgb_u8: np.ndarray) -> str:
    return hashlib.sha256(rgb_u8.tobytes() + str(rgb_u8.shape).encode()).hexdigest()[:20]


def full_mask(rgb_u8: np.ndarray, cache_dir: Path) -> np.ndarray:
    """The subject's alpha (0..1) over the whole photo, the photo's size. Cached on disk as an 8-bit PNG."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / f"{_key(rgb_u8)}-mask.png"
    if path.exists():
        return cv2.imread(str(path), cv2.IMREAD_GRAYSCALE).astype(np.float32) / 255.0
    a = mask(rgb_u8)
    a[a < 0.02] = 0                                       # no faint haze around the subject
    cv2.imwrite(str(path), np.round(a * 255).astype(np.uint8))
    return np.round(a * 255) / 255.0


def cutout(rgb_u8: np.ndarray, cache_dir: Path) -> np.ndarray:
    """Premultiplied RGBA float32 of the product, trimmed to its box (with a small margin). Cached on disk.
    For where the subject is in the photo, use full_mask: this one is cropped."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / f"{_key(rgb_u8)}.png"
    if path.exists():
        rgba = cv2.cvtColor(cv2.imread(str(path), cv2.IMREAD_UNCHANGED), cv2.COLOR_BGRA2RGBA)
    else:
        a = full_mask(rgb_u8, cache_dir)
        rgba = np.dstack([rgb_u8, np.round(a * 255).astype(np.uint8)])
        ys, xs = np.nonzero(rgba[..., 3] > 8)
        if len(xs) == 0:
            raise ValueError("the cut-out found no product in the photo")
        m = int(0.02 * max(rgb_u8.shape[:2]))
        y0, y1 = max(ys.min() - m, 0), min(ys.max() + m + 1, rgba.shape[0])
        x0, x1 = max(xs.min() - m, 0), min(xs.max() + m + 1, rgba.shape[1])
        rgba = rgba[y0:y1, x0:x1]
        cv2.imwrite(str(path), cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGRA))
    f = rgba.astype(np.float32) / 255.0
    f[..., :3] *= f[..., 3:4]
    return f
