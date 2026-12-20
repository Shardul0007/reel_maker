"""Splitting text into what a reader sees as one character, so the typewriter never shows half a Hindi syllable.

A cluster is a base character plus everything that attaches to it: combining marks (matras, anusvara, nukta), and a
virama (halant) together with the consonant it joins, so क्ष or ल्ह appear whole. ZWJ and ZWNJ stay with their
neighbours. Python's unicodedata has no grapheme segmentation, and the `regex` package is not installed, so this is
the small subset of UAX #29 and the Devanagari conjunct rule that our captions need.
"""
from __future__ import annotations

import unicodedata

VIRAMAS = {"\u094D", "\u09CD", "\u0A4D", "\u0ACD", "\u0B4D", "\u0BCD", "\u0C4D", "\u0CCD", "\u0D4D"}
JOINERS = {"\u200D", "\u200C"}


def _attaches(ch: str) -> bool:
    return unicodedata.category(ch) in ("Mn", "Mc", "Me") or ch in JOINERS or "\uFE00" <= ch <= "\uFE0F"


def clusters(text: str) -> list[str]:
    out: list[str] = []
    for ch in text:
        if out and (_attaches(ch) or out[-1][-1] in VIRAMAS or out[-1][-1] == "\u200D"):
            out[-1] += ch
        else:
            out.append(ch)
    return out
