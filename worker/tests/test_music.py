"""Music suggestions and the voice + music mix. Mock mode; the 'song' is a test tone made by FFmpeg."""
import json
import re

import pytest

import config
import storage
from models import ReelSpec
from providers import Providers
from providers.mock import MockImage, MockSTT, MockText, MockTTS, MockVideo
from render import music as music_mod
from render.ffmpeg import run


def spec(**kw):
    base = {"id": "r", "shop_id": "s", "scenes": [{"id": "s1", "type": "photo_zoom", "duration_s": 2.0}]}
    base.update(kw)
    return ReelSpec.model_validate(base)


def test_mood_rules():
    assert music_mod.mood_for(spec(title="Diwali collection"))[0] == "festive"
    assert music_mod.mood_for(spec(title="Dhanteras puja special"))[0] == "devotional"
    assert music_mod.mood_for(spec(), "Jewellers")[0] == "calm"
    assert music_mod.mood_for(spec(), template_mood="soft lo-fi")[0] == "lofi"
    assert music_mod.mood_for(spec())[0] == "upbeat"


def test_suggestions_rank_by_mood(monkeypatch):
    tracks = [{"id": "a", "mood": "calm", "duration_s": 60, "energy": 2},
              {"id": "b", "mood": "festive", "duration_s": 60, "energy": 4},
              {"id": "c", "mood": "festive", "duration_s": 5, "energy": 5}]
    monkeypatch.setattr(music_mod, "library", lambda: tracks)
    picks = music_mod.suggest_tracks(spec(title="Diwali"))
    assert [p["id"] for p in picks][:2] == ["b", "c"]
    chosen = music_mod.choose_music(spec(title="Diwali"))
    assert chosen.music.track == "b" and chosen.music.mood == "festive"


def test_mix_runs_with_voice_volume_and_music(tmp_path, monkeypatch):
    for mod in (config, storage):
        monkeypatch.setattr(mod, "LOCAL_MEDIA_DIR", tmp_path)
    import render.text_overlay as to
    monkeypatch.setattr(to, "LOCAL_MEDIA_DIR", tmp_path)
    song = tmp_path / "song.wav"     # a loud test tone stands in for a track
    run(["-y", "-f", "lavfi", "-i", "sine=f=330:d=8:sample_rate=44100,volume=4", "-ac", "2", str(song)])
    from PIL import Image
    import io
    buf = io.BytesIO(); Image.new("RGB", (360, 640), (40, 90, 120)).save(buf, format="PNG")
    photo = storage.save_upload("s", buf.getvalue(), "png")
    sp = spec(scenes=[{"id": "s1", "type": "photo_zoom", "duration_s": 2.5, "voice": {"line": "Aaj hi aaiye"},
                       "source": {"asset_id": photo}}],
              music={"track": str(song), "volume": 0.18, "start_s": 1.0}, voice={"volume": 1.3})
    from render.reel import render_reel
    p = Providers(text=MockText(), image=MockImage(), video=MockVideo(), stt=MockSTT(), tts=MockTTS())
    sp, final, _ = render_reel(sp, p)
    log = run(["-i", str(storage.asset_path("s", final)), "-af", "loudnorm=print_format=json", "-f", "null", "-"])
    lufs = float(re.search(r'"input_i"\s*:\s*"(-?[\d.]+)"', log).group(1))
    assert -40 < lufs < -18, lufs          # the loud tone was matched down to a quiet bed under the voice


def test_finish_plan_sets_style_music_and_ig_songs():
    from render.plan import finish_plan
    out = finish_plan(spec(title="Diwali collection"), "boutique", {"music_mood": "festive dhol"},
                      ai_style=None, ai_mood=None,
                      instagram_audio=[{"song": "Some Diwali song", "why": "trending this week"}, "Another song", 5])
    assert out.text_style == "festive" and out.music.mood == "festive"
    assert [s["song"] for s in out.music.instagram_audio] == ["Some Diwali song", "Another song"]
    assert out.music.instagram_audio[0]["search"] == "Some Diwali song"


def test_finish_plan_adds_ai_video_with_the_product_on_top():
    from render.plan import add_ai_video
    sp = spec(scenes=[{"id": f"s{i}", "type": "photo_zoom", "duration_s": 3.0, "source": {"asset_id": f"p{i}"},
                       "text": {"content": "x"}} for i in range(1, 5)], festival_id="diwali")
    out = add_ai_video(sp, "Blouse boutique", target=2)
    ai = [s for s in out.scenes if s.type == "ai_shot"]
    assert [s.id for s in ai] == ["s1", "s4"]                  # the hook and the last scene
    assert ai[0].source.product_asset_id == "p1" and ai[0].source.product_motion == "rise"
    assert "diya" in ai[0].source.ai_prompt and ai[0].text.position == "top"
    assert add_ai_video(out, target=2) == out                  # already has 2: unchanged
