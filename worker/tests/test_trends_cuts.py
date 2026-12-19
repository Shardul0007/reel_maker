"""Trends, close-up cuts and the Google TTS prompt, all free (no network)."""
from providers import Providers
from providers.base import ProviderResult
from providers.mock import MockImage, MockSTT, MockText, MockTTS, MockVideo
from render import qa, trends
from render.scene import _detail_cuts
from render.story import GAME_FALLBACK, plan_story
from render.voice import director_prompt

TREND = {"id": "t3", "name": "Aura Loss Meter", "kind": "format", "what_it_is": "an aura meter drops on a mishap",
         "why_it_spreads": "relatable", "recipe": {"hook": "the meter in the first second", "shot_seconds": 2,
                                                   "sound": "a trending audio"},
         "fits": ["boutique"], "example_hook": "-500 aura", "caution": "keep it light"}
MATCH = {"id": "t8", "name": "India vs SL T20I", "kind": "event", "when": "22 Dec", "what_it_is": "the match",
         "why_it_spreads": "everyone watches", "recipe": {}, "fits": ["any"], "example_hook": "Match day look?"}


def test_rank_puts_fitting_trends_first_and_mixes_kinds():
    ts = [dict(TREND), dict(MATCH), {**TREND, "id": "x", "name": "Cafe latte art", "fits": ["cafe"]},
          {**TREND, "id": "y", "name": "Two", "kind": "format"}, {**TREND, "id": "z", "name": "Three", "kind": "format"}]
    names = [t["name"] for t in trends.rank_trends(ts, {"category": "Blouse boutique"})]
    assert "Cafe latte art" not in names and "India vs SL T20I" in names
    assert sum(1 for t in ts if t["name"] in names and t["kind"] == "format") <= 2


def test_fetch_trends_without_key_uses_builtin(monkeypatch, tmp_path):
    monkeypatch.setattr(trends, "LOCAL_MEDIA_DIR", tmp_path)
    monkeypatch.setattr(trends, "has_key", lambda name: False)
    got, costs = trends.fetch_trends("Paschim Vihar")
    assert got and costs == [] and all("recipe" in t for t in got)


def test_trend_and_moment_reach_the_story_prompt():
    seen = []

    class Text(MockText):
        def generate_json(self, task, prompt, schema, images=None, videos=None):
            seen.append(prompt)
            return ProviderResult(data=dict(GAME_FALLBACK, format="story"), cost_inr=0, model="m")
    p = Providers(text=Text(), image=MockImage(), video=MockVideo(), stt=MockSTT(), tts=MockTTS())
    story, _ = plan_story(p, {"name": "Gupta Boutique"}, "match day blouse", trend=TREND, moment=MATCH, critic=False)
    assert "Aura Loss Meter" in seen[0] and "India vs SL T20I" in seen[0] and "Copy the mechanic" in seen[0]
    assert story["trend"] == "Aura Loss Meter" and story["moment"] == "India vs SL T20I"
    assert story["trend_sound"] == "a trending audio"
    plain = []

    class Plain(Text):
        def generate_json(self, task, prompt, schema, images=None, videos=None):
            plain.append(prompt)
            return super().generate_json(task, prompt, schema, images, videos)
    plan_story(Providers(text=Plain(), image=MockImage(), video=MockVideo(), stt=MockSTT(), tts=MockTTS()),
               {"name": "x"}, "t", critic=False)
    assert "Ride a current trend" not in plain[0] and "NEW MISSION" not in plain[0]


def test_detail_cuts_crop_inside_the_frame():
    cuts, crops = _detail_cuts([[0.1, 0.3, 0.4, 0.7], [0.6, 0.0, 0.95, 1.0]], 1080, 1920, 4.0)
    assert cuts == [1.52, 2.76] and len(crops) == 2
    for c in crops:
        w, h, x, y = (int(v) for v in c.split(",")[0][5:].split(":"))
        assert 0.55 * 1080 - 2 <= w <= 0.9 * 1080 and x >= 0 and y >= 0 and x + w <= 1080 and y + h <= 1920
    assert _detail_cuts([[0.1, 0.1, 0.5, 0.5]], 1080, 1920, 2.0) == ([], [])     # too short to cut
    assert len(_detail_cuts([[0.1, 0.1, 0.5, 0.5], [0.5, 0.5, 0.9, 0.9]], 1080, 1920, 3.0)[0]) == 1


def test_qa_boxes_are_cleaned():
    assert qa._boxes([{"box_2d": [100, 200, 600, 800]}, {"box_2d": [0, 0, 10, 10]}, {"what": "x"}]) == \
        [[0.1, 0.2, 0.6, 0.8]]


def test_google_tts_prompt_puts_words_only_in_the_transcript():
    p = director_prompt("Tension mat lo!", "Meera Didi", "warm")
    assert p.rstrip().endswith("## TRANSCRIPT:\nTension mat lo!") and "Style: warm" in p
