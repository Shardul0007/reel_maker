"""Camera moves on a still: push in, pull out, pan, tilt (milestone 1); rotate drift, handheld micro-drift and 2.5D
parallax come in milestone 2.

A move is a 2x3 affine matrix per frame that maps source pixels to frame pixels; OpenCV warps with sub-pixel
precision (cubic). That is why FFmpeg's zoompan is not used: it rounds the crop to whole pixels and shakes on slow
zooms (trac.ffmpeg.org ticket 4298). The view always covers the whole frame: no move ever shows an image edge.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .easing import ease

MOVES = ("push_in", "pull_out", "pan_left", "pan_right", "tilt_up", "tilt_down", "static")


@dataclass
class Move:
    kind: str = "push_in"
    amount: float = 0.12              # push/pull: extra zoom at the end (0.12 = 12 %); pan/tilt: zoom that makes room
    focus: tuple[float, float] = (0.5, 0.5)   # point of the image the move drifts towards (fractions of the image)
    ease: str = "in_out_sine"


def cover_scale(src_w: int, src_h: int, out_w: int, out_h: int) -> float:
    """Scale at which the image just covers the frame (like CSS object-fit: cover)."""
    return max(out_w / src_w, out_h / src_h)


def view(move: Move, src_w: int, src_h: int, out_w: int, out_h: int, p: float) -> tuple[float, float, float]:
    """(scale k, centre x, centre y) of the view at progress p: frame = k * (source - centre) + frame centre.
    Centre is in continuous source coordinates (pixel edges at whole numbers)."""
    if move.kind not in MOVES:
        raise ValueError(f"unknown camera move {move.kind!r}")
    e = ease(move.ease, p)
    s = cover_scale(src_w, src_h, out_w, out_h)
    mid = np.array([src_w / 2, src_h / 2])
    focus = np.array([move.focus[0] * src_w, move.focus[1] * src_h])
    a = max(0.0, move.amount)
    if move.kind == "push_in":
        z, c = 1 + a * e, mid + (focus - mid) * e
    elif move.kind == "pull_out":
        z, c = 1 + a * (1 - e), focus + (mid - focus) * e
    elif move.kind == "static":
        z, c = 1 + a, focus
    else:
        z, c = 1 + a, focus.copy()
    k = s * z
    half_w, half_h = out_w / (2 * k), out_h / (2 * k)
    lo = np.array([half_w, half_h])
    hi = np.array([src_w - half_w, src_h - half_h])
    if move.kind in ("pan_left", "pan_right"):       # the view travels across the whole room the zoom makes
        start, end = (hi[0], lo[0]) if move.kind == "pan_left" else (lo[0], hi[0])
        c[0] = start + (end - start) * e
    elif move.kind in ("tilt_up", "tilt_down"):
        start, end = (hi[1], lo[1]) if move.kind == "tilt_up" else (lo[1], hi[1])
        c[1] = start + (end - start) * e
    c = np.clip(c, lo, hi)
    return float(k), float(c[0]), float(c[1])


def matrix(move: Move, src_w: int, src_h: int, out_w: int, out_h: int, p: float) -> np.ndarray:
    """2x3 matrix taking source pixel indices to frame pixel indices (pixel centres at index + 0.5)."""
    k, cx, cy = view(move, src_w, src_h, out_w, out_h, p)
    return np.array([[k, 0.0, out_w / 2 - 0.5 + k * (0.5 - cx)],
                     [0.0, k, out_h / 2 - 0.5 + k * (0.5 - cy)]], dtype=np.float64)


def warp(src: np.ndarray, m: np.ndarray, out_w: int, out_h: int) -> np.ndarray:
    """The frame seen through matrix m. Cubic, sub-pixel; reflected border only guards the interpolation kernel."""
    interp = cv2.INTER_AREA if m[0, 0] < 0.75 else cv2.INTER_CUBIC
    return cv2.warpAffine(src, m, (out_w, out_h), flags=interp, borderMode=cv2.BORDER_REFLECT_101)


def apply(points: np.ndarray, m: np.ndarray) -> np.ndarray:
    """Source points (N, 2) in pixel indices to frame points through matrix m."""
    pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    return pts @ m[:, :2].T + m[:, 2]
