"""Transitions between scenes. Milestone 1: cut and zoom crossfade with flash. Milestone 3 adds whip pan, zoom blur,
luma wipe, dip to brand colour and match cut.

A transition takes the outgoing frame a, the incoming frame b and progress p in [0, 1] and returns the mixed frame.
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


TRANSITIONS: dict[str, Callable[..., np.ndarray]] = {
    "cut": cut,
    "zoom_crossfade_flash": zoom_crossfade_flash,
}
