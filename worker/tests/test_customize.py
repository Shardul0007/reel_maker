"""Per-scene look overrides, copy-style, AI-edit fields and music options. Mock mode, no paid calls."""
import json

import pytest

from config import REPO_ROOT
from models import (EDIT_FIELD_HELP, DEMO_EDIT_FIELDS, ReelSpec, SceneChange, SmartEditPatch, apply_patch,
                    copy_text_style)
from render.captions import build_ass, customise, look_for
from render.hashing import scene_hash
from render.scene import voice_language


def spec():
    return ReelSpec.model_validate({"id": "r", "shop_id": "s", "language": "hinglish", "scenes": [
        {"id": "s1", "type": "photo_zoom", "text": {"content": "इस *दिवाली*", "font": "rozha", "color": "#FFD86B",
                                                    "x": 0.5, "y": 0.3, "angle": 5, "scale": 1.3}},
        {"id": "s2", "type": "photo_zoom", "text": {"content": "आज ही आइए"}},
        {"id": "s3", "type": "photo_zoom", "text": {"content": "Paschim Vihar"}}]})


def test_overrides_reach_the_ass():
    s = spec().scene("s1").text
    ass = build_ass(s.content, 1080, 1920, 2.0, s.size, s.position, "pop", over=s.look())
    assert "Style: Main,Rozha One," in ass and "&H006BD8FF" in ass          # font and colour (ASS is BGR)
    assert "\\pos(540," in ass and "\\frz-5.0" in ass                         # dragged x and tilt
    assert customise(look_for("pop"), {"animation": "none"}).anim == "none"


def test_copy_style_copies_look_not_words():
    new = copy_text_style(spec(), "s1", ["s2", "s3"])
    for sid in ("s2", "s3"):
        t = new.scene(sid).text
        assert (t.font, t.color, t.x, t.angle, t.scale) == ("rozha", "#FFD86B", 0.5, 5, 1.3)
    assert new.scene("s2").text.content == "आज ही आइए"
    assert scene_hash(new.scene("s2"), new) != scene_hash(spec().scene("s2"), spec())   # re-renders


def test_ai_edit_can_change_look_and_language_and_resets_voice():
    s = spec()
    s.scenes[1].voice.line, s.scenes[1].voice.audio_asset_id = "Aaj hi aaiye", "old"
    patch = SmartEditPatch(scene_id="s2", changes=[
        SceneChange(field="text.color", value="#E53935"), SceneChange(field="text.y", value=0.7),
        SceneChange(field="voice.language", value="ta-IN"), SceneChange(field="text.font", value=None)])
    new = apply_patch(s, patch)
    assert new.scene("s2").text.color == "#E53935" and new.scene("s2").voice.audio_asset_id is None
    assert voice_language(new.scene("s2"), new) == "ta-IN" and voice_language(new.scene("s1"), new) == "hi-IN"
    with pytest.raises(Exception):                                           # out of range is rejected
        apply_patch(s, SmartEditPatch(scene_id="s2", changes=[SceneChange(field="text.x", value=3)]))
    assert set(EDIT_FIELD_HELP) == DEMO_EDIT_FIELDS


def test_app_catalogue_matches_the_model():
    c = json.loads((REPO_ROOT / "data" / "customize.json").read_text(encoding="utf-8"))
    from render.captions import FONT_NAMES
    assert {f["id"] for f in c["fonts"]} == set(FONT_NAMES)
    assert {a["id"] for a in c["animations"]} == {"pop", "fade", "words", "none"}
    assert all(t["field"] in DEMO_EDIT_FIELDS for t in c["color_targets"])


def test_copy_style_job(tmp_path, monkeypatch):
    import config, storage
    from jobs import LocalStore, run_pending
    from providers import Providers
    from providers.mock import MockImage, MockSTT, MockText, MockTTS, MockVideo
    import render.text_overlay as to
    for mod in (config, storage, to):
        monkeypatch.setattr(mod, "LOCAL_MEDIA_DIR", tmp_path)
    from PIL import Image
    import io
    buf = io.BytesIO(); Image.new("RGB", (360, 640), (120, 30, 60)).save(buf, format="PNG")
    photo = storage.save_upload("s", buf.getvalue(), "png")
    sp = spec()
    for sc in sp.scenes:
        sc.source.asset_id = photo
    store = LocalStore(tmp_path / ".db")
    store.insert("reels", {"id": "r", "shop_id": "s", "spec": sp.model_dump(mode="json")})
    store.insert("jobs", {"type": "reel_render", "shop_id": "s", "status": "queued", "attempts": 0,
                          "payload": {"reel_id": "r", "copy_style": {"from": "s1", "to": ["s3"]}}})
    p = Providers(text=MockText(), image=MockImage(), video=MockVideo(), stt=MockSTT(), tts=MockTTS())
    job = run_pending(store, p)[0]
    assert job["status"] == "done", job.get("error")
    saved = ReelSpec.model_validate(store.select("reels", id="r")[0]["spec"])
    assert saved.scene("s3").text.font == "rozha" and saved.scene("s2").text.font is None


def test_every_indian_script_has_its_baloo_font():
    from render.captions import script_font
    samples = {"এই": "Baloo Da 2", "ਇਸ": "Baloo Paaji 2", "આ": "Baloo Bhai 2", "ଏହି": "Baloo Bhaina 2",
               "இந்த": "Baloo Thambi 2", "ఈ": "Baloo Tammudu 2", "ಈ": "Baloo Tamma 2", "ഈ": "Baloo Chettan 2"}
    for text, family in samples.items():
        assert (script_font(text) or "").startswith(family), text
    assert script_font("इस दिवाली") is None          # Devanagari and Latin use Baloo 2 itself
