"""Price tag stamp and offer badge.

Prices and offers come only from the shop owner (golden rule 3): the story schema refuses a badge or caption whose
amount is not in the owner's facts (director/schema.py), so nothing here ever invents a number.

Both stamp in: they drop from 1.7x with a firm landing (out_back), settle to a small tilt, and give one soft pulse.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import skia

from ..engine import compose
from ..engine.easing import ease
from ..engine.format import Format
from ..text import skia_text as st


def _canvas(w: int, h: int):
    info = skia.ImageInfo.Make(w, h, skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType)
    surf = skia.Surface.MakeRaster(info)
    c = surf.getCanvas()
    c.clear(skia.ColorTRANSPARENT)
    return surf, c


def _paint(colour: str, alpha: float = 1.0, stroke: float = 0.0) -> skia.Paint:
    r, g, b = (int(round(v * 255)) for v in compose.hex_rgb(colour))
    p = skia.Paint(AntiAlias=True, Color=skia.Color(r, g, b, int(alpha * 255)))
    if stroke:
        p.setStyle(skia.Paint.kStroke_Style)
        p.setStrokeWidth(stroke)
    return p


def _with_text(surf, block: st.Block, cx: float, cy: float) -> np.ndarray:
    img = compose.to_float(surf.makeImageSnapshot().toarray())
    ox, oy = cx - block.width / 2, cy - block.height / 2
    for w in block.words:
        compose.place(img, w.sprite, ox + w.x, oy + w.y)
    return img


def price_tag(text: str, fmt: Format, colour: str = "#FFD23F", text_colour: str = "#1A1A1A",
              size: float = 0.05) -> np.ndarray:
    """A shop price tag: a card with a pointed left end and a punched hole, the price in bold."""
    block = st.layout(text, st.TextStyle(size=size, color=text_colour, shadow=0.0), fmt)
    h = block.height + 0.03 * fmt.height
    point = h * 0.45
    w = block.width + point + 0.07 * fmt.width
    pad = int(0.02 * fmt.height)
    surf, c = _canvas(int(w) + 2 * pad, int(h) + 2 * pad)
    path = skia.Path()
    x0, y0 = pad, pad
    path.moveTo(x0 + point, y0)
    path.lineTo(x0 + w - h * 0.15, y0)
    path.quadTo(x0 + w, y0, x0 + w, y0 + h * 0.15)
    path.lineTo(x0 + w, y0 + h * 0.85)
    path.quadTo(x0 + w, y0 + h, x0 + w - h * 0.15, y0 + h)
    path.lineTo(x0 + point, y0 + h)
    path.lineTo(x0, y0 + h / 2)
    path.close()
    shadow = _paint("#000000", 0.28)
    shadow.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, pad * 0.35))
    c.save(); c.translate(0, pad * 0.3); c.drawPath(path, shadow); c.restore()
    c.drawPath(path, _paint(colour))
    hole = skia.Paint(AntiAlias=True, BlendMode=skia.BlendMode.kClear)
    c.drawCircle(x0 + point * 0.7, y0 + h / 2, h * 0.08, hole)
    return _with_text(surf, block, x0 + point + (w - point) / 2, y0 + h / 2)


def offer_badge(text: str, fmt: Format, colour: str = "#E63946", text_colour: str = "#FFFFFF",
                size: float = 0.036) -> np.ndarray:
    """A round rosette with a scalloped edge and a thin inner ring, the offer in two or three short lines."""
    block = st.layout(text, st.TextStyle(size=size, color=text_colour, shadow=0.0, line_spacing=0.9), fmt,
                      max_width=0.26)
    r = max(block.width, block.height) / 2 + 0.03 * fmt.width
    pad = int(0.02 * fmt.height)
    n = int(2 * (r * 1.12) + 2 * pad)
    surf, c = _canvas(n, n)
    cx = cy = n / 2
    path = skia.Path()
    teeth = 22
    for i in range(teeth * 2 + 1):
        a = math.pi * i / teeth
        rr = r * (1.12 if i % 2 == 0 else 1.02)
        x, y = cx + rr * math.cos(a), cy + rr * math.sin(a)
        path.moveTo(x, y) if i == 0 else path.lineTo(x, y)
    path.close()
    shadow = _paint("#000000", 0.3)
    shadow.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, pad * 0.35))
    c.save(); c.translate(0, pad * 0.3); c.drawPath(path, shadow); c.restore()
    c.drawPath(path, _paint(colour))
    c.drawCircle(cx, cy, r * 0.9, _paint("#FFFFFF", 0.85, stroke=max(1.5, r * 0.03)))
    return _with_text(surf, block, cx, cy)


@dataclass
class Badge:
    sprite: np.ndarray
    x: float               # px, centre
    y: float
    start: float = 0.4
    angle: float = -8.0

    def draw(self, frame: np.ndarray, t: float, scene_end: float) -> None:
        local = (t - self.start) / 0.38
        if local <= 0:
            return
        scale = 1.0 + 0.7 * (1 - ease("out_back", local))
        alpha = ease("out_quad", local * 2.5)
        pulse = 0.04 * math.exp(-((t - self.start - 0.55) / 0.12) ** 2)       # one soft beat after landing
        leave = 1.0 - ease("in_quad", (t - (scene_end - 0.2)) / 0.2) if t > scene_end - 0.2 else 1.0
        angle = self.angle * ease("out_cubic", local) + 6 * (1 - ease("out_cubic", local))
        compose.place(frame, self.sprite, self.x, self.y, scale=scale + pulse, opacity=alpha * leave,
                      angle_deg=angle)
