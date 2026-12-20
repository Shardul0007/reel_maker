"""The director: writer, free checks, critic, and at most one rewrite.

    1. writer (call 1) -> build the story from its template -> free checks
    2a. checks fail   -> rewrite (call 2) with the problems -> checks again -> critic (call 3) if they pass
    2b. checks pass   -> critic (call 2); if it finds problems -> rewrite (call 3) -> checks again
                         (the critic is not asked again: one rewrite at most, never more than 3 calls)

Normally that is two free calls. A result is ok only when nothing is left to fix; otherwise its problems say why.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from ..templates import Script, build
from . import checks, critic, freeform, writer
from .brief import Brief
from .checks import Problem
from .llm import LLM
from .schema import Story


@dataclass
class Direction:
    ok: bool
    story: Optional[Story]
    script: Optional[Script]
    images: dict
    problems: list[Problem]
    calls: int
    rewrites: int
    review: Optional[critic.Review] = None
    notes: list[str] = field(default_factory=list)
    writer_output: Optional[writer.WriterOutput] = None


def _assess(out, brief: Brief, base: Path):
    """Build the story; return (story, script, images, problems). Build errors are problems too.

    A free-form storyboard's new pictures do not exist yet: the product photo stands in for them while the director
    works (render_reel swaps in the made pictures afterwards)."""
    if isinstance(out, freeform.FreeformOutput):
        try:
            made = {s.id: brief.images[0].path for s in out.made()}
            story = freeform.build(out, brief.shop, brief.facts, brief, made)
        except ValueError as e:
            return None, None, {}, [Problem("build", "F", str(e).replace("\n", " ")[:600])]
        return story, None, {}, checks.run(story, None, brief)
    try:
        images = out.image_paths(brief)
        script = out.script()
        story = build(script, brief.shop, brief.facts, images, base)
    except ValueError as e:                              # includes pydantic's ValidationError
        msg = str(e).replace("\n", " ")
        return None, None, {}, [Problem("build", out.template, msg[:600])]
    return story, script, images, checks.run(story, script, brief)


def _from_review(r: critic.Review) -> list[Problem]:
    return [Problem("critic", p.where, p.problem + (f" Fix: {p.fix}" if p.fix else "")) for p in r.problems]


def direct(brief: Brief, base: Path, llm: LLM) -> Direction:
    base = Path(base)
    notes = []
    if getattr(llm, "note", None):
        notes.append(llm.note)
    write = freeform.write if brief.template == "F" else writer.write
    out = write(brief, llm)
    calls, rewrites = 1, 0
    story, script, images, problems = _assess(out, brief, base)

    if problems:                                           # 2a
        out = write(brief, llm, previous=out, problems=[p.line() for p in problems])
        calls, rewrites = calls + 1, 1
        story, script, images, problems = _assess(out, brief, base)
        if problems:
            return Direction(False, story, script, images, problems, calls, rewrites, notes=notes, writer_output=out)
        rv = critic.review(brief, base, story, llm)
        calls += 1
        cp = [] if rv.ok else _from_review(rv)
        if cp:
            notes.append("the critic found problems after the one rewrite; no second rewrite")
        return Direction(not cp, story, script, images, cp, calls, rewrites, rv, notes, out)

    rv = critic.review(brief, base, story, llm)           # 2b
    calls += 1
    if rv.ok or not rv.problems:
        return Direction(True, story, script, images, [], calls, rewrites, rv, notes, out)
    out = write(brief, llm, previous=out, problems=[p.line() for p in _from_review(rv)])
    calls, rewrites = calls + 1, 1
    story, script, images, problems = _assess(out, brief, base)
    notes.append("critic not re-run after the rewrite (one rewrite at most, three calls at most)")
    return Direction(not problems, story, script, images, problems, calls, rewrites, rv, notes, out)
