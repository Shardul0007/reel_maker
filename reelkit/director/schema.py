"""story.json: what the writer (Gemini, milestone 5) produces and the renderer consumes. Pydantic checks every field
before anything renders: unknown effects, linear motion, characters a font cannot draw and impossible timings are
refused with a clear message instead of a broken reel.

Paths (images, logo, music) are relative to the story file's folder.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..effects import registry
from ..effects.light import GRADES
from ..effects.transitions import TRANSITIONS
from ..engine.camera import MOVES
from ..engine.easing import MONOTONIC
from ..text import fonts
from ..text.skia_text import POSITIONS

Fraction = float
Point = tuple[Fraction, Fraction]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _in_unit(p: Point) -> Point:
    if not all(0.0 <= v <= 1.0 for v in p):
        raise ValueError(f"point {p} must be fractions in [0, 1]")
    return p


class CameraSpec(Strict):
    move: Literal[MOVES] = "push_in"  # type: ignore[valid-type]
    amount: float = Field(0.12, ge=0.0, le=0.35)
    focus: Point = (0.5, 0.5)
    ease: str = "in_out_sine"
    rotate: float = Field(0.0, ge=-4.0, le=4.0, description="degrees turned over the shot")
    handheld: float = Field(0.0, ge=0.0, le=1.0, description="slow micro-drift, as if hand-held")
    parallax: float = Field(0.0, ge=0.0, le=0.05, description="2.5D: share of width the foreground slides")
    parallax_axis: Literal["x", "y"] = "x"
    focus_pull: Optional[Literal["to_near", "to_far"]] = None

    _focus = field_validator("focus")(lambda cls, v: _in_unit(v))

    @field_validator("ease")
    @classmethod
    def _smooth(cls, v: str) -> str:
        if v not in MONOTONIC or "linear" in v:
            raise ValueError(f"camera ease {v!r} not allowed; use one of {MONOTONIC}")
        return v


class EffectUse(Strict):
    name: str
    params: dict = Field(default_factory=dict)

    @model_validator(mode="after")
    def _known(self):
        try:
            eff = registry.get(self.name)
        except KeyError:
            raise ValueError(f"unknown effect {self.name!r}; known: {registry.names()}") from None
        self.params = eff.params(**self.params).model_dump()
        return self


class CaptionSpec(Strict):
    text: str = Field(min_length=1, max_length=140)
    animation: Literal["word_pop", "fade", "typewriter", "slide_up"] = "word_pop"
    position: Union[Literal["top", "upper", "center", "lower"], Point] = "lower"
    accents: list[str] = Field(default_factory=list)
    size: float = Field(0.055, ge=0.02, le=0.10)
    font: Literal[fonts.FAMILIES] = "Baloo 2"  # type: ignore[valid-type]
    color: str = "#FFFFFF"
    accent_color: str = "#FFD23F"
    stroke: float = Field(0.0, ge=0.0, le=0.2)
    start: float = Field(0.2, ge=0.0)
    end: Optional[float] = None
    scrim: float = Field(0.0, ge=0.0, le=0.8, description="soft dark backing; QA sets it when the picture is too bright")

    @model_validator(mode="after")
    def _drawable(self):
        missing = fonts.missing_glyphs(self.text, self.font)
        if missing:
            raise ValueError(f"font {self.font!r} cannot draw {missing} in {self.text!r}")
        low = self.text.lower()
        for a in self.accents:
            if a.lower() not in low:
                raise ValueError(f"accent {a!r} is not in the caption {self.text!r}")
        if self.end is not None and self.end <= self.start:
            raise ValueError("caption end must be after its start")
        return self


assert set(POSITIONS) == {"top", "upper", "center", "lower"}


class ProductSpec(Strict):
    image: str
    center: Point = (0.5, 0.56)
    height: float = Field(0.52, ge=0.15, le=0.85)
    shadow: float = Field(0.5, ge=0.0, le=1.0)
    float_amount: float = Field(0.008, ge=0.0, le=0.03)
    enter: float = Field(0.6, ge=0.0, le=2.0)
    reflection: float = Field(0.0, ge=0.0, le=0.6, description="mirrored copy on a glossy floor below")

    _center = field_validator("center")(lambda cls, v: _in_unit(v))


class PanelSpec(Strict):
    image: str
    focus: Point = (0.5, 0.4)
    label: Optional[str] = Field(None, max_length=16)

    _focus = field_validator("focus")(lambda cls, v: _in_unit(v))

    @model_validator(mode="after")
    def _drawable(self):
        if self.label:
            missing = fonts.missing_glyphs(self.label, "Baloo 2")
            if missing:
                raise ValueError(f"cannot draw {missing} in panel label {self.label!r}")
        return self


class ChatMessage(Strict):
    text: str = Field(min_length=1, max_length=120)
    side: Literal["in", "out"] = "in"

    @model_validator(mode="after")
    def _drawable(self):
        missing = fonts.missing_glyphs(self.text, "Baloo 2")
        if missing:
            raise ValueError(f"cannot draw {missing} in chat message {self.text!r}")
        return self


class ChatSpec(Strict):
    messages: list[ChatMessage] = Field(min_length=1, max_length=6)
    start: float = Field(0.2, ge=0.0)
    gap: float = Field(0.7, ge=0.2, le=2.0, description="pause after each message")


class BadgeSpec(Strict):
    kind: Literal["price", "offer"]
    text: str = Field(min_length=1, max_length=24)
    position: Point = (0.72, 0.30)
    start: float = Field(0.4, ge=0.0)
    angle: float = Field(-8.0, ge=-20.0, le=20.0)
    color: Optional[str] = None

    _pos = field_validator("position")(lambda cls, v: _in_unit(v))


class TransitionSpec(Strict):
    name: Literal[tuple(TRANSITIONS)] = "zoom_crossfade_flash"  # type: ignore[valid-type]
    duration: float = Field(0.4, ge=0.0, le=1.0)


class CutSpec(Strict):
    """A jump to a closer view of the scene's own picture, part way through the scene: one picture gives several
    shots (from the partner's engine, 20 Dec 2026)."""
    at: float = Field(ge=0.3, description="seconds from the start of the scene")
    zoom: float = Field(1.8, ge=1.0, le=2.5, description="how much closer than the scene's own view")
    focus: Point = (0.5, 0.5)
    move: Literal[MOVES] = "push_in"  # type: ignore[valid-type]
    amount: float = Field(0.08, ge=0.0, le=0.35)

    _focus = field_validator("focus")(lambda cls, v: _in_unit(v))


class SceneSpec(Strict):
    id: Optional[str] = None
    kind: Literal["image", "brand", "panels", "end_card"] = "image"
    subject: Optional[Literal["person", "product"]] = Field(
        None, description="what the photo shows; set by templates. QA keeps captions off a person's head")
    image: Optional[str] = None
    background: Literal["sharp", "blur"] = "sharp"
    duration: float = Field(ge=0.8, le=6.0)
    camera: CameraSpec = Field(default_factory=CameraSpec)
    effects: list[EffectUse] = Field(default_factory=list)
    captions: list[CaptionSpec] = Field(default_factory=list)
    product: Optional[ProductSpec] = None
    chat: Optional[ChatSpec] = None
    panels: list[PanelSpec] = Field(default_factory=list, max_length=3)
    badges: list[BadgeSpec] = Field(default_factory=list, max_length=2)
    transition_in: TransitionSpec = Field(default_factory=TransitionSpec)
    cuts: list[CutSpec] = Field(default_factory=list, max_length=4)
    grade: str = "warm_luxury"
    title: Optional[str] = Field(None, max_length=60, description="end card: a short line (the offer)")
    end_style: Literal["luxury", "pop"] = Field("luxury", description="end card: serif and gold, or rounded and bouncy")

    @model_validator(mode="after")
    def _shape(self):
        if self.kind == "image" and not self.image:
            raise ValueError("an image scene needs an image")
        if self.kind == "panels" and len(self.panels) not in (2, 3):
            raise ValueError("a panels scene needs 2 panels (split screen) or 3 (cards)")
        if self.kind != "panels" and self.panels:
            raise ValueError("panels are only for a scene of kind 'panels'")
        if self.kind == "panels" and (self.image or self.product):
            raise ValueError("a panels scene takes its images from its panels")
        if self.grade not in GRADES:
            raise ValueError(f"unknown grade {self.grade!r}; known: {sorted(GRADES)}")
        for e in self.effects:
            if e.params.get("on") == "product" and self.product is None:
                raise ValueError(f"effect {e.name!r} is set on the product, but the scene has no product")
        if self.cuts:
            if self.kind != "image" or self.background == "blur":
                raise ValueError("cuts need a sharp image scene: they jump to a closer view of its picture")
            times = [0.0] + [c.at for c in self.cuts] + [self.duration]
            if any(b - a < 0.3 for a, b in zip(times, times[1:])):
                raise ValueError("cuts must be in time order, at least 0.3 s apart and 0.3 s before the scene ends")
        for c in self.captions:
            if c.start >= self.duration:
                raise ValueError(f"caption {c.text!r} starts after the scene ends")
        return self


class ShopSpec(Strict):
    name: str = Field(min_length=1, max_length=40)
    name_local: Optional[str] = Field(None, max_length=40)
    area: Optional[str] = Field(None, max_length=50)
    whatsapp: Optional[str] = Field(None, max_length=20)
    logo: Optional[str] = None
    brand_color: str = "#7A1F2B"


AMOUNT = re.compile(r"(?:₹|\brs\.?|\binr\b)\s*(\d[\d,]*(?:\.\d+)?)|(\d[\d,]*(?:\.\d+)?)\s*(?:%|percent|/-|rupees?|off)",
                    re.IGNORECASE)


def amounts(text: str) -> set[str]:
    """Prices and percentages written in text, as bare numbers: "₹1,499" and "Rs 1499" both give "1499"."""
    return {(a or b).replace(",", "").rstrip(".") for a, b in AMOUNT.findall(text or "")}


class OwnerFacts(Strict):
    """What only the owner can say (golden rule 3). Any price or discount in the reel must be written here."""
    prices: list[str] = Field(default_factory=list)
    offers: list[str] = Field(default_factory=list)
    claims: list[str] = Field(default_factory=list, description="claims the owner stands behind: 'pure silk', "
                                                                "'ready in 2 days', 'hallmarked'")

    def allowed(self) -> set[str]:
        return set().union(*(amounts(x) for x in self.prices + self.offers)) if self.prices or self.offers else set()


class Story(Strict):
    version: Literal[1] = 1
    template: Optional[str] = None
    shop: ShopSpec
    facts: OwnerFacts = Field(default_factory=OwnerFacts)
    hook: str = Field(min_length=1, max_length=90)
    scenes: list[SceneSpec] = Field(min_length=2, max_length=10)
    post_caption: str = Field("", max_length=2200)
    music: Optional[str] = None

    @model_validator(mode="after")
    def _timing(self):
        ends = [i for i, s in enumerate(self.scenes) if s.kind == "end_card"]
        if ends and ends != [len(self.scenes) - 1]:
            raise ValueError("the end card must be the last scene, and only once")
        total = self.total
        if not 4.0 <= total <= 20.0:
            raise ValueError(f"reel is {total:.1f}s; keep it between 4 and 20 s")
        for prev, cur in zip(self.scenes, self.scenes[1:]):
            d = cur.transition_in.duration
            if d > min(prev.duration, cur.duration):
                raise ValueError(f"a {d}s transition is longer than the scene next to it")
        return self

    @model_validator(mode="after")
    def _owner_amounts_only(self):
        allowed = self.facts.allowed()
        texts = [("hook", self.hook), ("post caption", self.post_caption)]
        for i, s in enumerate(self.scenes):
            texts += [(f"scene {i + 1} caption", c.text) for c in s.captions]
            texts += [(f"scene {i + 1} badge", b.text) for b in s.badges]
            texts += [(f"scene {i + 1} panel", pn.label) for pn in s.panels if pn.label]
            if s.chat:
                texts += [(f"scene {i + 1} chat", m.text) for m in s.chat.messages]
            if s.title:
                texts.append((f"scene {i + 1} title", s.title))
        for where, text in texts:
            extra = amounts(text) - allowed
            if extra:
                raise ValueError(f"{where} has {sorted(extra)} that the owner did not give (prices and offers come "
                                 f"only from the owner): {text!r}")
        return self

    @property
    def total(self) -> float:
        return sum(s.duration for s in self.scenes)


def load(path: Union[str, Path]) -> tuple[Story, Path]:
    """The story and the folder its paths are relative to."""
    path = Path(path)
    return Story.model_validate(json.loads(path.read_text(encoding="utf-8"))), path.resolve().parent
