"""Partner's job handlers: shop_memory, ideas_generate, post_generate, reel_plan. Owner: partner.

jobs.py picks up HANDLERS from this file. Each handler is handler(job, store, providers) -> result dict.
`providers` is the job runner's CostGuard: every paid call is checked against the shop's monthly limit
and logged to `costs` automatically. `store` is the Supabase store (or the local JSON store in mock mode).
Shapes: docs/contracts.md section 4.
"""
from __future__ import annotations

import io
import subprocess
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from PIL import Image, ImageOps

import storage
from ai import tasks
from models import ReelSpec

MAX_PHOTOS = 15
MAX_VIDEOS = 4
PHOTO_EDGE = 1024                   # photos are shrunk before going to Gemini (cheaper, faster)
VIDEO_MAX_SECONDS = 30              # each video is cut to this and shrunk to 360p, 10 fps, no audio


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _one(store, table: str, **eq) -> dict:
    rows = store.select(table, **eq)
    if not rows:
        raise ValueError(f"{table} {eq} not found")
    return rows[0]


def _ext(key: str) -> str:
    return key.rsplit(".", 1)[-1].lower()


def _asset_bytes(store, shop_id: str, asset_id: str) -> tuple[bytes, str]:
    rows = store.select("assets", id=asset_id)
    key = rows[0]["storage_key"] if rows else storage.find_key(shop_id, asset_id)
    return storage.fetch_to_local(key).read_bytes(), key


def save_asset(store, shop_id: str, data: bytes, ext: str, kind: str, **extra) -> str:
    """Store a generated file and add its `assets` row. Returns the asset id."""
    asset_id = storage.save_generated(shop_id, data, ext)
    key = storage.generated_key(shop_id, asset_id, ext)
    store.insert("assets", {"id": asset_id, "shop_id": shop_id, "kind": kind, "storage_key": key,
                            "mime": storage.mime_for(key), **extra})
    return asset_id


def _shrink_photo(data: bytes) -> bytes:
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    img.thumbnail((PHOTO_EDGE, PHOTO_EDGE))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


def _shrink_video(path: Path) -> bytes:
    from render.ffmpeg import ffmpeg_bin

    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "small.mp4"
        subprocess.run([ffmpeg_bin(), "-y", "-i", str(path), "-t", str(VIDEO_MAX_SECONDS), "-an",
                        "-vf", "scale=-2:360,fps=10", "-c:v", "libx264", "-preset", "veryfast", "-crf", "30",
                        "-pix_fmt", "yuv420p", str(out)], check=True, capture_output=True)
        return out.read_bytes()


# ----------------------------------------------------------------------------- shop_memory

def handle_shop_memory(job: dict, store, providers) -> dict:
    shop_id = job["payload"]["shop_id"]
    shop = _one(store, "shops", id=shop_id)
    assets = sorted(store.select("assets", shop_id=shop_id), key=lambda a: a.get("created_at") or "")
    photos, videos = [], []
    for a in assets:
        try:
            if a["kind"] == "photo" and len(photos) < MAX_PHOTOS:
                photos.append((a["id"], _shrink_photo(storage.fetch_to_local(a["storage_key"]).read_bytes())))
            elif a["kind"] == "video" and len(videos) < MAX_VIDEOS:
                videos.append((a["id"], _shrink_video(storage.fetch_to_local(a["storage_key"]))))
        except Exception as exc:  # noqa: BLE001 - one bad upload should not stop the memory
            print(f"[shop_memory] skipped asset {a['id']}: {exc}")
    if not photos and not videos:
        raise ValueError("no photos or videos uploaded yet")
    notes = [v["summary"] for v in store.select("voice_notes", shop_id=shop_id, confirmed=True) if v.get("summary")]
    memory, _ = tasks.shop_memory(providers, shop, photos, videos, "\n".join(notes))
    memory["updated_at"] = _now()
    store.update("shops", {"id": shop_id}, {"memory": memory})
    return {"summary_line": memory.get("summary_line"), "photos": len(photos), "videos": len(videos)}


# ----------------------------------------------------------------------------- ideas_generate

def week_start_of(d: Optional[str] = None) -> str:
    day = date.fromisoformat(d) if d else date.today()
    return (day - timedelta(days=day.weekday())).isoformat()


def handle_ideas_generate(job: dict, store, providers) -> dict:
    payload = job["payload"]
    shop_id = payload["shop_id"]
    week = payload.get("week_start") or week_start_of()
    shop = _one(store, "shops", id=shop_id)
    four_weeks_ago = (date.fromisoformat(week) - timedelta(days=28)).isoformat()
    previous = store.select("ideas", shop_id=shop_id)
    recent = [i["title"] for i in previous if str(i.get("week_start", "")) >= four_weeks_ago]

    data, _ = tasks.weekly_ideas(providers, shop, week, recent)
    photos = [a["id"] for a in store.select("assets", shop_id=shop_id, kind="photo")]
    created = []
    for i, idea in enumerate(data["posts"]):
        product = idea.get("product_asset_id")
        if product not in photos:
            product = photos[i % len(photos)] if photos else None
        row = store.insert("ideas", {
            "shop_id": shop_id, "week_start": week, "kind": "post", "title": idea["title"],
            "brief": idea.get("brief"), "festival_id": idea.get("festival_id"),
            "offer_suggestion": idea.get("offer_suggestion"),
            "payload": {"product_asset_id": product, "background_idea": idea.get("background_idea"),
                        "headline": idea.get("headline")}})
        created.append(row["id"])
    for idea in data["reels"]:
        row = store.insert("ideas", {
            "shop_id": shop_id, "week_start": week, "kind": "reel", "title": idea["title"],
            "brief": idea.get("brief"), "festival_id": idea.get("festival_id"),
            "template_id": idea.get("template_id"), "offer_suggestion": idea.get("offer_suggestion"),
            "payload": {"scenes": idea.get("scenes") or []}})
        created.append(row["id"])
    return {"week_start": week, "ideas": created, "posts": len(data["posts"]), "reels": len(data["reels"]),
            "festivals": data["festivals"]}


# ----------------------------------------------------------------------------- post_generate

def background_prompt(shop: dict, post: dict, idea: Optional[dict]) -> str:
    mem = shop.get("memory") or {}
    products = mem.get("products") or [{}]
    template = tasks.prompt_section("background", "Post background")
    return tasks.fill(
        template, style=", ".join(mem.get("style") or ["clean, premium"]),
        product_type=products[0].get("type") or shop.get("category") or "product",
        category=shop.get("category") or "local",
        background_idea=post.get("background_prompt") or ((idea or {}).get("payload") or {}).get("background_idea")
        or mem.get("interior") or "a softly lit shop corner",
        product_colours=", ".join(products[0].get("colours") or mem.get("colours") or ["its own colours"]),
        product_position="lower middle")


def handle_post_generate(job: dict, store, providers) -> dict:
    from render.post import make_post

    post_id = job["payload"]["post_id"]
    post = _one(store, "posts", id=post_id)
    shop_id = post["shop_id"]
    shop = _one(store, "shops", id=shop_id)
    idea = store.select("ideas", id=post["idea_id"])[0] if post.get("idea_id") else None
    if not post.get("product_asset_id"):
        raise ValueError("post has no product photo")
    store.update("posts", {"id": post_id}, {"status": "generating"})
    try:
        product, _ = _asset_bytes(store, shop_id, post["product_asset_id"])
        text = post.get("text") or {}
        headline = text.get("headline") or ((idea or {}).get("payload") or {}).get("headline") or shop.get("name", "")
        offer = text.get("offer") if text.get("owner_confirmed_offer") else None     # golden rule 3
        logo = None
        if (logo_id := (shop.get("brand") or {}).get("logo_asset_id")):
            try:
                logo, _ = _asset_bytes(store, shop_id, logo_id)
            except Exception:  # noqa: BLE001
                logo = None
        prompt = background_prompt(shop, post, idea)
        result = make_post(product, prompt, headline, providers, offer=offer, logo=logo)

        cutout_id = save_asset(store, shop_id, result["cutout"], "png", "cutout")
        bg_id = save_asset(store, shop_id, result["background"], "png", "background")
        final_id = save_asset(store, shop_id, result["post"], "png", "post_render", width=1080, height=1350)

        item = {"headline": headline, "product": ((shop.get("memory") or {}).get("products") or [{}])[0].get("type"),
                "idea": (idea or {}).get("title")}
        cap, _ = tasks.caption(providers, shop, item, confirmed_offer=offer)
    except Exception:
        store.update("posts", {"id": post_id}, {"status": "failed"})
        raise
    store.update("posts", {"id": post_id}, {
        "cutout_asset_id": cutout_id, "background_asset_id": bg_id, "final_asset_id": final_id,
        "background_prompt": post.get("background_prompt") or prompt, "caption": cap["caption"],
        "hashtags": cap["hashtags"], "status": "ready"})
    return {"final_asset_id": final_id, "cutout_ok": result.get("cutout_ok"), "caption": cap["caption"]}


# ----------------------------------------------------------------------------- reel_plan

def handle_reel_plan(job: dict, store, providers) -> dict:
    reel_id = job["payload"]["reel_id"]
    reel = _one(store, "reels", id=reel_id)
    shop_id = reel["shop_id"]
    shop = _one(store, "shops", id=shop_id)
    idea = store.select("ideas", id=reel["idea_id"])[0] if reel.get("idea_id") else {
        "title": reel.get("title") or "Shop reel", "brief": "Show the shop and its best products", "payload": {}}
    template = next((t for t in tasks.active_templates() if t["id"] == idea.get("template_id")), None)
    uploads = {"photos": [a["id"] for a in store.select("assets", shop_id=shop_id, kind="photo")],
               "videos": [a["id"] for a in store.select("assets", shop_id=shop_id, kind="video")]}
    store.update("reels", {"id": reel_id}, {"status": "planning"})
    try:
        idea_in = {k: idea.get(k) for k in ("title", "brief", "festival_id", "template_id")}
        idea_in["draft_scenes"] = (idea.get("payload") or {}).get("scenes") or []
        script, _ = tasks.reel_script(providers, shop, idea_in, template=template, uploads=uploads)
        if not script["scenes"]:
            raise ValueError("no usable scenes: upload a few photos or videos first")
    except Exception:
        store.update("reels", {"id": reel_id}, {"status": "failed"})
        raise
    from render.styles import choose_style, normalise, suggest_style

    old = reel.get("spec") or {}
    spec = ReelSpec(id=reel_id, shop_id=shop_id, title=script["title"], idea_id=reel.get("idea_id"),
                    festival_id=idea.get("festival_id"), template_id=idea.get("template_id"),
                    language=shop.get("language") or "hinglish", version=int(old.get("version") or 0) + 1,
                    scenes=script["scenes"])
    if old.get("music"):
        spec.music = spec.music.model_validate(old["music"])
    # The AI's style pick if valid, else Shardul's rule-based suggestion (render/styles.py).
    spec = choose_style(spec, script.get("text_style"), shop.get("category") or "")
    reason = script.get("style_reason") if normalise(script.get("text_style")) == spec.text_style \
        else suggest_style(spec, shop.get("category") or "")[1]
    store.update("reels", {"id": reel_id}, {"spec": spec.model_dump(mode="json"), "title": spec.title,
                                             "version": spec.version, "status": "draft", "updated_at": _now()})
    return {"title": spec.title, "scenes": len(spec.scenes), "text_style": spec.text_style, "style_reason": reason,
            "ai_shots": sum(1 for s in spec.scenes if s.type == "ai_shot")}


HANDLERS = {
    "shop_memory": handle_shop_memory,
    "ideas_generate": handle_ideas_generate,
    "post_generate": handle_post_generate,
    "reel_plan": handle_reel_plan,
}
