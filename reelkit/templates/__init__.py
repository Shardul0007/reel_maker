"""Templates T1 to T5: a script (the words) plus the shop's images become a complete story.json.

The writer (milestone 5) chooses a template and writes only words: the hook, one caption per slot, chat messages for
T1, an offer badge for T5, the end card line and the post caption. Everything visual (timing, camera, effects,
transitions, layout) comes from the template, so every reel is finished and consistent however the words change.

    T1 chat hook        2 images: worn, surface         chat on brand colour 4 s, worn, surface, detail, end card
    T2 story            3 images: before, product, after problem, the shop's turn, product pop-out, payoff, end card
    T3 detail tour      1 image:  product               wide, two details found automatically, hero cut-out, end card
    T4 three ways       3 images: look1, look2, look3   three cards, each look full screen, end card
    T5 festive offer    1 image:  product               hero cut-out with reflection, offer badge, detail, end card

Images are paths relative to `base`, the folder the story will be rendered from.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import cv2
import numpy as np
from pydantic import Field

from ..director.schema import ChatMessage, OwnerFacts, ShopSpec, Story, Strict, amounts
from ..prep import cutout, source
from .. import paths


class SlotText(Strict):
    slot: str
    caption: str = Field(min_length=1, max_length=80)
    accents: list[str] = Field(default_factory=list, max_length=3)
    badge: Optional[str] = Field(None, max_length=24, description="T5 offer slot: the offer as the owner gave it")


class Script(Strict):
    """What the writer produces: words only."""
    template: str
    hook: str = Field(min_length=3, max_length=70)
    chat: list[ChatMessage] = Field(default_factory=list, max_length=3)
    scenes: list[SlotText]
    end_title: Optional[str] = Field(None, max_length=40)
    post_caption: str = Field(min_length=1, max_length=2200)


@dataclass(frozen=True)
class Slot:
    id: str
    max_chars: int = 32
    badge: bool = False
    what: str = ""                     # what the caption should say (shown to the writer)


@dataclass(frozen=True)
class Template:
    id: str
    name: str
    roles: tuple[str, ...]             # image roles needed
    slots: tuple[Slot, ...]
    builder: Callable
    chat: bool = False                 # needs 1 to 3 chat messages after the hook
    needs_offer: bool = False          # needs an offer from the owner
    use: str = ""                      # when the writer should pick it
    roles_help: dict = field(default_factory=dict)


# ------------------------------------------------------------------ helpers

def detail_points(img: np.ndarray, n: int = 2, mask: Optional[np.ndarray] = None) -> list[tuple[float, float]]:
    """The n most detailed places in an image (fractions), far apart: where embroidery, zari or carving is.

    Detail is local contrast (the Laplacian), averaged over about a sixth of the image so one sharp edge does not
    win over a patch of fine work. Points stay away from the borders so a push in can centre on them. A product mask
    (0..1, same size) keeps them on the product."""
    h, w = img.shape[:2]
    s = 256 / max(h, w)
    small = cv2.resize(img, (max(1, int(w * s)), max(1, int(h * s))), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY).astype(np.float32)
    energy = cv2.GaussianBlur(np.abs(cv2.Laplacian(gray, cv2.CV_32F)), (0, 0), 0.06 * 256)
    sh, sw = energy.shape
    if mask is not None:
        m = cv2.resize(mask.astype(np.float32), (sw, sh), interpolation=cv2.INTER_AREA)
        energy *= cv2.GaussianBlur(m, (0, 0), 4)
    ys, xs = np.mgrid[0:sh, 0:sw].astype(np.float32)
    fx, fy = xs / sw, ys / sh
    inside = (fx > 0.18) & (fx < 0.82) & (fy > 0.18) & (fy < 0.82)
    e = np.where(inside, energy, 0.0)
    pts = []
    for _ in range(n):
        k = int(np.argmax(e))
        y, x = divmod(k, sw)
        pts.append((round(float((x + 0.5) / sw), 3), round(float((y + 0.5) / sh), 3)))
        e[np.hypot(fx - fx[y, x], fy - fy[y, x]) < 0.28] = 0.0
    return pts


class _Ctx:
    """What a builder may use: the shop's images (loaded once), owner facts and the script by slot."""

    def __init__(self, script: Script, images: dict[str, str], facts: OwnerFacts, base: Path,
                 cache_dir: Optional[Path]):
        self.script, self.images, self.facts, self.base = script, images, facts, base
        self.cache_dir = cache_dir or paths.cache_dir()
        self.by_slot = {s.slot: s for s in script.scenes}
        self._rgb: dict[str, np.ndarray] = {}

    def rgb(self, role: str) -> np.ndarray:
        if role not in self._rgb:
            self._rgb[role] = source.load_rgb(self.base / self.images[role])
        return self._rgb[role]

    def subject(self, role: str) -> tuple[float, tuple[float, float], float]:
        """(share of the image the cut-out covers, centre of its box, height of its box), as fractions."""
        alpha = cutout.full_mask(self.rgb(role), self.cache_dir / "cutouts")
        ys, xs = np.nonzero(alpha > 0.5)
        if len(ys) == 0:
            return 0.0, (0.5, 0.5), 0.0
        h, w = alpha.shape
        box = ((xs.min() + xs.max()) / 2 / w, (ys.min() + ys.max()) / 2 / h)
        return float((alpha > 0.5).mean()), (round(box[0], 3), round(box[1], 3)), (ys.max() - ys.min()) / h

    def is_clear_subject(self, role: str) -> bool:
        """True when the product stands apart from a background; False when it fills the frame (a close-up)."""
        return 0.1 < self.subject(role)[0] < 0.6

    def details(self, role: str, n: int = 2) -> list[tuple[float, float]]:
        """Detail points, kept on the product when the product is a clear subject (not the whole frame)."""
        img = self.rgb(role)
        alpha = cutout.full_mask(img, self.cache_dir / "cutouts")
        cover = float((alpha > 0.5).mean())
        return detail_points(img, n, alpha if 0.1 < cover < 0.9 else None)

    def cap(self, slot: str, animation: str = "word_pop", position="lower", **kw) -> dict:
        s = self.by_slot[slot]
        return dict(text=s.caption, accents=s.accents, animation=animation, position=position, **kw)

    def hook(self, animation: str = "word_pop", position="top", **kw) -> dict:
        return dict(text=self.script.hook, animation=animation, position=position, **kw)

    def end(self, duration: float = 2.4) -> dict:
        return {"id": "end", "kind": "end_card", "duration": duration, "camera": {"move": "push_in", "amount": 0.05},
                "effects": [{"name": "gold_dust", "params": {"count": 30}}], "title": self.script.end_title,
                "transition_in": {"name": "dip_to_color", "duration": 0.5}}


def _tr(name: str, d: float) -> dict:
    return {"name": name, "duration": d}


def _rupees(n: str) -> str:
    """'2499' -> '₹2,499', '149900' -> '₹1,49,900' (Indian grouping)."""
    whole, _, frac = n.partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return "₹" + whole + ("." + frac if frac else "")


# ------------------------------------------------------------------ the five templates

def _in_place(c: _Ctx, role: str, **extra) -> dict:
    """A product cut-out laid exactly over where it stands in its (blurred) photo: it pops forward in place."""
    _, centre, height = c.subject(role)
    return {"image": c.images[role], "center": list(centre), "height": round(min(max(height, 0.15), 0.85), 3),
            **extra}


def _t3_hero(c: _Ctx) -> dict:
    scene = {"id": "hero", "image": c.images["product"], "duration": 2.4, "camera": {"move": "push_in", "amount": 0.05},
             "captions": [c.cap("hero", position="top")], "transition_in": _tr("zoom_blur", 0.4)}
    if c.is_clear_subject("product"):
        scene.update(background="blur", product={"image": c.images["product"], "center": [0.5, 0.5],
                                                  "height": 0.55, "reflection": 0.25})
    else:                                                    # a close-up: pull back to the whole piece instead
        scene.update(camera={"move": "pull_out", "amount": 0.12},
                     effects=[{"name": "light_leak", "params": {"side": "right", "strength": 0.35}}])
    return scene


def _t1(c: _Ctx) -> list[dict]:
    d = c.details("surface", 1)[0]
    chat = [{"text": c.script.hook, "side": "in"}] + [m.model_dump() for m in c.script.chat]
    return [
        {"id": "hook", "kind": "brand", "duration": 4.0, "chat": {"messages": chat, "start": 0.2, "gap": 0.35},
         "effects": [{"name": "bokeh", "params": {"strength": 0.16, "count": 10}}]},
        {"id": "worn", "image": c.images["worn"], "duration": 2.2,
         "camera": {"move": "push_in", "amount": 0.08, "focus": [0.5, 0.38], "handheld": 0.4, "parallax": 0.02},
         "effects": [{"name": "light_leak", "params": {"side": "right", "strength": 0.3}}],
         "captions": [c.cap("worn", "slide_up", "top")], "transition_in": _tr("whip_pan", 0.36)},
        {"id": "surface", "image": c.images["surface"], "duration": 2.0,
         "camera": {"move": "pan_left", "amount": 0.1}, "effects": [{"name": "gobo", "params": {"strength": 0.28}}],
         "captions": [c.cap("surface")], "transition_in": _tr("zoom_blur", 0.4)},
        {"id": "detail", "image": c.images["surface"], "duration": 2.0,
         "camera": {"move": "push_in", "amount": 0.3, "focus": list(d), "rotate": 1.2},
         "effects": [{"name": "glints", "params": {"count": 4}}],
         "captions": [c.cap("detail", "typewriter")], "transition_in": _tr("zoom_crossfade_flash", 0.4)},
        c.end(2.4),
    ]


def _t2(c: _Ctx) -> list[dict]:
    return [
        {"id": "hook", "image": c.images["before"], "duration": 2.6,
         "camera": {"move": "push_in", "amount": 0.1, "focus": [0.5, 0.35], "handheld": 0.5},
         "captions": [c.hook()]},
        {"id": "turn", "image": c.images["product"], "duration": 2.2, "camera": {"move": "pan_right", "amount": 0.08},
         "effects": [{"name": "light_leak", "params": {"side": "left", "strength": 0.35}}],
         "captions": [c.cap("turn", "slide_up")], "transition_in": _tr("whip_pan", 0.36)},
        {"id": "product", "image": c.images["product"], "background": "blur", "duration": 2.6,
         "camera": {"move": "push_in", "amount": 0.05},
         "product": _in_place(c, "product"),
         "effects": [{"name": "glints", "params": {"count": 4, "on": "product"}}],
         "captions": [c.cap("product", "typewriter", "top")], "transition_in": _tr("zoom_blur", 0.4)},
        {"id": "payoff", "image": c.images["after"], "duration": 2.6, "grade": "festive",
         "camera": {"move": "pull_out", "amount": 0.1, "focus": [0.5, 0.35], "parallax": 0.02},
         "effects": [{"name": "bokeh", "params": {"strength": 0.25}}],
         "captions": [c.cap("payoff")], "transition_in": _tr("luma_wipe", 0.5)},
        c.end(2.4),
    ]


def _t3(c: _Ctx) -> list[dict]:
    p1, p2 = c.details("product", 2)
    return [
        {"id": "wide", "image": c.images["product"], "duration": 2.4, "camera": {"move": "push_in", "amount": 0.06},
         "effects": [{"name": "shimmer"}], "captions": [c.hook()]},
        {"id": "detail1", "image": c.images["product"], "duration": 2.2,
         "camera": {"move": "push_in", "amount": 0.35, "focus": list(p1)},
         "effects": [{"name": "glints", "params": {"count": 4}}],
         "captions": [c.cap("detail1", "typewriter")], "transition_in": _tr("zoom_crossfade_flash", 0.4)},
        {"id": "detail2", "image": c.images["product"], "duration": 2.2,
         "camera": {"move": "pan_left", "amount": 0.3, "focus": list(p2), "rotate": -1.5},
         "effects": [{"name": "gobo", "params": {"strength": 0.25}}],
         "captions": [c.cap("detail2", "slide_up")], "transition_in": _tr("whip_pan", 0.36)},
        _t3_hero(c),
        c.end(2.4),
    ]


def _t4(c: _Ctx) -> list[dict]:
    looks = ("look1", "look2", "look3")
    cams = [{"move": "push_in", "amount": 0.08, "focus": [0.5, 0.38], "handheld": 0.3},
            {"move": "pan_right", "amount": 0.08, "focus": [0.5, 0.4]},
            {"move": "pull_out", "amount": 0.08, "focus": [0.5, 0.38], "parallax": 0.02}]
    trans = [_tr("whip_pan", 0.36), _tr("zoom_blur", 0.4), _tr("luma_wipe", 0.5)]
    scenes = [{"id": "intro", "kind": "panels", "duration": 3.0,
               "panels": [{"image": c.images[r], "focus": [0.5, 0.35], "label": c.by_slot[r].caption} for r in looks],
               "captions": [c.hook("slide_up")]}]
    for i, r in enumerate(looks):
        scenes.append({"id": r, "image": c.images[r], "duration": 2.2 if i == 0 else 2.0, "camera": cams[i],
                       "captions": [c.cap(r, size=0.075)], "transition_in": trans[i]})
    return scenes + [c.end(2.4)]


def _t5(c: _Ctx) -> list[dict]:
    p1, p2 = c.details("product", 2)
    offer = c.by_slot["offer"]
    badges = [{"kind": "offer", "text": offer.badge, "position": [0.68, 0.4], "start": 0.5}] if offer.badge else []
    price = sorted(amounts(c.facts.prices[0])) if c.facts.prices else []
    if price:
        badges.append({"kind": "price", "text": _rupees(price[0]), "position": [0.3, 0.68], "start": 0.9,
                       "angle": 6.0})
    return [
        {"id": "hero", "image": c.images["product"], "background": "blur", "duration": 3.0, "grade": "festive",
         "camera": {"move": "push_in", "amount": 0.05},
         "product": {"image": c.images["product"], "center": [0.5, 0.52], "height": 0.56, "reflection": 0.3},
         "effects": [{"name": "bokeh"}, {"name": "light_leak", "params": {"side": "left", "strength": 0.22}}],
         "captions": [c.hook("slide_up")]},
        {"id": "offer", "image": c.images["product"], "duration": 3.0, "grade": "festive",
         "camera": {"move": "push_in", "amount": 0.12, "focus": list(p1)},
         "effects": [{"name": "bokeh", "params": {"strength": 0.2}}],
         "captions": [c.cap("offer", position="top")], "badges": badges, "transition_in": _tr("zoom_blur", 0.4)},
        {"id": "detail", "image": c.images["product"], "duration": 2.4, "grade": "festive",
         "camera": {"move": "push_in", "amount": 0.28, "focus": list(p2)},
         "effects": [{"name": "glints", "params": {"count": 4}}],
         "captions": [c.cap("detail", "typewriter")], "transition_in": _tr("whip_pan", 0.36)},
        c.end(2.6),
    ]


TEMPLATES: dict[str, Template] = {t.id: t for t in (
    Template("T1", "Chat hook", ("worn", "surface"),
             (Slot("worn", what="the product being worn: the reaction it gets"),
              Slot("surface", what="the product laid out: what it is made of"),
              Slot("detail", what="one close detail: the craft")),
             _t1, chat=True, use="a relatable question or problem a customer would text a friend",
             roles_help={"worn": "a person wearing or using the product", "surface": "the product laid flat or on display"}),
    Template("T2", "Story with a character", ("before", "product", "after"),
             (Slot("turn", what="the shop as the turn of the story"),
              Slot("product", what="the product that solves it"),
              Slot("payoff", what="the happy ending")),
             _t2, use="a small problem, the shop solves it, a happy ending",
             roles_help={"before": "the customer with the problem", "product": "the product on its own",
                         "after": "the customer happy with the product"}),
    Template("T3", "Detail tour", ("product",),
             (Slot("detail1", what="the first detail: craft or material"),
              Slot("detail2", what="a second detail"),
              Slot("hero", what="why it is special, or who it is for")),
             _t3, use="one product with fine work worth looking at closely",
             roles_help={"product": "the product, sharp, filling most of the frame"}),
    Template("T4", "Three ways to style", ("look1", "look2", "look3"),
             (Slot("look1", 14, what="occasion or style of look 1, one or two words"),
              Slot("look2", 14, what="occasion or style of look 2"),
              Slot("look3", 14, what="occasion or style of look 3")),
             _t4, use="one piece shown three ways, or three pieces for three occasions",
             roles_help={"look1": "first look", "look2": "second look", "look3": "third look"}),
    Template("T5", "Festive offer", ("product",),
             (Slot("offer", badge=True, what="the offer, in the owner's words; badge: the offer short, e.g. 15% OFF"),
              Slot("detail", what="one close detail of the product")),
             _t5, needs_offer=True, use="the owner has an offer or a festival price",
             roles_help={"product": "the product on its own"}),
)}


PERSON_ROLES = {"worn", "before", "after", "look1", "look2", "look3"}   # roles whose photo shows a person


def build(script: Script, shop: ShopSpec, facts: OwnerFacts, images: dict[str, str], base: Path,
          cache_dir: Optional[Path] = None) -> Story:
    """The complete, validated story for a script. Raises ValueError (pydantic's ValidationError is one) when the
    script does not fit its template or says something the owner did not."""
    if script.template not in TEMPLATES:
        raise ValueError(f"unknown template {script.template!r}; known: {sorted(TEMPLATES)}")
    t = TEMPLATES[script.template]
    missing = [r for r in t.roles if r not in images]
    if missing:
        raise ValueError(f"template {t.id} needs images for: {', '.join(missing)}")
    want, got = [s.id for s in t.slots], [s.slot for s in script.scenes]
    if want != got:
        raise ValueError(f"template {t.id} has slots {want}, the script gives {got}")
    for slot, s in zip(t.slots, script.scenes):
        if len(s.caption) > slot.max_chars:
            raise ValueError(f"caption for slot {slot.id!r} is too long ({len(s.caption)} > {slot.max_chars} "
                             f"characters): {s.caption!r}")
        if s.badge and not slot.badge:
            raise ValueError(f"slot {slot.id!r} takes no badge")
    if t.chat and not script.chat:
        raise ValueError(f"template {t.id} opens on a chat: the script needs 1 to 3 chat messages after the hook")
    if not t.chat and script.chat:
        raise ValueError(f"template {t.id} has no chat")
    if t.needs_offer and not facts.offers:
        raise ValueError(f"template {t.id} needs an offer from the owner (facts.offers is empty)")
    c = _Ctx(script, images, facts, Path(base), cache_dir)
    scenes = t.builder(c)
    role_of = {path: role for role, path in images.items()}
    for s in scenes:                  # the role says what the photo shows: QA keeps captions off a person's head
        role = role_of.get(s.get("image"))
        if role is not None and s.get("kind", "image") == "image":
            s["subject"] = "person" if role in PERSON_ROLES else "product"
    story = {"version": 1, "template": t.id, "shop": shop.model_dump(), "facts": facts.model_dump(),
             "hook": script.hook, "scenes": scenes, "post_caption": script.post_caption}
    return Story.model_validate(story)
