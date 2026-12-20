"""The fonts that ship with reelkit (SIL Open Font Licence; licence files sit next to them in reelkit/fonts).

Baloo 2 and Mukta cover Latin and Devanagari, so one caption can mix Hinglish and Hindi. Rozha One is a Devanagari
display face for titles. Playfair Display (serif, Latin only) and Poppins (Regular and SemiBold, Latin and
Devanagari) are the luxury end card's faces, ported from the partner's engine on 20 Dec 2026. Text is shaped by
Skia's paragraph module (HarfBuzz), which is what joins Hindi conjuncts and places matras correctly.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import skia

FONT_DIR = Path(__file__).resolve().parents[1] / "fonts"
FAMILIES = ("Baloo 2", "Mukta", "Rozha One", "Playfair Display", "Poppins")
LATIN_ONLY = ("Playfair Display",)     # a Hindi caption in it is refused (missing glyphs); Poppins has Hindi


@lru_cache(maxsize=1)
def manager() -> skia.FontMgr:
    return skia.FontMgr.New_Custom_Directory(str(FONT_DIR))


@lru_cache(maxsize=1)
def collection() -> skia.textlayout.FontCollection:
    fc = skia.textlayout.FontCollection()
    fc.setDefaultFontManager(manager())
    return fc


@lru_cache(maxsize=None)
def typeface(family: str) -> skia.Typeface:
    if family not in FAMILIES:
        raise ValueError(f"font {family!r} is not shipped; use one of {FAMILIES}")
    tf = manager().matchFamilyStyle(family, skia.FontStyle())       # weight 400: the default face
    if tf is None:
        raise FileNotFoundError(f"font {family!r} not found in {FONT_DIR}")
    return tf


def missing_glyphs(text: str, family: str) -> list[str]:
    """Characters the font has no glyph for (they would render as empty boxes). Spaces and joiners excluded."""
    font = skia.Font(typeface(family), 40)
    chars = [c for c in dict.fromkeys(text) if not c.isspace() and c not in "\u200c\u200d"]
    glyphs = font.textToGlyphs("".join(chars))
    return [c for c, g in zip(chars, glyphs) if g == 0]
