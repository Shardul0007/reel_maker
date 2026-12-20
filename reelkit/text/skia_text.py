"""Captions drawn with Skia: each word is shaped (HarfBuzz) and rendered once into a sprite with its stroke, fill and
shadow; reelkit breaks lines itself and animates the word sprites per frame.

Breaking lines at spaces is safe for Hindi: conjuncts and matras never cross a space, so shaping word by word gives
the same glyphs as shaping the whole line.

Animations: word_pop (words pop in one by one, accent colour on key words), fade, typewriter (one grapheme cluster
at a time with a blinking cursor, so Hindi syllables appear whole) and slide_up (lines rise into place and accent words
get a highlight bar that wipes in behind them). The chat hook and badges are in effects/chat.py and effects/badges.py.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import Optional, Sequence

import cv2
import numpy as np
import skia

from ..engine import compose
from ..engine.easing import ease
from ..engine.format import SAFE_BOTTOM, SAFE_LEFT, SAFE_RIGHT, SAFE_TOP, Format
from . import fonts
from .graphemes import clusters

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
    letter_spacing: float = 0.0       # extra space between letters, share of font size; never applied to Hindi
    weight: int = 400                 # 400 regular, 600 semibold (where the family ships that weight)


@dataclass
class Word:
    text: str
    sprite: np.ndarray        # premultiplied RGBA float32
    x: float                  # centre of the word's ink box, in block coordinates (px)
    y: float
    accent: bool
    line: int
    adv: float = 0.0          # advance width (px)
    prefixes: dict = field(default_factory=dict)   # typewriter: clusters shown -> sprite


@dataclass
class Block:
    words: list[Word]
    width: float
    height: float
    lines: int = 1
    style: Optional[TextStyle] = None
    size_px: float = 0.0
    line_h: float = 0.0
    accent_mode: str = "color"


def _paint(color: str, stroke_px: float = 0.0) -> skia.Paint:
    r, g, b = (int(round(c * 255)) for c in compose.hex_rgb(color))
    p = skia.Paint(AntiAlias=True)
    p.setColor(skia.Color(r, g, b))
    if stroke_px > 0:
        p.setStyle(skia.Paint.kStroke_Style)
        p.setStrokeWidth(stroke_px)
        p.setStrokeJoin(skia.Paint.kRound_Join)
    return p


DEVANAGARI = re.compile(r"[\u0900-\u097F]")


def _paragraph(text: str, family: str, size_px: float, paint: skia.Paint, letter_spacing: float = 0.0,
               weight: int = 400) -> skia.textlayout.Paragraph:
    tl = skia.textlayout
    ts = tl.TextStyle()
    ts.setFontFamilies([family])
    ts.setFontSize(size_px)
    if weight != 400:
        ts.setFontStyle(skia.FontStyle(weight, skia.FontStyle.kNormal_Width, skia.FontStyle.kUpright_Slant))
    if letter_spacing and not DEVANAGARI.search(text):      # spacing pulls a conjunct's parts apart
        ts.setLetterSpacing(letter_spacing * size_px)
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


BAR_PAD = 0.18            # highlight bar padding each side of the word, share of font size
BAR_TEXT = "#1A1A1A"      # accent words on a highlight bar are dark, so they read on the bright bar


def word_sprite(text: str, style: TextStyle, size_px: float, accent: bool = False,
                accent_mode: str = "color") -> tuple[np.ndarray, float, float]:
    """(sprite, advance width, line height) for one word: stroke under fill, blurred shadow under both."""
    stroke_px = style.stroke * size_px
    if accent and accent_mode == "bar":
        style = replace(style, color=BAR_TEXT, stroke=0.0, shadow=0.0)
        stroke_px = 0.0
    colour = style.accent_color if accent and accent_mode == "color" else style.color
    fill = _paragraph(text, style.family, size_px, _paint(colour), style.letter_spacing, style.weight)
    adv, line_h = fill.MaxIntrinsicWidth, fill.Height
    blur = style.shadow_blur * size_px if style.shadow > 0 else 0.0
    off = (style.shadow_offset[0] * size_px, style.shadow_offset[1] * size_px) if style.shadow > 0 else (0.0, 0.0)
    pad = int(np.ceil(stroke_px + 2 * blur + max(abs(off[0]), abs(off[1])) + 2))
    w, h = int(np.ceil(adv)) + 2 * pad, int(np.ceil(line_h)) + 2 * pad
    surf = _surface(w, h)
    canvas = surf.getCanvas()
    canvas.clear(skia.ColorTRANSPARENT)
    if stroke_px > 0:
        _paragraph(text, style.family, size_px, _paint(style.stroke_color, 2 * stroke_px), style.letter_spacing,
                   style.weight).paint(canvas, pad, pad)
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
           max_width: float = SAFE_RIGHT - SAFE_LEFT, accent_mode: str = "color", align: str = "center") -> Block:
    """Words placed in lines no wider than max_width (share of frame width), centred. Accents are matched
    case-insensitively, ignoring punctuation; a phrase in accents marks each of its words. accent_mode "color" paints
    accent words in the accent colour; "bar" paints them dark, for a highlight bar behind them (slide_up)."""
    size_px = style.size * fmt.height
    want = {_clean(w) for a in accents for w in a.split()}
    max_px = max_width * fmt.width
    space = _paragraph("a a", style.family, size_px, _paint("#FFFFFF")).MaxIntrinsicWidth - \
        _paragraph("aa", style.family, size_px, _paint("#FFFFFF")).MaxIntrinsicWidth
    lines: list[list[tuple[str, np.ndarray, float, bool]]] = []
    line_h = 0.0
    def pads_of(ln):
        """(left, right) bar padding per word: a run of highlighted words shares one bar, so only its ends pad."""
        row = []
        for k, (_, _, _, accent, room) in enumerate(ln):
            left = room / 2 if room and (k == 0 or not ln[k - 1][3]) else 0.0
            right = room / 2 if room and (k == len(ln) - 1 or not ln[k + 1][3]) else 0.0
            row.append((left, right))
        return row

    def width_of(ln):
        return sum(a + l + r for (_, _, a, _, _), (l, r) in zip(ln, pads_of(ln))) + space * (len(ln) - 1)

    for para in text.split("\n"):
        current = []
        for raw in para.split():
            accent = _clean(raw) in want
            sprite, adv, lh = word_sprite(raw, style, size_px, accent, accent_mode)
            line_h = max(line_h, lh)
            room = 2 * BAR_PAD * size_px if accent and accent_mode == "bar" else 0.0   # the bar needs its own space
            item = (raw, sprite, adv, accent, room)
            if current and width_of(current + [item]) > max_px:
                lines.append(current)
                current = []
            current.append(item)
        if current:
            lines.append(current)
    step = line_h * style.line_spacing
    pads = [pads_of(ln) for ln in lines]
    words, block_w = [], 0.0
    widths = [width_of(ln) for ln in lines]
    block_w = max(widths, default=0.0)
    for li, (ln, lw, pd) in enumerate(zip(lines, widths, pads)):
        x = (block_w - lw) / 2 if align == "center" else 0.0
        for (raw, sprite, adv, accent, room), (left, right) in zip(ln, pd):
            words.append(Word(raw, sprite, x + left + adv / 2, li * step + line_h / 2, accent, li, adv))
            x += left + adv + right + space
    return Block(words, block_w, step * (len(lines) - 1) + line_h, len(lines), style, size_px, line_h, accent_mode)


def anchor(block: Block, fmt: Format, position) -> tuple[float, float]:
    """Frame position (px) of the block's top-left so its centre sits at the named slot or (x, y) fractions,
    kept inside the safe zone."""
    cx, cy = (0.5, POSITIONS[position]) if isinstance(position, str) else position
    x = cx * fmt.width - block.width / 2
    y = cy * fmt.height - block.height / 2
    x = min(max(x, SAFE_LEFT * fmt.width), SAFE_RIGHT * fmt.width - block.width)
    y = min(max(y, SAFE_TOP * fmt.height), SAFE_BOTTOM * fmt.height - block.height)
    return x, y


ANIMATIONS = ("word_pop", "fade", "typewriter", "slide_up")


@dataclass
class Animation:
    style: str = "word_pop"        # one of ANIMATIONS
    start: float = 0.2             # seconds into the scene
    end: Optional[float] = None    # when it leaves; None = stays to the end of the scene
    stagger: float = 0.09          # word_pop: delay between words
    pop: float = 0.38              # word_pop: how long one word takes to land
    out: float = 0.25              # fade-out time at the end
    rate: float = 16.0             # typewriter: clusters per second
    line_gap: float = 0.14         # slide_up: delay between lines


def _prefix_sprite(block: Block, w: Word, n: int) -> np.ndarray:
    """The word's first n clusters, rendered like the word (cached on the word)."""
    if n not in w.prefixes:
        text = "".join(clusters(w.text)[:n])
        w.prefixes[n] = word_sprite(text, block.style, block.size_px, w.accent, block.accent_mode)[0]
    return w.prefixes[n]


def _bar_runs(block: Block) -> list[tuple[Word, float, float]]:
    """(first word, left px, right px) for each run of accent words next to each other on one line."""
    runs, cur = [], None
    for w in block.words:
        if w.accent and cur is not None and cur[0].line == w.line and cur[3] is prev:
            cur[2] = w.x + w.adv / 2
            cur[3] = w
        elif w.accent:
            cur = [w, w.x - w.adv / 2, w.x + w.adv / 2, w]
            runs.append(cur)
        prev = w
    return [(r[0], r[1], r[2]) for r in runs]


def _bar_sprite(block: Block, w: Word, span: float) -> np.ndarray:
    """A rounded bar in the accent colour, span px wide plus padding, as premultiplied RGBA."""
    key = -1
    if key not in w.prefixes:
        pad_x, h = BAR_PAD * block.size_px, 0.95 * block.size_px
        width = int(np.ceil(span + 2 * pad_x))
        surf = _surface(width, int(np.ceil(h)))
        c = surf.getCanvas()
        c.clear(skia.ColorTRANSPARENT)
        c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeWH(width, h), h * 0.18, h * 0.18),
                    _paint(block.style.accent_color))
        w.prefixes[key] = compose.to_float(surf.makeImageSnapshot().toarray())
    return w.prefixes[key]


def _typewriter(frame, block, ox, oy, t, anim, leave):
    """Clusters appear at anim.rate per second (a space is one keystroke); a cursor follows the last one, and
    blinks for 1.2 s once the text is complete, then goes."""
    typed = (t - anim.start) * anim.rate
    total = sum(len(clusters(w.text)) + 1 for w in block.words) - 1
    left, cursor = typed, None
    for w in block.words:
        n = len(clusters(w.text))
        k = int(min(max(left, 0.0), n))
        pad = (w.sprite.shape[1] - w.adv) / 2
        x_left = ox + w.x - w.sprite.shape[1] / 2                # a prefix shares the word's left padding
        if k == 0:
            cursor = cursor or (x_left + pad, oy + w.y)
            break
        sprite = w.sprite if k == n else _prefix_sprite(block, w, k)
        compose.place(frame, sprite, x_left + sprite.shape[1] / 2, oy + w.y, opacity=leave)
        cursor = (x_left + sprite.shape[1] - pad + 0.06 * block.size_px, oy + w.y)
        if k < n:
            break
        left -= n + 1
    after = (typed - total) / anim.rate                            # seconds since the last keystroke
    if cursor and (after < 0 or (after < 1.2 and int(after * 2.5) % 2 == 0)):
        h = int(block.size_px * 0.8)
        bar = np.zeros((h, max(2, int(block.size_px * 0.07)), 4), np.float32)
        bar[...] = (*compose.hex_rgb(block.style.color), 1.0)
        compose.place(frame, bar, cursor[0], cursor[1], opacity=leave)


def _slide_up(frame, block, ox, oy, t, anim, leave):
    def motion(line):
        local = (t - anim.start - line * anim.line_gap) / 0.42
        return local, (1 - ease("out_cubic", local)) * block.line_h * 0.7, ease("out_quad", local * 1.6) * leave
    if block.accent_mode == "bar":
        for first, left, right in _bar_runs(block):          # bars first, so every word sits on top of them
            local, dy, alpha = motion(first.line)
            grow = ease("out_cubic", (local - 0.45) / 0.7)
            if local <= 0 or grow <= 0:
                continue
            bar = _bar_sprite(block, first, right - left)
            cut = bar[:, :max(1, int(round(bar.shape[1] * grow)))]
            x_left = ox + (left + right) / 2 - bar.shape[1] / 2
            compose.place(frame, cut, x_left + cut.shape[1] / 2, oy + first.y + dy + block.size_px * 0.02,
                          opacity=alpha)
    for w in block.words:
        local, dy, alpha = motion(w.line)
        if local <= 0:
            continue
        compose.place(frame, w.sprite, ox + w.x, oy + w.y + dy, opacity=alpha)


def draw(frame: np.ndarray, block: Block, origin: tuple[float, float], t: float, anim: Animation,
         scene_end: float) -> None:
    """Draw the block at scene time t in place."""
    end = anim.end if anim.end is not None else scene_end
    if t < anim.start or t > end + 1e-6:
        return
    leave = 1.0 - ease("in_quad", (t - (end - anim.out)) / anim.out) if anim.out > 0 and t > end - anim.out else 1.0
    ox, oy = origin
    if anim.style == "typewriter":
        return _typewriter(frame, block, ox, oy, t, anim, leave)
    if anim.style == "slide_up":
        return _slide_up(frame, block, ox, oy, t, anim, leave)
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


def scrim_sprite(block: Block, strength: float) -> np.ndarray:
    """A soft dark rounded backing a little larger than the block (premultiplied RGBA): keeps text readable on a
    busy or bright picture without a hard box."""
    pad = 0.35 * block.size_px
    w, h = int(block.width + 2 * pad), int(block.height + 2 * pad)
    blur = pad * 0.5
    m = int(blur * 2.5) + 1
    a = np.zeros((h + 2 * m, w + 2 * m), np.float32)
    cv2.rectangle(a, (m + int(pad * 0.4), m + int(pad * 0.4)), (m + w - int(pad * 0.4), m + h - int(pad * 0.4)), 1.0, -1)
    a = cv2.GaussianBlur(a, (0, 0), blur) * strength
    out = np.zeros((*a.shape, 4), np.float32)
    out[..., 3] = a                                    # black: premultiplied colour stays 0
    return out


@dataclass
class Caption:
    """A laid-out caption ready to draw: what the timeline keeps per scene."""
    block: Block
    origin: tuple[float, float]
    anim: Animation = field(default_factory=Animation)
    scrim: float = 0.0                 # 0 = none; set by QA when the picture behind is too bright or busy
    _scrim: Optional[np.ndarray] = field(default=None, repr=False)

    def box(self) -> tuple[float, float, float, float]:
        """(x0, y0, x1, y1) of the text in frame pixels."""
        x, y = self.origin
        return x, y, x + self.block.width, y + self.block.height

    def draw(self, frame: np.ndarray, t: float, scene_end: float) -> None:
        if self.scrim > 0:
            end = self.anim.end if self.anim.end is not None else scene_end
            a = min(ease("out_quad", (t - self.anim.start) / 0.3),
                    1.0 - ease("in_quad", (t - (end - self.anim.out)) / max(self.anim.out, 1e-3)))
            if a > 0:
                if self._scrim is None:
                    self._scrim = scrim_sprite(self.block, self.scrim)
                x0, y0, x1, y1 = self.box()
                compose.place(frame, self._scrim, (x0 + x1) / 2, (y0 + y1) / 2, opacity=a)
        draw(frame, self.block, self.origin, t, self.anim, scene_end)
