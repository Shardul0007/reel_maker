"""One call for the partner's reel_plan: fill in the look and the music the AI didn't. Owner: Shardul.

    from render.plan import finish_plan
    spec = finish_plan(spec, shop_category=shop["category"], template=template,
                       ai_style=script.get("text_style"), ai_mood=script.get("music_mood"),
                       instagram_audio=script.get("instagram_audio"))

- text_style: the AI's pick if valid, else rules (render/styles.py)
- music: mood from the AI or the template, else rules; the best library track if the owner hasn't chosen one
- instagram_audio: up to 3 song suggestions for the owner to add inside Instagram (never mixed into the video)
"""
from __future__ import annotations

from typing import Optional

from models import ReelSpec

from .music import choose_music
from .styles import choose_style


def finish_plan(spec: ReelSpec, shop_category: str = "", template: Optional[dict] = None,
                ai_style: Optional[str] = None, ai_mood: Optional[str] = None,
                instagram_audio: Optional[list] = None) -> ReelSpec:
    template = template or {}
    out = choose_style(spec, ai_style or None, shop_category)
    out = choose_music(out, shop_category, template.get("music_mood", ""), ai_mood)
    clean = []
    for s in (instagram_audio or [])[:3]:
        if isinstance(s, dict) and s.get("song"):
            clean.append({"song": str(s["song"])[:80], "why": str(s.get("why", ""))[:120],
                          "search": str(s.get("search") or s["song"])[:60]})
        elif isinstance(s, str) and s.strip():
            clean.append({"song": s.strip()[:80], "why": "", "search": s.strip()[:60]})
    out.music.instagram_audio = clean
    return out
