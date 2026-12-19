"""Game layer, cast with their own voices, the critic pass and the still check, all in mock mode (free)."""
import io

import config
import storage
from PIL import Image
from providers import Providers
from providers.mock import MockImage, MockSTT, MockText, MockTTS, MockVideo
from render import game, qa
from render.cast import FALLBACK as CAST, make_cast
from render.reel import render_reel
from render.scene import speaker_voice
from render.story import GAME_FALLBACK, critique_story, plan_story, story_to_spec

OBJ = ["Blouse dhoondo", "Fitting karao"]


def _mock(tmp_path, monkeypatch):
    for mod in (config, storage):
        monkeypatch.setattr(mod, "LOCAL_MEDIA_DIR", tmp_path)
    import render.text_overlay as to
    monkeypatch.setattr(to, "LOCAL_MEDIA_DIR", tmp_path)
    return Providers(text=MockText(), image=MockImage(), video=MockVideo(), stt=MockSTT(), tts=MockTTS())


def test_game_overlays_and_sounds():
    ass = game.game_ass({"mission": {"title": "Farewell Look", "objectives": OBJ}, "xp": "+100 drip"}, 1080, 1920, 3.0)
    assert "NEW MISSION" in ass and "FAREWELL LOOK" in ass and "Blouse dhoondo" in ass and "+100 DRIP" in ass
    done = game.game_ass({"complete": {"title": "Farewell Look", "objectives": OBJ}}, 1080, 1920, 3.0, talking=True)
    assert "MISSION COMPLETE" in done
    assert game.suppresses_text({"complete": {"title": "x"}}) and not game.suppresses_text({"xp": "+1"})
    kinds = [k for _, k in game.cues({"intro": {"name": "Meera"}, "xp": "+1", "complete": {"title": "x"}}, 3.0, False)]
    assert {"shutter", "coin", "fanfare"} <= set(kinds) and len(kinds) <= 4
    assert "tpad=start_duration" in game.freeze_chain({"intro": {"name": "M"}}, talking=False)
    assert game.freeze_chain({"intro": {"name": "M"}}, talking=True) == ""   # lip-synced shots keep moving
    for banned in ("Wasted", "Mission Passed", "GTA", "Roblox"):           # genre words only, never a game's own
        assert banned not in ass + done


def test_cast_gets_own_voices_and_portraits(tmp_path, monkeypatch):
    p = _mock(tmp_path, monkeypatch)
    cast, costs = make_cast(p, "s", {"name": "Gupta Boutique", "category": "boutique", "area": "Paschim Vihar"})
    assert [m["name"] for m in cast] == [m["name"] for m in CAST]
    assert len({m["voice"] for m in cast}) == 3 and all(m["image_asset_id"] for m in cast)
    assert len(costs) == 4                                                 # one design call + three portraits


def test_game_story_maps_cast_speakers_and_game(tmp_path, monkeypatch):
    p = _mock(tmp_path, monkeypatch)
    story, results = plan_story(p, {"name": "Gupta Boutique"}, "Farewell blouses", fmt="game")
    assert story["title"] == GAME_FALLBACK["title"] and story["format"] == "game"
    cast = [{"id": "c1", "name": "Riya", "voice": "Despina", "role": "college girl"}]
    brand = {"name": "Meera Didi", "voice": "Aoede", "role": "helper"}
    buf = io.BytesIO(); Image.new("RGB", (400, 500), (120, 20, 40)).save(buf, format="PNG")
    prod = storage.save_upload("s", buf.getvalue(), "png")
    spec = story_to_spec(story, "s", [prod], brand="Gupta Boutique", cast=cast, character=brand,
                         interior_asset_id="int1", logo_asset_id=None)
    s1, s2, _, s4 = spec.scenes
    assert s1.game["mission"]["title"] == "Farewell Look" and s1.source.cast_ids == ["c1"]
    assert s1.voice.speaker == "c1" and speaker_voice(s1, spec)[0] == "Despina"
    assert s2.voice.speaker == "brand" and speaker_voice(s2, spec)[0] == "Aoede" and s2.source.in_shop
    assert spec.scenes[2].voice.speaker == "narrator" and speaker_voice(spec.scenes[2], spec)[0] is None
    assert s4.game["complete"]["objectives"] == s1.game["mission"]["objectives"]


def test_game_reel_renders_with_logo(tmp_path, monkeypatch):
    p = _mock(tmp_path, monkeypatch)
    story = GAME_FALLBACK
    buf = io.BytesIO(); Image.new("RGB", (400, 500), (120, 20, 40)).save(buf, format="PNG")
    prod = storage.save_upload("s", buf.getvalue(), "png")
    logo = storage.save_upload("s", buf.getvalue(), "png")
    spec = story_to_spec(story, "s", [prod], brand="Gupta Boutique", logo_asset_id=logo, animate="key")
    spec.quality = "preview"                     # stills only, the cheapest stage
    spec, final, report = render_reel(spec, p)
    assert storage.asset_path("s", final).exists() and all(s.render.status == "ready" for s in spec.scenes)


def test_critic_and_still_check_are_free_in_mock_mode():
    p = Providers(text=MockText(), image=MockImage(), video=MockVideo(), stt=MockSTT(), tts=MockTTS())
    r, review = critique_story(p, GAME_FALLBACK, {"name": "x"}, "t")
    assert review["score"] is None
    costs = []
    assert qa.check_still(p, b"png", "a boutique", costs) == {"ok": True, "problems": [], "details": []} and costs == []


def test_weak_script_is_rewritten_by_the_mediator_once():
    from providers.base import ProviderResult
    calls = []

    class Text(MockText):
        def generate_json(self, task, prompt, schema, images=None, videos=None):
            calls.append((task, prompt))
            if task == "story_critic":
                return ProviderResult(data={"score": 4, "problems": ["calm hook"]}, cost_inr=0.01, model="critic")
            title = "Second" if "calm hook" in prompt else "First"
            return ProviderResult(data=dict(GAME_FALLBACK, title=title), cost_inr=0.01, model="writer")
    p = Providers(text=Text(), image=MockImage(), video=MockVideo(), stt=MockSTT(), tts=MockTTS())
    story, results = plan_story(p, {"name": "x"}, "t", fmt="game")
    assert story["title"] == "Second" and story["review"] == {"score": 4, "problems": ["calm hook"], "rewritten": True}
    assert [c[0] for c in calls] == ["story_mediator", "story_critic", "story_mediator"] and len(results) == 3
    assert story["shots"][0]["game"]["mission"]       # the rewrite keeps the game cards (the mediator writes it)
