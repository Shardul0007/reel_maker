"""Reel text styles: the catalogue the owner picks from, and the suggestion when the AI gives none. Owner: Shardul.

Flow (docs/contracts.md section 1):
- reel_plan (Gemini) may set spec.text_style; if it doesn't, or gives an unknown id, suggest_style() picks one.
- The app shows data/styles.json (name, Hindi name, description, preview image) with the suggestion first.
- Owner switches style -> the app sets spec.text_style and queues reel_render. Every scene's text is redrawn,
  voice lines and AI clips are reused, so a restyle costs nothing and takes a few seconds.
"""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Optional

from config import REPO_ROOT
from models import ReelSpec

from .captions import ALIASES, LOOKS

FESTIVE_WORDS = ("diwali", "दिवाली", "dhanteras", "karwa", "करवा", "teej", "तीज", "rakhi", "राखी", "holi", "होली",
                 "navratri", "नवरात्रि", "eid", "ईद", "wedding", "shaadi", "शादी", "lohri", "durga", "puja", "पूजा")
CALM_SHOPS = ("jewel", "jewell", "cafe", "café", "salon", "spa", "bakery", "ज्वेल")


@lru_cache(maxsize=1)
def catalogue() -> dict:
    return json.loads((REPO_ROOT / "data" / "styles.json").read_text(encoding="utf-8"))


def style_ids() -> list[str]:
    return [s["id"] for s in catalogue()["styles"]]


def normalise(style: Optional[str]) -> Optional[str]:
    if not style:
        return None
    style = ALIASES.get(style.strip().lower(), style.strip().lower())
    return style if style in LOOKS else None


def suggest_style(spec: ReelSpec, shop_category: str = "") -> tuple[str, str]:
    """(style id, short reason). Simple rules; the AI's own pick wins when it gives a valid one."""
    words = " ".join([spec.title, spec.festival_id or "", *(s.text.content for s in spec.scenes),
                      *(s.voice.line or "" for s in spec.scenes)]).lower()
    voiced = sum(1 for s in spec.scenes if s.voice.line)
    if spec.festival_id or any(w in words for w in FESTIVE_WORDS):
        return "festive", "festival reel"
    if spec.scenes and voiced >= max(2, len(spec.scenes) // 2):
        return "karaoke", "most scenes have a voice-over"
    if any(w in shop_category.lower() for w in CALM_SHOPS):
        return "clean", "calm, premium shop"
    return "pop", "works for most reels"


def choose_style(spec: ReelSpec, ai_style: Optional[str] = None, shop_category: str = "") -> ReelSpec:
    """Set spec.text_style: the AI's valid pick, else the rule-based suggestion."""
    picked = normalise(ai_style) or suggest_style(spec, shop_category)[0]
    out = spec.model_copy(deep=True)
    out.text_style = picked
    return out


def restyle(spec: ReelSpec, style: str) -> ReelSpec:
    """The owner picked another style. Re-render with render_reel(): only text changes, nothing is paid for."""
    picked = normalise(style)
    if not picked:
        raise ValueError(f"unknown style {style!r}; choose one of {style_ids()}")
    out = spec.model_copy(deep=True)
    out.text_style = picked
    return out
