"""Add a background-music track to the library (data/music/ + data/music.json). Spends nothing.

Only add tracks whose licence allows commercial use on a business Instagram account. Run from worker/:
    python scripts/add_music.py path/to/track.mp3 --id diya-dhol --title "Diya Dhol" --mood festive \
        --tags diwali,wedding --energy 4 --license "Pixabay Content License" \
        --source https://pixabay.com/music/... [--attribution "Music: ..."] [--best-start 12.5]
Moods: data/music.json "moods". Energy: 1 (very calm) to 5 (very energetic).
The file is converted to a 44.1 kHz stereo .m4a (small, loops cleanly) and its loudness is measured.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import REPO_ROOT  # noqa: E402
from render.ffmpeg import media_duration, run  # noqa: E402

CAT = REPO_ROOT / "data" / "music.json"
DIR = REPO_ROOT / "data" / "music"


def loudness(path: Path) -> float:
    log = run(["-i", str(path), "-af", "loudnorm=I=-16:TP=-2:LRA=11:print_format=json", "-f", "null", "-"])
    m = re.search(r'"input_i"\s*:\s*"(-?[\d.]+)"', log)
    return float(m.group(1)) if m else 0.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--id", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--mood", required=True)
    ap.add_argument("--tags", default="")
    ap.add_argument("--energy", type=int, default=3, choices=range(1, 6))
    ap.add_argument("--license", required=True, help="licence name, e.g. 'Pixabay Content License'")
    ap.add_argument("--source", required=True, help="page the track was downloaded from")
    ap.add_argument("--attribution", default="", help="credit line if the licence needs one (added to captions)")
    ap.add_argument("--best-start", type=float, default=0.0, help="where the best part starts, seconds")
    a = ap.parse_args()

    cat = json.loads(CAT.read_text(encoding="utf-8"))
    if a.mood not in cat["moods"]:
        raise SystemExit(f"mood must be one of {list(cat['moods'])}")
    if not re.fullmatch(r"[a-z0-9-]+", a.id):
        raise SystemExit("id: lowercase letters, digits and dashes only")
    DIR.mkdir(parents=True, exist_ok=True)
    out = DIR / f"{a.id}.m4a"
    run(["-y", "-i", str(Path(a.file).resolve()), "-vn", "-ac", "2", "-ar", "44100", "-c:a", "aac", "-b:a", "160k",
         str(out)])
    entry = {"id": a.id, "title": a.title, "file": out.name, "mood": a.mood,
             "tags": [t.strip() for t in a.tags.split(",") if t.strip()], "energy": a.energy,
             "duration_s": round(media_duration(out), 2), "loudness_lufs": loudness(out),
             "best_start_s": a.best_start,
             "license": {"name": a.license, "source": a.source, "attribution": a.attribution or None}}
    cat["tracks"] = [t for t in cat["tracks"] if t["id"] != a.id] + [entry]
    CAT.write_text(json.dumps(cat, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(entry, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
