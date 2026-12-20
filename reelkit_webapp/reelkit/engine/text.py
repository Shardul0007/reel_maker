"""On-screen text with Skia: correct shaping for Latin and Devanagari.

Each word is shaped and rasterised once (with its soft shadow) into a sprite;
line layout and animation are done here, so per-frame cost is only blending.

Markup in overlay text:  *accent words*  (accent font + accent colour)
                         **bold words**  (bold font, text colour)
"""
from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass
from typing import List, Optional

import cv2
import numpy as np
import skia

from .util import blend_rgba, clamp01, ease, ease_out_back, hex_bgr

FONT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "fonts")

_FONT_FILES = {
    "PopLight": "Poppins-Light.ttf",
    "PopRegular": "Poppins-Regular.ttf",
    "PopMedium": "Poppins-Medium.ttf",
    "PopSemi": "Poppins-SemiBold.ttf",
    "PopBold": "Poppins-Bold.ttf",
    "PopLightItalic": "Poppins-LightItalic.ttf",
    "Playfair": "PlayfairDisplay.ttf",
    "PlayfairItalic": "PlayfairDisplay-Italic.ttf",
    "Rozha": "RozhaOne-Regular.ttf",
    "Baloo": "Baloo2-ExtraBold.ttf",
    "MuktaRegular": "Mukta-Regular.ttf",
    "MuktaSemi": "Mukta-SemiBold.ttf",
    "MuktaBold": "Mukta-Bold.ttf",
    "MuktaXBold": "Mukta-ExtraBold.ttf",
}

# role -> font alias, per (script, preset)
_ROLES = {
    ("latin", "luxury"):    dict(body="PopRegular", bold="PopSemi", accent="PlayfairItalic", display="Playfair"),
    ("latin", "minimal"):   dict(body="PopRegular", bold="PopSemi", accent="PlayfairItalic", display="PopSemi"),
    ("latin", "editorial"): dict(body="PopRegular", bold="PopBold", accent="PlayfairItalic", display="Playfair"),
    ("latin", "festive"):   dict(body="PopMedium", bold="Baloo", accent="Rozha", display="Rozha"),
    ("latin", "playful"):   dict(body="PopSemi", bold="Baloo", accent="Baloo", display="Baloo"),
    ("devanagari", "*"):    dict(body="MuktaSemi", bold="MuktaXBold", accent="Baloo", display="Rozha"),
}

SIZES = {"s": 50, "m": 70, "l": 90, "xl": 116}
POS_Y = {"top": 0.17, "upper": 0.30, "center": 0.47, "lower": 0.65, "bottom": 0.73}
SAFE_TOP, SAFE_BOTTOM = 260 / 1920, 1500 / 1920


class Fonts:
    _inst = None

    def __init__(self):
        tl = skia.textlayout
        self.provider = tl.TypefaceFontProvider()
        for alias, f in _FONT_FILES.items():
            p = os.path.join(FONT_DIR, f)
            if os.path.exists(p):
                self.provider.registerTypeface(skia.Typeface.MakeFromFile(p), alias)
        self.collection = tl.FontCollection()
        self.collection.setDefaultFontManager(self.provider)
        self.unicode = skia.Unicodes.ICU.Make()

    @classmethod
    def get(cls) -> "Fonts":
        if cls._inst is None:
            cls._inst = Fonts()
        return cls._inst

    @staticmethod
    def roles(script: str, preset: str) -> dict:
        if script == "devanagari":
            return _ROLES[("devanagari", "*")]
        return _ROLES.get(("latin", preset), _ROLES[("latin", "luxury")])

    def shape(self, text: str, family: str, size: float, color_bgr, letter_spacing: float = 0.0, shadow: bool = True):
        """Return (BGRA sprite, baseline_y, advance_w, pad) for one word, with soft shadow."""
        tl = skia.textlayout
        ps = tl.ParagraphStyle()
        st = tl.TextStyle()
        st.setFontFamilies([family])
        st.setFontSize(size)
        b, g, r = color_bgr
        st.setColor(skia.Color(r, g, b))
        if letter_spacing:
            st.setLetterSpacing(letter_spacing)
        bld = tl.ParagraphBuilder.make(ps, self.collection, self.unicode)
        bld.pushStyle(st)
        bld.addText(text)
        para = bld.Build()
        para.layout(10000)
        adv = float(para.LongestLine)
        pad = int(size * 0.28) + 4
        w = int(math.ceil(adv)) + 2 * pad
        h = int(math.ceil(para.Height)) + 2 * pad
        surf = skia.Surface(w, h)
        c = surf.getCanvas()
        c.clear(skia.ColorTRANSPARENT)
        para.paint(c, pad, pad)
        arr = surf.makeImageSnapshot().toarray(colorType=skia.kBGRA_8888_ColorType).copy()
        # unpremultiply colour (Skia gives premultiplied), then add a soft dark shadow
        a = arr[:, :, 3:4].astype(np.float32) / 255.0
        col = np.where(a > 0, arr[:, :, :3].astype(np.float32) / np.maximum(a, 1e-3), 0)
        sh = cv2.GaussianBlur(arr[:, :, 3], (0, 0), max(1.5, size * 0.07)).astype(np.float32) / 255.0
        sh = np.roll(sh, int(size * 0.03) + 1, axis=0) * (0.55 if shadow else 0.0)
        out_a = a[:, :, 0] + sh * (1 - a[:, :, 0])
        out_c = (col * a + 0 * (sh * (1 - a[:, :, 0]))[:, :, None]) / np.maximum(out_a[:, :, None], 1e-3)
        out = np.dstack([np.clip(out_c, 0, 255), np.clip(out_a * 255, 0, 255)]).astype(np.uint8)
        return out, pad + float(para.AlphabeticBaseline), adv, pad


@dataclass
class Word:
    sprite: np.ndarray
    baseline: float
    adv: float
    pad: int
    line: int = 0
    x: float = 0.0      # left of advance box, frame coords
    y: float = 0.0      # baseline, frame coords
    order: int = 0
    chars: int = 1


def _tokens(text: str):
    """Split '**bold** plain *accent*' into (word, kind) pairs."""
    out = []
    for part in re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*)", text):
        if not part:
            continue
        if part.startswith("**"):
            kind, body = "bold", part[2:-2]
        elif part.startswith("*"):
            kind, body = "accent", part[1:-1]
        else:
            kind, body = "body", part
        for w in body.split():
            out.append((w, kind))
    return out


class TextBlock:
    """One overlay: laid out once, drawn per frame by its animation style."""

    def __init__(self, ov, style, W: int, H: int, scene_dur: float):
        f = Fonts.get()
        roles = Fonts.roles(style.script, style.preset.value if hasattr(style.preset, "value") else style.preset)
        self.ov = ov
        self.W, self.H = W, H
        k = W / 1080.0
        size = SIZES[ov.size.value] * k
        self.size = size
        text_c = hex_bgr(style.text_color)
        acc_c = hex_bgr(style.accent_color)
        self.start = ov.start
        self.end = ov.end if ov.end is not None else scene_dur
        self.kind = ov.style.value

        lines_tokens: List[List[tuple]] = []
        if ov.style.value == "chat" and ov.speaker:
            lines_tokens.append([(ov.speaker.rstrip(":") + ":", "speaker")])
        lines_tokens.append(_tokens(ov.text))

        fam = {"body": roles["body"], "bold": roles["bold"], "accent": roles["accent"], "speaker": roles["bold"]}
        colr = {"body": text_c, "bold": text_c, "accent": acc_c, "speaker": text_c}
        szm = {"body": 1.0, "bold": 1.0, "accent": 1.04, "speaker": 1.0}

        max_w = 0.84 * W
        space = 0.27 * size
        line_h = 1.2 * size
        words: List[Word] = []
        lines: List[List[Word]] = []
        for group in lines_tokens:
            cur: List[Word] = []
            cur_w = 0.0
            for (t, kd) in group:
                spr, base, adv, pad = f.shape(t, fam[kd], size * szm[kd], colr[kd])
                wd = Word(spr, base, adv, pad, chars=len(t))
                add = adv if not cur else adv + space
                if cur and cur_w + add > max_w:
                    lines.append(cur)
                    cur, cur_w = [], 0.0
                    add = adv
                cur.append(wd)
                cur_w += add
            if cur:
                lines.append(cur)
        block_h = line_h * len(lines)
        cy = POS_Y[ov.position.value] * H
        top = cy - block_h / 2
        top = max(SAFE_TOP * H, min(top, SAFE_BOTTOM * H - block_h))
        order = 0
        for li, ln in enumerate(lines):
            lw = sum(w.adv for w in ln) + space * (len(ln) - 1)
            x = (W - lw) / 2
            base_y = top + li * line_h + size * 0.95
            for w in ln:
                w.line, w.x, w.y, w.order = li, x, base_y, order
                order += 1
                x += w.adv + space
                words.append(w)
        self.words = words
        self.n_lines = len(lines)
        self.block = (int(min(w.x for w in words) - size * 0.5), int(top - size * 0.25),
                      int(max(w.x + w.adv for w in words) + size * 0.5), int(top + block_h + size * 0.25))
        self.panel = self._panel() if ov.panel else None
        self.total_chars = sum(w.chars for w in words)
        self.has_speaker = ov.style.value == "chat" and bool(ov.speaker)
        self.scrim = None
        self._scrim_checked = False

    def _decide_scrim(self, frame):
        x0, y0, x1, y1 = [int(v) for v in self.block]
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(self.W, x1), min(self.H, y1)
        reg = cv2.cvtColor(frame[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
        if reg.size == 0:
            return
        busy = float(reg.std()) / 60.0 + max(0.0, float(reg.mean()) - 110) / 120.0
        if busy < 0.45:
            return
        strength = min(0.62, 0.3 + 0.35 * busy)
        w, h = int((x1 - x0) * 1.35), int((y1 - y0) * 2.0)
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        d = ((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2
        a = np.clip(1 - d, 0, 1) ** 1.3 * strength
        self.scrim = (np.dstack([np.zeros((h, w, 3), np.uint8), (a * 255).astype(np.uint8)]),
                      (x0 + x1) // 2 - w // 2, (y0 + y1) // 2 - h // 2)

    def _panel(self):
        x0, y0, x1, y1 = self.block
        w, h = x1 - x0, y1 - y0
        s = skia.Surface(w, h)
        c = s.getCanvas()
        c.clear(skia.ColorTRANSPARENT)
        p = skia.Paint(AntiAlias=True, Color=skia.Color(0, 0, 0, 120))
        c.drawRoundRect(skia.Rect(0, 0, w, h), self.size * 0.35, self.size * 0.35, p)
        return s.makeImageSnapshot().toarray(colorType=skia.kBGRA_8888_ColorType).copy()

    # ------------------------------------------------------------- drawing
    def _draw_word(self, frame, w: Word, alpha: float, scale: float = 1.0, dy: float = 0.0, clip: float = 1.0):
        if alpha <= 0.003:
            return
        spr = w.sprite
        if clip < 0.999:
            cw = int(w.pad + clip * w.adv)
            if cw <= w.pad:
                return
            spr = spr[:, :cw]
        x = w.x - w.pad
        y = w.y - w.baseline + dy
        if abs(scale - 1.0) > 0.01:
            h0, w0 = spr.shape[:2]
            nw, nh = max(1, int(w0 * scale)), max(1, int(h0 * scale))
            spr = cv2.resize(spr, (nw, nh), interpolation=cv2.INTER_LINEAR)
            x += (w0 - nw) / 2
            y += (h0 - nh) / 2
        blend_rgba(frame, spr, int(round(x)), int(round(y)), alpha)

    def draw(self, frame: np.ndarray, t: float) -> None:
        lt = t - self.start
        if lt < 0 or t > self.end:
            return
        out = clamp01((self.end - t) / 0.25)
        if not self._scrim_checked:
            self._scrim_checked = True
            if self.panel is None:
                self._decide_scrim(frame)
        if self.scrim is not None:
            spr, sx, sy = self.scrim
            blend_rgba(frame, spr, sx, sy, clamp01(lt / 0.35) * out)
        if self.panel is not None:
            blend_rgba(frame, self.panel, self.block[0], self.block[1], clamp01(lt / 0.3) * out)
        k = self.kind
        if k == "word_pop":
            for w in self.words:
                p = (lt - w.order * 0.11) / 0.34
                if p <= 0:
                    continue
                self._draw_word(frame, w, clamp01(p * 1.8) * out, scale=0.55 + 0.45 * ease_out_back(p))
        elif k == "slide_up":
            for w in self.words:
                p = (lt - w.line * 0.18) / 0.5
                if p <= 0:
                    continue
                e = ease("out", p)
                self._draw_word(frame, w, clamp01(p * 1.6) * out, dy=(1 - e) * self.size * 0.6)
        elif k == "fade":
            p = clamp01(lt / 0.5)
            for w in self.words:
                self._draw_word(frame, w, p * out, dy=(1 - ease("out", p)) * self.size * 0.2)
        else:  # typewriter / chat
            words = self.words
            t0 = 0.0
            if self.has_speaker:
                sp = [w for w in words if w.line == 0]
                for w in sp:
                    self._draw_word(frame, w, clamp01(lt / 0.2) * out)
                words = [w for w in words if w.line > 0]
                t0 = 0.45
            window = max(0.5, (self.end - self.start) * 0.62 - t0)
            cps = max(20.0, sum(w.chars + 1 for w in words) / window)
            typed = max(0.0, (lt - t0) * cps)
            acc = 0.0
            for w in words:
                if typed <= acc:
                    break
                frac = clamp01((typed - acc) / max(1, w.chars))
                self._draw_word(frame, w, out, clip=frac)
                acc += w.chars + 1
