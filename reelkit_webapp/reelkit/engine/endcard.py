"""Brand end card: shop name, tagline, line, area, WhatsApp pill, CTA."""
from __future__ import annotations

import cv2
import numpy as np
import skia

from . import design
from .text import Fonts
from .util import blend_rgba, clamp01, ease, hex_bgr, unpremultiply


def _darker(hex_color: str, f: float) -> str:
    b, g, r = hex_bgr(hex_color)
    return "#%02X%02X%02X" % (int(r * f), int(g * f), int(b * f))


class EndCardRenderer:
    def __init__(self, sb, W, H, logo_img=None):
        self.W, self.H = W, H
        st, br, ec = sb.style, sb.brand, sb.end_card
        self.dur = ec.duration
        k = W / 1080
        f = Fonts.get()
        roles = Fonts.roles(st.script, st.preset.value)
        text_c, acc_c = hex_bgr(st.text_color), hex_bgr(st.accent_color)
        self.bg = design.gradient(W, H, st.brand_color, _darker(st.brand_color, 0.45))
        items = []   # (sprite, x, y, delay)
        y = H * 0.34
        if logo_img is not None:
            lh, lw = logo_img.shape[:2]
            s = min(W * 0.5 / lw, H * 0.16 / lh)
            logo = cv2.resize(logo_img, (int(lw * s), int(lh * s)), interpolation=cv2.INTER_AREA)
            if logo.shape[2] == 3:
                logo = np.dstack([logo, np.full(logo.shape[:2], 255, np.uint8)])
            items.append((logo, int((W - logo.shape[1]) / 2), int(y - logo.shape[0] / 2), 0.0))
            y += logo.shape[0] / 2 + 70 * k
        name_size = 104 * k if len(br.shop_name) <= 12 else 84 * k
        spr, base, adv, pad = f.shape(br.shop_name.upper() if st.script == "latin" else br.shop_name,
                                      roles["display"], name_size, text_c, letter_spacing=name_size * 0.06)
        while adv > W * 0.86 and name_size > 40:
            name_size *= 0.9
            spr, base, adv, pad = f.shape(br.shop_name.upper() if st.script == "latin" else br.shop_name,
                                          roles["display"], name_size, text_c, letter_spacing=name_size * 0.06)
        items.append((spr, int((W - spr.shape[1]) / 2), int(y - base), 0.1))
        y += name_size * 0.55
        if br.tagline:
            ts = 34 * k
            spr, base, adv, pad = f.shape(br.tagline.upper() if st.script == "latin" else br.tagline,
                                          roles["bold"], ts, acc_c, letter_spacing=ts * 0.2)
            y += ts * 1.2
            items.append((spr, int((W - spr.shape[1]) / 2), int(y - base), 0.22))
        self.divider_y = int(y + 46 * k)
        y = self.divider_y + 40 * k
        if ec.line:
            ls = 52 * k
            spr, base, adv, pad = f.shape(ec.line, roles["accent"], ls, text_c)
            y += ls
            items.append((spr, int((W - spr.shape[1]) / 2), int(y - base), 0.4))
        if br.area:
            a_s = 40 * k
            spr, base, adv, pad = f.shape(br.area, roles["body"], a_s, text_c)
            y += a_s * 1.5
            items.append((spr, int((W - spr.shape[1]) / 2), int(y - base), 0.5))
        if ec.show_whatsapp and br.whatsapp:
            y += 60 * k
            items.append((self._pill(f"WhatsApp  {br.whatsapp}", roles["bold"], 46 * k, st.accent_color,
                                     _darker(st.brand_color, 0.6)), None, int(y), 0.62))
            y += 120 * k
        if ec.cta:
            cs = 38 * k
            spr, base, adv, pad = f.shape(ec.cta, roles["body"], cs, text_c)
            y += cs
            items.append((spr, int((W - spr.shape[1]) / 2), int(y - base), 0.75))
        # centre the whole block vertically around 46% of the height
        top = min(yy for _, _, yy, _ in items)
        bottom = max(yy + s.shape[0] for s, _, yy, _ in items)
        shift = int(H * 0.46 - (top + bottom) / 2)
        self.divider_y += shift
        self.items = [(s, (x if x is not None else int((W - s.shape[1]) / 2)), yy + shift, d) for s, x, yy, d in items]
        self.acc = acc_c
        self.k = k

    def _pill(self, text, fam, size, fill_hex, text_hex):
        f = Fonts.get()
        spr, base, adv, pad = f.shape(text, fam, size, hex_bgr(text_hex), shadow=False)
        h = int(size * 2.0)
        w = int(adv + size * 1.8)
        s = skia.Surface(w, h)
        c = s.getCanvas()
        c.clear(skia.ColorTRANSPARENT)
        b, g, r = hex_bgr(fill_hex)
        c.drawRoundRect(skia.Rect(0, 0, w, h), h / 2, h / 2, skia.Paint(AntiAlias=True, Color=skia.Color(r, g, b)))
        pill = unpremultiply(s.makeImageSnapshot().toarray(colorType=skia.kBGRA_8888_ColorType))
        # text sprite was made with a dark shadow; strip it for the pill
        t = spr.copy()
        blend_rgba_bgra(pill, t, int((w - adv) / 2 - pad), int(h / 2 - base + size * 0.36))
        return pill

    def render(self, t: float) -> np.ndarray:
        z = 1.0 + 0.04 * ease("out", t / self.dur)
        M = cv2.getRotationMatrix2D((self.W / 2, self.H / 2), 0, z)
        frame = cv2.warpAffine(self.bg, M, (self.W, self.H), borderMode=cv2.BORDER_REFLECT_101)
        for spr, x, y, d in self.items:
            p = clamp01((t - d) / 0.45)
            if p <= 0:
                continue
            blend_rgba(frame, spr, x, int(y + (1 - ease("out", p)) * 26 * self.k), p)
        p = clamp01((t - 0.3) / 0.5)
        if p > 0:
            half = int(self.W * 0.14 * ease("out", p))
            cx = self.W // 2
            cv2.line(frame, (cx - half, self.divider_y), (cx + half, self.divider_y), self.acc, max(1, int(2 * self.k)), cv2.LINE_AA)
        return frame


def blend_rgba_bgra(dst, src, x, y):
    """Blend BGRA onto BGRA (keeps dst alpha)."""
    h, w = src.shape[:2]
    H, W = dst.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    s = src[y0 - y:y1 - y, x0 - x:x1 - x].astype(np.float32)
    d = dst[y0:y1, x0:x1].astype(np.float32)
    a = s[:, :, 3:4] / 255.0
    d[:, :, :3] = d[:, :, :3] * (1 - a) + s[:, :, :3] * a
    dst[y0:y1, x0:x1] = d.astype(np.uint8)
