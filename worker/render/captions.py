"""Reel and post text as ASS subtitles rendered by libass (inside FFmpeg). Owner: Shardul.

Why ASS: libass shapes Hindi with HarfBuzz like drawtext does, and also gives us per-word colour, solid
label boxes, rotation, vector shapes (offer stickers) and animation (pop-in, word-by-word).

Text markup inside `scene.text.content` (plain text still works):
    *word*            highlight colour for that word or phrase (the key word, for example *दिवाली*)
    kicker | headline small line above the big one, for example "नया | दिवाली *कलेक्शन*"
    new lines          kept as line breaks
    [[20% OFF]]        round offer sticker (only text the owner confirmed: golden rule 3)

Styles (`spec.text_style`):
    pop      Baloo 2 ExtraBold, white with a thick outline, highlight in yellow, pops in   (default)
    box      Baloo 2 ExtraBold on solid colour label boxes, like Instagram's own text
    festive  Rozha One in gold with a deep outline, pops in; for festival reels
    karaoke  spoken-word captions: 3-word groups at the bottom, the current word yellow and 115% bigger
             (the pattern of CapCut / MoneyPrinterTurbo / whisper-word-captions)
    clean    Mukta ExtraBold, small shadow, simple fade
Old names still work: bold_center -> pop, label_boxed -> box, thin_minimal -> clean.

Positions keep clear of Instagram's own buttons and caption (top 12%, right 12%, bottom 25%).
"""
from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from config import REPO_ROOT

from .text_overlay import visual_len

FONTS_DIR = REPO_ROOT / "fonts"
CAPTIONS_VERSION = 4  # bump when the look changes, so cached scene renders are redone

ALIASES = {"bold_center": "pop", "label_boxed": "box", "thin_minimal": "clean"}


@dataclass(frozen=True)
class Look:
    font: str
    text: str            # colours as RRGGBB
    highlight: str
    outline: str
    outline_k: float     # outline width as a share of the font size
    shadow_k: float
    box: Optional[str] = None
    anim: str = "pop"    # pop | words | fade
    kicker_font: str = "Mukta ExtraBold"


LOOKS = {
    "pop": Look("Baloo 2 ExtraBold", "FFFFFF", "FFD400", "000000", 0.10, 0.05),
    "box": Look("Baloo 2 ExtraBold", "1A1A1A", "C2185B", "FFFFFF", 0.28, 0.0, box="FFFFFF", anim="pop"),
    "festive": Look("Rozha One", "FFD86B", "FFFFFF", "5A0B0B", 0.09, 0.06),
    "karaoke": Look("Baloo 2 ExtraBold", "FFFFFF", "FFD400", "000000", 0.10, 0.04, anim="words"),
    "poster": Look("Baloo 2 ExtraBold", "FFFFFF", "FFD23F", "2A0A0A", 0.075, 0.07),   # drawn by render/poster.py
    "clean": Look("Mukta ExtraBold", "FFFFFF", "FFE082", "000000", 0.03, 0.06, anim="fade"),
}

# font size (share of frame width) and characters per line
SIZES = {"s": (0.066, 21), "m": (0.098, 14), "l": (0.125, 11)}


def look_for(style: str) -> Look:
    return LOOKS.get(ALIASES.get(style, style), LOOKS["pop"])


FONT_NAMES = {"baloo": "Baloo 2 ExtraBold", "rozha": "Rozha One", "mukta": "Mukta ExtraBold"}

# Baloo 2 has a sister font for each Indian script, same look. Used when its file is in fonts/; otherwise
# libass falls back to the system's font for that script (Nirmala UI on Windows, Noto on Linux).
SCRIPT_FONTS = [  # (first, last code point, family, file)
    (0x0980, 0x09FF, "Baloo Da 2 ExtraBold", "BalooDa2-ExtraBold.ttf"),          # Bengali
    (0x0A00, 0x0A7F, "Baloo Paaji 2 ExtraBold", "BalooPaaji2-ExtraBold.ttf"),    # Gurmukhi
    (0x0A80, 0x0AFF, "Baloo Bhai 2 ExtraBold", "BalooBhai2-ExtraBold.ttf"),      # Gujarati
    (0x0B00, 0x0B7F, "Baloo Bhaina 2 ExtraBold", "BalooBhaina2-ExtraBold.ttf"),  # Odia
    (0x0B80, 0x0BFF, "Baloo Thambi 2 ExtraBold", "BalooThambi2-ExtraBold.ttf"),  # Tamil
    (0x0C00, 0x0C7F, "Baloo Tammudu 2 ExtraBold", "BalooTammudu2-ExtraBold.ttf"),  # Telugu
    (0x0C80, 0x0CFF, "Baloo Tamma 2 ExtraBold", "BalooTamma2-ExtraBold.ttf"),    # Kannada
    (0x0D00, 0x0D7F, "Baloo Chettan 2 ExtraBold", "BalooChettan2-ExtraBold.ttf"),  # Malayalam
]


def script_font(text: str) -> Optional[str]:
    """The Baloo sister font for the first non-Devanagari Indian script in the text, if we have it."""
    for ch in text:
        cp = ord(ch)
        for lo, hi, family, file in SCRIPT_FONTS:
            if lo <= cp <= hi:
                return family if (FONTS_DIR / file).exists() else None
    return None


def customise(look: Look, over: dict, text: str = "") -> Look:
    """The style's look with the scene's own choices on top."""
    from dataclasses import replace
    changes: dict = {}
    if over.get("font") in FONT_NAMES:
        changes["font"] = FONT_NAMES[over["font"]]
    for field, key in (("text", "color"), ("highlight", "highlight_color"), ("outline", "outline_color")):
        if over.get(key):
            changes[field] = over[key].lstrip("#").upper()
    if over.get("box_color"):
        changes["box"] = over["box_color"].lstrip("#").upper()
        if not look.box:
            changes["outline_k"] = 0.28   # in box mode the outline width is the box padding
            changes["shadow_k"] = 0.0
    if over.get("animation"):
        changes["anim"] = over["animation"]
    look = replace(look, **changes) if changes else look
    family = script_font(text)
    if family and look.font.startswith(("Baloo", "Mukta")):
        look = replace(look, font=family, kicker_font=family)
    return look


def ass_color(rrggbb: str, alpha: int = 0) -> str:
    r, g, b = rrggbb[0:2], rrggbb[2:4], rrggbb[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def _escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace("{", "(").replace("}", ")")


def split_kicker(text: str) -> tuple[Optional[str], str]:
    if " | " in text:
        kicker, rest = text.split(" | ", 1)
        return kicker.strip(), rest.strip()
    return None, text.strip()


STICKER_RE = re.compile(r"\[\[(.+?)\]\]")


def split_sticker(text: str) -> tuple[str, Optional[str]]:
    """Pull a [[...]] offer sticker out of the text."""
    m = STICKER_RE.search(text)
    if not m:
        return text, None
    return (text[:m.start()] + text[m.end():]).strip(), m.group(1).strip()


def wrap_words(text: str, chars: int) -> list[str]:
    """Balanced lines (no lonely last word). Markup stars don't count towards the length."""
    out: list[str] = []
    for para in text.splitlines():
        words = para.split()
        if not words:
            continue
        total = visual_len(para.replace("*", ""))
        n = max(1, -(-total // chars))
        target = min(chars, -(-total // n) + 2)
        line = ""
        for w in words:
            cand = f"{line} {w}".strip()
            if line and visual_len(cand.replace("*", "")) > target:
                out.append(line)
                line = w
            else:
                line = cand
        out.append(line)
    return out


def _tokens(line: str) -> list[tuple[str, bool]]:
    """Split a line into (word, highlighted) using *...* markup, which may span several words."""
    tokens, hl = [], False
    for part in re.split(r"(\*)", line):
        if part == "*":
            hl = not hl
            continue
        for i, w in enumerate(part.split()):
            # punctuation right after a *highlight* ("*zari*,") sticks to the word before it
            if i == 0 and tokens and not part[:1].isspace() and not any(c.isalnum() for c in w):
                tokens[-1] = (tokens[-1][0] + w, tokens[-1][1])
            else:
                tokens.append((w, hl))
    return tokens


def word_groups(text: str, size: int = 3) -> list[list[tuple[str, bool]]]:
    """Caption pages: up to `size` words, a new page after . ? ! , or a line break."""
    pages, cur = [], []
    for line in text.splitlines():
        for w, hl in _tokens(line):
            cur.append((w, hl))
            if len(cur) >= size or w[-1:] in ".?!,।":
                pages.append(cur)
                cur = []
        if cur:
            pages.append(cur)
            cur = []
    return pages


def spoken_words(text: str) -> list[str]:
    """The words a spoken-word caption shows, in order (markup removed)."""
    return [w for page in word_groups(text) for w, _ in page]


def _word_times(words: list[str], start: float, end: float) -> list[tuple[float, float]]:
    """Spread words over [start, end] by visual length. Stand-in until TTS gives word timestamps."""
    weights = [max(2, visual_len(w)) + 2 for w in words]
    total, t, out = sum(weights) or 1, start, []
    for wt in weights:
        d = (end - start) * wt / total
        out.append((t, t + d))
        t += d
    return out


def build_ass(text: str, width: int, height: int, duration: float, size: str = "m",
              position: str = "center", style: str = "pop", voice_s: Optional[float] = None,
              sticker: Optional[str] = None, sticker_color: str = "E53935", accent: Optional[str] = None,
              still: bool = False, sticker_xy: tuple[float, float] = (0.22, 0.66),
              spoken: Optional[str] = None, times: Optional[list[tuple[float, float]]] = None,
              over: Optional[dict] = None) -> str:
    """Full ASS document for one scene (or one post when still=True: no animation, everything visible).

    Spoken-word styles (karaoke): `spoken` is the voice line, shown as captions at the bottom in time with
    `times` (one (start, end) per word, from render/words.py); `text` stays as a headline. Without `spoken`,
    the text itself is shown word by word.

    `over`: the scene's own look (SceneText.look(): style, font, scale, colours, x, y, angle, animation);
    any value that is None falls back to the reel's style."""
    over = {k: v for k, v in (over or {}).items() if v is not None}
    look = customise(look_for(over.get("style") or style), over, text + " " + (spoken or ""))
    hl = accent or look.highlight
    k_scale = float(over.get("scale", 1.0))
    if look.anim == "words" and spoken and position in ("bottom", "footer"):
        position = "top"            # the spoken captions use the lower part of the screen
    scale, chars = SIZES.get(size, SIZES["m"])
    fs = round(width * scale * k_scale)
    chars = max(6, round(chars / k_scale))
    text, found = split_sticker(text)
    sticker = sticker or found
    kicker, body = split_kicker(text)
    lines = wrap_words(body, chars) if body else []

    line_h = fs * 1.18
    block_h = len(lines) * line_h + (fs * 0.9 if kicker else 0)
    cx = round(width * 0.47)                         # nudged left of Instagram's right-hand buttons
    top_y = {"top": height * 0.13, "bottom": height * 0.74 - block_h,
             "footer": height * 0.90 - block_h}.get(position, height * 0.44 - block_h / 2)
    if "x" in over:                                  # dragged by the owner: centre of the text block
        cx = round(width * over["x"])
    if "y" in over:
        top_y = height * over["y"] - block_h / 2
    top_y = min(max(top_y, height * 0.02), height * 0.98 - block_h)   # keep it on screen
    tilt = (f"\\org({cx},{round(top_y + block_h / 2)})\\frz{-float(over['angle']):.1f}"
            if over.get("angle") else "")

    outline = max(1.0, fs * look.outline_k)
    shadow = fs * look.shadow_k
    border_style = 3 if look.box else 1
    out_col = ass_color(look.box if look.box else look.outline)
    head = (
        "[Script Info]\nScriptType: v4.00+\nWrapStyle: 2\nScaledBorderAndShadow: yes\n"
        f"PlayResX: {width}\nPlayResY: {height}\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Main,{look.font},{fs},{ass_color(look.text)},{ass_color(hl)},{out_col},{ass_color('000000', 0x80)},"
        f"0,0,0,0,100,100,0,0,{border_style},{outline:.1f},{shadow:.1f},8,0,0,0,1\n"
        f"Style: Kicker,{look.kicker_font},{round(fs * 0.66)},{ass_color('1A1A1A')},{ass_color('1A1A1A')},"
        f"{ass_color(hl)},{ass_color('000000', 0x80)},0,0,0,0,100,100,0,0,3,{fs * 0.16:.1f},0,8,0,0,0,1\n"
        f"Style: Sticker,{look.kicker_font},{round(width * 0.06)},{ass_color('FFFFFF')},{ass_color('FFFFFF')},"
        f"{ass_color('000000')},{ass_color('000000', 0x80)},0,0,0,0,100,100,0,0,1,0,{width * 0.004:.1f},5,0,0,0,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    def ts(t: float) -> str:
        t = max(0.0, t)
        return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"

    end = ts(duration + 0.05)
    events: list[str] = []
    y = top_y
    if kicker:
        anim = "" if still else r"\fad(120,0)\fscx70\fscy70\t(0,160,\fscx100\fscy100)"
        events.append(f"Dialogue: 2,{ts(0)},{end},Kicker,,0,0,0,,{{\\an8\\pos({cx},{round(y)}){tilt}{anim}}}"
                      f"{_escape(kicker.replace('*', ''))}")
        y += fs * 0.9

    if look.anim == "words" and not still:
        if spoken and spoken.strip():
            events += _karaoke_events(spoken, look, hl, round(width * SIZES["m"][0]), width, height, duration,
                                      voice_s, ts, times)
        else:
            events += _karaoke_events(body, look, hl, fs, width, height, duration, voice_s, ts, times)
            lines = []

    for i, line in enumerate(lines):
        delay = 0 if still else int(i * 110)
        parts = []
        for w, is_hl in _tokens(line):
            col = ass_color(hl) if is_hl else ass_color(look.text)
            parts.append("{\\1c" + col + "}" + _escape(w))
        body_txt = " ".join(parts)
        if still or look.anim == "none":
            anim = ""
        elif look.anim == "fade":
            anim = f"\\fad({200 + delay},0)"
        else:  # pop: small and invisible -> overshoot -> settle
            anim = (f"\\alpha&HFF&\\fscx45\\fscy45\\t({delay},{delay + 1},\\alpha&H00&)"
                    f"\\t({delay},{delay + 140},\\fscx112\\fscy112)\\t({delay + 140},{delay + 240},\\fscx100\\fscy100)")
        events.append(f"Dialogue: 1,{ts(0)},{end},Main,,0,0,0,,{{\\an8\\pos({cx},{round(y)}){tilt}{anim}}}{body_txt}")
        y += line_h

    if sticker and spoken and look.anim == "words" and sticker_xy == (0.22, 0.66):
        sticker_xy = (0.22, 0.52)       # keep the badge clear of the spoken captions
    if sticker:
        events += _sticker_events(sticker, width, height, ts(0), end, sticker_color, still, sticker_xy)
    return head + "\n".join(events) + "\n"


def _karaoke_events(body: str, look: Look, hl: str, fs: int, width: int, height: int, duration: float,
                    voice_s: Optional[float], ts, times: Optional[list[tuple[float, float]]] = None) -> list[str]:
    """One event per spoken word: its whole 3-word page shown, the current word highlighted and bigger."""
    pages = word_groups(body)
    flat = [w for page in pages for w, _ in page]
    if not flat:
        return []
    if not times or len(times) != len(flat):
        span_end = min(duration - 0.1, voice_s + 0.05 if voice_s else duration * 0.9)
        times = _word_times(flat, 0.1, max(0.6, span_end))
    cx, y = round(width * 0.47), round(height * 0.70)
    out, k = [], 0
    for p, page in enumerate(pages):
        for j in range(len(page)):
            a, b = times[k]
            if j == len(page) - 1:                      # last word of the page holds until the next page
                b = times[k + 1][0] if k + 1 < len(flat) else duration + 0.05
            parts = []
            for m, (w, is_hl) in enumerate(page):
                if m == j:
                    tag = f"\\1c{ass_color(hl)}\\fscx115\\fscy115"
                else:
                    tag = f"\\1c{ass_color(hl if is_hl else look.text)}\\fscx100\\fscy100"
                parts.append("{" + tag + "}" + _escape(w))
            pop = "\\fscx80\\fscy80\\t(0,90,\\fscx100\\fscy100)" if j == 0 else ""
            out.append(f"Dialogue: 1,{ts(a)},{ts(b)},Main,,0,0,0,,{{\\an5\\pos({cx},{y})\\fs{fs}{pop}}}" + " ".join(parts))
            k += 1
    return out


def _circle(r: float) -> str:
    """Circle drawn in a 0..2r box (centre r,r), placed with \\an7 so its centre lands exactly where we want."""
    k, c = 0.5523 * r, r
    pts = [(c, 0), (c + k, 0, 2 * r, c - k, 2 * r, c), (2 * r, c + k, c + k, 2 * r, c, 2 * r),
           (c - k, 2 * r, 0, c + k, 0, c), (0, c - k, c - k, 0, c, 0)]
    out = f"m {pts[0][0]:.0f} {pts[0][1]:.0f}"
    for seg in pts[1:]:
        out += " b " + " ".join(f"{v:.0f}" for v in seg)
    return out


def _sticker_events(text: str, width: int, height: int, start: str, end: str, color: str, still: bool,
                    xy: tuple[float, float] = (0.22, 0.66)) -> list[str]:
    """Round, tilted offer badge (for example "20% OFF"); reels: bottom left, clear of Instagram's buttons."""
    r = width * 0.13
    x, y = round(width * xy[0]), round(height * xy[1])
    lines = wrap_words(text, 8)[:3]
    longest = max(visual_len(ln.replace("*", "")) for ln in lines)
    fs = round(min(width * 0.075, (2 * r * 0.8) / max(3, longest) * 2.3, (2 * r * 0.7) / len(lines) / 1.1))
    pop = "" if still else r"\fscx30\fscy30\t(250,420,\fscx115\fscy115)\t(420,520,\fscx100\fscy100)"
    shape = (f"Dialogue: 3,{start},{end},Sticker,,0,0,0,,{{\\an7\\pos({x - round(r)},{y - round(r)})\\org({x},{y})\\frz12\\p1\\bord{width * 0.006:.0f}"
             f"\\3c{ass_color('FFFFFF')}\\1c{ass_color(color)}\\shad{width * 0.005:.0f}{pop}}}{_circle(r)}{{\\p0}}")
    words = "\\N".join(_escape(ln.replace("*", "")) for ln in lines)
    label = (f"Dialogue: 4,{start},{end},Sticker,,0,0,0,,{{\\an5\\pos({x},{y})\\org({x},{y})\\frz12\\fs{fs}\\shad0{pop}}}{words}")
    return [shape, label]


def ass_filter(ass_path: Path, workdir: Path) -> str:
    """The FFmpeg filter that draws this ASS file. Fonts are copied next to it to avoid Windows path escaping."""
    fonts = workdir / "fonts"
    if not fonts.exists():
        fonts.mkdir(parents=True)
        for f in FONTS_DIR.glob("*.[ot]tf"):
            shutil.copyfile(f, fonts / f.name)
    return f"ass={ass_path.name}:fontsdir=fonts:shaping=complex"


def sfx_cues(text: str, style: str, hook: bool, animation: Optional[str] = None) -> list[tuple[float, str]]:
    """Where a short sound goes: a whoosh on the hook's first frame, a pop when text or a sticker lands."""
    cues: list[tuple[float, str]] = [(0.0, "whoosh")] if hook else []
    rest, sticker = split_sticker(text)
    if rest.strip() and (animation or look_for(style).anim) == "pop":
        cues.append((0.05, "pop"))
    if sticker:
        cues.append((0.3, "pop"))
    return cues
