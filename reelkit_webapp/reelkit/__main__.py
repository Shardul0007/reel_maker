"""reelkit command line.

  python -m reelkit setup     (once: downloads the local depth model for 3D camera moves, 99 MB)
  python -m reelkit validate  STORYBOARD.json
  python -m reelkit direct    --brief brief.json --photos photos/ --out storyboard.json [--live]
  python -m reelkit render    --storyboard sb.json --photos photos/ --out reel.mp4
                              [--mode mock|manual] [--frames-dir my_frames/] [--preview]
  python -m reelkit run       --brief brief.json --photos photos/ --out reel.mp4 [--live-director]
                              [--mode mock|manual] [--frames-dir ...] [--preview]

No image model is ever called: make the frames yourself and pass --mode manual --frames-dir.
The only API call is the text director (direct --live / run --live-director).
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from .schema import Storyboard


def _load_env(path=".env"):
    if os.path.exists(path):
        for line in open(path):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def main(argv=None):
    _load_env()
    ap = argparse.ArgumentParser(prog="reelkit")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("setup")
    v = sub.add_parser("validate")
    v.add_argument("storyboard")

    d = sub.add_parser("direct")
    d.add_argument("--brief", required=True)
    d.add_argument("--photos", required=True)
    d.add_argument("--out", required=True)
    d.add_argument("--live", action="store_true")
    d.add_argument("--storyboard", help="mock mode: existing storyboard to load")

    for name in ("render", "run"):
        r = sub.add_parser(name)
        if name == "render":
            r.add_argument("--storyboard", required=True)
        else:
            r.add_argument("--brief", required=True)
            r.add_argument("--live-director", action="store_true")
            r.add_argument("--storyboard", help="mock director: storyboard to use")
        r.add_argument("--photos", required=True)
        r.add_argument("--out", required=True)
        r.add_argument("--work", default="work")
        r.add_argument("--mode", default="mock", choices=["mock", "manual"])
        r.add_argument("--frames-dir")
        r.add_argument("--preview", action="store_true")

    a = ap.parse_args(argv)

    if a.cmd == "setup":
        from . import depth
        if not depth.available():
            print("downloading the depth model (99 MB)...")
            depth.download()
        print("depth model ready")
        return 0

    if a.cmd == "validate":
        sb = Storyboard.model_validate(json.load(open(a.storyboard)))
        print(f"OK: {sb.title} | {len(sb.scenes)} scenes | {sb.total_duration():.1f}s | "
              f"{sb.nano_frame_count()} frames to make by hand")
        return 0

    from .director import direct
    from .frames import load_photos
    from .pipeline import render

    if a.cmd == "direct":
        sb = direct(json.load(open(a.brief)), load_photos(a.photos),
                    mode="live" if a.live else "mock", storyboard_path=a.storyboard,
                    log_path=os.path.splitext(a.out)[0] + "_director_log.json")
        open(a.out, "w").write(sb.model_dump_json(indent=1))
        print(f"storyboard: {a.out} | {len(sb.scenes)} scenes | {sb.nano_frame_count()} nano frames")
        return 0

    if a.cmd == "run":
        sb = direct(json.load(open(a.brief)), load_photos(a.photos),
                    mode="live" if a.live_director else "mock", storyboard_path=a.storyboard)
        os.makedirs(a.work, exist_ok=True)
        open(os.path.join(a.work, "storyboard.json"), "w").write(sb.model_dump_json(indent=1))
    else:
        sb = Storyboard.model_validate(json.load(open(a.storyboard)))

    rep = render(sb, a.photos, a.out, a.work, mode=a.mode, frames_dir=a.frames_dir, preview=a.preview)
    print(json.dumps({k: rep[k] for k in ("output", "duration_s", "scenes", "nano_frames_planned", "timings_s")},
                     indent=1))
    print("frame maker:", rep["frame_maker"]["mode"], "| stand-ins:", ", ".join(rep["standins"]) or "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
