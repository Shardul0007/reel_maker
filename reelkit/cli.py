"""reelkit command line.

    reelkit render --story story.json [--preview] [--out reel.mp4]
    reelkit frame  --story story.json --at 2.5 [--preview] [--out frame.png]   # one frame, to check a look quickly
    reelkit effects                                                           # every effect and its parameters
    reelkit prep   --story story.json   (or --images a.png b.png)             # Real-ESRGAN and depth, once per image
    reelkit templates                                                         # T1 to T5: images and slots each needs
    reelkit build  --brief brief.json --script script.json [--out story.json] # a template filled in: a story.json
    reelkit write  --brief brief.json [--seed 3] [--out-dir dir]              # the director: writer + critic -> story
    reelkit qa     --story story.json [--fix]                                 # check captions, safe zones, length, label
    reelkit batch  --briefs a.json b.json ... --out-dir reels [--preview]     # director -> QA -> render, per brief
    reelkit reel   --shop shop.json --photos p.png --product "..." --out-dir r [--template T1] [--preview]
                                                   # what the worker calls: stage -> director -> QA -> render

For build, a brief is {"shop": {...}, "facts": {...}, "images": {role: path}}. For write, the director's brief lists
photos with a line about each and lets the writer cast them: see reelkit/director/brief.py and
stories/director_demo/brief.json. Image paths are relative to the brief. Mock unless PROVIDER_MODE=live and a real
GEMINI_FREE_API_KEY (no billing) are set.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="reelkit")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("render", help="render a story.json to an MP4")
    r.add_argument("--story", required=True)
    r.add_argument("--out")
    r.add_argument("--preview", action="store_true", help="540x960, a few seconds")
    r.add_argument("--upscale", choices=("cached", "esrgan", "off"), default="cached",
                   help="cached: use Real-ESRGAN results from `reelkit prep` (default); esrgan: make missing ones "
                        "(minutes per image); off: Lanczos only")
    f = sub.add_parser("frame", help="render one frame to a PNG")
    f.add_argument("--story", required=True)
    f.add_argument("--at", type=float, required=True, help="seconds into the reel")
    f.add_argument("--out")
    f.add_argument("--preview", action="store_true")
    sub.add_parser("effects", help="list effects and their parameters")
    pr = sub.add_parser("prep", help="upscale (Real-ESRGAN) and depth for images, cached for every later render")
    pr.add_argument("--story")
    pr.add_argument("--images", nargs="*", default=[])
    pr.add_argument("--cache", help="cache folder (default: REELKIT_CACHE or ~/.cache/reelkit)")
    pr.add_argument("--no-upscale", action="store_true")
    sub.add_parser("templates", help="list the templates: image roles and caption slots")
    b = sub.add_parser("build", help="fill a template from a brief and a script into a story.json")
    b.add_argument("--brief", required=True)
    b.add_argument("--script", required=True)
    b.add_argument("--out", help="default: story.json next to the brief")
    w = sub.add_parser("write", help="the director: the writer and critic make a story from a brief")
    w.add_argument("--brief", required=True)
    w.add_argument("--seed", type=int, default=0, help="mock mode: which variation")
    w.add_argument("--out-dir", help="default: the brief's folder")
    q = sub.add_parser("qa", help="check a story: captions on the product or unreadable, safe zones, length, AI label")
    q.add_argument("--story", required=True)
    q.add_argument("--fix", action="store_true", help="make the fixes QA can (move a caption, add a backing) and "
                                                     "save the story as <name>.fixed.json")
    bt = sub.add_parser("batch", help="director, QA and render for each brief; one folder and a summary")
    bt.add_argument("--briefs", nargs="+", required=True)
    bt.add_argument("--out-dir", required=True)
    bt.add_argument("--preview", action="store_true")
    bt.add_argument("--seed", type=int, default=0, help="mock mode: brief i uses seed + i")
    rl = sub.add_parser("reel", help="photos to a posted-ready reel: render_reel, what the reel_maker worker calls")
    rl.add_argument("--shop", required=True, help='shop.json: {"shop": {...}, "facts": {...}} or just the shop')
    rl.add_argument("--photos", nargs="+", required=True, help="the owner's photos, the product photo first")
    rl.add_argument("--product", required=True)
    rl.add_argument("--template", choices=["F", "T1", "T2", "T3", "T4", "T5"],
                    help="F: free-form, the director plans every shot (default T5 with an offer, else T1)")
    rl.add_argument("--theme")
    rl.add_argument("--out-dir", required=True)
    rl.add_argument("--preview", action="store_true")
    rl.add_argument("--frames-dir", help="hand-made mode (free): pictures made in the Gemini app, saved as "
                                         "<role>.png; the prompts are written to <out-dir>/shots.json")
    a = ap.parse_args(argv)

    if a.cmd == "reel":
        return _reel(a)
    if a.cmd == "qa":
        return _qa(a)
    if a.cmd == "batch":
        from . import batch
        rows = batch.run([Path(b) for b in a.briefs], Path(a.out_dir), preview=a.preview, seed=a.seed)
        for r in rows:
            state = "ok  " if r["ok"] else "FAIL"
            extra = f"{r.get('template')}  {r.get('duration')}s  rendered in {r.get('render_seconds')}s" \
                if "mp4" in r else r.get("error", "")
            print(f"{state} {r['name']}: {extra}")
        print(f"{sum(r['ok'] for r in rows)} of {len(rows)} ok; summary in {Path(a.out_dir) / 'summary.json'}")
        return 0 if all(r["ok"] for r in rows) else 1
    if a.cmd == "templates":
        from .templates import TEMPLATES
        for t in TEMPLATES.values():
            print(f"{t.id}  {t.name}: {t.use}")
            for role in t.roles:
                print(f"    image  {role:8s} {t.roles_help.get(role, '')}")
            for s in t.slots:
                print(f"    slot   {s.id:8s} up to {s.max_chars} characters{', with a badge' if s.badge else ''}: {s.what}")
            if t.chat:
                print("    chat   1 to 3 messages after the hook")
            if t.needs_offer:
                print("    needs  an offer from the owner")
        return 0
    if a.cmd == "write":
        return _write(a)
    if a.cmd == "build":
        from .director.schema import OwnerFacts, ShopSpec
        from .templates import Script, build
        brief_path = Path(a.brief)
        brief = json.loads(brief_path.read_text(encoding="utf-8"))
        script = Script.model_validate(json.loads(Path(a.script).read_text(encoding="utf-8")))
        story = build(script, ShopSpec.model_validate(brief["shop"]), OwnerFacts.model_validate(brief.get("facts", {})),
                      brief["images"], brief_path.resolve().parent)
        out = Path(a.out) if a.out else brief_path.with_name("story.json")
        out.write_text(story.model_dump_json(indent=2, exclude_defaults=True), encoding="utf-8")
        print(f"{out}  {story.template}  {story.total:.1f}s  {len(story.scenes)} scenes")
        return 0

    if a.cmd == "effects":
        from .effects.registry import catalogue
        print(json.dumps(catalogue(), indent=2, ensure_ascii=False))
        return 0
    if a.cmd == "prep":
        return _prep(a)
    from .director.schema import load
    from .engine import compose
    from .engine.format import FINAL, PREVIEW
    from .engine.timeline import Timeline
    story, base = load(a.story)
    fmt = PREVIEW if a.preview else FINAL
    tl = Timeline(story, base, fmt, upscale=getattr(a, "upscale", "cached"))
    for note in tl.notes:
        print("note:", note)
    stem = Path(a.story).stem
    if a.cmd == "frame":
        import cv2
        out = Path(a.out or f"out/{stem}_{a.at:.2f}s.png")
        out.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(out), cv2.cvtColor(compose.to_u8(tl.frame_at(a.at)), cv2.COLOR_RGB2BGR))
        print(out)
        return 0
    out = Path(a.out or f"out/{stem}{'_preview' if a.preview else ''}.mp4")
    res = tl.render(out, (base / story.music) if story.music else None)
    print(f"{res.path}  {res.fmt.width}x{res.fmt.height}  {res.duration_s:.2f}s  {res.frames} frames  "
          f"rendered in {res.seconds:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())


def _prep(a) -> int:
    import time
    from .prep import depth, models, source, upscale
    images: list[Path] = [Path(p) for p in a.images]
    needs_depth: set[Path] = set()
    if a.story:
        from .director.schema import load
        story, base = load(a.story)
        for s in story.scenes:
            images += [base / pn.image for pn in s.panels]
            if s.image and s.kind == "image" and s.background == "sharp":
                images.append(base / s.image)
                if s.camera.parallax > 0 or s.camera.focus_pull:
                    needs_depth.add(base / s.image)
    else:
        needs_depth = set(images)
    from .paths import cache_dir
    cache = Path(a.cache) if a.cache else cache_dir()
    seen = set()
    for img in images:
        if img in seen:
            continue
        seen.add(img)
        rgb = source.load_rgb(img)
        if img in needs_depth and models.available("depth"):
            t = time.time()
            depth.depth(rgb, cache / "depth")
            print(f"depth    {img.name}  {time.time() - t:.1f}s")
        if not a.no_upscale:
            if upscale.cached(rgb, cache / "upscale") is not None:
                print(f"upscale  {img.name}  already cached")
                continue
            t = time.time()
            upscale.upscale(rgb, cache / "upscale",
                            progress=lambda i, n: print(f"  {img.name} tile {i}/{n}", flush=True) if i % 10 == 0 else None)
            print(f"upscale  {img.name}  {time.time() - t:.0f}s")
    return 0


def _write(a) -> int:
    from .director import llm as llmmod
    from .director.brief import Brief
    from .director.run import direct
    brief_path = Path(a.brief)
    brief = Brief.model_validate(json.loads(brief_path.read_text(encoding="utf-8")))
    base = brief_path.resolve().parent
    model = llmmod.from_env(seed=a.seed)
    r = direct(brief, base, model)
    out_dir = Path(a.out_dir) if a.out_dir else base
    out_dir.mkdir(parents=True, exist_ok=True)
    report = {"ok": r.ok, "model": model.describe(), "calls": r.calls, "rewrites": r.rewrites,
              "template": r.story.template if r.story else None, "images": r.images,
              "problems": [p.line() for p in r.problems], "notes": r.notes,
              "review": r.review.model_dump() if r.review else None,
              "why": r.writer_output.why if r.writer_output else None}
    (out_dir / "director.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    if r.script:
        (out_dir / "script.json").write_text(r.script.model_dump_json(indent=2), encoding="utf-8")
    if r.story and r.ok:
        if out_dir.resolve() != base:
            print("note: image paths in story.json are relative to the brief's folder; render it from there")
        (out_dir / "story.json").write_text(r.story.model_dump_json(indent=2, exclude_defaults=True), encoding="utf-8")
    print(f"{'ok' if r.ok else 'NOT OK'}  {report['template']}  {r.calls} calls  {r.rewrites} rewrite(s)  "
          f"mode {report['model']['mode']}")
    for line in report["problems"] + report["notes"]:
        print("  ", line)
    return 0 if r.ok else 1


def _qa(a) -> int:
    from . import qa
    from .director.schema import load
    story, base = load(a.story)
    if a.fix:
        story, rep, fixed = qa.check_and_fix(story, base)
        out = Path(a.story).with_suffix(".fixed.json")
        out.write_text(story.model_dump_json(indent=2, exclude_defaults=True), encoding="utf-8")
        for n in fixed:
            print("fixed  ", n)
        print("saved  ", out)
    else:
        rep = qa.check(story, base)
    for f in rep.findings:
        print("  ", f.line())
    print(f"{'ok' if rep.ok else 'NOT OK'}  {rep.duration:.1f}s")
    return 0 if rep.ok else 1


def _reel(a) -> int:
    from .api import render_reel
    d = json.loads(Path(a.shop).read_text(encoding="utf-8"))
    shop, facts = (d["shop"], d.get("facts")) if "shop" in d else (d, None)
    if shop.get("logo") and not Path(shop["logo"]).is_absolute():
        shop["logo"] = str(Path(a.shop).resolve().parent / shop["logo"])
    r = render_reel(shop, a.photos, a.template, product=a.product, facts=facts, theme=a.theme, out_dir=a.out_dir,
                    preview=a.preview, frames_dir=a.frames_dir, on_cost=lambda c: print(f"cost   {c['what']:16s} {c['mode']:4s} "
                                                               f"{c['model']}  x{c['units']}  Rs {c['cost_inr']:.2f}"
                                                               + ("  (cached)" if c.get("cached") else "")))
    for n in r.notes:
        print("note  ", n)
    for p in r.problems:
        print("PROBLEM", p)
    print(f"{'ok' if r.ok else 'NOT OK'}  {r.template}  {r.duration}s  paid images {r.paid_calls}  Rs {r.cost_inr:.2f}"
          f"  -> {r.mp4}")
    return 0 if r.ok else 1
