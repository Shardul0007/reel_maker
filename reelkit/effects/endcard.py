"""End card: the shop's logo, name (and Hindi name), area, a WhatsApp pill and the AI label, from the shop profile.

The logo is always the owner's file, pasted as it is: it is never drawn by AI. Elements pop in one after another.
The AI label is always there (the QA step checks for it).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
import skia

from ..engine import compose
from ..engine.easing import ease
from ..engine.format import SAFE_BOTTOM, SAFE_TOP, Format
from ..text import skia_text as st

AI_LABEL = "AI-generated images"
WHATSAPP_GREEN = "#25D366"


def _pill(text: str, fmt: Format, color: str = WHATSAPP_GREEN, scale: float = 1.0) -> np.ndarray:
    """A rounded pill with white text, as premultiplied RGBA."""
    style = st.TextStyle(size=0.030 * scale, color="#FFFFFF", shadow=0)
    block = st.layout(text, style, fmt, max_width=0.8)
    pad_x, pad_y = 0.045 * fmt.width * scale, 0.012 * fmt.height * scale
    w, h = int(block.width + 2 * pad_x), int(block.height + 2 * pad_y)
    info = skia.ImageInfo.Make(w, h, skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType)
    surf = skia.Surface.MakeRaster(info)
    c = surf.getCanvas()
    c.clear(skia.ColorTRANSPARENT)
    r, g, b = (int(round(v * 255)) for v in compose.hex_rgb(color))
    c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeWH(w, h), h / 2, h / 2), skia.Paint(AntiAlias=True, Color=skia.Color(r, g, b)))
    sprite = compose.to_float(surf.makeImageSnapshot().toarray())
    for word in block.words:
        compose.place(sprite, word.sprite, pad_x + word.x, pad_y + word.y)
    return sprite


def load_logo(path: Path) -> np.ndarray:
    img = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if img is None:
        raise FileNotFoundError(f"cannot read logo {path}")
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA)
    elif img.shape[2] == 3:
        img = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)
    return compose.premultiply(cv2.cvtColor(img, cv2.COLOR_BGRA2RGBA))


@dataclass
class Item:
    sprite: Optional[np.ndarray] = None       # a single sprite (logo, pill) ...
    caption: Optional[st.Caption] = None      # ... or a text block
    center: tuple[float, float] = (0.5, 0.5)  # px, for sprites
    delay: float = 0.0
    logo: bool = False                        # logo: revealed by a growing circle, then one shine sweep


class EndCard:
    """Built once per reel. The stack is laid out, shrunk step by step until it fits the safe zone, then centred
    vertically in it, so a long shop name or a missing logo never pushes anything under Instagram's buttons."""

    SCALES = (1.0, 0.92, 0.84, 0.76, 0.68)

    def __init__(self, fmt: Format, name: str, area: Optional[str] = None, name_local: Optional[str] = None,
                 whatsapp: Optional[str] = None, logo: Optional[Path] = None, title: Optional[str] = None,
                 accent: str = "#FFD23F"):
        self.fmt = fmt
        logo_img = load_logo(logo) if logo else None
        room = (SAFE_BOTTOM - 0.02) - (SAFE_TOP + 0.06)
        for s in self.SCALES:
            items, height = self._stack(s, name, area, name_local, whatsapp, logo_img, title, accent)
            if height <= room:
                break
        else:
            raise ValueError(f"end card does not fit the safe zone even at {self.SCALES[-1]:.0%} size")
        top = (SAFE_TOP + 0.06) + (room - height) / 2
        dy = top * fmt.height
        for it in items:                                     # move the stack from y = 0 to its centred place
            if it.caption is not None:
                it.caption.origin = (it.caption.origin[0], it.caption.origin[1] + dy)
            else:
                it.center = (it.center[0], it.center[1] + dy)
        self.items, self.top, self.bottom = items, top, top + height

    def _stack(self, s, name, area, name_local, whatsapp, logo_img, title, accent):
        """Items stacked from y = 0 at scale s; returns (items, total height as a share of frame height)."""
        fmt = self.fmt
        W, H = fmt.width, fmt.height
        items: list[Item] = []
        y, delay = 0.0, 0.15
        if logo_img is not None:
            k = min(0.34 * W / logo_img.shape[1], 0.16 * H / logo_img.shape[0]) * s
            lg = cv2.resize(logo_img, (max(1, int(logo_img.shape[1] * k)), max(1, int(logo_img.shape[0] * k))),
                            interpolation=cv2.INTER_AREA)
            items.append(Item(sprite=lg, center=(0.5 * W, y * H + lg.shape[0] / 2), delay=delay, logo=True))
            y += lg.shape[0] / H + 0.04 * s
            delay += 0.25

        def text(t, style, gap, anim="word_pop"):
            """Stack a text block with its top at y, then move y below it."""
            nonlocal y, delay
            block = st.layout(t, style, fmt)
            origin = (W / 2 - block.width / 2, y * H)
            items.append(Item(caption=st.Caption(block, origin, st.Animation(style=anim, start=delay, out=0)),
                              delay=delay))
            y += block.height / H + gap * s
            delay += 0.22

        if title:
            text(title, st.TextStyle(size=0.040 * s, color=accent), 0.012)
        text(name, st.TextStyle(family="Baloo 2" if logo_img is not None else "Rozha One",
                                size=(0.058 if logo_img is not None else 0.068) * s), 0.012)
        if name_local:
            text(name_local, st.TextStyle(family="Rozha One", size=0.046 * s), 0.02)
        if area:
            text(area, st.TextStyle(size=0.034 * s, color="#F2E6D0"), 0.035, anim="fade")
        if whatsapp:
            pill = _pill(f"WhatsApp  {whatsapp}", fmt, scale=s)
            items.append(Item(sprite=pill, center=(0.5 * W, y * H + pill.shape[0] / 2), delay=delay))
            y += pill.shape[0] / H + 0.02 * s
            delay += 0.25
        label = st.layout(AI_LABEL, st.TextStyle(size=0.021, color="#FFFFFF", shadow=0.4), fmt)
        items.append(Item(caption=st.Caption(label, (W / 2 - label.width / 2, y * H),
                                             st.Animation(style="fade", start=0.0, out=0)), delay=0.0))
        return items, y + label.height / H

    @staticmethod
    def _logo_at(sprite: np.ndarray, local: float) -> np.ndarray:
        """The logo opened by a circle from its centre (first 0.5 s), then crossed by one diagonal shine."""
        h, w = sprite.shape[:2]
        ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
        out = sprite
        open_ = ease("out_cubic", local / 0.5)
        if open_ < 1:
            r = open_ * np.hypot(w, h) / 2
            d = np.hypot(xs - w / 2, ys - h / 2)
            out = out * np.clip((r - d) / 3 + 0.5, 0, 1)[..., None]
        s = (local - 0.55) / 0.45
        if 0 < s < 1:
            band = (xs + ys * 0.5) / (w + h * 0.5)
            g = np.exp(-((band - (s * 1.4 - 0.2)) / 0.06) ** 2) * 0.55
            out = out.copy()
            out[..., :3] += (g * out[..., 3])[..., None] * (1 - out[..., :3])
        return out

    def draw(self, frame: np.ndarray, t: float, duration: float) -> None:
        for it in self.items:
            if it.caption is not None:
                it.caption.draw(frame, t, duration + 1.0)
            elif it.logo:
                local = t - it.delay
                if local > 0:
                    compose.place(frame, self._logo_at(it.sprite, local), it.center[0], it.center[1])
            else:
                local = (t - it.delay) / 0.45
                if local <= 0:
                    continue
                compose.place(frame, it.sprite, it.center[0], it.center[1],
                              scale=0.7 + 0.3 * ease("out_back", local), opacity=ease("out_quad", local * 1.6))
