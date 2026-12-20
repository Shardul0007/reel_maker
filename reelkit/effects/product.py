"""Product layer: the real product, cut out of its photo, floating over the scene with a soft shadow.

It enters with a small eased scale-up, then bobs gently. Its pixels are the photo's own (hard rule 4).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np

from ..engine import compose
from ..engine.easing import ease


@dataclass
class ProductLayer:
    cut: np.ndarray                     # premultiplied RGBA float32
    center: tuple[float, float] = (0.5, 0.55)   # frame fractions
    height: float = 0.55                # product height as a share of frame height
    enter: float = 0.6                  # seconds of the entrance
    float_amount: float = 0.008         # bob, share of frame height
    float_period: float = 3.2           # seconds per bob
    shadow: float = 0.5                 # shadow opacity

    def matrix(self, t: float, W: int, H: int) -> np.ndarray:
        """Product px -> frame px at scene time t."""
        h, w = self.cut.shape[:2]
        k = self.height * H / h
        e = ease("out_cubic", t / self.enter) if self.enter > 0 else 1.0
        k *= 0.9 + 0.1 * e
        bob = self.float_amount * H * math.sin(2 * math.pi * t / self.float_period) * e
        cx, cy = self.center[0] * W, self.center[1] * H + bob + (1 - e) * 0.02 * H
        return np.array([[k, 0, cx - k * w / 2], [0, k, cy - k * h / 2]], np.float64)

    def opacity(self, t: float) -> float:
        return ease("out_quad", t / (self.enter * 0.6)) if self.enter > 0 else 1.0

    def draw(self, frame: np.ndarray, t: float) -> np.ndarray:
        """Draw in place; returns the matrix used (light effects follow the product with it)."""
        H, W = frame.shape[:2]
        m = self.matrix(t, W, H)
        op = self.opacity(t)
        if self.shadow > 0:   # soft shadow a little below (light from above), made at quarter size: it is a blur
            q = 4
            sm = m / q
            sm[1, 2] += 0.018 * H / q
            a = cv2.warpAffine(self.cut[..., 3], sm, (W // q, H // q), flags=cv2.INTER_LINEAR,
                               borderMode=cv2.BORDER_CONSTANT)
            a = cv2.GaussianBlur(a, (0, 0), 0.012 * H / q) * (self.shadow * op)
            a = cv2.resize(a, (W, H), interpolation=cv2.INTER_LINEAR)
            frame *= 1.0 - a[..., None]
        compose.place_matrix(frame, self.cut, m, opacity=op)
        return m
