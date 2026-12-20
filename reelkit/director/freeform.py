"""Free-form storyboards (template "F"), ported from the partner's director on 20 Dec 2026.

The writer decides the shots: how many (3 to 8), what each one shows, the camera, cuts to closer views of the same
picture, the transition into it, a short caption and one light effect. A shot shows one of the owner's photos
(`photo`, an index) or asks for a new picture made from the product photo (`make`, a prompt). New pictures are made
after the director is done, by Nano Banana, by hand or by the mock, and keep the product's design (reelkit.stage).

The reel opens either on a chat (the hook as the first message, on the brand colour) or on the first shot with the
hook as its caption, and always ends on the end card. The whole reel stays between 10 and 15 seconds.
"""
from __future__ import annotations

from pathlib import Path
from string import Template as Fill
from typing import Literal, Optional, Sequence

from pydantic import Field, field_validator, model_validator

from ..engine.camera import MOVES
from .brief import Brief
from .llm import LLM
from .schema import ChatMessage, OwnerFacts, ShopSpec, Story, Strict, _in_unit

PROMPTS = Path(__file__).parent / "prompts"
CHAT_S = 3.6                          # the chat opening
END_S = 2.4                           # the end card
MIN_S, MAX_S = 9.5, 15.5
TRANSITIONS = ("cut", "crossfade", "flash", "zoom_blur", "whip_pan", "whip_pan_right", "slide_up", "luma_wipe",
               "zoom_crossfade_flash", "dip_to_color")
EFFECTS = ("none", "glints", "shimmer", "light_leak", "bokeh", "gobo", "gold_dust")
PERSON_WORDS = ("wearing", "wears", "woman", "man", "girl", "bride", "model", "people", "customer", "friends", "her ",
                "his ", "smiling", "pehne")


class FreeCut(Strict):
    at: float = Field(ge=0.5, le=3.5, description="seconds into the shot")
    zoom: float = Field(1.8, ge=1.3, le=2.5)
    focus: Optional[tuple[float, float]] = Field(None, description="where to look closer; empty = the most "
                                                                    "detailed spot, found automatically")

    @field_validator("focus")
    @classmethod
    def _f(cls, v):
        return None if v is None else _in_unit(v)


class FreeShot(Strict):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]{0,15}$")
    purpose: str = Field(min_length=3, max_length=120, description="what this beat does in the story")
    photo: Optional[int] = Field(None, ge=0, description="index of the owner's photo this shot shows")
    make: Optional[str] = Field(None, min_length=10, max_length=400,
                                description="a new picture to make from the product photo: what it shows")
    duration: float = Field(ge=1.2, le=4.0)
    move: Literal[MOVES] = "push_in"  # type: ignore[valid-type]
    focus: tuple[float, float] = (0.5, 0.45)
    cuts: list[FreeCut] = Field(default_factory=list, max_length=2)
    caption: Optional[str] = Field(None, min_length=1, max_length=48)
    accents: list[str] = Field(default_factory=list, max_length=2)
    position: Literal["top", "upper", "center", "lower"] = "lower"
    transition: Literal[TRANSITIONS] = "crossfade"  # type: ignore[valid-type]
    effect: Literal[EFFECTS] = "none"  # type: ignore[valid-type]

    _focus = field_validator("focus")(lambda cls, v: _in_unit(v))

    @model_validator(mode="after")
    def _one_picture(self):
        if (self.photo is None) == (self.make is None):
            raise ValueError(f"shot {self.id!r}: give either photo (an owner photo) or make (a new picture), not both")
        times = [0.0] + [c.at for c in self.cuts] + [self.duration]
        if any(b - a < 0.6 for a, b in zip(times, times[1:])):
            raise ValueError(f"shot {self.id!r}: cuts must be in order, at least 0.6 s apart and before the end")
        return self


class FreeformOutput(Strict):
    hook: str = Field(min_length=3, max_length=70)
    chat: list[ChatMessage] = Field(default_factory=list, max_length=3,
                                    description="1 to 3 replies after the hook to open on a chat; empty = no chat")
    shots: list[FreeShot] = Field(min_length=3, max_length=8)
    end_title: Optional[str] = Field(None, max_length=40)
    post_caption: str = Field(min_length=1, max_length=2200)
    why: str = Field("", max_length=300)

    @model_validator(mode="after")
    def _length(self):
        ids = [s.id for s in self.shots]
        if len(set(ids)) != len(ids):
            raise ValueError("shot ids must be different")
        total = self.total
        if not MIN_S <= total <= MAX_S:
            raise ValueError(f"the reel would be {total:.1f} seconds (chat {CHAT_S if self.chat else 0} s, shots, end "
                             f"card {END_S} s); keep it between {MIN_S:.0f} and {MAX_S:.0f} seconds")
        return self

    @property
    def total(self) -> float:
        return (CHAT_S if self.chat else 0.0) + sum(s.duration for s in self.shots) + END_S

    def made(self) -> list[FreeShot]:
        return [s for s in self.shots if s.make]


def _is_person(text: str) -> bool:
    low = f" {text.lower()} "
    return any(w in low for w in PERSON_WORDS)


def build(out: FreeformOutput, shop: ShopSpec, facts: OwnerFacts, brief: Brief, made: dict[str, str],
          cache_dir: Optional[Path] = None) -> Story:
    """The complete, validated story. made: shot id -> picture for the `make` shots (a stand-in until made)."""
    from ..prep import cutout, source
    from ..templates import detail_points
    from .. import paths
    cache_dir = cache_dir or paths.cache_dir()
    scenes: list[dict] = []
    if out.chat:
        chat = [{"text": out.hook, "side": "in"}] + [m.model_dump() for m in out.chat]
        scenes.append({"id": "hook", "kind": "brand", "duration": CHAT_S,
                       "chat": {"messages": chat, "start": 0.2, "gap": 0.35},
                       "effects": [{"name": "bokeh", "params": {"strength": 0.16, "count": 10}}]})
    for k, s in enumerate(out.shots):
        if s.photo is not None:
            if s.photo >= len(brief.images):
                raise ValueError(f"shot {s.id!r} shows photo {s.photo}, but there are only {len(brief.images)} "
                                 f"photos (0 to {len(brief.images) - 1})")
            image, about = brief.images[s.photo].path, brief.images[s.photo].about
        else:
            image, about = made[s.id], s.make
        cuts = []
        for c in s.cuts:
            focus = c.focus
            if focus is None:
                rgb = source.load_rgb(Path(image))
                alpha = cutout.full_mask(rgb, cache_dir / "cutouts")
                cover = float((alpha > 0.5).mean())
                focus = detail_points(rgb, 1, alpha if 0.1 < cover < 0.9 else None)[0]
            cuts.append({"at": c.at, "zoom": c.zoom, "focus": list(focus), "move": "push_in", "amount": 0.06})
        caption = s.caption
        accents = [a for a in s.accents if caption and a.lower() in caption.lower()]
        pan = s.move in ("pan_left", "pan_right", "tilt_up", "tilt_down")
        scene = {"id": s.id, "image": image, "duration": s.duration,
                 "subject": "person" if _is_person(about) else "product",
                 "camera": {"move": s.move, "amount": 0.14 if pan else 0.1, "focus": list(s.focus),
                            "ease": "ramp" if cuts else "in_out_sine", "handheld": 0.3},
                 "cuts": cuts,
                 "transition_in": {"name": s.transition, "duration": 0.0 if s.transition == "cut" else 0.4}}
        captions = []
        start = 0.3
        if k == 0 and not out.chat:                  # no chat: the hook always opens the reel, on the first shot
            hook_end = round(min(1.8, 0.55 * s.duration), 2) if caption else None
            hook_at = s.position if scene["subject"] == "person" else "top"     # a face is usually at the top
            captions.append({"text": out.hook, "position": hook_at, "start": 0.15, "end": hook_end})
            start = (hook_end or 0) + 0.1
        if caption:
            captions.append({"text": caption, "accents": accents, "position": s.position, "start": round(start, 2)})
        if captions:
            scene["captions"] = captions
        if s.effect != "none":
            scene["effects"] = [{"name": s.effect}]
        scenes.append(scene)
    scenes.append({"id": "end", "kind": "end_card", "duration": END_S, "title": out.end_title,
                   "camera": {"move": "push_in", "amount": 0.05},
                   "effects": [{"name": "gold_dust", "params": {"count": 30}}],
                   "transition_in": {"name": "dip_to_color", "duration": 0.5}})
    return Story.model_validate({"version": 1, "template": "F", "shop": shop.model_dump(), "facts": facts.model_dump(),
                                 "hook": out.hook, "scenes": scenes, "post_caption": out.post_caption})


def prompt(brief: Brief, previous: Optional[FreeformOutput] = None, problems: Sequence[str] = ()) -> str:
    s, f = brief.shop, brief.facts
    shop = f"{s.name}" + (f" ({s.name_local})" if s.name_local else "") + (f", {s.area}" if s.area else "") + \
           f". Kind of shop: {brief.category}."
    prev = ""
    if previous is not None:
        prev = ("\n# Your previous answer\n" + previous.model_dump_json(indent=1) +
                "\n\n# Fix exactly these problems, keep everything else that worked\n" +
                "\n".join(f"- {p}" for p in problems) + "\n")
    return Fill((PROMPTS / "freeform.md").read_text(encoding="utf-8")).substitute(
        shop=shop, product=brief.product,
        theme=f"Festival or moment: {brief.theme}" if brief.theme else "",
        notes=f"Owner's notes: {brief.notes}" if brief.notes else "",
        prices="; ".join(f.prices) or "none", offers="; ".join(f.offers) or "none",
        claims="; ".join(f.claims) or "none",
        images="\n".join(f"{i}: {im.about}" for i, im in enumerate(brief.images)),
        moves=", ".join(MOVES), transitions=", ".join(TRANSITIONS), effects=", ".join(EFFECTS),
        min_s="10", max_s="15", chat_s=CHAT_S, end_s=END_S,          # asked a little inside the allowed 9.5-15.5
        language=brief.language, recent="; ".join(brief.recent_hooks) or "none", previous=prev)


def write(brief: Brief, llm: LLM, previous: Optional[FreeformOutput] = None,
          problems: Sequence[str] = ()) -> FreeformOutput:
    return llm.generate("freeform", prompt(brief, previous, problems), FreeformOutput,
                        context={"brief": brief, "previous": previous, "problems": list(problems)})
