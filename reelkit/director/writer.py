"""The writer: one model call that picks a template, casts the photos into its roles and writes the words."""
from __future__ import annotations

from pathlib import Path
from string import Template as Fill
from typing import Optional, Sequence

from pydantic import Field

from ..templates import TEMPLATES, Script, SlotText
from .brief import Brief
from .llm import LLM
from .schema import ChatMessage, Strict

PROMPTS = Path(__file__).parent / "prompts"


class RoleImage(Strict):
    role: str
    image: int = Field(ge=0, description="index of the photo in the brief")


class WriterOutput(Strict):
    template: str
    images: list[RoleImage]
    hook: str = Field(min_length=3, max_length=70)
    chat: list[ChatMessage] = Field(default_factory=list, max_length=3)
    scenes: list[SlotText]
    end_title: Optional[str] = Field(None, max_length=40)
    post_caption: str = Field(min_length=1, max_length=2200)
    why: str = Field("", max_length=300)

    def script(self) -> Script:
        return Script(template=self.template, hook=self.hook, chat=self.chat, scenes=self.scenes,
                      end_title=self.end_title, post_caption=self.post_caption)

    def image_paths(self, brief: Brief) -> dict[str, str]:
        out = {}
        for ri in self.images:
            if ri.image >= len(brief.images):
                raise ValueError(f"role {ri.role!r} points at photo {ri.image}, but there are only "
                                 f"{len(brief.images)} photos (0 to {len(brief.images) - 1})")
            out[ri.role] = brief.images[ri.image].path
        return out


def eligible(brief: Brief) -> list[str]:
    """Templates this brief can fill: enough photos, and an owner offer for the offer template."""
    ok = [t.id for t in TEMPLATES.values()
          if len(t.roles) <= len(brief.images) and (brief.facts.offers or not t.needs_offer)]
    if brief.template == "F":
        return ["F"]
    if brief.template:
        if brief.template not in ok:
            raise ValueError(f"template {brief.template} cannot be made from this brief "
                             f"(it needs {len(TEMPLATES[brief.template].roles)} photos"
                             f"{' and an offer' if TEMPLATES[brief.template].needs_offer else ''})")
        return [brief.template]
    return ok


def _template_lines(ids: Sequence[str]) -> str:
    lines = []
    for tid in ids:
        t = TEMPLATES[tid]
        lines.append(f"{t.id} {t.name}: {t.use}")
        lines.append("  photo roles: " + "; ".join(f"{r} = {t.roles_help.get(r, r)}" for r in t.roles))
        for s in t.slots:
            lines.append(f"  slot {s.id} (up to {s.max_chars} characters{', plus a badge' if s.badge else ''}): {s.what}")
        if t.chat:
            lines.append("  chat: the hook is the first message; add 1 to 3 more ('in' = friend, 'out' = reply)")
    return "\n".join(lines)


def prompt(brief: Brief, previous: Optional[WriterOutput] = None, problems: Sequence[str] = ()) -> str:
    s, f = brief.shop, brief.facts
    shop = f"{s.name}" + (f" ({s.name_local})" if s.name_local else "") + (f", {s.area}" if s.area else "") + \
           f". Kind of shop: {brief.category}."
    prev = ""
    if previous is not None:
        prev = ("\n# Your previous answer\n" + previous.model_dump_json(indent=1) +
                "\n\n# Fix exactly these problems, keep everything else that worked\n" +
                "\n".join(f"- {p}" for p in problems) + "\n")
    return Fill((PROMPTS / "writer.md").read_text(encoding="utf-8")).substitute(
        shop=shop, product=brief.product,
        theme=f"Festival or moment: {brief.theme}" if brief.theme else "",
        notes=f"Owner's notes: {brief.notes}" if brief.notes else "",
        prices="; ".join(f.prices) or "none", offers="; ".join(f.offers) or "none",
        claims="; ".join(f.claims) or "none",
        images="\n".join(f"{i}: {im.about}" for i, im in enumerate(brief.images)),
        templates=_template_lines(eligible(brief)), language=brief.language,
        recent="; ".join(brief.recent_hooks) or "none", previous=prev)


def write(brief: Brief, llm: LLM, previous: Optional[WriterOutput] = None,
          problems: Sequence[str] = ()) -> WriterOutput:
    return llm.generate("writer", prompt(brief, previous, problems), WriterOutput,
                        context={"brief": brief, "previous": previous, "problems": list(problems)})
