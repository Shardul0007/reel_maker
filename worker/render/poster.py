"""Poster look: the layered ad design of good Indian shop creatives (posts, carousel covers, reel scenes).

Built from what makes such creatives stop the scroll (studied 18 Dec 2026 on reference posts):
- a brand tab hanging from the top (shop name, also in the local script),
- a short kicker with hand-drawn burst marks,
- a huge two-colour headline (white + yellow key words) with a deep outline and shadow,
- a sub-line on a tilted highlighter ribbon,
- warm darkening behind the text so it reads on any background.
Everything is drawn by libass (FFmpeg), so it stays editable per scene. Product pixels are untouched.

Text markup: "kicker | headline | sub" (1, 2 or 3 parts; "*word*" = yellow key word).
"""
from __future__ import annotations

import math
from typing import Optional

from .captions import _escape, _tokens, ass_color, script_font, wrap_words

YELLOW, WHITE, INK, CREAM, MAROON = "FFD23F", "FFFFFF", "2A0A0A", "FFF3DC", "7A1020"


def split_poster(text: str) -> tuple[Optional[str], str, Optional[str]]:
    parts = [p.strip() for p in text.split("|")]
    if len(parts) >= 3:
        return parts[0] or None, parts[1], " ".join(parts[2:]) or None
    if len(parts) == 2:
        return parts[0] or None, parts[1], None
    return None, parts[0], None


def _rounded_rect(w: float, h: float, r: float) -> str:
    """ASS vector drawing of a rounded rectangle in a 0..w x 0..h box."""
    r = min(r, w / 2, h / 2)
    k = r * 0.45
    return (f"m {r:.0f} 0 l {w - r:.0f} 0 b {w - k:.0f} 0 {w:.0f} {k:.0f} {w:.0f} {r:.0f} "
            f"l {w:.0f} {h - r:.0f} b {w:.0f} {h - k:.0f} {w - k:.0f} {h:.0f} {w - r:.0f} {h:.0f} "
            f"l {r:.0f} {h:.0f} b {k:.0f} {h:.0f} 0 {h - k:.0f} 0 {h - r:.0f} l 0 {r:.0f} b 0 {k:.0f} {k:.0f} 0 {r:.0f} 0")


def _ribbon(w: float, h: float) -> str:
    """A highlighter-marker ribbon with slightly ragged ends."""
    j = h * 0.18
    return (f"m {j:.0f} {j * 0.6:.0f} l {w - j * 0.4:.0f} 0 l {w:.0f} {h * 0.35:.0f} l {w - j * 0.7:.0f} {h * 0.62:.0f} "
            f"l {w - j * 0.2:.0f} {h:.0f} l {j * 0.5:.0f} {h - j * 0.3:.0f} l 0 {h * 0.6:.0f} l {j * 0.8:.0f} {h * 0.3:.0f}")


def _burst(cx: float, cy: float, size: float, side: int) -> str:
    """Three short hand-drawn strokes fanning out (side=-1 left, 1 right), as one drawing at absolute coords."""
    out = []
    for i, ang in enumerate((-35, 0, 35)):
        a = math.radians(ang) if side > 0 else math.radians(180 - ang)
        L = size * (0.9 if i == 1 else 0.7)
        x1, y1 = cx + math.cos(a) * size * 0.35, cy + math.sin(a) * size * 0.35
        x2, y2 = cx + math.cos(a) * (size * 0.35 + L), cy + math.sin(a) * (size * 0.35 + L)
        nx, ny = -math.sin(a) * size * 0.07, math.cos(a) * size * 0.07
        out.append(f"m {x1 + nx:.0f} {y1 + ny:.0f} l {x2 + nx * 0.5:.0f} {y2 + ny * 0.5:.0f} "
                   f"l {x2 - nx * 0.5:.0f} {y2 - ny * 0.5:.0f} l {x1 - nx:.0f} {y1 - ny:.0f}")
    return " ".join(out)


def poster_ass(text: str, width: int, height: int, duration: float, brand: Optional[str] = None,
               brand_local: Optional[str] = None, still: bool = False, top: float = 0.075,
               scale: float = 1.0, dim_top: float = 0.50, accent: str = YELLOW) -> str:
    """Full ASS document for the poster look. `top`: where the text block starts (share of height)."""
    kicker, headline, sub = split_poster(text)
    W, H = width, height
    fs = round(W * 0.112 * scale)                          # headline size
    kfs, sfs, bfs = round(fs * 0.46), round(fs * 0.36), round(W * 0.038)
    head_font = "Baloo 2 ExtraBold"
    head_font = script_font(headline) or head_font
    kick_font = script_font(kicker or "") or head_font
    sub_font = script_font(sub or "") or "Mukta ExtraBold"
    styles = [
        f"Style: Head,{head_font},{fs},{ass_color(WHITE)},{ass_color(accent)},{ass_color(INK)},{ass_color('000000', 0x60)},"
        f"0,0,0,0,100,100,0,0,1,{fs * 0.075:.1f},{fs * 0.07:.1f},8,0,0,0,1",
        f"Style: Kick,{kick_font},{kfs},{ass_color(WHITE)},{ass_color(WHITE)},{ass_color(INK)},{ass_color('000000', 0x70)},"
        f"0,0,0,0,100,100,0,0,1,{kfs * 0.09:.1f},{kfs * 0.06:.1f},8,0,0,0,1",
        f"Style: Sub,{sub_font},{sfs},{ass_color(INK)},{ass_color(MAROON)},{ass_color(INK)},{ass_color('000000', 0xFF)},"
        f"0,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1",
        f"Style: Brand,{script_font(brand or '') or head_font},{bfs},{ass_color(MAROON)},{ass_color(MAROON)},"
        f"{ass_color(CREAM)},{ass_color('000000', 0xFF)},0,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1",
        f"Style: Draw,Arial,20,{ass_color(WHITE)},{ass_color(WHITE)},{ass_color('000000')},{ass_color('000000', 0xFF)},"
        f"0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1",
    ]
    head = ("[Script Info]\nScriptType: v4.00+\nWrapStyle: 2\nScaledBorderAndShadow: yes\n"
            f"PlayResX: {W}\nPlayResY: {H}\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, "
            "SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, "
            "Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            + "\n".join(styles) + "\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, "
            "Effect, Text\n")

    def ts(t: float) -> str:
        t = max(0.0, t)
        return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"

    end = ts(duration + 0.05)
    ev: list[str] = []
    cx = W / 2

    def pop(delay: int) -> str:
        if still:
            return ""
        return (f"\\alpha&HFF&\\fscx40\\fscy40\\t({delay},{delay + 1},\\alpha&H00&)"
                f"\\t({delay},{delay + 150},\\fscx110\\fscy110)\\t({delay + 150},{delay + 250},\\fscx100\\fscy100)")

    # 1. warm darkening behind the text: one soft-edged block (from the top, or up from the bottom for low text)
    if top < 0.5:
        ev.append(f"Dialogue: 0,{ts(0)},{end},Draw,,0,0,0,,{{\\pos(0,{-H * 0.1:.0f})\\1c&H0A0A3A&\\1a&H50&\\bord0\\shad0"
                  f"\\blur{H * 0.05:.0f}\\p1}}m 0 0 l {W} 0 l {W} {H * (dim_top + 0.02):.0f} l 0 {H * (dim_top - 0.06):.0f}{{\\p0}}")
    else:
        ev.append(f"Dialogue: 0,{ts(0)},{end},Draw,,0,0,0,,{{\\pos(0,0)\\1c&H0A0A3A&\\1a&H50&\\bord0\\shad0"
                  f"\\blur{H * 0.05:.0f}\\p1}}m 0 {H * (top - 0.05):.0f} l {W} {H * (top - 0.08):.0f} l {W} {H * 1.1:.0f} "
                  f"l 0 {H * 1.1:.0f}{{\\p0}}")

    y = H * top
    # 2. brand tab hanging from the top edge
    if brand:
        lines = [b for b in (brand_local, brand) if b]
        tab_w = max(len(x) for x in lines) * bfs * 0.62 + bfs * 2.2
        tab_h = bfs * 1.0 * len(lines) + bfs * 0.7
        ev.append(f"Dialogue: 2,{ts(0)},{end},Draw,,0,0,0,,{{\\pos({cx - tab_w / 2:.0f},{-bfs:.0f})\\1c{ass_color(CREAM)}"
                  f"\\bord0\\shad{bfs * 0.12:.0f}\\4a&H90&\\p1}}{_rounded_rect(tab_w, tab_h + bfs, bfs * 0.9)}{{\\p0}}")
        for k, line in enumerate(lines):
            size = "" if k == len(lines) - 1 else f"\\fs{round(bfs * 0.8)}\\1c{ass_color('B3261E')}"
            ev.append(f"Dialogue: 3,{ts(0)},{end},Brand,,0,0,0,,{{\\pos({cx:.0f},{bfs * 0.85 + k * bfs * 1.0:.0f}){size}}}"
                      f"{_escape(line)}")
        y = max(y, tab_h + bfs * 0.5)

    # 3. kicker with burst marks
    if kicker:
        kk = kicker.replace("*", "")
        ev.append(f"Dialogue: 4,{ts(0)},{end},Kick,,0,0,0,,{{\\an8\\pos({cx:.0f},{y:.0f}){pop(0)}}}{_escape(kk)}")
        half = len(kk) * kfs * 0.27 + kfs * 0.6
        for side in (-1, 1):
            ev.append(f"Dialogue: 3,{ts(0)},{end},Draw,,0,0,0,,{{\\pos(0,0)\\1c{ass_color(accent)}\\bord0\\shad0"
                      f"{'' if still else chr(92) + 'fad(250,0)'}\\p1}}{_burst(cx + side * half, y + kfs * 0.62, kfs, side)}{{\\p0}}")
        y += kfs * 1.15

    # 4. headline: two-colour, big, popping in line by line
    for i, line in enumerate(wrap_words(headline, 13)):
        parts = ["{\\1c" + (ass_color(accent) if hl else ass_color(WHITE)) + "}" + _escape(w) for w, hl in _tokens(line)]
        ev.append(f"Dialogue: 5,{ts(0)},{end},Head,,0,0,0,,{{\\an8\\pos({cx:.0f},{y:.0f}){pop(120 + i * 120)}}}"
                  + " ".join(parts))
        y += fs * 0.84

    # 5. sub-line on a tilted highlighter ribbon
    if sub:
        sub_lines = wrap_words(sub.replace("*", ""), 34)
        rw = max(len(s) for s in sub_lines) * sfs * 0.50 + sfs * 1.6
        rh = sfs * 1.02 * len(sub_lines) + sfs * 0.55
        ry = y + sfs * 0.5
        rot = "" if still else "\\fad(200,0)"
        org = f"\\org({cx:.0f},{ry + rh / 2:.0f})\\frz3"
        ev.append(f"Dialogue: 6,{ts(0)},{end},Draw,,0,0,0,,{{\\pos({cx - rw / 2:.0f},{ry:.0f}){org}\\1c{ass_color(accent)}"
                  f"\\bord0\\shad{sfs * 0.1:.0f}\\4a&HA0&{rot}\\p1}}{_ribbon(rw, rh)}{{\\p0}}")
        for k, line in enumerate(sub_lines):
            ev.append(f"Dialogue: 7,{ts(0)},{end},Sub,,0,0,0,,{{\\pos({cx:.0f},{ry + sfs * 0.78 + k * sfs * 1.02:.0f})"
                      f"{org}{rot}}}{_escape(line)}")
    return head + "\n".join(ev) + "\n"
