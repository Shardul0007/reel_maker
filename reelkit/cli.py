"""reelkit command line.

    reelkit render --story story.json [--preview] [--out reel.mp4]
    reelkit frame  --story story.json --at 2.5 [--preview] [--out frame.png]   # one frame, to check a look quickly
    reelkit effects                                                           # every effect and its parameters
    reelkit prep   --story story.json   (or --images a.png b.png)             # Real-ESRGAN and depth, once per image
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
    a = ap.parse_args(argv)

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
