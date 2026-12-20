"""The one call the reel_maker worker makes:

    render_reel(shop, images, template) -> ReelResult (result.mp4 is the reel)

From the owner's uploaded photos to a reel ready to post:

    1. stage     Nano Banana makes the shots the template needs from the product photo (paid; mock by default)
    2. direct    the writer and critic write the story on the free Gemini key (mock by default)
    3. qa        caption, contrast, safe zone, length and AI-label checks, with the fixes QA can make itself
    4. render    1080x1920 MP4 (540x960 with preview=True)

Every model call becomes a cost row in the shape of reel_maker's costs table (provider, model, units, cost_inr) plus
mode, what and cached. Rows go to on_cost as they happen and are returned; result.json in out_dir keeps them too.
Paid rows are the live, uncached Nano Banana images; nothing else here costs money.

When no template is given: T5 (festive offer) if the owner gave an offer, else T1 (chat hook).
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Optional, Sequence, Union

from . import paths, qa, stage
from .batch import rebase
from .director import freeform, llm as llmmod
from .director.brief import Brief, ImageInfo
from .director.run import direct, from_plan
from .director.schema import OwnerFacts, ShopSpec
from .engine.format import FINAL, PREVIEW
from .engine.timeline import Timeline
from .templates import TEMPLATES

Photo = Union[str, Path, dict]


@dataclass
class ReelResult:
    ok: bool
    mp4: Optional[Path]
    template: Optional[str]
    duration: float = 0.0
    costs: list[dict] = field(default_factory=list)
    paid_calls: int = 0
    cost_inr: float = 0.0
    images: dict = field(default_factory=dict)          # role -> picture used
    shots: list = field(default_factory=list)           # pictures to make (shots.json): prompt, photo to attach, file
    checks: dict = field(default_factory=dict)          # staged role -> design check
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    qa_fixed: list[str] = field(default_factory=list)
    render_seconds: float = 0.0
    cache_dir: Optional[Path] = None
    plan: Optional[dict] = None                         # {"template", "plan"}: the director's output, editable


def _photos(images: Sequence[Photo], product: str) -> list[ImageInfo]:
    out = []
    for im in images:
        if isinstance(im, dict):
            out.append(ImageInfo(path=str(Path(im["path"]).resolve()), about=im.get("about") or f"the {product}"))
        else:
            out.append(ImageInfo(path=str(Path(im).resolve()), about=f"the owner's photo of the {product}"))
    return out


def render_reel(shop: Union[dict, ShopSpec], images: Sequence[Photo], template: Optional[str] = None, *,
                product: str, facts: Union[dict, OwnerFacts, None] = None, theme: Optional[str] = None,
                notes: Optional[str] = None, category: str = "clothing", language: str = "hinglish",
                recent_hooks: Sequence[str] = (), out_dir: Union[str, Path], preview: bool = False,
                env: Optional[dict] = None, on_cost: Optional[Callable[[dict], None]] = None,
                image_client=None, llm: Optional[llmmod.LLM] = None, cache_dir: Optional[Path] = None,
                seed: int = 0, frames_dir: Union[str, Path, None] = None, plan_only: bool = False,
                plan: Optional[dict] = None) -> ReelResult:
    """images: the owner's photos, the main product photo first (a path, or {"path", "about"}). Paths in shop
    (logo) are absolute or relative to the current folder.

    frames_dir: hand-made mode, ₹0. The pictures the template needs are read from <frames_dir>/<role>.png, made by
    the owner in the Gemini app from the prompts written to <out_dir>/shots.json. Missing ones get stand-ins: the
    reel renders as a preview, and result.ok stays false until every picture is there.

    plan_only: stop after the director: plan.json and shots.json are written, nothing is paid (template pictures are
    planned with free stand-ins that are described the same way). plan: a saved plan (maybe edited by the owner) is
    used instead of the director; it must pass the same free checks or nothing renders."""
    t0 = time.time()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = Path(cache_dir or paths.cache_dir())
    shop = shop if isinstance(shop, ShopSpec) else ShopSpec.model_validate(shop)
    if shop.logo:
        shop = shop.model_copy(update={"logo": str(Path(shop.logo).resolve())})
    facts = facts if isinstance(facts, OwnerFacts) else OwnerFacts.model_validate(facts or {})
    template = template or ("T5" if facts.offers else "T1")
    if template not in TEMPLATES and template != "F":
        raise ValueError(f"unknown template {template!r}; known: {sorted(TEMPLATES)}")
    res = ReelResult(ok=False, mp4=None, template=template, cache_dir=cache_dir)

    def cost(row: dict) -> None:
        res.costs.append(row)
        if on_cost:
            on_cost(row)

    model = llm or llmmod.from_env(env, seed=seed)
    if getattr(model, "note", None):
        res.notes.append(model.note)
    if plan_only:                                    # never pay for pictures before the plan is approved
        stager = stage.from_env({}, cache_dir=cache_dir)
        stager.note = None
    else:
        stager = stage.from_env(env, cache_dir=cache_dir, client=image_client, llm=model,
                                frames_dir=Path(frames_dir) if frames_dir is not None else None)
    if stager.note:
        res.notes.append(stager.note)
    photos = _photos(images, product)
    if not photos:
        raise ValueError("render_reel needs at least one photo")

    # 1. stage
    product_photo = Path(photos[0].path)
    res.shots = stage.shot_list(template, product_photo, product, area=shop.area, theme=theme)
    _save_shots(res, out_dir)
    stand_ins = []

    def make(role, prompt=None, about=None):
        """Stage one picture; returns it, or None after recording the problem."""
        try:
            s = stager.stage(role, product_photo, product, area=shop.area, theme=theme, prompt=prompt, about=about)
        except (stage.CapReached, stage.StageError) as e:
            res.problems.append(f"stage {role}: {e}")
            return None
        finally:
            res.paid_calls = stager.paid_calls
        for row in [s.row] + s.extra_rows:
            cost(row)
        res.checks[role] = s.check
        if s.stand_in:
            stand_ins.append(f"stage {role}: {s.check}")
        if s.check.startswith("different"):
            res.problems.append(f"stage {role}: the design changed ({s.check[len('different: '):]})")
        return s

    for role in stage.roles_to_stage(template):
        s = make(role)
        if s is not None:
            photos.append(ImageInfo(path=str(s.path), about=s.about))
    if res.problems:
        return _finish(res, out_dir, t0)

    # 2. direct
    brief = Brief(shop=shop, facts=facts, category=category, product=product, theme=theme, notes=notes,
                  language=language, images=photos, template=template, recent_hooks=list(recent_hooks))
    if plan is not None:
        d = from_plan(brief, out_dir, plan)
    else:
        try:
            d = direct(brief, out_dir, model)
        except (ValueError, llmmod.LLMError) as e:
            res.problems.append(f"director: {e}")
            return _finish(res, out_dir, t0)
        cost({"provider": "google", "model": getattr(model, "model", "mock"), "units": d.calls, "unit": "calls",
              "mode": model.mode, "what": "director", "cost_inr": 0.0, "cached": False})
    res.notes += d.notes
    res.images = dict(d.images)
    if d.writer_output is not None:
        res.plan = {"template": template, "plan": d.writer_output.model_dump(mode="json")}
    if not d.ok:
        res.problems += [f"{'plan' if plan is not None else 'director'}: {p.line()}" for p in d.problems]
        return _finish(res, out_dir, t0)
    (out_dir / "plan.json").write_text(json.dumps(res.plan, indent=2, ensure_ascii=False), encoding="utf-8")
    story = d.story
    if template == "F":
        res.shots = [{"role": s.id, "prompt": stage.custom_prompt(s.make, product), "attach": product_photo.name,
                      "file": f"{s.id}.png", "about": s.make, "make": True} for s in d.writer_output.made()]
        _save_shots(res, out_dir)
    if plan_only:
        res.ok = True
        return _finish(res, out_dir, t0)
    if template == "F":                                 # the director's new pictures: made now, then swapped in
        out = d.writer_output
        made = {}
        for s in out.made():
            got = make(s.id, prompt=stage.custom_prompt(s.make, product), about=s.make)
            if got is not None:
                made[s.id] = str(got.path)
        if res.problems:
            return _finish(res, out_dir, t0)
        story = freeform.build(out, shop, facts, brief, made, cache_dir)
        res.images = {sc.id: sc.image for sc in story.scenes if sc.image}

    res.problems += stand_ins                 # a preview can render; the reel is not finished
    # 3. qa, 4. render
    story, rep, fixed = qa.check_and_fix(story, out_dir, cache_dir)
    res.qa_fixed = fixed
    (out_dir / "qa.json").write_text(json.dumps(rep.to_dict() | {"fixed": fixed}, indent=2, ensure_ascii=False),
                                     encoding="utf-8")
    (out_dir / "story.json").write_text(rebase(story, out_dir, out_dir).model_dump_json(indent=2, exclude_defaults=True),
                                        encoding="utf-8")
    r = Timeline(story, out_dir, PREVIEW if preview else FINAL, cache_dir=cache_dir).render(out_dir / "reel.mp4")
    res.mp4, res.duration, res.render_seconds = r.path, round(r.duration_s, 2), round(r.seconds, 1)
    res.problems += [f"qa: {f.line()}" for f in rep.findings if f.severity == "error"]
    res.notes += [f"qa: {f.line()}" for f in rep.findings if f.severity == "warn"]
    res.ok = rep.ok and not res.problems
    return _finish(res, out_dir, t0)


def _save_shots(res: ReelResult, out_dir: Path) -> None:
    (out_dir / "shots.json").write_text(json.dumps(res.shots, indent=2, ensure_ascii=False), encoding="utf-8")


def _finish(res: ReelResult, out_dir: Path, t0: float) -> ReelResult:
    res.cost_inr = round(sum(c["cost_inr"] for c in res.costs), 2)
    data = asdict(res) | {"seconds": round(time.time() - t0, 1)}
    data["mp4"] = res.mp4.name if res.mp4 else None
    data["cache_dir"] = None
    (out_dir / "result.json").write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return res
