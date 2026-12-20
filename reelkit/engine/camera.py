"""Camera moves on a still.

Milestone 1: push in, pull out, pan, tilt. Milestone 2: rotate drift, handheld micro-drift, and a margin that keeps
room for the per-pixel moves of engine/depthcam.py (2.5D parallax, depth focus pull).

A move is a 2x3 affine matrix per frame that maps source pixels to frame pixels; OpenCV warps with sub-pixel
precision (cubic). That is why FFmpeg's zoompan is not used: it rounds the crop to whole pixels and shakes on slow
zooms (trac.ffmpeg.org ticket 4298). The view always covers the whole frame: no move ever shows an image edge, even
rotated or shaken, because the base zoom is chosen for the largest angle and drift the shot will reach.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np

from .easing import ease

MOVES = ("push_in", "pull_out", "pan_left", "pan_right", "tilt_up", "tilt_down", "static")

HANDHELD_SHIFT = 0.0035   # share of frame height the handheld drift reaches at strength 1
HANDHELD_TURN = 0.30      # degrees the handheld drift turns at strength 1


@dataclass
class Move:
    kind: str = "push_in"
    amount: float = 0.12              # push/pull: extra zoom at the end (0.12 = 12 %); pan/tilt: zoom that makes room
    focus: tuple[float, float] = (0.5, 0.5)   # point of the image the move drifts towards (fractions of the image)
    ease: str = "in_out_sine"
    rotate: float = 0.0               # degrees turned over the shot, centred on level: -rotate/2 -> +rotate/2
    handheld: float = 0.0             # 0..1: slow, small, smooth drift, as if the phone were held
    margin: float = 0.0               # extra zoom so per-pixel offsets (parallax) never reach an edge
    seed: int = 0                     # handheld drift pattern; the same seed gives the same shake
    duration: float = 3.0             # seconds the move lasts on screen (handheld drift runs in real time)
    zoom: float = 1.0                 # a closer view of the same picture (a cut inside a scene): 2 = twice as close


def cover_scale(src_w: int, src_h: int, out_w: int, out_h: int, angle_deg: float = 0.0) -> float:
    """Scale at which the image just covers the frame turned by angle (like CSS object-fit: cover)."""
    c, s = abs(math.cos(math.radians(angle_deg))), abs(math.sin(math.radians(angle_deg)))
    return max((out_w * c + out_h * s) / src_w, (out_w * s + out_h * c) / src_h)


def _handheld(move: Move, t: float, out_h: int) -> tuple[float, float, float]:
    """(dx, dy) in frame px and an angle in degrees: sums of slow sines with seeded phases (smooth, never random
    frame to frame)."""
    if move.handheld <= 0:
        return 0.0, 0.0, 0.0
    rng = np.random.default_rng(1000 + move.seed)
    ph = rng.uniform(0, 2 * math.pi, 9)
    f = (0.31, 0.53, 0.89)
    w = (0.6, 0.3, 0.1)

    def wave(o):
        return sum(wi * math.sin(2 * math.pi * fi * t + ph[o + i]) for i, (fi, wi) in enumerate(zip(f, w)))
    a = HANDHELD_SHIFT * out_h * move.handheld
    return a * wave(0), a * wave(3), HANDHELD_TURN * move.handheld * wave(6)


def _angle(move: Move, p: float) -> float:
    return move.rotate * (ease("in_out_sine", p) - 0.5)


def base_scale(move: Move, src_w: int, src_h: int, out_w: int, out_h: int) -> float:
    """The zoom at the move's start, chosen once for the whole shot so that the largest turn and drift stay
    covered (the zoom never pumps)."""
    turn = abs(move.rotate) / 2 + HANDHELD_TURN * move.handheld
    drift = 2 * HANDHELD_SHIFT * out_h * move.handheld
    return cover_scale(src_w, src_h, out_w + 2 * drift, out_h + 2 * drift, turn) * (1 + max(0.0, move.margin)) \
        * max(1.0, move.zoom)


def view(move: Move, src_w: int, src_h: int, out_w: int, out_h: int, p: float) -> tuple[float, float, float]:
    """(scale k, centre x, centre y) of the view at progress p, before turn and drift. Centre is in continuous
    source coordinates (pixel edges at whole numbers)."""
    if move.kind not in MOVES:
        raise ValueError(f"unknown camera move {move.kind!r}")
    e = ease(move.ease, p)
    s = base_scale(move, src_w, src_h, out_w, out_h)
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
    # the frame, turned by the largest angle and pushed by the largest drift, must stay inside the image
    turn = math.radians(abs(move.rotate) / 2 + HANDHELD_TURN * move.handheld)
    drift = 2 * HANDHELD_SHIFT * out_h * move.handheld
    ext_w, ext_h = out_w + 2 * drift, out_h + 2 * drift
    half_w = (ext_w * abs(math.cos(turn)) + ext_h * abs(math.sin(turn))) / (2 * k)
    half_h = (ext_w * abs(math.sin(turn)) + ext_h * abs(math.cos(turn))) / (2 * k)
    half_w *= 1 + max(0.0, move.margin)
    half_h *= 1 + max(0.0, move.margin)
    lo = np.array([half_w, half_h])
    hi = np.array([src_w - half_w, src_h - half_h])
    lo, hi = np.minimum(lo, mid), np.maximum(hi, mid)       # guard rounding: never an empty range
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
    dx, dy, dturn = _handheld(move, p * move.duration, out_h)
    th = math.radians(_angle(move, p) + dturn)
    r = np.array([[math.cos(th), -math.sin(th)], [math.sin(th), math.cos(th)]]) * k
    t = np.array([out_w / 2 - 0.5 + dx, out_h / 2 - 0.5 + dy]) - r @ np.array([cx - 0.5, cy - 0.5])
    return np.hstack([r, t[:, None]])


def warp(src: np.ndarray, m: np.ndarray, out_w: int, out_h: int) -> np.ndarray:
    """The frame seen through matrix m. Cubic, sub-pixel; reflected border only guards the interpolation kernel."""
    scale = math.sqrt(abs(np.linalg.det(m[:, :2])))
    interp = cv2.INTER_AREA if scale < 0.75 else cv2.INTER_CUBIC
    return cv2.warpAffine(src, m, (out_w, out_h), flags=interp, borderMode=cv2.BORDER_REFLECT_101)


def apply(points: np.ndarray, m: np.ndarray) -> np.ndarray:
    """Source points (N, 2) in pixel indices to frame points through matrix m."""
    pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    return pts @ m[:, :2].T + m[:, 2]


def max_zoom(move: Move, src_w: int, src_h: int, out_w: int, out_h: int) -> float:
    """The largest scale the move reaches, relative to plain cover: what the source must be sized for."""
    return base_scale(move, src_w, src_h, out_w, out_h) * (1 + max(0.0, move.amount)) / cover_scale(
        src_w, src_h, out_w, out_h)
