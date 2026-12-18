"""Word timings for spoken captions, style suggestion and owner restyle. Mock mode, no paid calls."""
import pytest

from models import ReelSpec
from render.styles import choose_style, normalise, restyle, suggest_style
from render.words import map_timings, spread


def test_same_count_uses_sarvam_times_directly():
    timed = [{"text": "Haath", "start": 0.1, "end": 0.4}, {"text": "ki", "start": 0.45, "end": 0.6},
             {"text": "zari,", "start": 0.62, "end": 1.1}]
    assert map_timings(["Haath", "ki", "zari,"], timed) == [(0.1, 0.4), (0.45, 0.6), (0.62, 1.1)]


def test_different_spelling_and_count_maps_by_position():
    # Sarvam wrote it in Devanagari as 2 words; we show 3 Latin words. Times stay in order and in range.
    timed = [{"text": "हाथकी", "start": 0.2, "end": 0.8}, {"text": "ज़री", "start": 0.9, "end": 1.5},
             {"text": "x", "start": None, "end": None}]
    out = map_timings(["Haath", "ki", "zari"], timed)
    assert out[0][0] >= 0.2 and out[-1][1] <= 1.5
    assert all(a <= b for a, b in out) and all(out[i][0] <= out[i + 1][0] for i in range(2))


def test_no_timings_falls_back_to_spread():
    assert map_timings(["a", "b"], []) is None
    s = spread(["Haath", "ki", "zari"], 0.3, 1.5)
    assert s[0][0] == 0.3 and abs(s[-1][1] - 1.5) < 1e-9


def spec(**kw):
    base = {"id": "r", "shop_id": "s", "scenes": [{"id": "s1", "type": "photo_zoom"}, {"id": "s2", "type": "photo_zoom"}]}
    base.update(kw)
    return ReelSpec.model_validate(base)


def test_suggestion_rules_and_ai_pick():
    assert suggest_style(spec(title="Diwali collection"))[0] == "festive"
    voiced = spec(scenes=[{"id": "a", "type": "photo_zoom", "voice": {"line": "x"}},
                          {"id": "b", "type": "photo_zoom", "voice": {"line": "y"}}])
    assert suggest_style(voiced)[0] == "karaoke"
    assert suggest_style(spec(), "Jewellers")[0] == "clean"
    assert suggest_style(spec())[0] == "pop"
    assert choose_style(spec(), ai_style="Box").text_style == "box"          # the AI's valid pick wins
    assert choose_style(spec(), ai_style="neon").text_style == "pop"         # unknown -> rules
    assert normalise("bold_center") == "pop"


def test_restyle_rejects_unknown():
    assert restyle(spec(), "festive").text_style == "festive"
    with pytest.raises(ValueError):
        restyle(spec(), "comic-sans")
