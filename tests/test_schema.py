"""Milestone 1: story.json validation. A bad story must be refused before anything renders."""
import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from reelkit.director.schema import Story, load

STORY = Path(__file__).resolve().parents[1] / "stories" / "blouse_story.json"


@pytest.fixture
def raw():
    return json.loads(STORY.read_text(encoding="utf-8"))


def test_the_example_story_is_valid():
    story, base = load(STORY)
    assert story.total == pytest.approx(12.2)
    assert story.scenes[-1].kind == "end_card"
    for s in story.scenes:
        if s.image:
            assert (base / s.image).exists(), s.image


def _bad(raw, change):
    r = copy.deepcopy(raw)
    change(r)
    with pytest.raises(ValidationError) as e:
        Story.model_validate(r)
    return str(e.value)


def test_unknown_effect_is_refused(raw):
    assert "sparkle_storm" in _bad(raw, lambda r: r["scenes"][1]["effects"].append({"name": "sparkle_storm"}))


def test_wrong_effect_parameter_is_refused(raw):
    _bad(raw, lambda r: r["scenes"][1]["effects"][0]["params"].update(brightness=3))


def test_linear_or_overshooting_camera_ease_is_refused(raw):
    _bad(raw, lambda r: r["scenes"][0]["camera"].update(ease="linear"))
    _bad(raw, lambda r: r["scenes"][0]["camera"].update(ease="out_back"))


def test_too_much_zoom_is_refused(raw):
    _bad(raw, lambda r: r["scenes"][0]["camera"].update(amount=0.6))


def test_accent_word_must_be_in_the_caption(raw):
    _bad(raw, lambda r: r["scenes"][0]["captions"][0].update(accents=["Holi"]))


def test_text_the_font_cannot_draw_is_refused(raw):
    _bad(raw, lambda r: r["scenes"][0]["captions"][0].update(text="Diwali 漢字"))


def test_end_card_must_be_last(raw):
    def move(r):
        r["scenes"].insert(1, r["scenes"].pop())
    _bad(raw, move)


def test_reel_longer_than_20_seconds_is_refused(raw):
    def longer(r):
        for s in r["scenes"]:
            s["duration"] = 5.0
    _bad(raw, longer)


def test_transition_longer_than_its_scene_is_refused(raw):
    def tight(r):
        r["scenes"][1]["duration"] = 0.8
        r["scenes"][1]["transition_in"]["duration"] = 1.0
    _bad(raw, tight)


def test_extra_fields_are_refused(raw):
    _bad(raw, lambda r: r["scenes"][0].update(colour_pop=True))


def test_image_scene_needs_an_image(raw):
    _bad(raw, lambda r: r["scenes"][0].pop("image"))


def test_effect_on_a_missing_product_is_refused(raw):
    _bad(raw, lambda r: r["scenes"][2].pop("product"))


# milestone 3: owner-only amounts, chat, badges

from reelkit.director.schema import amounts


def test_amounts_are_read_in_the_usual_ways():
    assert amounts("Sirf ₹1,499 mein") == {"1499"}
    assert amounts("Rs. 999 only") == {"999"}
    assert amounts("20% off aaj") == {"20"}
    assert amounts("Flat 30 off") == {"30"}
    assert amounts("Diwali 2026 collection, 3 din") == set()


def test_words_ending_in_rs_or_inr_are_not_prices():
    assert amounts("Swarnika Jewellers, Paschim Vihar") == set()
    assert amounts("Tailors, Ladies Corners. Message us") == set()
    assert amounts("Cinra, 20 colours") == set()


def test_a_price_the_owner_did_not_give_is_refused(raw):
    msg = _bad(raw, lambda r: r["scenes"][1]["captions"][0].update(text="Haath ki zari, sirf ₹1,499"))
    assert "1499" in msg and "owner" in msg


def test_a_price_from_the_owner_is_allowed(raw):
    r = copy.deepcopy(raw)
    r["facts"] = {"prices": ["Zari blouse ₹1,499"], "offers": ["Diwali: 20% off till 2 Nov"]}
    r["scenes"][1]["captions"][0]["text"] = "Haath ki zari, sirf ₹1,499"
    r["scenes"][1]["badges"] = [{"kind": "offer", "text": "20% OFF"}]
    Story.model_validate(r)
    r["scenes"][1]["badges"] = [{"kind": "offer", "text": "25% OFF"}]
    with pytest.raises(ValidationError):
        Story.model_validate(r)


def test_amounts_in_chat_and_hook_are_checked_too(raw):
    _bad(raw, lambda r: r.update(hook="Sab kuch 50% off!"))
    def chat(r):
        r["scenes"][0]["chat"] = {"messages": [{"text": "Kitne ka hai?"}, {"text": "Bas ₹799", "side": "out"}]}
    _bad(raw, chat)
