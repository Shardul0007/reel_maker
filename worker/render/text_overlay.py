"""On-screen text as a transparent full-frame PNG. Owner: Shardul.

Uses FFmpeg's drawtext with HarfBuzz shaping (FFmpeg 6.1+ built with libharfbuzz, which the
imageio-ffmpeg binary is), so Devanagari renders correctly. Pillow on Windows lacks the raqm
layout engine and would break Hindi.

Font: FONT_FILE in .env, else the first .ttf/.otf/.ttc in repo fonts/, else a system font that
covers Devanagari and Latin (Windows Nirmala UI, macOS Kohinoor, Linux Noto Sans Devanagari).
"""
from __future__ import annotations

import hashlib
import math
import shutil
import unicodedata
from functools import lru_cache
from pathlib import Path

from config import LOCAL_MEDIA_DIR, REPO_ROOT, env

from .ffmpeg import run

_SYSTEM_FONTS = [
    "C:/Windows/Fonts/Nirmala.ttc",
    "C:/Windows/Fonts/NirmalaB.ttf",
    "C:/Windows/Fonts/mangal.ttf",
    "/System/Library/Fonts/Kohinoor.ttc",
    "/System/Library/Fonts/Supplemental/Devanagari Sangam MN.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/noto/NotoSansDevanagari-Bold.ttf",
]

# Font size and characters per line, relative to a 1080 px wide frame
TEXT_RENDER_VERSION = 2  # bump when wrapping or styling changes, to invalidate cached text images

_SIZES = {"s": (0.052, 30), "m": (0.070, 22), "l": (0.096, 16)}

_STYLES = {
    "bold_center": "fontcolor=white:borderw={bw}:bordercolor=black@0.55:shadowx=0:shadowy={sh}:shadowcolor=black@0.35",
    "label_boxed": "fontcolor=white:box=1:boxcolor=black@0.45:boxborderw={pad}",
    "thin_minimal": "fontcolor=white:borderw=1:bordercolor=black@0.35",
}


@lru_cache(maxsize=1)
def find_font() -> Path:
    override = env("FONT_FILE")
    if override and Path(override).exists():
        return Path(override)
    fonts_dir = REPO_ROOT / "fonts"
    if fonts_dir.exists():
        for pattern in ("*.ttf", "*.otf", "*.ttc"):
            found = sorted(fonts_dir.glob(pattern))
            if found:
                return found[0]
    for candidate in _SYSTEM_FONTS:
        if Path(candidate).exists():
            return Path(candidate)
    raise FileNotFoundError("No Devanagari font found: put one (e.g. Noto Sans Devanagari) in fonts/ or set FONT_FILE")


def _cache_dir() -> Path:
    d = LOCAL_MEDIA_DIR / ".cache" / "text"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _local_font(cache: Path) -> str:
    """Copy the font next to the work files so the filter can use a plain relative name (no Windows path escaping)."""
    src = find_font()
    name = "font" + src.suffix.lower()
    dst = cache / name
    if not dst.exists() or dst.stat().st_size != src.stat().st_size:
        shutil.copyfile(src, dst)
    return name


def visual_len(s: str) -> int:
    """Length as it looks: Devanagari vowel signs, nasal marks and halant take no width of their own."""
    return sum(1 for c in s if unicodedata.category(c) not in ("Mn", "Mc", "Cf"))


def _wrap_para(para: str, chars: int) -> list[str]:
    words = para.split()
    if not words:
        return [""]
    total = visual_len(para)
    lines_needed = max(1, math.ceil(total / chars))
    target = min(chars, math.ceil(total / lines_needed) + 2)   # balanced lines, no lonely last word
    lines, current = [], ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and visual_len(candidate) > target:
            lines.append(current)
            current = word
        else:
            current = candidate
    lines.append(current)
    return lines


def wrap(text: str, size: str, width: int) -> str:
    _, chars = _SIZES.get(size, _SIZES["m"])
    chars = max(8, int(chars * width / 1080))
    lines: list[str] = []
    for para in text.strip().splitlines():
        lines.extend(_wrap_para(para, chars))
    return "\n".join(lines)


def render_text_png(text: str, position: str = "center", size: str = "m", style: str = "bold_center",
                    width: int = 1080, height: int = 1920) -> bytes:
    """Transparent width x height PNG with the text placed at top, center or bottom."""
    cache = _cache_dir()
    key = hashlib.sha256(f"v{TEXT_RENDER_VERSION}|{text}|{position}|{size}|{style}|{width}x{height}|{find_font()}".encode()).hexdigest()[:20]
    out = cache / f"t_{key}.png"
    if out.exists():
        return out.read_bytes()

    font = _local_font(cache)
    (cache / f"t_{key}.txt").write_text(wrap(text, size, width), encoding="utf-8")

    scale, _ = _SIZES.get(size, _SIZES["m"])
    fontsize = int(width * scale)
    y = {"top": "h*0.10", "center": "(h-text_h)/2", "bottom": "h*0.80-text_h",
         "footer": "h*0.955-text_h"}.get(position, "(h-text_h)/2")
    look = _STYLES.get(style, _STYLES["bold_center"]).format(
        bw=max(2, int(fontsize * 0.06)), sh=max(2, int(fontsize * 0.05)), pad=int(fontsize * 0.3))
    drawtext = (
        f"drawtext=fontfile={font}:textfile=t_{key}.txt:expansion=none:text_shaping=1"
        f":fontsize={fontsize}:line_spacing={-int(fontsize * 0.55)}:text_align=C"
        f":x=(w-text_w)/2:y={y}:{look}"
    )
    run(["-f", "lavfi", "-i", f"color=c=black@0.0:s={width}x{height},format=rgba",
         "-frames:v", "1", "-vf", f"format=rgba,{drawtext}", out.name], cwd=cache)
    return out.read_bytes()
