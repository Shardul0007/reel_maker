"""Preview images for the app's style picker: data/styles/<id>.jpg (one frame per style). Spends nothing.

Run from worker/ after changing a style:  python scripts/style_previews.py
Uses output/bakeoff/stills/product.png if present, else a plain gradient.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import REPO_ROOT  # noqa: E402
from render.captions import ass_filter, build_ass  # noqa: E402
from render.ffmpeg import run  # noqa: E402
from render.styles import catalogue  # noqa: E402

W, H = 540, 960
HEADLINE = "नया | इस *दिवाली* चमकिए"
SPOKEN = "Haath ki *zari*, sirf aapke liye"


def main() -> None:
    out = REPO_ROOT / "data" / "styles"
    out.mkdir(parents=True, exist_ok=True)
    photo = REPO_ROOT / "output" / "bakeoff" / "stills" / "product.png"
    src = ["-loop", "1", "-i", str(photo)] if photo.exists() else \
        ["-f", "lavfi", "-i", f"gradients=s={W}x{H}:c0=7b1e3a:c1=e0a96d:d=1"]
    for s in catalogue()["styles"]:
        sid = s["id"]
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            # frame at 0.9 s: pop-ins have landed, spoken captions are on their second word
            ass = build_ass(HEADLINE, W, H, 3.0, "l", "top", sid, voice_s=2.6,
                            spoken=SPOKEN if s["spoken_captions"] else None)
            (d / "t.ass").write_text(ass, encoding="utf-8")
            run(["-y", *src, "-t", "3", "-vf",
                 f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},{ass_filter(d / 't.ass', d)}",
                 "-ss", "0.9", "-frames:v", "1", "-q:v", "3", str(out / f"{sid}.jpg")], cwd=d)
        print(out / f"{sid}.jpg")
    frames = [a for s in catalogue()["styles"] for a in ("-i", str(out / f"{s['id']}.jpg"))]
    run(["-y", *frames, "-filter_complex", f"hstack={len(catalogue()['styles'])}",
         str(REPO_ROOT / "output" / "style_previews.jpg")])


if __name__ == "__main__":
    main()
