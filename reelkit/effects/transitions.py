"""Transitions between scenes: cut, zoom crossfade with flash (milestone 1), whip pan, zoom blur, luma wipe, dip to
brand colour and match cut (milestone 3).

A transition takes the outgoing frame a, the incoming frame b and progress p in [0, 1] (plus keyword options such as
the brand colour) and returns the mixed frame. At p = 0 it is exactly a, at p = 1 exactly b, and it changes smoothly
in between: tests/test_transitions.py checks both on every transition here.
"""
from __future__ import annotations

import math
from typing import Callable

import cv2
import numpy as np

from ..engine.easing import ease


def _zoom(frame: np.ndarray, z: float) -> np.ndarray:
    if abs(z - 1) < 1e-4:
        return frame
    H, W = frame.shape[:2]
    m = np.array([[z, 0, (W - 1) / 2 * (1 - z)], [0, z, (H - 1) / 2 * (1 - z)]], np.float64)
    return cv2.warpAffine(frame, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)


def cut(a: np.ndarray, b: np.ndarray, p: float, **_) -> np.ndarray:
    return a if p < 0.5 else b


def zoom_crossfade_flash(a: np.ndarray, b: np.ndarray, p: float, zoom: float = 0.10, flash: float = 0.32,
                         **_) -> np.ndarray:
    """The outgoing shot pushes in, the incoming one settles from slightly zoomed, a soft white flash at the join."""
    e = ease("in_out_sine", p)
    out = _zoom(a, 1 + zoom * ease("in_quad", p)) * (1 - e) + _zoom(b, 1 + zoom * (1 - ease("out_quad", p))) * e
    f = flash * math.exp(-((p - 0.5) / 0.22) ** 2)
    if f > 0.003:
        out += (1.0 - out) * f
    return np.clip(out, 0.0, 1.0, out=out)


def _blur_x(img: np.ndarray, px: float) -> np.ndarray:
    k = int(round(px))
    return cv2.blur(img, (k, 1)) if k >= 2 else img


def whip_pan(a: np.ndarray, b: np.ndarray, p: float, direction: str = "left", **_) -> np.ndarray:
    """A fast camera swing: a slides out, b slides in, both streaked by motion blur that peaks mid-swing."""
    H, W = a.shape[:2]
    e = ease("in_out_cubic", p)
    speed = math.sin(math.pi * p)                             # 0 at both ends, 1 in the middle
    shift = e * W if direction == "left" else -e * W
    out = np.empty_like(a)
    s = int(round(shift))
    if direction == "left":
        out[:, :W - s] = a[:, s:]
        out[:, W - s:] = b[:, :s]
    else:
        s = -s
        out[:, s:] = a[:, :W - s]
        out[:, :s] = b[:, W - s:]
    return _blur_x(out, speed * 0.18 * W)


def _radial(img: np.ndarray, strength: float, n: int = 6) -> np.ndarray:
    """Zoom blur: the average of a few copies scaled up from the centre."""
    if strength < 1e-3:
        return img
    acc = np.zeros_like(img)
    for i in range(n):
        acc += _zoom(img, 1 + strength * i / (n - 1))
    return acc / n


def zoom_blur(a: np.ndarray, b: np.ndarray, p: float, strength: float = 0.18, **_) -> np.ndarray:
    """a rushes forward into a zoom blur and b comes out of one: a punchy push between two shots."""
    def rush(q):        # a, zooming in and blurring, q 0 -> 1
        return _radial(_zoom(a, 1 + 0.25 * ease("in_cubic", q)), strength * ease("in_quad", q))

    def land(q):        # b, coming out of the blur, q 0 -> 1
        return _radial(_zoom(b, 1 + 0.25 * (1 - ease("out_cubic", q))), strength * (1 - ease("out_quad", q)))

    lo, hi = 0.3, 0.7                                         # the two blurs cross over the middle, never a hard switch
    if p <= lo:
        return rush(p / 0.5)
    if p >= hi:
        return land((p - 0.5) / 0.5)
    k = ease("in_out_sine", (p - lo) / (hi - lo))
    return rush(min(p / 0.5, 1.0)) * (1 - k) + land(max((p - 0.5) / 0.5, 0.0)) * k


def luma_wipe(a: np.ndarray, b: np.ndarray, p: float, softness: float = 0.12, **_) -> np.ndarray:
    """b appears through its own light: its brightest parts first, sweeping on a diagonal, with a soft edge."""
    H, W = a.shape[:2]
    lum = cv2.GaussianBlur(b.mean(axis=2), (0, 0), W / 60)
    ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
    diag = (xs / W + ys / H) / 2
    key = 0.55 * (1 - lum) + 0.45 * diag                     # bright and top-left first
    key = (key - key.min()) / max(float(key.max() - key.min()), 1e-6)
    edge = ease("in_out_sine", p) * (1 + 2 * softness) - softness
    m = np.clip((edge - key) / softness + 0.5, 0, 1)[..., None]
    return a * (1 - m) + b * m


def dip_to_color(a: np.ndarray, b: np.ndarray, p: float, color=(0.48, 0.12, 0.17), **_) -> np.ndarray:
    """a fades into the brand colour, then b fades out of it."""
    c = np.array(color, np.float32)
    if p < 0.5:
        k = ease("in_out_sine", p / 0.5)
        return a * (1 - k) + c * k
    k = ease("in_out_sine", (p - 0.5) / 0.5)
    return c * (1 - k) + b * k


def match_cut(a: np.ndarray, b: np.ndarray, p: float, **_) -> np.ndarray:
    """A cut that relies on matching shapes: the writer frames both shots alike (camera focus); the join is a
    four-frame soften so the eye carries the shape across instead of noticing the cut."""
    k = ease("in_out_sine", p)
    return a * (1 - k) + b * k


def crossfade(a: np.ndarray, b: np.ndarray, p: float, **_) -> np.ndarray:
    """A plain dissolve."""
    k = ease("in_out_sine", p)
    return a * (1 - k) + b * k


def flash(a: np.ndarray, b: np.ndarray, p: float, strength: float = 0.7, **_) -> np.ndarray:
    """A camera flash at the join: a dissolve under a bright white peak (no zoom)."""
    out = crossfade(a, b, p)
    g0 = math.exp(-(0.5 / 0.24) ** 2)                 # the bell's value at the ends: subtracted, so p = 0 is a
    f = strength * max(0.0, math.exp(-((p - 0.5) / 0.24) ** 2) - g0) / (1 - g0)
    if f > 0.003:
        out = out + (1.0 - out) * f
    return np.clip(out, 0.0, 1.0)


def slide_up(a: np.ndarray, b: np.ndarray, p: float, **_) -> np.ndarray:
    """b slides up over a, which drifts up a little and darkens: like swiping to the next story."""
    H = a.shape[0]
    e = ease("out_cubic", p)
    off = int(round(e * H))
    shift = int(round(e * H * 0.25))
    out = np.empty_like(a)
    if shift:
        out[:H - shift] = a[shift:]
        out[H - shift:] = a[H - 1:]
    else:
        out[:] = a
    out *= 1 - 0.5 * e
    if off:
        out[H - off:] = b[:off]
    return out


def whip_pan_right(a: np.ndarray, b: np.ndarray, p: float, **kw) -> np.ndarray:
    return whip_pan(a, b, p, direction="right")


TRANSITIONS: dict[str, Callable[..., np.ndarray]] = {
    "cut": cut,
    "zoom_crossfade_flash": zoom_crossfade_flash,
    "whip_pan": whip_pan,
    "zoom_blur": zoom_blur,
    "luma_wipe": luma_wipe,
    "dip_to_color": dip_to_color,
    "match_cut": match_cut,
    "crossfade": crossfade,
    "flash": flash,
    "slide_up": slide_up,
    "whip_pan_right": whip_pan_right,
}
