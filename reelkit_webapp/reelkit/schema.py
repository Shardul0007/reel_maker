"""Storyboard schema v1.

The story director (Gemini) writes a Storyboard. The engine only executes it.
Every creative choice the director can make is an enum or a bounded number here,
so a bad or malicious model answer is rejected before anything renders.
"""
from __future__ import annotations

from enum import Enum
from typing import List, Literal, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SCHEMA_VERSION = "1.0"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------- frames

class FrameKind(str, Enum):
    nano_edit = "nano_edit"          # Nano Banana edits the owner's photo(s): product + background may change
    nano_generate = "nano_generate"  # Nano Banana makes a new scene, using photos/frames only as references
    source = "source"                # owner photo used as it is
    design = "design"                # background drawn in code (no image model)


class DesignKind(str, Enum):
    gobo_leaves = "gobo_leaves"      # moving leaf shadows on a colour (Kkuber hook)
    gradient = "gradient"
    solid = "solid"
    velvet = "velvet"                # soft folds in a colour


class FrameSpec(Strict):
    kind: FrameKind
    prompt: Optional[str] = Field(None, max_length=1200,
        description="Nano Banana prompt. Required for nano_edit / nano_generate.")
    refs: List[str] = Field(default_factory=list, max_length=6,
        description="Asset ids ('photo:necklace_front') or earlier frames ('frame:s2') used as references.")
    design: Optional[DesignKind] = None
    color: Optional[str] = Field(None, pattern=r"^#[0-9A-Fa-f]{6}$")
    color2: Optional[str] = Field(None, pattern=r"^#[0-9A-Fa-f]{6}$")
    crop: Optional[Tuple[float, float, float, float]] = Field(None,
        description="Normalised x, y, w, h crop of the frame before the camera move.")

    @model_validator(mode="after")
    def _check(self):
        if self.kind in (FrameKind.nano_edit, FrameKind.nano_generate) and not self.prompt:
            raise ValueError("nano frames need a prompt")
        if self.kind == FrameKind.nano_edit and not self.refs:
            raise ValueError("nano_edit needs at least one ref photo")
        if self.kind == FrameKind.source and len(self.refs) != 1:
            raise ValueError("source frames take exactly one ref")
        if self.kind == FrameKind.design and not self.design:
            raise ValueError("design frames need a design kind")
        if self.crop:
            x, y, w, h = self.crop
            if not (0 <= x < 1 and 0 <= y < 1 and 0.1 <= w <= 1 and 0.1 <= h <= 1 and x + w <= 1.001 and y + h <= 1.001):
                raise ValueError("crop out of range")
        return self


# ---------------------------------------------------------------- camera

class Move(str, Enum):
    static = "static"
    push_in = "push_in"
    pull_out = "pull_out"
    pan_left = "pan_left"
    pan_right = "pan_right"
    pan_up = "pan_up"
    pan_down = "pan_down"
    rotate_cw = "rotate_cw"
    rotate_ccw = "rotate_ccw"
    push_rotate = "push_rotate"      # slow push with a 2-3 degree roll (Kkuber velvet shot)
    orbit_left = "orbit_left"        # swing around the subject; needs depth
    orbit_right = "orbit_right"


class Ease(str, Enum):
    linear = "linear"
    in_out = "in_out"
    out = "out"
    in_ = "in"
    ramp = "ramp"                    # fast in, slow drift, fast out: motion carries through the cut


class Camera(Strict):
    move: Move = Move.push_in
    intensity: float = Field(0.5, ge=0.0, le=1.0)
    focus: Tuple[float, float] = (0.5, 0.5)
    ease: Ease = Ease.in_out
    drift: bool = True               # tiny handheld float
    depth: float = Field(0.0, ge=0.0, le=1.0,
        description="3D parallax: the subject moves against its background. 0 = flat, 0.6 = normal.")


class Cut(Strict):
    """A jump to a closer (or wider) view of the same frame, inside one scene."""
    at: float = Field(..., ge=0.3, le=5.7, description="Seconds from the start of the scene.")
    crop: Tuple[float, float, float, float] = Field(...,
        description="Normalised x, y, w, h part of the frame this view shows. w and h at least 0.35.")
    move: Move = Move.push_in
    intensity: float = Field(0.5, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _check(self):
        x, y, w, h = self.crop
        if not (x >= 0 and y >= 0 and 0.35 <= w <= 1 and 0.35 <= h <= 1 and x + w <= 1.001 and y + h <= 1.001):
            raise ValueError("cut crop out of range (w and h from 0.35 to 1, inside the frame)")
        return self


# ---------------------------------------------------------------- text

class TextStyle(str, Enum):
    typewriter = "typewriter"
    word_pop = "word_pop"
    slide_up = "slide_up"
    fade = "fade"
    chat = "chat"                    # "Speaker:" bold line + typed reply


class TextPosition(str, Enum):
    top = "top"
    upper = "upper"
    center = "center"
    lower = "lower"
    bottom = "bottom"


class TextSize(str, Enum):
    s = "s"
    m = "m"
    l = "l"
    xl = "xl"


class TextOverlay(Strict):
    style: TextStyle = TextStyle.word_pop
    text: str = Field(..., min_length=1, max_length=140,
        description="Words wrapped in *stars* get the accent font/colour.")
    speaker: Optional[str] = Field(None, max_length=24)
    position: TextPosition = TextPosition.center
    size: TextSize = TextSize.l
    start: float = Field(0.15, ge=0.0, le=8.0)
    end: Optional[float] = Field(None, ge=0.2, le=8.0)
    panel: bool = False              # soft dark panel behind text for busy frames


# ---------------------------------------------------------------- effects / transitions

class EffectKind(str, Enum):
    light_sweep = "light_sweep"
    glints = "glints"
    particles = "particles"
    light_leak = "light_leak"
    bokeh = "bokeh"
    focus_pull = "focus_pull"
    darken = "darken"


class Effect(Strict):
    kind: EffectKind
    intensity: float = Field(0.6, ge=0.0, le=1.0)


class TransitionKind(str, Enum):
    cut = "cut"
    crossfade = "crossfade"
    zoom_blur = "zoom_blur"
    whip_left = "whip_left"
    whip_right = "whip_right"
    flash = "flash"
    slide_up = "slide_up"
    luma_wipe = "luma_wipe"
    dip = "dip"


class Transition(Strict):
    kind: TransitionKind = TransitionKind.crossfade
    duration: float = Field(0.4, ge=0.0, le=1.0)


# ---------------------------------------------------------------- scenes / story

class Scene(Strict):
    id: str = Field(..., pattern=r"^[a-z0-9_]{1,24}$")
    purpose: str = Field(..., max_length=200, description="What this beat does in the story.")
    duration: float = Field(..., ge=0.8, le=6.0)
    frame: FrameSpec
    camera: Camera = Camera()
    texts: List[TextOverlay] = Field(default_factory=list, max_length=3)
    effects: List[Effect] = Field(default_factory=list, max_length=4)
    transition_in: Transition = Transition()
    cuts: List[Cut] = Field(default_factory=list, max_length=4,
        description="Extra views of this frame, in time order. Turns one image into several shots.")

    @model_validator(mode="after")
    def _cuts_in_order(self):
        times = [0.0] + [c.at for c in self.cuts] + [self.duration]
        if self.cuts and any(b - a < 0.3 for a, b in zip(times, times[1:])):
            raise ValueError("cuts must be in time order, at least 0.3 s apart and before the end of the scene")
        return self


class Concept(Strict):
    customer_motivation: str = Field(..., max_length=240)
    central_message: str = Field(..., max_length=240)
    hook: str = Field(..., max_length=240)
    payoff: str = Field(..., max_length=240)
    cta: str = Field(..., max_length=120)
    why_not_a_slideshow: str = Field(..., max_length=300,
        description="How the scenes connect as a story, not a list of photos.")


class StylePreset(str, Enum):
    luxury = "luxury"
    festive = "festive"
    minimal = "minimal"
    editorial = "editorial"
    playful = "playful"


class Style(Strict):
    preset: StylePreset = StylePreset.luxury
    text_color: str = Field("#FFFFFF", pattern=r"^#[0-9A-Fa-f]{6}$")
    accent_color: str = Field("#F2C14E", pattern=r"^#[0-9A-Fa-f]{6}$")
    brand_color: str = Field("#123B2A", pattern=r"^#[0-9A-Fa-f]{6}$")
    script: Literal["latin", "devanagari"] = "latin"


class Brand(Strict):
    shop_name: str = Field(..., max_length=40)
    tagline: Optional[str] = Field(None, max_length=60)
    area: Optional[str] = Field(None, max_length=60)
    whatsapp: Optional[str] = Field(None, max_length=20)
    logo: Optional[str] = Field(None, description="Asset id of a logo image, e.g. 'photo:logo'.")


class EndCard(Strict):
    duration: float = Field(2.2, ge=1.5, le=4.0)
    line: Optional[str] = Field(None, max_length=60)
    cta: Optional[str] = Field(None, max_length=40)
    show_whatsapp: bool = True


class PhotoNote(Strict):
    """What the director sees in an owner photo, and whether its background can be shown."""
    photo: str = Field(..., pattern=r"^photo:")
    shows: str = Field(..., max_length=200)
    background: Literal["clean", "poor"]
    problem: Optional[str] = Field(None, max_length=200, description="What is wrong with the background.")


class Storyboard(Strict):
    version: Literal["1.0"] = SCHEMA_VERSION
    title: str = Field(..., max_length=80)
    concept: Concept
    photo_notes: List[PhotoNote] = Field(default_factory=list, max_length=20,
        description="One entry per owner photo.")
    style: Style = Style()
    brand: Brand
    scenes: List[Scene] = Field(..., min_length=2, max_length=14)
    end_card: Optional[EndCard] = EndCard()
    caption: Optional[str] = Field(None, max_length=2200, description="Instagram post caption.")

    @field_validator("scenes")
    @classmethod
    def _unique_ids(cls, v):
        ids = [s.id for s in v]
        if len(ids) != len(set(ids)):
            raise ValueError("scene ids must be unique")
        return v

    @model_validator(mode="after")
    def _check_refs_and_length(self):
        seen = set()
        for s in self.scenes:
            for r in s.frame.refs:
                if r.startswith("frame:") and r[6:] not in seen:
                    raise ValueError(f"scene {s.id} refers to {r} before it exists")
                if not (r.startswith("frame:") or r.startswith("photo:")):
                    raise ValueError(f"bad ref {r}")
            seen.add(s.id)
        total = self.total_duration()
        if not 6.0 <= total <= 30.0:
            raise ValueError(f"total duration {total:.1f}s outside 6-30s")
        return self

    def total_duration(self) -> float:
        t = 0.0
        for i, s in enumerate(self.scenes):
            t += s.duration
            if i > 0:
                t -= min(s.transition_in.duration, 0.9 * min(s.duration, self.scenes[i - 1].duration)) \
                    if s.transition_in.kind != TransitionKind.cut else 0.0
        if self.end_card:
            t += self.end_card.duration
        return t

    def nano_frame_count(self) -> int:
        return sum(1 for s in self.scenes if s.frame.kind in (FrameKind.nano_edit, FrameKind.nano_generate))
