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
    # ai_shot with the real product on top (golden rule 1): the AI makes only the moving background; the owner's
    # product photo is cut out and laid over it with its original pixels (float, rise or still), with a shadow.
    product_asset_id: Optional[str] = None
    product_cutout_asset_id: Optional[str] = None   # cached cut-out PNG (engine fills it)
    product_motion: Literal["float", "rise", "still"] = "float"
    product_scale: float = Field(0.62, ge=0.3, le=0.9)   # product height as a share of the frame height
    # "staged": Nano Banana puts the product INTO the scene (AI-enhanced, design kept faithful; golden rule 1 as
    # changed 18 Dec 2026), then the video model animates it. "overlay": the cut-out is laid over the AI video.
    product_mode: Literal["overlay", "staged"] = "overlay"
    with_character: bool = False      # the shop's character (spec.character) appears in this shot
    cast_ids: list[str] = Field(default_factory=list)   # other cast members in the frame (spec.cast ids)
    in_shop: bool = False             # the shot is inside the shop: its real interior photo is a reference
    # Close-up cuts inside the shot (free): boxes [ymin, xmin, ymax, xmax] (0..1) of the still's best details,
    # found by the still check (render/qa.py). The shot cuts wide -> detail -> detail; [] = no cuts.
    ai_cuts: list[list[float]] = Field(default_factory=list)
    lip_sync: bool = False            # the character speaks this shot's voice line on screen (render/lipsync.py)
    angle_of: Optional[str] = None    # id of the earlier scene this shot re-frames: same moment, another camera angle
    angle: Optional[str] = None       # the new angle, e.g. "close-up on her hands", "low angle", "over the shoulder"
    angle_from: Optional[str] = None  # still id of angle_of's frame this still was made from (stale if it changes)
    ai_synced_clip_asset_id: Optional[str] = None   # the AI clip with the mouth synced to the voice
    ai_synced_from: Optional[str] = None            # "<clip id>:<voice id>" it was made from; stale if they change
    ai_clip_resolution: Optional[str] = None        # "480P" (draft) or "768P" (final) the clip was made at
    keep_draft: bool = False          # owner is happy with the 480P draft clip: don't re-make it at 768P
    ai_motion: Optional[str] = None   # the shot's camera and action for the video model (story shots); None = gentle


Font = Literal["baloo", "rozha", "mukta"]
Animation = Literal["pop", "fade", "words", "none"]
HEX = r"^#[0-9A-Fa-f]{6}$"


class SceneText(BaseModel):
    """On-screen text of one scene. Every look field is optional: None = use the reel's text_style.

    The owner's customize panel and the AI edit both write these (docs/contracts.md section 2)."""
    content: str = ""
    position: Literal["top", "center", "bottom"] = "center"
    size: Literal["s", "m", "l"] = "m"
    style: Optional[str] = None            # a style id from data/styles.json, for this scene only
    font: Optional[Font] = None            # baloo (rounded), rozha (festive serif), mukta (clean)
    scale: Optional[float] = Field(None, ge=0.5, le=2.0)   # fine size on top of `size` (pinch / slider)
    color: Optional[str] = Field(None, pattern=HEX)        # main text colour, "#RRGGBB"
    highlight_color: Optional[str] = Field(None, pattern=HEX)   # colour of *key words*
    outline_color: Optional[str] = Field(None, pattern=HEX)
    box_color: Optional[str] = Field(None, pattern=HEX)    # solid label box behind the text
    x: Optional[float] = Field(None, ge=0.0, le=1.0)       # dragged position: centre of the text block,
    y: Optional[float] = Field(None, ge=0.0, le=1.0)       #   as a share of width / height; overrides position
    angle: Optional[float] = Field(None, ge=-30, le=30)    # tilt in degrees
    animation: Optional[Animation] = None  # pop, fade, words (word by word), none

    def look(self) -> dict:
        """The look fields only (what "copy style" copies)."""
        return {k: getattr(self, k) for k in TEXT_LOOK_FIELDS}


TEXT_LOOK_FIELDS = ("position", "size", "style", "font", "scale", "color", "highlight_color", "outline_color",
                    "box_color", "x", "y", "angle", "animation")


class SceneVoice(BaseModel):
    line: Optional[str] = None
    language: Optional[str] = None  # BCP-47 like hi-IN, en-IN, ta-IN; None = the reel's language (Sarvam's 11)
    # Delivery direction for the expressive voice (render/voice.py), e.g. "excited, like showing a friend".
    # The line itself may carry inline emotion tags such as "[sighs]" or "[excited]"; captions never show them.
    style: Optional[str] = None
    # Who speaks the line: "narrator" (default), "brand" (the shop's character) or a spec.cast id. Each has its
    # own voice (render/voice.py), so a reel sounds like people talking, not one announcer.
    speaker: Optional[str] = None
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
    # How this scene comes in from the previous one (render/transitions.py). cut, fade: plain. The rest blend the
    # previous scene's last frame into this one: whip_left/whip_right (fast blurred pan, matches a camera move),
    # zoom (punch into the new shot), slide_up (matches a tilt), dissolve (soft, time passing), flash (white flash).
    transition: Literal["cut", "fade", "whip_left", "whip_right", "zoom", "slide_up", "dissolve", "flash"] = "cut"
    # Game layer (render/game.py), any subset: {"mission": {"title", "objectives": [..]}, "intro": {"name", "tag"},
    # "xp": "+100 DRIP", "complete": {"title", "objectives": [..]}}. Drawn by us, never by the AI.
    game: Optional[dict] = None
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
    volume: float = Field(1.0, ge=0.0, le=2.0)   # voice-over loudness in the final mix (1 = as recorded)


class ReelMusic(BaseModel):
    track: Optional[str] = None   # a track id from data/music.json, an uploaded asset id, or a repo path
    volume: float = Field(0.18, ge=0.0, le=1.0)
    duck: bool = True             # lower the music while someone speaks
    start_s: float = Field(0.0, ge=0.0)   # where in the song to start (owner picks the best part)
    mood: Optional[str] = None    # festive, upbeat, calm, romantic, devotional, lofi (data/music.json moods)
    # Songs the owner can add inside Instagram when posting (Instagram licenses them there; we never put
    # copyrighted songs into the video). Each: {"song": "...", "why": "...", "search": "..."}.
    instagram_audio: list[dict] = Field(default_factory=list)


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
    # How AI shots are rendered (cost control, 18 Dec 2026):
    #   preview: no video at all, every AI shot is its still with a slow zoom (only stills are paid for)
    #   draft:   video at 480P ($0.025/s instead of $0.04/s), to check the motion cheaply
    #   final:   video at 768P; 480P draft clips are re-made unless source.keep_draft
    quality: Literal["preview", "draft", "final"] = "final"
    brand_name: Optional[str] = None     # shown in the poster look's brand tab (shop name)
    brand_local: Optional[str] = None    # the shop name in the local script, e.g. "गुप्ता बुटीक"
    # The shop's recurring character (render/character.py): {name, description, personality, catchphrase,
    # image_asset_id}. Shots with source.with_character show this person, drawn from the reference portrait.
    character: Optional[dict] = None
    # Recurring customers of the shop (render/cast.py): [{id, name, role, description, personality, catchphrase,
    # voice, image_asset_id}]. Shots list who is in the frame in source.cast_ids.
    cast: list[dict] = Field(default_factory=list)
    narrator_voice: Optional[str] = None    # Gemini TTS voice for the narrator (default Kore)
    interior_asset_id: Optional[str] = None # a photo of the shop's real interior, for shots inside the shop
    logo_asset_id: Optional[str] = None     # the shop's real logo: pasted on the last scene (never drawn by AI)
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
    # added 18 Dec 2026: the full look of the scene's text, and the voice language
    "text.style", "text.font", "text.scale", "text.color", "text.highlight_color", "text.outline_color",
    "text.box_color", "text.x", "text.y", "text.angle", "text.animation", "voice.language",
    # AI scene with the real product on top
    "source.product_asset_id", "source.product_motion", "source.product_scale",
    "voice.style", "source.lip_sync", "source.angle",
}
EDIT_FIELDS = DEMO_EDIT_FIELDS

# What each editable field takes: for the AI edit prompt and the app's customize panel.
EDIT_FIELD_HELP = {
    "source.angle": "for a shot that re-frames the previous moment: the camera angle (close-up, low angle, wide...)",
    "source.lip_sync": "true when the shop's character says this line on screen (mouth moves with the voice)",
    "voice.style": "how the line is spoken: e.g. excited, warm and smiling, whispering a secret, dramatic",
    "source.product_asset_id": "AI scene: the owner's product photo to show on top of the AI video (original pixels)",
    "source.product_motion": "float, rise or still: how the product moves over the AI video",
    "source.product_scale": "0.3 to 0.9: product height as a share of the screen",
    "text.content": "on-screen text; markup: *key word*, small label | headline, [[offer sticker]] (owner-confirmed only)",
    "text.size": "s, m or l",
    "text.position": "top, center or bottom (ignored when x and y are set)",
    "text.style": "style id from data/styles.json for this scene only, or null for the reel's style",
    "text.font": "baloo (rounded, friendly), rozha (festive, elegant), mukta (clean, modern), or null",
    "text.scale": "0.5 to 2.0, multiplies the size; null = 1",
    "text.color": "#RRGGBB main text colour, or null",
    "text.highlight_color": "#RRGGBB colour of *key words*, or null",
    "text.outline_color": "#RRGGBB outline colour, or null",
    "text.box_color": "#RRGGBB solid box behind the text, or null for no box",
    "text.x": "0 to 1, horizontal centre of the text (0 left, 1 right), or null",
    "text.y": "0 to 1, vertical centre of the text (0 top, 1 bottom), or null",
    "text.angle": "-30 to 30 degrees tilt, or null",
    "text.animation": "pop, fade, words (word by word) or none, or null for the style's own",
    "voice.line": "what the voice-over says",
    "voice.language": "hi-IN, en-IN, bn-IN, gu-IN, kn-IN, ml-IN, mr-IN, od-IN, pa-IN, ta-IN, te-IN, or null",
    "duration_s": "scene length in seconds",
    "source.ai_prompt": "mood scene for the AI shot (never the product, no people, no text); costs a new still and clip",
    "source.ai_use_still": "true = use the AI still with a slow zoom instead of video (free)",
}


class SceneChange(BaseModel):
    field: str
    value: Union[bool, int, float, str, None] = None   # None resets a look field to the reel's style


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
        if change.field in ("source.product_asset_id", "source.product_scale"):
            scene.source.product_cutout_asset_id = None   # cut out again at the new size
        if change.field in ("voice.line", "voice.language", "voice.style", "voice.speaker"):
            scene.voice.audio_asset_id = None      # voice must be regenerated
            scene.voice.audio_duration_s = None
        if change.field == "source.ai_prompt":
            scene.source.ai_still_asset_id = None  # new still and clip needed
            scene.source.ai_clip_asset_id = None
    new.version += 1
    type(scene).model_validate(scene.model_dump())   # reject out-of-range values (colours, x/y, scale)
    return new


def copy_text_style(spec: ReelSpec, from_scene: str, to_scenes: list[str]) -> ReelSpec:
    """'Format painter': copy one scene's text look (not its words) to other scenes. Nothing is paid for."""
    new = spec.model_copy(deep=True)
    look = new.scene(from_scene).text.look()
    for sid in to_scenes:
        if sid == from_scene:
            continue
        for k, v in look.items():
            setattr(new.scene(sid).text, k, v)
    new.version += 1
    return new
