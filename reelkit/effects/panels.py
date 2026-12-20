"""Several images on one screen: a split screen (2) or a row of cards (3, "3 ways to wear").

Split screen: the frame is cut into a top and a bottom half with a thin line between; the top half slides in from
the left, the bottom from the right a moment later, and each half keeps a slow push in of its own.

Cards: three portrait cards fanned out (turned -5, 0 and +5 degrees, the middle one on top), with rounded corners, a
soft shadow and a short label under each, rising into place one after the other inside the safe zone.
"""
from __future__ import annotations

from typing import Optional, Sequence

import cv2
import numpy as np

from ..engine import compose
from ..engine.easing import ease
from ..engine.format import SAFE_BOTTOM, SAFE_LEFT, SAFE_RIGHT, SAFE_TOP, Format
from ..text import skia_text as st

PUSH = 1.07          # extra size each split half is prepared at, so it can push in without showing an edge


def _cover(img: np.ndarray, w: int, h: int, focus: tuple[float, float]) -> np.ndarray:
    """img cropped to the w:h aspect around focus (fractions), then resized to w x h (float RGB 0..1)."""
    ih, iw = img.shape[:2]
    k = max(w / iw, h / ih)
    cw, ch = w / k, h / k
    x0 = min(max(focus[0] * iw - cw / 2, 0), iw - cw)
    y0 = min(max(focus[1] * ih - ch / 2, 0), ih - ch)
    m = np.float32([[k, 0, -x0 * k], [0, k, -y0 * k]])
    interp = cv2.INTER_AREA if k < 1 else cv2.INTER_LANCZOS4
    out = cv2.warpAffine(img, m, (w, h), flags=interp, borderMode=cv2.BORDER_REFLECT_101)
    return compose.to_float(out) if out.dtype == np.uint8 else out


def _rounded(rgb: np.ndarray, radius: float) -> np.ndarray:
    """Premultiplied RGBA card with anti-aliased rounded corners."""
    h, w = rgb.shape[:2]
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32) + 0.5
    dx = np.maximum(np.maximum(radius - xs, xs - (w - radius)), 0)
    dy = np.maximum(np.maximum(radius - ys, ys - (h - radius)), 0)
    a = np.clip(radius - np.sqrt(dx ** 2 + dy ** 2) + 0.5, 0, 1)
    return np.concatenate([rgb * a[..., None], a[..., None]], axis=-1).astype(np.float32)


def _with_shadow(card: np.ndarray, blur: float) -> np.ndarray:
    pad = int(blur * 2.5) + 2
    big = np.pad(card, ((pad, pad), (pad, pad), (0, 0)))
    sh = cv2.GaussianBlur(big[..., 3], (0, 0), blur) * 0.45
    sh = np.roll(sh, int(blur * 0.5), axis=0)
    out = big.copy()
    out[..., 3] = big[..., 3] + sh * (1 - big[..., 3])
    return out


class Panels:
    def __init__(self, images: Sequence[np.ndarray], focus: Sequence[tuple[float, float]],
                 labels: Sequence[Optional[str]], fmt: Format, start: float = 0.1, stagger: float = 0.28,
                 enter: float = 0.55, line_color: tuple[float, float, float] = (1.0, 1.0, 1.0)):
        if len(images) not in (2, 3):
            raise ValueError("panels take 2 images (split screen) or 3 (cards)")
        self.fmt, self.start, self.stagger, self.enter = fmt, start, stagger, enter
        self.line = np.array(line_color, np.float32)
        W, H = fmt.size
        self.mode = "split" if len(images) == 2 else "cards"
        if self.mode == "split":
            self.gap = max(2, int(round(0.004 * H)))
            hh = (H - self.gap) // 2
            self.rects = [(0, 0, W, hh), (0, H - hh, W, hh)]
            self.tiles = [_cover(img, int(W * PUSH), int(hh * PUSH), f) for img, f in zip(images, focus)]
            self.labels = []
        else:
            w = int(0.30 * W)
            h = int(w * 16 / 9)
            mid = (SAFE_LEFT + SAFE_RIGHT) / 2 * W
            style = st.TextStyle(size=0.034, shadow=0.7)
            self.labels = [st.layout(l, style, fmt) if l else None for l in labels]
            label_h = max((b.height for b in self.labels if b), default=0) + 0.02 * H
            cy = min(0.48 * H, SAFE_BOTTOM * H - label_h - h / 2 - 0.02 * H)
            self.angles = (-5.0, 0.0, 5.0)
            self.rects = [(int(mid + dx * W - w / 2), int(cy - h / 2 + abs(dx) * 0.06 * H), w, h)
                          for dx in (-0.22, 0.0, 0.22)]
            self.cards = [_with_shadow(_rounded(_cover(img, w, h, f), 0.08 * w), 0.012 * H)
                          for img, f in zip(images, focus)]

    def _local(self, i: int, t: float) -> float:
        return (t - self.start - i * self.stagger) / self.enter

    def draw(self, frame: np.ndarray, t: float) -> None:
        if self.mode == "split":
            self._split(frame, t)
        else:
            self._cards(frame, t)

    def _split(self, frame: np.ndarray, t: float) -> None:
        W, H = self.fmt.size
        for i, ((x, y, w, h), tile) in enumerate(zip(self.rects, self.tiles)):
            local = self._local(i, t)
            if local <= 0:
                continue
            e = ease("out_cubic", local)
            side = -1 if i == 0 else 1
            dx = side * (1 - e) * W
            push = 1.0 + (PUSH - 1.0) * ease("in_out_sine", min(max((t - self.start) / 4.0, 0), 1))
            s = push / PUSH                                         # tile px -> panel px
            th, tw = tile.shape[:2]
            m = np.float32([[s, 0, w / 2 - s * tw / 2 + dx], [0, s, h / 2 - s * th / 2]])
            region = cv2.warpAffine(tile, m, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                                    borderValue=(0, 0, 0))
            cover = np.zeros((h, w), np.float32)
            x_lo, x_hi = max(0, int(round(dx))), min(w, int(round(dx + w)))
            if x_hi > x_lo:
                cover[:, x_lo:x_hi] = 1.0
            a = cover[..., None] * ease("out_quad", local * 2)
            frame[y:y + h, x:x + w] = frame[y:y + h, x:x + w] * (1 - a) + region * a
        if self._local(1, t) > 0:                                   # the dividing line, once both halves are in
            k = ease("out_cubic", self._local(1, t))
            y0 = self.rects[0][3]
            span = int(W * k)
            frame[y0:y0 + self.gap, (W - span) // 2:(W + span) // 2] = self.line

    def _cards(self, frame: np.ndarray, t: float) -> None:
        H = self.fmt.height
        for i in (0, 2, 1):                                         # the middle card lies on top
            (x, y, w, h), card = self.rects[i], self.cards[i]
            local = self._local(i, t)
            if local <= 0:
                continue
            rise = (1 - ease("out_cubic", local)) * 0.05 * H
            scale = 0.9 + 0.1 * ease("out_back", local)
            alpha = ease("out_quad", local * 1.8)
            compose.place(frame, card, x + w / 2, y + h / 2 + rise, scale=scale, opacity=alpha,
                          angle_deg=self.angles[i] * ease("out_cubic", local))
        for i in range(3):
            (x, y, w, h) = self.rects[i]
            local = self._local(i, t)
            rise = (1 - ease("out_cubic", local)) * 0.05 * H if local > 0 else 0.0
            block = self.labels[i]
            if block is not None:
                la = ease("out_quad", (local - 0.5) * 2)
                if la > 0:
                    ox = x + w / 2 - block.width / 2
                    oy = y + h + 0.012 * H + rise
                    for wd in block.words:
                        compose.place(frame, wd.sprite, ox + wd.x, oy + wd.y, opacity=la)
