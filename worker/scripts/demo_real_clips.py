"""Render a reel through the job runner using the real clips from the video model test. Spends nothing.

Needs output/bakeoff/ from `scripts/video_bakeoff.py` (stills + turbo clips). Run from worker/:
    python scripts/demo_real_clips.py
Writes output/real_reel.mp4 and prints the job results. Uses a local store in output/real_reel_db.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import storage  # noqa: E402
from config import REPO_ROOT  # noqa: E402
from jobs import LocalStore, run_pending  # noqa: E402
from models import ReelSpec  # noqa: E402
from providers import get_providers  # noqa: E402

BAKE = REPO_ROOT / "output" / "bakeoff"
SHOP = "demo-boutique"


def main() -> None:
    need = [BAKE / "stills" / "festive.png", BAKE / "stills" / "product.png", BAKE / "turbo_festive_768p_5s.mp4"]
    missing = [p.name for p in need if not p.exists()]
    if missing:
        raise SystemExit(f"Missing {missing}: run scripts/video_bakeoff.py first.")

    festive_still = storage.save_generated(SHOP, need[0].read_bytes(), "png")
    festive_clip = storage.save_generated(SHOP, need[2].read_bytes(), "mp4")
    product_photo = storage.save_upload(SHOP, need[1].read_bytes(), "png")   # stands in for the owner's photo

    spec = ReelSpec.model_validate({
        "id": "real-reel", "shop_id": SHOP, "title": "Diwali collection",
        "scenes": [
            {"id": "s1", "type": "ai_shot", "duration_s": 3.5, "transition": "fade",
             "text": {"content": "दिवाली स्पेशल", "position": "top", "size": "l"},
             "voice": {"line": "Is Diwali, apne look mein thoda sparkle laaiye."},
             "source": {"ai_prompt": "diyas on a boutique counter", "ai_still_asset_id": festive_still,
                        "ai_clip_asset_id": festive_clip}},
            {"id": "s2", "type": "photo_zoom", "duration_s": 3.0,
             "text": {"content": "हाथ की ज़री वाला ब्लाउज़", "position": "bottom", "size": "m"},
             "source": {"asset_id": product_photo, "zoom": "in"}},
            {"id": "s3", "type": "ai_shot", "duration_s": 2.5, "transition": "fade",
             "text": {"content": "आज ही आइए", "position": "center", "size": "l"},
             "source": {"ai_prompt": "diyas on a boutique counter", "ai_still_asset_id": festive_still,
                        "ai_use_still": True, "zoom": "out"}},
        ]})

    db = REPO_ROOT / "output" / "real_reel_db"
    shutil.rmtree(db, ignore_errors=True)
    store = LocalStore(db)
    store.insert("reels", {"id": spec.id, "shop_id": SHOP, "spec": spec.model_dump(mode="json")})
    store.insert("jobs", {"type": "reel_render", "shop_id": SHOP, "status": "queued", "attempts": 0,
                          "payload": {"reel_id": spec.id}})
    providers = get_providers()
    print("providers:", providers.status())
    done = run_pending(store, providers)
    job = done[0]
    print("job:", job["status"], job.get("result") or job.get("error"))
    if job["status"] == "done":
        final = storage.asset_path(SHOP, job["result"]["final_asset_id"])
        dest = REPO_ROOT / "output" / "real_reel.mp4"
        shutil.copyfile(final, dest)
        print("reel:", dest)
    print("costs logged:", store.select("costs"))


if __name__ == "__main__":
    main()
