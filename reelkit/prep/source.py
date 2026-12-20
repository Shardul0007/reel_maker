"""Loading source images and getting them to the size the camera needs.

Milestone 1 resizes with Lanczos. Milestone 2 replaces the upscale with Real-ESRGAN x4plus (prep/upscale.py), so
1K images stay sharp through 1.3x zooms.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np


def load_rgb(path: Path) -> np.ndarray:
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(f"cannot read image {path}")
    return cv2.cvtColor(img, cv2.COLOR_BGR2RGB)


def fit_for_camera(rgb: np.ndarray, out_w: int, out_h: int, max_zoom: float) -> np.ndarray:
    """Resize so that at the move's largest zoom the camera samples the image at about 1:1 (no blurry upscaling
    inside the warp). Never shrinks below that size; never enlarges past it."""
    h, w = rgb.shape[:2]
    need = max(out_w / w, out_h / h) * max_zoom
    if abs(need - 1.0) < 0.02:
        return rgb
    interp = cv2.INTER_LANCZOS4 if need > 1 else cv2.INTER_AREA
    return cv2.resize(rgb, (int(round(w * need)), int(round(h * need))), interpolation=interp)


def blurred_background(rgb: np.ndarray, out_w: int, out_h: int, darken: float = 0.35) -> np.ndarray:
    """A soft, darker version of an image that covers the frame: behind a floating product or an end card."""
    h, w = rgb.shape[:2]
    s = max(out_w / w, out_h / h)
    img = cv2.resize(rgb, (int(np.ceil(w * s)), int(np.ceil(h * s))), interpolation=cv2.INTER_AREA)
    y0, x0 = (img.shape[0] - out_h) // 2, (img.shape[1] - out_w) // 2
    img = img[y0:y0 + out_h, x0:x0 + out_w]
    img = cv2.GaussianBlur(img, (0, 0), out_w / 40)
    return np.clip(img.astype(np.float32) * (1 - darken), 0, 255).astype(np.uint8)
