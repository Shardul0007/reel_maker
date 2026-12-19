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
    assert story["title"] == FALLBACK["title"]   # mock text has no story: the built-in one is used
    buf = io.BytesIO(); Image.new("RGB", (400, 500), (120, 20, 40)).save(buf, format="PNG")
    prod = storage.save_upload("s", buf.getvalue(), "png")
    spec = story_to_spec(story, "s", [prod], brand="Gupta Boutique")
    assert all(s.type == "ai_shot" and s.source.ai_motion for s in spec.scenes)
    staged = [s for s in spec.scenes if s.source.product_mode == "staged"]
    assert len(staged) == 4 and all(s.source.product_asset_id == prod for s in staged)
    assert spec.scenes[0].text.style == "poster"
    spec, final, report = render_reel(spec, p)
    assert storage.asset_path("s", final).exists() and len(report.rendered) == 5
    moving = [s for s in spec.scenes if not s.source.ai_use_still]          # hook and reveal get paid video
    assert moving and all(s.source.ai_clip_asset_id for s in moving)
    assert all(s.source.ai_still_asset_id for s in spec.scenes)


def test_ai_music_prompt_and_no_key(monkeypatch):
    from render import ai_music
    from models import ReelSpec
    spec = ReelSpec.model_validate({"id": "r", "shop_id": "s", "music": {"mood": "festive"},
                                    "scenes": [{"id": "s1", "type": "photo_zoom"}]})
    prompt = ai_music.music_prompt(spec, "Diwali blouse transformation")
    assert "dhol" in prompt and "no vocals" in prompt and "Diwali blouse" in prompt
    monkeypatch.setattr(ai_music, "has_key", lambda name: False)
    assert ai_music.add_ai_music(spec).music.track is None          # mock mode: no music, no error


def test_character_and_voice_tags_flow_into_the_spec():
    from render.story import FALLBACK, story_to_spec
    from render.voice import spoken_text
    char = {"name": "Meera Didi", "description": "x", "image_asset_id": "c1"}
    spec = story_to_spec(FALLBACK, "s", ["p1"], character=char)
    assert spec.character["name"] == "Meera Didi"
    assert [s.id for s in spec.scenes if s.source.with_character] == ["s2", "s5"]
    assert spec.scenes[0].voice.style == "frustrated, dramatic"
    assert spoken_text(spec.scenes[1].voice.line) == "Arre! Ye dekho!"           # tags never reach captions
    assert spoken_text("[sighs] Diwali aa gayi... [frustrated] kuch nahi?") == "Diwali aa gayi... kuch nahi?"


def test_mock_character_runs_without_keys(tmp_path, monkeypatch):
    import config, storage
    for mod in (config, storage):
        monkeypatch.setattr(mod, "LOCAL_MEDIA_DIR", tmp_path)
    from providers import Providers
    from providers.mock import MockImage, MockSTT, MockText, MockTTS, MockVideo
    from render.character import make_character
    p = Providers(text=MockText(), image=MockImage(), video=MockVideo(), stt=MockSTT(), tts=MockTTS())
    char, costs = make_character(p, "s", {"name": "Gupta Boutique", "category": "boutique"})
    assert char["name"] and storage.asset_path("s", char["image_asset_id"]).exists()


def test_lip_sync_only_for_character_lines_and_never_in_mock_mode(tmp_path, monkeypatch):
    from render.story import FALLBACK, story_to_spec
    spec = story_to_spec(FALLBACK, "s", ["p1"], character={"name": "M", "description": "x", "image_asset_id": "c"})
    assert [s.id for s in spec.scenes if s.source.lip_sync] == ["s2", "s5"]
    assert not any(s.source.lip_sync for s in story_to_spec(FALLBACK, "s", ["p1"]).scenes)   # no character
    from providers import Providers
    from providers.mock import MockImage, MockSTT, MockText, MockTTS, MockVideo
    from render import lipsync
    p = Providers(text=MockText(), image=MockImage(), video=MockVideo(), stt=MockSTT(), tts=MockTTS())
    assert not lipsync.available(p)


def _mock_providers():
    from providers import Providers
    from providers.mock import MockImage, MockSTT, MockText, MockTTS, MockVideo
    return Providers(text=MockText(), image=MockImage(), video=MockVideo(), stt=MockSTT(), tts=MockTTS())


def test_video_only_on_hook_reveal_and_talking_shots():
    from render.story import FALLBACK, story_to_spec
    char = {"name": "M", "description": "x", "image_asset_id": "c"}
    roles = {s["role"] for s in FALLBACK["shots"]}
    assert {"hook", "reveal"} <= roles
    spec = story_to_spec(FALLBACK, "s", ["p1"], character=char)
    video = [s.id for s in spec.scenes if not s.source.ai_use_still]
    assert video == ["s1", "s2", "s3", "s5"]                 # proof (s4) is a still with zoom
    assert all(not s.source.ai_use_still for s in story_to_spec(FALLBACK, "s", ["p1"], animate="all").scenes)


def test_preview_pays_for_no_video_and_final_remakes_draft_clips(tmp_path, monkeypatch):
    import config, storage
    for mod in (config, storage):
        monkeypatch.setattr(mod, "LOCAL_MEDIA_DIR", tmp_path)
    from render.reel import render_reel
    from render.story import FALLBACK, story_to_spec
    p = _mock_providers()
    calls = []
    real = p.video.image_to_video
    p.video.resolution = "768P"
    def spy(image, prompt, duration_s=5.0):
        calls.append(p.video.resolution)
        return real(image, prompt, duration_s=duration_s)
    p.video.image_to_video = spy
    spec = story_to_spec(FALLBACK, "s", [], voice=False)
    spec.quality = "preview"
    spec, _, _ = render_reel(spec, p)
    assert calls == [] and all(s.source.ai_still_asset_id for s in spec.scenes)
    spec.quality = "draft"
    spec, _, _ = render_reel(spec, p)
    assert calls == ["480P"] * 2 and p.video.resolution == "768P"        # only the hook and the reveal move
    drafts = {s.id: s.source.ai_clip_asset_id for s in spec.scenes if s.source.ai_clip_asset_id}
    next(s for s in spec.scenes if s.source.ai_clip_asset_id).source.keep_draft = True
    spec.quality = "final"
    spec, _, _ = render_reel(spec, p)
    assert calls[2:] == ["768P"]                                        # the kept draft is not re-made
    assert sum(1 for s in spec.scenes if s.source.ai_clip_asset_id in drafts.values()) == 1


def test_at_most_two_talking_shots_and_the_cta_keeps_its_line():
    import copy
    from render.story import FALLBACK, story_to_spec
    story = copy.deepcopy(FALLBACK)
    for sh in story["shots"]:
        sh["character"], sh["speaker"] = True, "character"
    spec = story_to_spec(story, "s", ["p1"], character={"name": "M", "description": "x", "image_asset_id": "c"})
    assert [s.id for s in spec.scenes if s.source.lip_sync] == ["s1", "s5"]


def test_shots_blend_in_from_the_previous_shot(tmp_path, monkeypatch):
    import config, storage
    for mod in (config, storage):
        monkeypatch.setattr(mod, "LOCAL_MEDIA_DIR", tmp_path)
    from render.hashing import scene_hash
    from render.reel import render_reel
    from render.story import FALLBACK, story_to_spec
    spec = story_to_spec(FALLBACK, "s", [], voice=False)
    assert spec.scenes[0].transition == "cut" and spec.scenes[2].transition == "zoom"
    spec.quality = "preview"
    spec, final, rep = render_reel(spec, _mock_providers())
    assert storage.asset_path("s", final).exists() and len(rep.rendered) == 5
    before = scene_hash(spec.scenes[2], spec)
    spec.scenes[1].render.asset_id = "other"          # the shot before changed: this transition must re-render
    assert scene_hash(spec.scenes[2], spec) != before


def test_angle_shot_reframes_the_previous_frame(tmp_path, monkeypatch):
    import copy
    import config, storage
    for mod in (config, storage):
        monkeypatch.setattr(mod, "LOCAL_MEDIA_DIR", tmp_path)
    from render.reel import render_reel
    from render.story import FALLBACK, story_to_spec
    story = copy.deepcopy(FALLBACK)
    story["shots"][3].update(angle_of_previous=True, angle="close-up on the zari", transition_in="whip_left")
    spec = story_to_spec(story, "s", [], voice=False)
    s4 = spec.scenes[3]
    assert s4.source.angle_of == "s3" and s4.transition == "cut"
    spec.quality = "preview"
    spec, _, _ = render_reel(spec, _mock_providers())
    s3, s4 = spec.scenes[2], spec.scenes[3]
    assert s4.source.angle_from == s3.source.ai_still_asset_id and s4.source.ai_still_asset_id
    s3.source.ai_still_asset_id = None                    # the re-framed shot gets a new frame ...
    spec, _, rep = render_reel(spec, _mock_providers())
    assert spec.scenes[3].source.angle_from == spec.scenes[2].source.ai_still_asset_id   # ... so the angle follows
