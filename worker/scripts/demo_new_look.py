"""Render the same reel in the new caption styles, to compare by eye. Spends nothing.

Needs output/bakeoff/ from `scripts/video_bakeoff.py` (stills + the turbo clip). Run from worker/:
    python scripts/demo_new_look.py                # styles: pop, karaoke, festive, box
    python scripts/demo_new_look.py --styles pop
Writes output/new_look/<style>.mp4 and output/new_look/sheet.jpg (frames from every reel, one row each).
Voices come from the mock provider (silent) unless Sarvam is wired, so karaoke timing is spread evenly.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import storage  # noqa: E402
from config import REPO_ROOT  # noqa: E402
from models import ReelSpec  # noqa: E402
from providers import get_providers  # noqa: E402
from render.ffmpeg import run  # noqa: E402
from render.reel import render_reel  # noqa: E402

BAKE = REPO_ROOT / "output" / "bakeoff"
OUT = REPO_ROOT / "output" / "new_look"
SHOP = "demo-boutique"


def spec_for(style: str, festive_still: str, festive_clip: str, product: str) -> ReelSpec:
    karaoke = style == "karaoke"
    return ReelSpec.model_validate({
        "id": f"look-{style}", "shop_id": SHOP, "title": "Diwali collection", "text_style": style,
        "scenes": [
            # hook: the product first, with motion on frame one and a question
            {"id": "s1", "type": "photo_zoom", "duration_s": 2.6,
             "text": {"content": ("Is Diwali kaunsa *blouse* pehnogi?" if karaoke
                                  else "नया | इस *दिवाली* चमकिए"), "position": "top", "size": "l"},
             "source": {"asset_id": product, "zoom": "in"}},
            {"id": "s2", "type": "ai_shot", "duration_s": 3.0,
             "text": {"content": ("Haath ki *zari*, ekdum boutique finish" if karaoke
                                  else "हाथ की *ज़री* वाला ब्लाउज़"), "position": "bottom", "size": "m"},
             "source": {"ai_prompt": "diyas on a boutique counter", "ai_still_asset_id": festive_still,
                        "ai_clip_asset_id": festive_clip}},
            {"id": "s3", "type": "photo_zoom", "duration_s": 2.6,
             "text": {"content": ("Sirf is hafte *20% off*, aaj hi aaiye" if karaoke
                                  else "सिर्फ़ इस हफ़्ते [[20% OFF]]"), "position": "center", "size": "l"},
             "source": {"asset_id": product, "zoom": "out"}},
            {"id": "s4", "type": "ai_shot", "duration_s": 2.4, "transition": "fade",
             "text": {"content": ("Paschim Vihar mein *aaj hi* aaiye" if karaoke
                                  else "आज ही आइए | *Paschim Vihar*"), "position": "center", "size": "m"},
             "source": {"ai_prompt": "diyas on a boutique counter", "ai_still_asset_id": festive_still,
                        "ai_use_still": True, "zoom": "pan_left"}},
        ]})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--styles", default="pop,karaoke,festive,box")
    args = ap.parse_args()
    need = [BAKE / "stills" / "festive.png", BAKE / "stills" / "product.png", BAKE / "turbo_festive_768p_5s.mp4"]
    missing = [p.name for p in need if not p.exists()]
    if missing:
        raise SystemExit(f"Missing {missing}: run scripts/video_bakeoff.py first.")
    festive_still = storage.save_generated(SHOP, need[0].read_bytes(), "png")
    festive_clip = storage.save_generated(SHOP, need[2].read_bytes(), "mp4")
    product = storage.save_upload(SHOP, need[1].read_bytes(), "png")

    OUT.mkdir(parents=True, exist_ok=True)
    providers = get_providers()
    rows = []
    for style in args.styles.split(","):
        spec, asset, report = render_reel(spec_for(style, festive_still, festive_clip, product), providers)
        dest = OUT / f"{style}.mp4"
        shutil.copyfile(storage.asset_path(SHOP, asset), dest)
        print(f"{style:<8} {dest}  ({report.seconds:.1f} s)" if hasattr(report, "seconds") else f"{style:<8} {dest}")
        # frames: mid-hook, mid scene 2, sticker landed, last scene
        row = OUT / f"{style}_row.jpg"
        run(["-y", "-i", str(dest), "-vf", "select='eq(n\\,45)+eq(n\\,110)+eq(n\\,185)+eq(n\\,280)',scale=270:480,"
             "tile=4x1", "-frames:v", "1", "-fps_mode", "vfr", str(row)])
        rows.append(row)
    if len(rows) > 1:
        ins = [a for r in rows for a in ("-i", str(r))]
        run(["-y", *ins, "-filter_complex", f"vstack={len(rows)}", str(OUT / "sheet.jpg")])
    print("sheet:", OUT / "sheet.jpg")


if __name__ == "__main__":
    main()
