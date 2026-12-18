"""Shared data shapes. Source of truth for docs/contracts.md sections 1 to 3.

Change only with both people agreeing, and update docs/contracts.md in the same PR.
"""
from __future__ import annotations

from typing import Literal, Optional, Union

from pydantic import BaseModel, Field

SceneType = Literal["real_clip", "photo_zoom", "ai_shot"]
Zoom = Literal["in", "out", "pan_left", "pan_right"]


class SceneSource(BaseModel):
    asset_id: Optional[str] = None
    start_s: Optional[float] = None
    end_s: Optional[float] = None
    zoom: Zoom = "in"
    ai_prompt: Optional[str] = None
    ai_still_asset_id: Optional[str] = None
    ai_clip_asset_id: Optional[str] = None
    ai_use_still: bool = False  # ai_shot: show the still with a slow zoom instead of paying for video


class SceneText(BaseModel):
    content: str = ""
    position: Literal["top", "center", "bottom"] = "center"
    size: Literal["s", "m", "l"] = "m"


class SceneVoice(BaseModel):
    line: Optional[str] = None
    audio_asset_id: Optional[str] = None
    audio_duration_s: Optional[float] = None


class SceneRender(BaseModel):
    asset_id: Optional[str] = None
    hash: Optional[str] = None
    status: Literal["pending", "rendering", "ready", "failed"] = "pending"
    error: Optional[str] = None


class Scene(BaseModel):
    id: str
    type: SceneType
    source: SceneSource = Field(default_factory=SceneSource)
    text: SceneText = Field(default_factory=SceneText)
    voice: SceneVoice = Field(default_factory=SceneVoice)
    duration_s: float = 3.0
    transition: Literal["cut", "fade"] = "cut"
    render: SceneRender = Field(default_factory=SceneRender)

    def final_duration(self) -> float:
        """Scene length: long enough for its voice line (docs/contracts.md)."""
        voice = self.voice.audio_duration_s or 0.0
        return max(self.duration_s, voice + 0.4 if voice else 0.0)


class ReelFormat(BaseModel):
    width: int = 1080
    height: int = 1920
    fps: int = 30


class ReelVoice(BaseModel):
    speaker: Optional[str] = None
    pace: float = 1.0


class ReelMusic(BaseModel):
    track: Optional[str] = None
    volume: float = 0.18


class ReelSpec(BaseModel):
    id: str
    shop_id: str
    title: str = ""
    idea_id: Optional[str] = None
    festival_id: Optional[str] = None
    template_id: Optional[str] = None
    language: str = "hinglish"
    format: ReelFormat = Field(default_factory=ReelFormat)
    voice: ReelVoice = Field(default_factory=ReelVoice)
    music: ReelMusic = Field(default_factory=ReelMusic)
    text_style: str = "bold_center"
    version: int = 1
    scenes: list[Scene] = Field(default_factory=list)

    def scene(self, scene_id: str) -> Scene:
        for s in self.scenes:
            if s.id == scene_id:
                return s
        raise KeyError(scene_id)


# --- Smart edit (docs/contracts.md section 3) ---

DEMO_EDIT_FIELDS = {
    "text.content", "text.size", "text.position",
    "voice.line", "duration_s", "source.ai_prompt", "source.ai_use_still",
}


class SceneChange(BaseModel):
    field: str
    value: Union[str, float, int]


class SmartEditPatch(BaseModel):
    scene_id: str
    changes: list[SceneChange] = Field(default_factory=list)
    needs_owner_confirmation: bool = False
    cost_estimate_inr: float = 0
    explanation: str = ""


def apply_patch(spec: ReelSpec, patch: SmartEditPatch, allowed: set[str] = DEMO_EDIT_FIELDS) -> ReelSpec:
    """Return a new spec with the patch applied to one scene. Raises on disallowed fields."""
    new = spec.model_copy(deep=True)
    scene = new.scene(patch.scene_id)
    for change in patch.changes:
        if change.field not in allowed:
            raise ValueError(f"field not allowed: {change.field}")
        obj = scene
        parts = change.field.split(".")
        for part in parts[:-1]:
            obj = getattr(obj, part)
        setattr(obj, parts[-1], change.value)
        if change.field == "voice.line":
            scene.voice.audio_asset_id = None      # voice must be regenerated
            scene.voice.audio_duration_s = None
        if change.field == "source.ai_prompt":
            scene.source.ai_still_asset_id = None  # new still and clip needed
            scene.source.ai_clip_asset_id = None
    new.version += 1
    return new
