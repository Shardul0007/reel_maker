"""Captions drawn with Skia: each word is shaped (HarfBuzz) and rendered once into a sprite with its stroke, fill and
shadow; reelkit breaks lines itself and animates the word sprites per frame.

Breaking lines at spaces is safe for Hindi: conjuncts and matras never cross a space, so shaping word by word gives
the same glyphs as shaping the whole line.

Text effects in this module: word_pop (words pop in one by one, accent colour on key words) and fade. Typewriter,
chat hook, slide-up with highlight bar and badges come in milestone 3.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional, Sequence

import cv2
import numpy as np
import skia

from ..engine import compose
from ..engine.easing import ease
from ..engine.format import SAFE_BOTTOM, SAFE_LEFT, SAFE_RIGHT, SAFE_TOP, Format
from . import fonts

# Named caption positions: y of the block's centre, as a share of frame height. All inside the safe zone.
POSITIONS = {"top": 0.20, "upper": 0.32, "center": 0.48, "lower": 0.66}


@dataclass(frozen=True)
class TextStyle:
    family: str = "Baloo 2"
    size: float = 0.055               # font size as a share of frame height
    color: str = "#FFFFFF"
    accent_color: str = "#FFD23F"
    stroke: float = 0.0               # outline width as a share of font size (0 = none)
    stroke_color: str = "#1A1A1A"
    shadow: float = 0.55              # shadow opacity (0 = none)
    shadow_blur: float = 0.10         # blur radius as a share of font size
    shadow_offset: tuple[float, float] = (0.0, 0.05)   # share of font size
    line_spacing: float = 0.85


@dataclass
class Word:
    text: str
    sprite: np.ndarray        # premultiplied RGBA float32
    x: float                  # centre of the word's ink box, in block coordinates (px)
    y: float
    accent: bool
    line: int


@dataclass
class Block:
    words: list[Word]
    width: float
    height: float
    lines: int = 1
    style: Optional[TextStyle] = None


def _paint(color: str, stroke_px: float = 0.0) -> skia.Paint:
    r, g, b = (int(round(c * 255)) for c in compose.hex_rgb(color))
    p = skia.Paint(AntiAlias=True)
    p.setColor(skia.Color(r, g, b))
    if stroke_px > 0:
        p.setStyle(skia.Paint.kStroke_Style)
        p.setStrokeWidth(stroke_px)
        p.setStrokeJoin(skia.Paint.kRound_Join)
    return p


def _paragraph(text: str, family: str, size_px: float, paint: skia.Paint) -> skia.textlayout.Paragraph:
    tl = skia.textlayout
    ts = tl.TextStyle()
    ts.setFontFamilies([family])
    ts.setFontSize(size_px)
    ts.setForegroundPaint(paint)
    ps = tl.ParagraphStyle()
    ps.setTextStyle(ts)
    b = tl.ParagraphBuilder.make(ps, fonts.collection(), skia.Unicodes.ICU.Make())
    b.addText(text)
    pg = b.Build()
    pg.layout(100000)
    return pg


def _surface(w: int, h: int) -> skia.Surface:
    info = skia.ImageInfo.Make(w, h, skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType)
    return skia.Surface.MakeRaster(info)


def word_sprite(text: str, style: TextStyle, size_px: float, accent: bool = False) -> tuple[np.ndarray, float, float]:
    """(sprite, advance width, line height) for one word: stroke under fill, blurred shadow under both."""
    stroke_px = style.stroke * size_px
    fill = _paragraph(text, style.family, size_px, _paint(style.accent_color if accent else style.color))
    adv, line_h = fill.MaxIntrinsicWidth, fill.Height
    blur = style.shadow_blur * size_px if style.shadow > 0 else 0.0
    off = (style.shadow_offset[0] * size_px, style.shadow_offset[1] * size_px) if style.shadow > 0 else (0.0, 0.0)
    pad = int(np.ceil(stroke_px + 2 * blur + max(abs(off[0]), abs(off[1])) + 2))
    w, h = int(np.ceil(adv)) + 2 * pad, int(np.ceil(line_h)) + 2 * pad
    surf = _surface(w, h)
    canvas = surf.getCanvas()
    canvas.clear(skia.ColorTRANSPARENT)
    if stroke_px > 0:
        _paragraph(text, style.family, size_px, _paint(style.stroke_color, 2 * stroke_px)).paint(canvas, pad, pad)
    fill.paint(canvas, pad, pad)
    ink = compose.to_float(surf.makeImageSnapshot().toarray())         # premultiplied RGBA
    if style.shadow > 0:
        a = ink[..., 3]
        shift = np.float32([[1, 0, off[0]], [0, 1, off[1]]])
        sa = cv2.warpAffine(a, shift, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        if blur > 0:
            sa = cv2.GaussianBlur(sa, (0, 0), blur / 2)
        sa *= style.shadow
        out = np.zeros_like(ink)
        out[..., 3] = sa                                                  # black shadow: colour 0, premultiplied
        out[..., :3] *= 1 - ink[..., 3:4]
        out[..., 3] *= 1 - ink[..., 3]
        out += ink
        ink = out
    return ink, adv, line_h


def _clean(word: str) -> str:
    return re.sub(r"[^\w\u0900-\u097F]", "", word).lower()


def layout(text: str, style: TextStyle, fmt: Format, accents: Sequence[str] = (),
           max_width: float = SAFE_RIGHT - SAFE_LEFT) -> Block:
    """Words placed in lines no wider than max_width (share of frame width), centred. Accents are matched
    case-insensitively, ignoring punctuation; a phrase in accents marks each of its words."""
    size_px = style.size * fmt.height
    want = {_clean(w) for a in accents for w in a.split()}
    max_px = max_width * fmt.width
    space = _paragraph("a a", style.family, size_px, _paint("#FFFFFF")).MaxIntrinsicWidth - \
        _paragraph("aa", style.family, size_px, _paint("#FFFFFF")).MaxIntrinsicWidth
    lines: list[list[tuple[str, np.ndarray, float, bool]]] = []
    line_h = 0.0
    for para in text.split("\n"):
        current, width = [], 0.0
        for raw in para.split():
            accent = _clean(raw) in want
            sprite, adv, lh = word_sprite(raw, style, size_px, accent)
            line_h = max(line_h, lh)
            add = adv if not current else space + adv
            if current and width + add > max_px:
                lines.append(current)
                current, width, add = [], 0.0, adv
            current.append((raw, sprite, adv, accent))
            width += add
        if current:
            lines.append(current)
    step = line_h * style.line_spacing
    words, block_w = [], 0.0
    widths = [sum(a for _, _, a, _ in ln) + space * (len(ln) - 1) for ln in lines]
    block_w = max(widths, default=0.0)
    for li, (ln, lw) in enumerate(zip(lines, widths)):
        x = (block_w - lw) / 2
        for raw, sprite, adv, accent in ln:
            words.append(Word(raw, sprite, x + adv / 2, li * step + line_h / 2, accent, li))
            x += adv + space
    return Block(words, block_w, step * (len(lines) - 1) + line_h, len(lines), style)


def anchor(block: Block, fmt: Format, position) -> tuple[float, float]:
    """Frame position (px) of the block's top-left so its centre sits at the named slot or (x, y) fractions,
    kept inside the safe zone."""
    cx, cy = (0.5, POSITIONS[position]) if isinstance(position, str) else position
    x = cx * fmt.width - block.width / 2
    y = cy * fmt.height - block.height / 2
    x = min(max(x, SAFE_LEFT * fmt.width), SAFE_RIGHT * fmt.width - block.width)
    y = min(max(y, SAFE_TOP * fmt.height), SAFE_BOTTOM * fmt.height - block.height)
    return x, y


@dataclass
class Animation:
    style: str = "word_pop"        # "word_pop" | "fade"
    start: float = 0.2             # seconds into the scene
    end: Optional[float] = None    # when it leaves; None = stays to the end of the scene
    stagger: float = 0.09          # word_pop: delay between words
    pop: float = 0.38              # word_pop: how long one word takes to land
    out: float = 0.25              # fade-out time at the end


def draw(frame: np.ndarray, block: Block, origin: tuple[float, float], t: float, anim: Animation,
         scene_end: float) -> None:
    """Draw the block at scene time t in place."""
    end = anim.end if anim.end is not None else scene_end
    if t < anim.start or t > end + 1e-6:
        return
    leave = 1.0 - ease("in_quad", (t - (end - anim.out)) / anim.out) if anim.out > 0 and t > end - anim.out else 1.0
    ox, oy = origin
    for i, w in enumerate(block.words):
        if anim.style == "word_pop":
            local = (t - anim.start - i * anim.stagger) / anim.pop
            if local <= 0:
                continue
            scale = 0.55 + 0.45 * ease("out_back", local)
            alpha = ease("out_quad", local * 2.2)
        elif anim.style == "fade":
            local = (t - anim.start) / 0.35
            scale, alpha = 1.0, ease("out_sine", local)
        else:
            raise ValueError(f"unknown text animation {anim.style!r}")
        compose.place(frame, w.sprite, ox + w.x, oy + w.y, scale=scale, opacity=alpha * leave)


@dataclass
class Caption:
    """A laid-out caption ready to draw: what the timeline keeps per scene."""
    block: Block
    origin: tuple[float, float]
    anim: Animation = field(default_factory=Animation)

    def draw(self, frame: np.ndarray, t: float, scene_end: float) -> None:
        draw(frame, self.block, self.origin, t, self.anim, scene_end)
