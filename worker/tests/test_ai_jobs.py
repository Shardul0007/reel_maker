"""Partner job handlers end to end in mock mode with the local store. They never call a paid API."""
import io

import pytest
from PIL import Image

import config
import storage
from ai import tasks
from jobs import LocalStore, run_pending
from models import ReelSpec, Scene
from providers import Providers
from providers.mock import MockImage, MockSTT, MockText, MockTTS, MockVideo


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LOCAL_MEDIA_DIR", tmp_path)
    monkeypatch.setattr(storage, "LOCAL_MEDIA_DIR", tmp_path)
    monkeypatch.setattr(storage, "USE_SUPABASE", False)
    import render.text_overlay as to
    monkeypatch.setattr(to, "LOCAL_MEDIA_DIR", tmp_path)
    store = LocalStore(tmp_path / ".db")
    providers = Providers(text=MockText(), image=MockImage(), video=MockVideo(), stt=MockSTT(), tts=MockTTS())
    shop = store.insert("shops", {"name": "Test Boutique", "category": "boutique", "region": "west-delhi",
                                  "area": "Paschim Vihar", "language": "hinglish", "brand": {}})
    photos = []
    for colour in ((20, 140, 140), (150, 20, 40)):
        buf = io.BytesIO()
        Image.new("RGB", (600, 750), colour).save(buf, format="JPEG")
        aid = storage.save_upload(shop["id"], buf.getvalue(), "jpg")
        store.insert("assets", {"id": aid, "shop_id": shop["id"], "kind": "photo",
                                "storage_key": storage.find_key(shop["id"], aid), "mime": "image/jpeg"})
        photos.append(aid)
    return store, providers, shop, photos


def _job(store, shop_id, type_, payload):
    return store.insert("jobs", {"shop_id": shop_id, "type": type_, "payload": payload, "status": "queued",
                                 "attempts": 0})


def test_memory_ideas_post_and_reel(env):
    store, providers, shop, photos = env
    sid = shop["id"]

    _job(store, sid, "shop_memory", {"shop_id": sid})
    _job(store, sid, "ideas_generate", {"shop_id": sid, "week_start": "2026-12-21"})
    done = run_pending(store, providers)
    assert [j["status"] for j in done] == ["done", "done"], [j.get("error") for j in done]
    memory = store.select("shops", id=sid)[0]["memory"]
    assert memory["summary_line"].startswith("Maine samjha")
    assert {p["asset_id"] for p in memory["best_photos"]} <= set(photos)
    ideas = store.select("ideas", shop_id=sid)
    assert sum(i["kind"] == "post" for i in ideas) == 5 and sum(i["kind"] == "reel" for i in ideas) == 2
    assert all(i["payload"]["product_asset_id"] in photos for i in ideas if i["kind"] == "post")

    post_idea = next(i for i in ideas if i["kind"] == "post")
    post = store.insert("posts", {"shop_id": sid, "idea_id": post_idea["id"], "product_asset_id": photos[0],
                                  "text": {"headline": "Christmas Special", "offer": "Flat 10% off",
                                           "owner_confirmed_offer": False}, "status": "draft"})
    reel_idea = next(i for i in ideas if i["kind"] == "reel")
    reel = store.insert("reels", {"shop_id": sid, "idea_id": reel_idea["id"], "spec": {}, "status": "draft"})
    _job(store, sid, "post_generate", {"post_id": post["id"]})
    _job(store, sid, "reel_plan", {"reel_id": reel["id"]})
    done = run_pending(store, providers)
    assert [j["status"] for j in done] == ["done", "done"], [j.get("error") for j in done]

    post = store.select("posts", id=post["id"])[0]
    assert post["status"] == "ready" and post["caption"] and post["hashtags"]
    final = store.select("assets", id=post["final_asset_id"])[0]
    assert final["kind"] == "post_render" and storage.fetch_to_local(final["storage_key"]).exists()

    spec = ReelSpec.model_validate(store.select("reels", id=reel["id"])[0]["spec"])
    assert 1 <= len(spec.scenes) <= 6
    assert sum(s.type == "ai_shot" for s in spec.scenes) <= 2
    for s in spec.scenes:
        if s.type == "photo_zoom":
            assert s.source.asset_id in photos


def test_clean_scenes_caps_ai_shots_and_fills_assets():
    raw = [{"id": "x", "type": "ai_shot", "source": {"ai_prompt": "lights"}, "text": {"content": "a"},
            "duration_s": 30}] * 4 + [{"id": "y", "type": "real_clip", "source": {"asset_id": "nope"},
                                       "text": {"content": "b"}, "duration_s": 1}]
    scenes = tasks.clean_scenes(raw, {"memory": {}}, {"photos": ["p1"], "videos": []})
    assert [s.type for s in scenes] == ["ai_shot", "ai_shot", "photo_zoom", "photo_zoom", "photo_zoom"]
    assert [s.id for s in scenes] == ["s1", "s2", "s3", "s4", "s5"]
    assert scenes[0].duration_s == 8 and scenes[-1].duration_s == 2
    assert scenes[2].source.asset_id == "p1"


def test_smart_edit_patch_rules():
    scene = Scene(id="s1", type="photo_zoom", source={"asset_id": "p1"})
    p = tasks.clean_patch({"changes": [{"field": "text.size", "value": "big"},
                                       {"field": "source.ai_prompt", "value": "diyas"},
                                       {"field": "delete", "value": "yes"}]},
                          scene, {"text.size", "voice.line"}, "text bada karo")
    assert [(c.field, c.value) for c in p.changes] == [("text.size", "l")]
    assert not p.needs_owner_confirmation and p.cost_estimate_inr == 0

    p = tasks.clean_patch({"changes": [{"field": "voice.line", "value": "Flat 20% off sirf aaj"}]},
                          scene, {"voice.line"}, "offer bolo")
    assert p.needs_owner_confirmation

    ai = Scene(id="s2", type="ai_shot", source={"ai_prompt": "lights"})
    p = tasks.clean_patch({"changes": [{"field": "source.ai_prompt", "value": "diyas on a table"}]},
                          ai, {"source.ai_prompt"}, "background mein diye")
    assert p.cost_estimate_inr == 21


def test_reel_plan_picks_a_known_style(env):
    store, providers, shop, photos = env
    reel = store.insert("reels", {"shop_id": shop["id"], "spec": {}, "status": "planning"})
    store.insert("jobs", {"shop_id": shop["id"], "type": "reel_plan", "payload": {"reel_id": reel["id"]},
                          "status": "queued", "attempts": 0})
    done = run_pending(store, providers)
    assert done[0]["status"] == "done", done[0].get("error")
    from render.styles import style_ids
    spec = store.select("reels", id=reel["id"])[0]["spec"]
    assert spec["text_style"] in style_ids()
    assert done[0]["result"]["text_style"] == spec["text_style"] and done[0]["result"]["style_reason"]


def test_ai_stickers_are_removed_and_owner_stickers_need_confirmation():
    assert tasks.strip_stickers("Naya | *Diwali* [[20% OFF]] collection") == "Naya | *Diwali* collection"
    raw = [{"type": "photo_zoom", "source": {}, "text": {"content": "[[Flat 50% OFF]] Sale"}, "duration_s": 3}]
    assert tasks.clean_scenes(raw, {"memory": {}}, {"photos": ["p1"]})[0].text.content == "Sale"
    scene = Scene(id="s1", type="photo_zoom", source={"asset_id": "p1"})
    p = tasks.clean_patch({"changes": [{"field": "text.content", "value": "[[NEW]] Collection"}]},
                          scene, {"text.content"}, "sticker lagao")
    assert p.needs_owner_confirmation


def test_sarvam_word_times_parses_words(monkeypatch):
    import providers.sarvam as sv

    class Resp:
        status_code = 200

        def json(self):
            return {"transcript": "aaj hi aaiye", "words": [
                {"text": "aaj", "start": 0.12, "end": 0.4}, {"text": "hi", "start": None, "end": None},
                {"text": "aaiye,", "start": 0.55, "end": 1.0}, {"text": " ", "start": 1.0, "end": 1.1}]}

    sent = {}
    monkeypatch.setattr(sv.requests, "post", lambda url, **kw: sent.update(kw) or Resp())
    r = sv.SarvamSTT().word_times(b"RIFF....WAVEfmt ")
    assert sent["data"]["timestamp_granularity"] == "word" and sent["data"]["model"] == "saaras:v4"
    assert r.data == [{"text": "aaj", "start": 0.12, "end": 0.4}, {"text": "hi", "start": None, "end": None},
                      {"text": "aaiye,", "start": 0.55, "end": 1.0}]
