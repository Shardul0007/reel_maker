"""Compositing on float frames. A frame is float32 RGB in [0, 1], shape (H, W, 3); a sprite is float32 RGBA with
premultiplied alpha, shape (h, w, 4). Sprites are placed with sub-pixel position and scale, so slow moves don't step.
"""
from __future__ import annotations

import math

import cv2
import numpy as np


def to_float(img_u8: np.ndarray) -> np.ndarray:
    return np.multiply(img_u8, np.float32(1.0 / 255.0), dtype=np.float32)        # one pass


def to_u8(frame: np.ndarray) -> np.ndarray:
    """Rounded and saturated to 0..255 in one SIMD pass (frames are never negative)."""
    return cv2.convertScaleAbs(frame, alpha=255.0)


def premultiply(rgba_u8: np.ndarray) -> np.ndarray:
    f = to_float(rgba_u8)
    f[..., :3] *= f[..., 3:4]
    return f


def hex_rgb(color: str) -> tuple[float, float, float]:
    c = color.lstrip("#")
    if len(c) != 6:
        raise ValueError(f"colour must be #RRGGBB, got {color!r}")
    return tuple(int(c[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def place(dst: np.ndarray, sprite: np.ndarray, cx: float, cy: float, scale: float = 1.0,
          opacity: float = 1.0, angle_deg: float = 0.0, additive: bool = False) -> None:
    """Draw sprite (premultiplied RGBA) centred at frame point (cx, cy), scaled and rotated, in place on dst.
    additive=True adds light (glints, dust) instead of covering what is below."""
    if opacity <= 0.001 or scale <= 0.001:
        return
    h, w = sprite.shape[:2]
    H, W = dst.shape[:2]
    rad = math.radians(angle_deg)
    cos, sin = math.cos(rad) * scale, math.sin(rad) * scale
    half_w = (abs(cos) * w + abs(sin) * h) / 2
    half_h = (abs(sin) * w + abs(cos) * h) / 2
    x0, y0 = int(math.floor(cx - half_w)) - 1, int(math.floor(cy - half_h)) - 1
    x1, y1 = int(math.ceil(cx + half_w)) + 2, int(math.ceil(cy + half_h)) + 2
    cx0, cy0, cx1, cy1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
    if cx0 >= cx1 or cy0 >= cy1:
        return
    # sprite pixel (u, v) -> ROI pixel: rotate/scale about the sprite centre, then move to (cx, cy) in ROI coords
    m = np.array([[cos, -sin, 0.0], [sin, cos, 0.0]], dtype=np.float64)
    sc = np.array([(w - 1) / 2, (h - 1) / 2])
    m[:, 2] = np.array([cx - cx0, cy - cy0]) - m[:, :2] @ sc
    roi = cv2.warpAffine(sprite, m, (cx1 - cx0, cy1 - cy0), flags=cv2.INTER_LINEAR,
                         borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    if opacity < 1:
        roi *= opacity
    _blend(dst[cy0:cy1, cx0:cx1], roi, additive)


def over_full(dst: np.ndarray, layer_rgb: np.ndarray, alpha: np.ndarray) -> None:
    """dst = layer over dst with a full-frame alpha (H, W) or (H, W, 1), straight (not premultiplied) colour."""
    a = alpha if alpha.ndim == 3 else alpha[..., None]
    dst *= 1.0 - a
    dst += layer_rgb * a


def screen(dst: np.ndarray, light: np.ndarray) -> None:
    """Screen blend light onto dst in place: brightens without clipping hard."""
    dst += light - dst * light


def place_matrix(dst: np.ndarray, sprite: np.ndarray, m: np.ndarray, opacity: float = 1.0) -> None:
    """Draw sprite (premultiplied RGBA) through affine matrix m (sprite px -> frame px), only over its box."""
    if opacity <= 0.001:
        return
    h, w = sprite.shape[:2]
    H, W = dst.shape[:2]
    corners = np.array([[0, 0], [w, 0], [0, h], [w, h]], np.float64) @ m[:, :2].T + m[:, 2]
    x0, y0 = np.floor(corners.min(0)).astype(int) - 1
    x1, y1 = np.ceil(corners.max(0)).astype(int) + 2
    x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
    if x0 >= x1 or y0 >= y1:
        return
    mm = m.copy()
    mm[:, 2] -= (x0, y0)
    roi = cv2.warpAffine(sprite, mm, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR,
                         borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    if opacity < 1:
        roi *= opacity
    _blend(dst[y0:y1, x0:x1], roi, False)


def _blend(region: np.ndarray, roi: np.ndarray, additive: bool) -> None:
    """roi (premultiplied RGBA) onto region, which is RGB (a frame) or premultiplied RGBA (another sprite)."""
    c = region.shape[2]
    if additive:
        region[..., :3] += roi[..., :3]
        return
    a = roi[..., 3]
    if c == 3 and roi.dtype == np.float32 and region.dtype == np.float32:   # a frame: OpenCV in place, bit-identical, ~3x faster
        cv2.multiply(region, cv2.merge((1.0 - a,) * 3), dst=region)
        cv2.add(region, cv2.cvtColor(roi, cv2.COLOR_RGBA2RGB), dst=region)
        return
    region *= (1.0 - a)[..., None]
    region += roi[..., :c]
