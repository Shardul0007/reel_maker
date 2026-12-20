"""Chat hook: a message thread that types itself out, the opening of template T1 (Kkuber style).

Incoming messages (white, left) are each preceded by a "typing" bubble with three bouncing dots; outgoing ones (light
green, right) pop straight in. Bubbles stack downward from the top of the safe zone and, if the thread grows past the
bottom of the safe zone, the whole thread scrolls up with an eased glide, like a real chat.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import skia

from ..engine import compose
from ..engine.easing import ease
from ..engine.format import SAFE_BOTTOM, SAFE_LEFT, SAFE_RIGHT, SAFE_TOP, Format
from ..text import skia_text as st

IN_BG, OUT_BG, TEXT = "#FFFFFF", "#DCF8C6", "#111B21"
TYPING = 0.55            # seconds the typing dots show before an incoming message


def _bubble(w: float, h: float, colour: str, side: str, radius: float) -> np.ndarray:
    """Rounded bubble with a small tail at the top outer corner, premultiplied RGBA."""
    tail = radius * 0.7
    W, H = int(np.ceil(w + tail)), int(np.ceil(h))
    info = skia.ImageInfo.Make(W, H, skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType)
    surf = skia.Surface.MakeRaster(info)
    c = surf.getCanvas()
    c.clear(skia.ColorTRANSPARENT)
    r, g, b = (int(round(v * 255)) for v in compose.hex_rgb(colour))
    paint = skia.Paint(AntiAlias=True, Color=skia.Color(r, g, b))
    x0 = tail if side == "in" else 0.0
    c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(x0, 0, w, h), radius, radius), paint)
    path = skia.Path()
    if side == "in":
        path.moveTo(0, 0); path.lineTo(tail + radius, 0); path.lineTo(tail + radius * 0.2, radius * 1.2)
    else:
        path.moveTo(W, 0); path.lineTo(W - tail - radius, 0); path.lineTo(W - tail - radius * 0.2, radius * 1.2)
    path.close()
    c.drawPath(path, paint)
    return compose.to_float(surf.makeImageSnapshot().toarray())


def _shadowed(sprite: np.ndarray, blur_px: float) -> np.ndarray:
    import cv2
    pad = int(blur_px * 2) + 2
    big = np.pad(sprite, ((pad, pad), (pad, pad), (0, 0)))
    sh = cv2.GaussianBlur(big[..., 3], (0, 0), blur_px) * 0.18
    sh = np.roll(sh, int(blur_px * 0.6), axis=0)
    out = np.zeros_like(big)
    out[..., 3] = sh * (1 - big[..., 3]) + big[..., 3]
    out[..., :3] = big[..., :3]
    return out


@dataclass
class Message:
    text: str
    side: str = "in"          # "in" | "out"


class ChatThread:
    def __init__(self, messages: list[Message], fmt: Format, start: float = 0.2, gap: float = 0.75,
                 size: float = 0.038, family: str = "Baloo 2"):
        W, H = fmt.size
        self.fmt, self.start = fmt, start
        style = st.TextStyle(family=family, size=size, color=TEXT, shadow=0.0, line_spacing=0.95)
        pad_x, pad_y = 0.035 * W, 0.010 * H
        radius = 0.022 * H
        max_w = 0.68
        self.items = []
        y = SAFE_TOP * H + 0.03 * H
        t = start
        for m in messages:
            block = st.layout(m.text, style, fmt, max_width=max_w, align="left")
            bw, bh = block.width + 2 * pad_x, block.height + 2 * pad_y
            bubble = _shadowed(_bubble(bw, bh, IN_BG if m.side == "in" else OUT_BG, m.side, radius), 0.006 * H)
            tail = radius * 0.7
            pad = (bubble.shape[1] - int(np.ceil(bw + tail))) / 2
            if m.side == "in":
                x_left = SAFE_LEFT * W - pad
            else:
                x_left = SAFE_RIGHT * W - bubble.shape[1] + pad
            text_x = x_left + pad + (tail if m.side == "in" else 0) + pad_x
            text_y = y + pad_y
            typing_at = t if m.side == "in" else None
            show = t + (TYPING if m.side == "in" else 0.0)
            self.items.append(dict(bubble=bubble, x=x_left + bubble.shape[1] / 2, y=y + bh / 2, h=bh,
                                   block=block, tx=text_x, ty=text_y, show=show, typing=typing_at, side=m.side,
                                   dots_x=x_left + pad + tail + 0.05 * W))
            y += bh + 0.014 * H
            t = show + gap
        # centre the finished thread in the safe zone (it scrolls only if it is taller than the zone)
        room = (SAFE_BOTTOM - SAFE_TOP) * H
        used = y - 0.014 * H - (SAFE_TOP * H + 0.03 * H)
        shift = max(0.0, (room - used) / 2 - 0.03 * H)
        for it in self.items:
            it["y"] += shift
            it["ty"] += shift
        y += shift
        self.end_y = y
        self.typing_bubble = _bubble(0.20 * W, 0.058 * H, IN_BG, "in", 0.022 * H)
        self.done = t - gap
        self.dot = self._dot(0.0085 * H)
        # the thread only ever shows between the top of the safe zone and a little below its bottom: draw that band
        self._band = (int(SAFE_TOP * H), min(H, int((SAFE_BOTTOM + 0.05) * H)))
        y0, y1 = self._band
        self._fade = np.clip((np.arange(y0, y1, dtype=np.float32) - SAFE_TOP * H) / (0.035 * H), 0, 1)[:, None, None]
        self._still = None                    # the finished thread, once nothing moves any more

    @staticmethod
    def _dot(r: float) -> np.ndarray:
        n = int(math.ceil(r)) + 2
        ys, xs = np.mgrid[-n:n + 1, -n:n + 1].astype(np.float32)
        a = np.clip(r - np.sqrt(xs ** 2 + ys ** 2) + 0.5, 0, 1)
        out = np.zeros((*a.shape, 4), np.float32)
        out[..., :3] = a[..., None] * 0.55
        out[..., 3] = a
        return out

    def scroll(self, t: float) -> float:
        """How far (px) the thread has scrolled up at time t, so the newest bubble stays inside the safe zone."""
        H = self.fmt.height
        limit = SAFE_BOTTOM * H
        off = 0.0
        for it in self.items:
            if t < it["show"]:
                break
            over = it["y"] + it["h"] / 2 - limit
            if over > 0:
                k = ease("in_out_cubic", (t - it["show"]) / 0.35)
                off = max(off, over * k)
        return off

    def draw(self, frame: np.ndarray, t: float) -> None:
        """Bubbles are drawn into their own layer, which fades out above the safe zone: old messages scroll away
        under a soft edge instead of running into Instagram's header."""
        y0, y1 = self._band
        still = t >= self.done + 0.45                 # every bubble has landed and the scroll has settled
        if still and self._still is not None:
            layer = self._still
        else:
            layer = np.zeros((y1 - y0, self.fmt.width, 4), np.float32)
            self._draw(layer, t, -y0)
            layer *= self._fade
            if still:
                self._still = layer
        sub = frame[y0:y1]
        sub *= 1.0 - layer[..., 3:4]
        sub += layer[..., :3]

    def _draw(self, frame: np.ndarray, t: float, oy: float = 0.0) -> None:
        H = self.fmt.height
        dy = -self.scroll(t) + oy
        for it in self.items:
            if it["typing"] is not None and it["typing"] <= t < it["show"]:
                tb = self.typing_bubble
                W = self.fmt.width
                cy = it["y"] - it["h"] / 2 + 0.029 * H + dy
                left = SAFE_LEFT * W
                compose.place(frame, tb, left + tb.shape[1] / 2, cy)
                for k in range(3):
                    bounce = max(0.0, math.sin(2 * math.pi * (2.2 * (t - it["typing"]) - k * 0.18)))
                    compose.place(frame, self.dot, left + 0.085 * W + k * 0.035 * W,
                                  cy - bounce * 0.008 * H)
                continue
            local = (t - it["show"]) / 0.32
            if local <= 0:
                continue
            scale = 0.82 + 0.18 * ease("out_back", local)
            alpha = ease("out_quad", local * 1.8)
            rise = (1 - ease("out_cubic", local)) * 0.015 * H
            # draw bubble and text into a temporary layer so they scale together around the bubble's centre
            compose.place(frame, it["bubble"], it["x"], it["y"] + dy + rise, scale=scale, opacity=alpha)
            for w in it["block"].words:
                wx = it["x"] + (it["tx"] + w.x - it["x"]) * scale
                wy = it["y"] + (it["ty"] + w.y - it["y"]) * scale + dy + rise
                compose.place(frame, w.sprite, wx, wy, scale=scale, opacity=alpha)
