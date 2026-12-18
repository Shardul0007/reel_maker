"""Background music: the library, suggestions for a reel, and checks. Owner: Shardul.

Two kinds of music, kept apart on purpose:
1. Library tracks (data/music.json + data/music/): licences that allow commercial use; mixed into the video under
   the Sarvam voice-over (ducked while the voice speaks, volume adjustable, both loudness-matched).
2. Instagram songs (spec.music.instagram_audio): popular or copyrighted songs the AI suggests. They are NOT mixed
   in. The owner adds one in Instagram's own music picker when posting, where Instagram licenses it. Business
   accounts may see a smaller music catalogue there, so each suggestion carries a search phrase as well.
"""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Optional

from config import REPO_ROOT
from models import ReelSpec

MUSIC_DIR = REPO_ROOT / "data" / "music"
FESTIVE = ("diwali", "दिवाली", "karwa", "teej", "wedding", "shaadi", "शादी", "rakhi", "holi", "navratri", "lohri", "eid")
DEVOTIONAL = ("puja", "पूजा", "aarti", "temple", "mandir", "dhanteras", "ganesh", "durga")
CALM_SHOPS = ("jewel", "salon", "spa", "premium", "bridal")
ROMANTIC = ("bridal", "valentine", "anniversary", "couple", "gift")


@lru_cache(maxsize=1)
def _catalogue() -> dict:
    p = REPO_ROOT / "data" / "music.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"moods": {}, "tracks": []}


def moods() -> dict:
    return _catalogue().get("moods", {})


def library() -> list[dict]:
    """Tracks that are present on disk."""
    return [t for t in _catalogue().get("tracks", []) if (MUSIC_DIR / t["file"]).exists()]


def mood_for(spec: ReelSpec, shop_category: str = "", template_mood: str = "") -> tuple[str, str]:
    """(mood, reason) for a reel. The template's music_mood wins when it names one of our moods."""
    for m in moods():
        if m in (template_mood or "").lower():
            return m, "the reel format's mood"
    if "lo-fi" in (template_mood or "").lower():
        return "lofi", "the reel format's mood"
    words = " ".join([spec.title, spec.festival_id or "", *(s.text.content for s in spec.scenes),
                      *(s.voice.line or "" for s in spec.scenes)]).lower()
    if any(w in words for w in DEVOTIONAL):
        return "devotional", "puja or temple theme"
    if spec.festival_id or any(w in words for w in FESTIVE):
        return "festive", "festival reel"
    if any(w in words for w in ROMANTIC):
        return "romantic", "bridal or gifting theme"
    if any(w in shop_category.lower() for w in CALM_SHOPS):
        return "calm", "calm, premium shop"
    if "cafe" in shop_category.lower() or "café" in shop_category.lower():
        return "lofi", "cafe"
    return "upbeat", "works for most shop reels"


def suggest_tracks(spec: ReelSpec, shop_category: str = "", template_mood: str = "", n: int = 3) -> list[dict]:
    """Up to n library tracks for the reel, best first: same mood, then by how well length and energy fit."""
    mood, reason = mood_for(spec, shop_category, template_mood)
    length = sum(s.final_duration() for s in spec.scenes) or 15.0
    voiced = any(s.voice.line for s in spec.scenes)

    def score(t: dict) -> float:
        s = 10.0 if t.get("mood") == mood else (3.0 if mood in t.get("tags", []) else 0.0)
        s += 2.0 if (t.get("duration_s") or 0) >= length else 0.0          # no loop needed
        s -= abs((t.get("energy") or 3) - (2 if voiced else 3)) * 0.5      # calmer under a voice-over
        return s

    ranked = sorted(library(), key=score, reverse=True)[:n]
    return [{"id": t["id"], "title": t.get("title", t["id"]), "mood": t.get("mood"),
             "reason": reason if t.get("mood") == mood else "closest match", "start_s": t.get("best_start_s", 0.0)}
            for t in ranked]


def choose_music(spec: ReelSpec, shop_category: str = "", template_mood: str = "",
                 ai_mood: Optional[str] = None) -> ReelSpec:
    """Fill spec.music.mood and, if the owner hasn't picked one, the best library track (if any)."""
    out = spec.model_copy(deep=True)
    mood = ai_mood if ai_mood in moods() else mood_for(spec, shop_category, template_mood)[0]
    out.music.mood = mood
    if not out.music.track:
        picks = suggest_tracks(out, shop_category, mood)
        if picks:
            out.music.track, out.music.start_s = picks[0]["id"], picks[0]["start_s"]
    return out
