"""Transitions between two moving scenes. a = outgoing frame, b = incoming, p = 0..1."""
from __future__ import annotations

import math

import cv2
import numpy as np

from .util import clamp01, ease, hex_bgr


def _zoom(img, z):
    if abs(z - 1) < 1e-3:
        return img
    H, W = img.shape[:2]
    M = cv2.getRotationMatrix2D((W / 2, H / 2), 0, z)
    return cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)


def _soft_blur(img, amount):
    if amount < 0.02:
        return img
    H, W = img.shape[:2]
    small = cv2.resize(img, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (0, 0), 0.5 + 6 * amount)
    return cv2.resize(small, (W, H), interpolation=cv2.INTER_LINEAR)


class Transitioner:
    def __init__(self, W, H, brand_hex="#000000"):
        self.W, self.H = W, H
        q = 4
        yy, xx = np.mgrid[0:H // q, 0:W // q].astype(np.float32)
        self.diag = (xx / (W // q) * 0.55 + yy / (H // q) * 0.45)
        self.brand = np.full((H, W, 3), hex_bgr(brand_hex), np.uint8)

    def __call__(self, kind: str, a: np.ndarray, b: np.ndarray, p: float) -> np.ndarray:
        W, H = self.W, self.H
        if kind == "cut":
            return b
        if kind == "crossfade":
            e = ease("in_out", p)
            return cv2.addWeighted(a, 1 - e, b, e, 0)
        if kind == "flash":
            e = ease("in_out", p)
            out = cv2.addWeighted(a, 1 - e, b, e, 0)
            peak = max(0.0, 1 - abs(p - 0.5) * 2.6)
            return cv2.add(out, np.full_like(out, int(235 * peak)))
        if kind == "dip":
            if p < 0.5:
                e = ease("in_out", p * 2)
                return cv2.addWeighted(a, 1 - e, self.brand, e, 0)
            e = ease("in_out", (p - 0.5) * 2)
            return cv2.addWeighted(self.brand, 1 - e, b, e, 0)
        if kind == "zoom_blur":
            if p < 0.5:
                k = ease("in", p * 2)
                fa = _soft_blur(_zoom(a, 1 + 0.35 * k), k)
                return cv2.addWeighted(fa, 1 - 0.3 * k, _soft_blur(_zoom(b, 1.25), 1.0), 0.3 * k, 0)
            k = ease("out", (p - 0.5) * 2)
            fb = _soft_blur(_zoom(b, 1.25 - 0.25 * k), 1 - k)
            return fb if k > 0.6 else cv2.addWeighted(_soft_blur(_zoom(a, 1.35), 1.0), 0.3 * (1 - k), fb, 1 - 0.3 * (1 - k), 0)
        if kind in ("whip_left", "whip_right"):
            e = ease("in_out", p)
            d = -1 if kind == "whip_left" else 1
            off = int(e * W)
            out = np.empty_like(a)
            if d < 0:
                out[:, :W - off] = a[:, off:]
                out[:, W - off:] = b[:, :off]
            else:
                out[:, off:] = a[:, :W - off]
                out[:, :off] = b[:, W - off:]
            k = int(W * 0.12 * math.sin(p * math.pi)) | 1
            if k > 3:
                out = cv2.blur(out, (k, 1))
            return out
        if kind == "slide_up":
            e = ease("out", p)
            off = int(e * H)
            out = a.copy()
            shift = int(e * H * 0.25)
            if shift:
                out[:H - shift] = a[shift:]
            out = cv2.convertScaleAbs(out, alpha=1 - 0.5 * e)
            if off:
                out[H - off:] = b[:off]
            return out
        if kind == "luma_wipe":
            c = -0.15 + 1.3 * ease("in_out", p)
            m = np.clip((self.diag - c) / 0.18 + 0.5, 0, 1)          # 1 = still a
            m = cv2.resize(m, (W, H), interpolation=cv2.INTER_LINEAR)[..., None]
            return (a.astype(np.float32) * m + b.astype(np.float32) * (1 - m)).astype(np.uint8)
        return b
