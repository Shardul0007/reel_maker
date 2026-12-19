"""Render hash: a scene re-renders only when this changes (docs/contracts.md section 2)."""
from __future__ import annotations

import hashlib
import json

from models import ReelSpec, Scene
from .captions import CAPTIONS_VERSION


def _prev_render(scene: Scene, spec: ReelSpec):
    """The previous scene's render, when this scene blends from its last frame (render/transitions.py)."""
    if scene.transition in ("cut", "fade"):
        return None
    ids = [s.id for s in spec.scenes]
    i = ids.index(scene.id) if scene.id in ids else 0
    return spec.scenes[i - 1].render.asset_id if i > 0 else None


def scene_hash(scene: Scene, spec: ReelSpec) -> str:
    payload = {
        "prev_render": _prev_render(scene, spec),
        "angle_ref": next((s.source.ai_still_asset_id for s in spec.scenes if s.id == scene.source.angle_of), None),
        "type": scene.type,
        "source": scene.source.model_dump(),
        "text": scene.text.model_dump(),
        "voice_line": scene.voice.line,
        "voice_audio": scene.voice.audio_asset_id,
        "voice_language": scene.voice.language,
        "voice_style": scene.voice.style,
        "voice_speaker": scene.voice.speaker,
        "game": scene.game,
        "cast": [m for m in spec.cast if m.get("id") in scene.source.cast_ids or m.get("id") == scene.voice.speaker],
        "interior": spec.interior_asset_id if scene.source.in_shop else None,
        "logo": spec.logo_asset_id if spec.scenes and scene.id == spec.scenes[-1].id else None,
        "lip_sync": scene.source.lip_sync,
        "duration_s": scene.duration_s,
        "transition": scene.transition,
        "format": spec.format.model_dump(),
        "text_style": spec.text_style,
        "quality": spec.quality if scene.type == "ai_shot" else None,
        "brand": [spec.brand_name, spec.brand_local],
        "character": (spec.character or {}).get("image_asset_id") if scene.source.with_character else None,
        "captions": CAPTIONS_VERSION,                       # new caption look -> re-render
        "hook": bool(spec.scenes) and spec.scenes[0].id == scene.id,   # first scene gets the punch-in
        "last": bool(spec.scenes) and spec.scenes[-1].id == scene.id,  # poster brand tab on the first and last
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def needs_render(scene: Scene, spec: ReelSpec) -> bool:
    return not (scene.render.asset_id and scene.render.hash == scene_hash(scene, spec))
