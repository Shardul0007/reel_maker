"""Check the job runner against the real Supabase project, then delete what it made. Spends nothing.

Needs SUPABASE_URL and SUPABASE_SECRET_KEY in .env, db/schema.sql run once, and the video test output
(output/bakeoff/) for the AI clip. Run from worker/:
    python scripts/supabase_check.py            # creates a test shop, renders a reel job, checks rows, cleans up
    python scripts/supabase_check.py --keep     # same, but leaves the rows to look at in the dashboard
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import storage  # noqa: E402
from config import REPO_ROOT  # noqa: E402
from jobs import SupabaseStore, get_store, run_pending  # noqa: E402
from models import ReelSpec  # noqa: E402
from providers import get_providers  # noqa: E402

BAKE = REPO_ROOT / "output" / "bakeoff"


def check(label: str, ok: bool, detail: str = "") -> bool:
    print(f"  [{'ok' if ok else 'FAIL'}] {label}{(': ' + detail) if detail else ''}")
    return ok


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()

    store = get_store()
    if not isinstance(store, SupabaseStore):
        raise SystemExit("SUPABASE_URL / SUPABASE_SECRET_KEY are not set: nothing to check.")
    if store._req("GET", "/jobs?select=id&status=eq.queued&limit=1"):
        raise SystemExit("There are queued jobs already; not running so they aren't picked up by this check.")

    shop = store.insert("shops", {"name": "TEST shop (supabase_check)", "category": "boutique",
                                  "monthly_cost_limit_inr": 300})
    sid = shop["id"]
    print("test shop:", sid)
    try:
        still = storage.save_generated(sid, (BAKE / "stills" / "festive.png").read_bytes(), "png")
        clip = storage.save_generated(sid, (BAKE / "turbo_festive_768p_5s.mp4").read_bytes(), "mp4")
        photo = storage.save_upload(sid, (BAKE / "stills" / "product.png").read_bytes(), "png")
        store.insert("assets", {"id": photo, "shop_id": sid, "kind": "photo", "mime": "image/png",
                                "storage_key": storage.find_key(sid, photo)})
        spec = ReelSpec.model_validate({"id": "pending", "shop_id": sid, "title": "Supabase check", "scenes": [
            {"id": "s1", "type": "ai_shot", "duration_s": 3.0, "text": {"content": "दिवाली स्पेशल", "position": "top"},
             "source": {"ai_prompt": "diyas on a counter", "ai_still_asset_id": still, "ai_clip_asset_id": clip}},
            {"id": "s2", "type": "photo_zoom", "duration_s": 2.5, "source": {"asset_id": photo}},
            {"id": "s3", "type": "ai_shot", "duration_s": 2.0,
             "source": {"ai_prompt": "diyas on a counter", "ai_still_asset_id": still, "ai_use_still": True}},
        ]})
        reel = store.insert("reels", {"shop_id": sid, "title": spec.title, "spec": spec.model_dump(mode="json")})
        job = store.insert("jobs", {"shop_id": sid, "type": "reel_render", "payload": {"reel_id": reel["id"]}})
        print("queued reel_render job", job["id"][:8], "for reel", reel["id"][:8])

        done = run_pending(store, get_providers())
        row = store.select("jobs", id=job["id"])[0]
        reel_row = store.select("reels", id=reel["id"])[0]
        assets = store.select("assets", shop_id=sid)
        kinds = sorted(a["kind"] for a in assets)
        print("checks:")
        ok = all([
            check("job finished", row["status"] == "done", row.get("error") or ""),
            check("job attempts and times set", row["attempts"] == 1 and bool(row["started_at"] and row["finished_at"])),
            check("reel status ready with final video", reel_row["status"] == "ready" and bool(reel_row["final_asset_id"])),
            check("scene renders saved in reels.spec",
                  all(s["render"]["status"] == "ready" for s in reel_row["spec"]["scenes"])),
            check("asset rows registered", {"ai_still", "ai_clip", "scene_render", "reel_render"} <= set(kinds),
                  ", ".join(kinds)),
            check("reel version saved", len(store.select("reel_versions", reel_id=reel["id"])) == 1),
            check("no cost rows (nothing paid)", store.select("costs", shop_id=sid) == []),
            check("final video file exists", storage.asset_path(sid, reel_row["final_asset_id"]).exists()),
        ])
        print("result:", "ALL OK" if ok else "SOME CHECKS FAILED", "| job result:", row.get("result"))
        del done
    finally:
        if args.keep:
            print("kept the test rows; delete the shop", sid, "in the dashboard when done")
        else:
            store._req("DELETE", f"/shops?id=eq.{sid}")  # cascades to assets, reels, versions, jobs, costs
            left = store.select("shops", id=sid) + store.select("jobs", shop_id=sid)
            print("cleaned up:", "yes" if not left else f"NO, rows left: {len(left)}")


if __name__ == "__main__":
    main()
