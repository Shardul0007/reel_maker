"""One render in its own process, so it can be cancelled cleanly. Started by jobs.py.

Writes one JSON object per line on stdout: {"progress": 0.4} ... then {"done": report} or {"error": text}.
"""
from __future__ import annotations

import argparse
import json

from reelkit.pipeline import render
from reelkit.schema import Storyboard


def say(**msg):
    print(json.dumps(msg), flush=True)


def main():
    ap = argparse.ArgumentParser()
    for name in ("storyboard", "photos", "frames", "out", "work"):
        ap.add_argument(f"--{name}", required=True)
    ap.add_argument("--preview", action="store_true")
    a = ap.parse_args()
    try:
        with open(a.storyboard, encoding="utf-8") as f:
            sb = Storyboard.model_validate(json.load(f))
        report = render(sb, a.photos, a.out, a.work, mode="manual", frames_dir=a.frames,
                        preview=a.preview, progress=lambda p: say(progress=round(p, 3)))
        say(done={"standins": report["standins"]})
    except FileNotFoundError as e:
        say(error="FFmpeg is not installed, or not on PATH." if e.filename == "ffmpeg" else f"File not found: {e}")
    except Exception as e:  # noqa: BLE001 - shown on screen
        say(error=str(e.args[0]) if isinstance(e, KeyError) and e.args else f"{type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
