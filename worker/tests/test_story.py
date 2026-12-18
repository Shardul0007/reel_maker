"""Story reels in mock mode: the mediator's story becomes AI scenes with the product staged, and renders."""
import io

import config
import storage
from PIL import Image
from providers import Providers
from providers.mock import MockImage, MockSTT, MockText, MockTTS, MockVideo
from render.reel import render_reel
from render.story import FALLBACK, plan_story, story_to_spec


def test_story_reel_renders_in_mock_mode(tmp_path, monkeypatch):
    for mod in (config, storage):
        monkeypatch.setattr(mod, "LOCAL_MEDIA_DIR", tmp_path)
    import render.text_overlay as to
    monkeypatch.setattr(to, "LOCAL_MEDIA_DIR", tmp_path)
    p = Providers(text=MockText(), image=MockImage(), video=MockVideo(), stt=MockSTT(), tts=MockTTS())
    story, _ = plan_story(p, {"name": "Gupta Boutique", "category": "boutique"}, "Diwali blouses", "diwali")
    assert story is FALLBACK                     # mock text has no story: the built-in one is used
    buf = io.BytesIO(); Image.new("RGB", (400, 500), (120, 20, 40)).save(buf, format="PNG")
    prod = storage.save_upload("s", buf.getvalue(), "png")
    spec = story_to_spec(story, "s", [prod], brand="Gupta Boutique")
    assert all(s.type == "ai_shot" and s.source.ai_motion for s in spec.scenes)
    staged = [s for s in spec.scenes if s.source.product_mode == "staged"]
    assert len(staged) == 4 and all(s.source.product_asset_id == prod for s in staged)
    assert spec.scenes[0].text.style == "poster"
    spec, final, report = render_reel(spec, p)
    assert storage.asset_path("s", final).exists() and len(report.rendered) == 5
    assert all(s.source.ai_clip_asset_id for s in spec.scenes)   # every shot got its own fresh clip


def test_ai_music_prompt_and_no_key(monkeypatch):
    from render import ai_music
    from models import ReelSpec
    spec = ReelSpec.model_validate({"id": "r", "shop_id": "s", "music": {"mood": "festive"},
                                    "scenes": [{"id": "s1", "type": "photo_zoom"}]})
    prompt = ai_music.music_prompt(spec, "Diwali blouse transformation")
    assert "dhol" in prompt and "no vocals" in prompt and "Diwali blouse" in prompt
    monkeypatch.setattr(ai_music, "has_key", lambda name: False)
    assert ai_music.add_ai_music(spec).music.track is None          # mock mode: no music, no error
