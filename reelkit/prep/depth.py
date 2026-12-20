"""Relative depth of a still with Depth Anything V2 Small (Apache-2.0), cached by image hash.

Returns float32 in [0, 1] at the image's size, 1 = nearest. The model gives relative inverse depth; it is stretched
between its 2nd and 98th percentiles so one bright speck does not flatten the rest. About 2.5 s per image on 2 cores.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import cv2
import numpy as np

from . import models

SHORT_SIDE = 518                      # the size the model was trained at; sides must be multiples of 14
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)


def _key(rgb_u8: np.ndarray) -> str:
    return hashlib.sha256(rgb_u8.tobytes() + str(rgb_u8.shape).encode() + b"dav2s").hexdigest()[:20]


def _run(rgb_u8: np.ndarray) -> np.ndarray:
    h, w = rgb_u8.shape[:2]
    s = SHORT_SIDE / min(h, w)
    nh, nw = max(14, int(round(h * s / 14)) * 14), max(14, int(round(w * s / 14)) * 14)
    x = cv2.resize(rgb_u8, (nw, nh), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
    x = ((x.astype(np.float32) / 255 - MEAN) / STD).transpose(2, 0, 1)[None]
    sess = models.session("depth")
    out = sess.run(None, {sess.get_inputs()[0].name: x})[0][0]
    lo, hi = np.percentile(out, (2, 98))
    d = np.clip((out - lo) / max(hi - lo, 1e-6), 0, 1).astype(np.float32)
    return cv2.resize(d, (w, h), interpolation=cv2.INTER_CUBIC).clip(0, 1)


def depth(rgb_u8: np.ndarray, cache_dir: Path) -> np.ndarray:
    """Depth map for the image (1 = near), from the cache when this exact image was seen before."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / f"{_key(rgb_u8)}.png"
    if path.exists():
        d16 = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
        if d16 is not None and d16.shape[:2] == rgb_u8.shape[:2]:
            return d16.astype(np.float32) / 65535
    d = _run(rgb_u8)
    cv2.imwrite(str(path), (d * 65535).round().astype(np.uint16))
    return d
