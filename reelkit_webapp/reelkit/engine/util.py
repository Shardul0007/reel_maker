"""Small shared helpers: colours, easing, image fitting, alpha compositing."""
from __future__ import annotations

import math

import cv2
import numpy as np


def hex_bgr(h: str):
    h = h.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return (b, g, r)


def clamp01(x: float) -> float:
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def ease(name: str, t: float) -> float:
    t = clamp01(t)
    if name == "linear":
        return t
    if name == "in":
        return t * t * t
    if name == "out":
        return 1 - (1 - t) ** 3
    if name == "ramp":
        return 0.45 * (1 - math.exp(-8 * t)) / (1 - math.exp(-8)) + 0.3 * t + 0.25 * t ** 10
    # in_out: smootherstep, gentle start and stop
    return t * t * t * (t * (t * 6 - 15) + 10)


def ease_out_back(t: float, s: float = 1.6) -> float:
    t = clamp01(t) - 1
    return t * t * ((s + 1) * t + s) + 1


def cover(img: np.ndarray, w: int, h: int, interp=cv2.INTER_AREA) -> np.ndarray:
    """Resize + centre-crop so img fills w x h."""
    ih, iw = img.shape[:2]
    s = max(w / iw, h / ih)
    nw, nh = max(w, int(round(iw * s))), max(h, int(round(ih * s)))
    interp = cv2.INTER_CUBIC if s > 1 else interp
    r = cv2.resize(img, (nw, nh), interpolation=interp)
    x0, y0 = (nw - w) // 2, (nh - h) // 2
    return r[y0:y0 + h, x0:x0 + w]


def sharpen(img: np.ndarray, amount: float = 0.35) -> np.ndarray:
    blur = cv2.GaussianBlur(img, (0, 0), 1.2)
    return cv2.addWeighted(img, 1 + amount, blur, -amount, 0)


def blend_rgba(dst: np.ndarray, src_bgra: np.ndarray, x: int, y: int, opacity: float = 1.0) -> None:
    """Alpha-blend a BGRA sprite onto a BGR frame in place, clipped to the frame."""
    if opacity <= 0.003:
        return
    H, W = dst.shape[:2]
    h, w = src_bgra.shape[:2]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    s = src_bgra[y0 - y:y1 - y, x0 - x:x1 - x]
    a = s[:, :, 3:4].astype(np.float32) * (opacity / 255.0)
    region = dst[y0:y1, x0:x1].astype(np.float32)
    region += (s[:, :, :3].astype(np.float32) - region) * a
    dst[y0:y1, x0:x1] = region.astype(np.uint8)


def add_glow(dst: np.ndarray, layer: np.ndarray) -> None:
    """Additive blend (screen-like) of a BGR layer onto dst, in place."""
    cv2.add(dst, layer, dst=dst)


def lut_curve(points) -> np.ndarray:
    xs, ys = zip(*points)
    return np.clip(np.interp(np.arange(256), xs, ys), 0, 255).astype(np.uint8)


def noise_field(w: int, h: int, scale: int, seed: int) -> np.ndarray:
    """Smooth value noise in 0..1, float32."""
    rng = np.random.default_rng(seed)
    small = rng.random((max(2, h // scale + 2), max(2, w // scale + 2))).astype(np.float32)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC).clip(0, 1)


def smooth_wobble(t: float, seed: float, freq: float = 0.35) -> float:
    """Deterministic smooth noise in about -1..1 (sum of sines)."""
    return (math.sin(t * freq * 6.283 + seed) * 0.6
            + math.sin(t * freq * 2.71 * 6.283 + seed * 1.7) * 0.3
            + math.sin(t * freq * 5.13 * 6.283 + seed * 2.3) * 0.1)


def unpremultiply(bgra: np.ndarray) -> np.ndarray:
    a = bgra[:, :, 3:4].astype(np.float32)
    c = np.where(a > 0, bgra[:, :, :3].astype(np.float32) * 255.0 / np.maximum(a, 1), 0)
    return np.dstack([np.clip(c, 0, 255), bgra[:, :, 3:4]]).astype(np.uint8)
