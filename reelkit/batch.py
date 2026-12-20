"""Batch: many briefs in, checked reels out. For each brief: the director writes the story, QA checks it and makes
the fixes it can, the engine renders it. Everything lands in one folder:

    <name>.mp4            the reel
    <name>.story.json     the story as rendered (after QA's fixes); its paths point back to the photos
    <name>.director.json  what the director did: calls, rewrites, problems, the critic's review
    <name>.qa.json        what QA found and fixed
    summary.json          one row per brief

A brief that cannot be made (say T5 asked for with no offer) or whose story the director could not get right is
reported, not rendered. One bad brief never stops the batch.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Callable, Optional

from . import paths, qa
from .director import llm as llmmod
from .director.brief import Brief
from .director.run import direct
from .director.schema import Story
from .engine.format import FINAL, PREVIEW
from .engine.timeline import Timeline


def rebase(story: Story, base: Path, to_dir: Path) -> Story:
    """The same story with its file paths relative to to_dir instead of base."""
    def re(p: Optional[str]) -> Optional[str]:
        return None if p is None else Path(os.path.relpath((base / p).resolve(), to_dir.resolve())).as_posix()
    d = story.model_dump()
    d["shop"]["logo"] = re(d["shop"].get("logo"))
    for s in d["scenes"]:
        s["image"] = re(s.get("image"))
        if s.get("product"):
            s["product"]["image"] = re(s["product"]["image"])
        for pn in s.get("panels") or []:
            pn["image"] = re(pn["image"])
    if d.get("music"):
        d["music"] = re(d["music"])
    return Story.model_validate(d)


def _dump(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def run(briefs: list[Path], out_dir: Path, preview: bool = False, seed: int = 0,
        llm_for: Optional[Callable[[int], llmmod.LLM]] = None, cache_dir: Optional[Path] = None) -> list[dict]:
    """Make a reel for each brief. llm_for(i) gives the model for brief i (default: from the environment, mock unless
    live is set up, seed + i so a mock batch varies). Returns one row per brief, also saved as summary.json."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = cache_dir or paths.cache_dir()
    fmt = PREVIEW if preview else FINAL
    rows, mode = [], None
    for i, bp in enumerate(briefs):
        bp = Path(bp)
        name = bp.stem
        row = {"name": name, "brief": str(bp), "ok": False}
        rows.append(row)
        t0 = time.time()
        try:
            brief = Brief.model_validate(json.loads(bp.read_text(encoding="utf-8")))
            base = bp.resolve().parent
            model = llm_for(i) if llm_for else llmmod.from_env(seed=seed + i)
            mode = model.describe()["mode"]
            d = direct(brief, base, model)
        except (ValueError, llmmod.LLMError) as e:              # pydantic's ValidationError is a ValueError
            row["error"] = str(e).replace("\n", " ")[:400]
            continue
        row.update(calls=d.calls, rewrites=d.rewrites, template=d.story.template if d.story else None,
                   hook=d.script.hook if d.script else None)
        _dump(out_dir / f"{name}.director.json",
              {"ok": d.ok, "calls": d.calls, "rewrites": d.rewrites, "problems": [p.line() for p in d.problems],
               "notes": d.notes, "images": d.images, "review": d.review.model_dump() if d.review else None,
               "why": d.writer_output.why if d.writer_output else None})
        if not d.ok:
            row["error"] = "director: " + "; ".join(p.line() for p in d.problems)[:400]
            continue
        story, rep, fixed = qa.check_and_fix(d.story, base, cache_dir)
        _dump(out_dir / f"{name}.qa.json", rep.to_dict() | {"fixed": fixed})
        saved = rebase(story, base, out_dir)
        (out_dir / f"{name}.story.json").write_text(saved.model_dump_json(indent=2, exclude_defaults=True),
                                                    encoding="utf-8")
        res = Timeline(story, base, fmt, cache_dir=cache_dir).render(out_dir / f"{name}.mp4")
        row.update(ok=rep.ok, qa_fixes=len(fixed), qa_warnings=sum(f.severity == "warn" for f in rep.findings),
                   duration=round(res.duration_s, 2), render_seconds=round(res.seconds, 1),
                   total_seconds=round(time.time() - t0, 1), mp4=f"{name}.mp4")
        if not rep.ok:
            row["error"] = "qa: " + "; ".join(f.line() for f in rep.findings if f.severity == "error")[:400]
    _dump(out_dir / "summary.json", {"reels": len(rows), "ok": sum(r["ok"] for r in rows), "mode": mode,
                                     "format": f"{fmt.width}x{fmt.height}", "rows": rows})
    return rows
