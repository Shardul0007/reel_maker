"""The critic: one model call that looks at the photos and the words together, as a strict creative director."""
from __future__ import annotations

from pathlib import Path
from string import Template as Fill

import cv2
from pydantic import Field

from ..prep import source
from .brief import Brief
from .llm import LLM
from .schema import Story, Strict

PROMPTS = Path(__file__).parent / "prompts"


class CriticProblem(Strict):
    where: str = Field(max_length=40)
    problem: str = Field(max_length=300)
    fix: str = Field("", max_length=300)


class Review(Strict):
    ok: bool
    problems: list[CriticProblem] = Field(default_factory=list, max_length=8)
    hook_strength: int = Field(3, ge=1, le=5)


def thumbnail(path: Path, side: int = 512) -> bytes:
    """A small JPEG of the photo, enough for the critic to see what it shows."""
    rgb = source.load_rgb(path)
    k = side / max(rgb.shape[:2])
    if k < 1:
        rgb = cv2.resize(rgb, (int(rgb.shape[1] * k), int(rgb.shape[0] * k)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 85])
    return buf.tobytes()


def review(brief: Brief, base: Path, story: Story, llm: LLM) -> Review:
    used = []                                            # the photos in the reel, in first-seen order
    for s in story.scenes:
        for p in [s.image] + [pn.image for pn in s.panels]:
            if p and p not in used:
                used.append(p)
    index = {p: i for i, p in enumerate(used)}
    lines = []
    for s in story.scenes:
        words = [c.text for c in s.captions] + [m.text for m in (s.chat.messages if s.chat else [])] + \
                [f"badge {b.text}" for b in s.badges] + [f"label {p.label}" for p in s.panels if p.label]
        if s.title:
            words.append(f"end card: {s.title}")
        pics = [index[p] for p in [s.image] + [pn.image for pn in s.panels] if p]
        where = f"photo {', '.join(map(str, pics))}" if pics else ("end card" if s.kind == "end_card" else "brand colour")
        lines.append(f"- {s.id}: {where}: " + (" / ".join(words) if words else "(no words)"))
    f = brief.facts
    text = Fill((PROMPTS / "critic.md").read_text(encoding="utf-8")).substitute(
        image_order=", ".join(f"photo {i}" for i in range(len(used))) or "none",
        scenes=f"Hook: {story.hook}\n" + "\n".join(lines), post_caption=story.post_caption,
        prices="; ".join(f.prices) or "none", offers="; ".join(f.offers) or "none", claims="; ".join(f.claims) or "none")
    images = [thumbnail(Path(base) / p) for p in used]
    return llm.generate("critic", text, Review, images=images, context={"brief": brief, "story": story})
