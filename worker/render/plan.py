"""One call for the partner's reel_plan: fill in the look and the music the AI didn't. Owner: Shardul.

    from render.plan import finish_plan
    spec = finish_plan(spec, shop_category=shop["category"], template=template,
                       ai_style=script.get("text_style"), ai_mood=script.get("music_mood"),
                       instagram_audio=script.get("instagram_audio"))

- text_style: the AI's pick if valid, else rules (render/styles.py)
- music: mood from the AI or the template, else rules; the best library track if the owner hasn't chosen one
- instagram_audio: up to 3 song suggestions for the owner to add inside Instagram (never mixed into the video)
- AI video: every reel gets at least AI_SCENES_PER_REEL AI scenes. Photo scenes are turned into "AI video background
  + the real product on top" (the hook first), so reels move and the product's pixels are never regenerated.
"""
from __future__ import annotations

import json
import os
from typing import Optional

from config import REPO_ROOT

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
    return add_ai_video(out, shop_category)


AI_SCENES_PER_REEL = int(os.getenv("AI_SCENES_PER_REEL", "2"))   # the app allows up to 2 today


def background_prompts(festival_id: Optional[str], shop_category: str) -> list[str]:
    data = json.loads((REPO_ROOT / "data" / "ai_scenes.json").read_text(encoding="utf-8"))
    cat = (shop_category or "").lower()
    found = list(data["festival"].get(festival_id or "", []))
    for key, prompts in data["category"].items():
        if key in cat or (key == "boutique" and any(w in cat for w in ("cloth", "blouse", "saree", "suit"))):
            found += prompts
    return found + data["default"]


def add_ai_video(spec: ReelSpec, shop_category: str = "", target: Optional[int] = None) -> ReelSpec:
    """Make sure the reel has AI video: turn photo scenes (hook first, then the last) into AI scenes with the
    product photo on top. Scenes that already are AI scenes count; real video clips are left alone."""
    target = AI_SCENES_PER_REEL if target is None else target
    out = spec.model_copy(deep=True)
    have = sum(1 for s in out.scenes if s.type == "ai_shot")
    photos = [i for i, s in enumerate(out.scenes) if s.type == "photo_zoom" and s.source.asset_id]
    order = ([0] if 0 in photos else []) + [i for i in reversed(photos) if i != 0]
    prompts = background_prompts(out.festival_id, shop_category)
    for n, i in enumerate(order[:max(0, target - have)]):
        s = out.scenes[i]
        s.source.product_asset_id = s.source.asset_id
        s.source.ai_prompt = prompts[n % len(prompts)]
        s.source.product_motion = "rise" if i == 0 else "float"
        s.source.ai_still_asset_id = s.source.ai_clip_asset_id = None
        s.type = "ai_shot"
        if s.text.position == "center":
            s.text.position = "top"          # the product sits in the middle
    return out
