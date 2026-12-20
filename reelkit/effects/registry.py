"""Effects by name. Each effect is one function with named parameters, described by a Pydantic model, so the story
writer (Gemini) can pick it by name in story.json and the schema rejects unknown names or bad values before render.

An effect function takes (frame, ctx, params) and changes the float frame in place.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Optional

import numpy as np
from pydantic import BaseModel


@dataclass
class Ctx:
    """What an effect may look at for one frame of one scene."""
    t: float                      # seconds since the scene started (negative while it is still transitioning in)
    duration: float               # the scene's length
    fmt: Any                      # engine.format.Format
    seed: int                     # per scene: random effects are repeatable
    image: Optional[np.ndarray]   # the scene's source image, float32 RGB, in its own pixels
    image_m: Optional[np.ndarray]  # 2x3: source image pixels -> frame pixels this frame
    product: Optional[np.ndarray] = None    # product cut-out, premultiplied RGBA float32, in its own pixels
    product_m: Optional[np.ndarray] = None  # 2x3: product pixels -> frame pixels this frame
    cache: dict = field(default_factory=dict)   # per scene, kept across frames (detected points, masks)

    @property
    def p(self) -> float:
        return min(max(self.t / self.duration, 0.0), 1.0) if self.duration > 0 else 1.0


@dataclass
class Effect:
    name: str
    group: str                    # camera | light | text | product | transition | end card
    params: type[BaseModel]
    fn: Callable[[np.ndarray, Ctx, BaseModel], None]
    doc: str


EFFECTS: dict[str, Effect] = {}


def effect(name: str, group: str, params: type[BaseModel]):
    def wrap(fn):
        if name in EFFECTS:
            raise ValueError(f"effect {name!r} registered twice")
        EFFECTS[name] = Effect(name, group, params, fn, (fn.__doc__ or "").strip().split("\n")[0])
        return fn
    return wrap


def get(name: str) -> Effect:
    _load()
    if name not in EFFECTS:
        raise KeyError(f"unknown effect {name!r}; known: {sorted(EFFECTS)}")
    return EFFECTS[name]


def names() -> list[str]:
    _load()
    return sorted(EFFECTS)


def _load() -> None:
    from . import light  # noqa: F401  (registers its effects on import)


def catalogue() -> list[dict]:
    """Every effect with its parameters, for the story writer's prompt."""
    _load()
    return [{"name": e.name, "group": e.group, "what": e.doc, "params": e.params.model_json_schema().get("properties", {})}
            for e in sorted(EFFECTS.values(), key=lambda e: (e.group, e.name))]
