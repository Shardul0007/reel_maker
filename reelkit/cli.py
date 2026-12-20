"""reelkit command line.

    reelkit render --story story.json [--preview] [--out reel.mp4]
    reelkit frame  --story story.json --at 2.5 [--preview] [--out frame.png]   # one frame, to check a look quickly
    reelkit effects                                                           # every effect and its parameters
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
    f = sub.add_parser("frame", help="render one frame to a PNG")
    f.add_argument("--story", required=True)
    f.add_argument("--at", type=float, required=True, help="seconds into the reel")
    f.add_argument("--out")
    f.add_argument("--preview", action="store_true")
    sub.add_parser("effects", help="list effects and their parameters")
    a = ap.parse_args(argv)

    if a.cmd == "effects":
        from .effects.registry import catalogue
        print(json.dumps(catalogue(), indent=2, ensure_ascii=False))
        return 0
    from .director.schema import load
    from .engine import compose
    from .engine.format import FINAL, PREVIEW
    from .engine.timeline import Timeline
    story, base = load(a.story)
    fmt = PREVIEW if a.preview else FINAL
    tl = Timeline(story, base, fmt)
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
