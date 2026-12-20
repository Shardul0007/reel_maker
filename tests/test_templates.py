"""Milestone 4: templates T1 to T5 build valid stories from a script, plus reflection, split screen and the grid."""
import copy
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from cutcheck import no_jumps
from reelkit.director.schema import OwnerFacts, ShopSpec, Story
from reelkit.effects.panels import Panels
from reelkit.effects.product import ProductLayer
from reelkit.engine.format import PREVIEW, SAFE_BOTTOM, SAFE_LEFT, SAFE_RIGHT, SAFE_TOP
from reelkit.engine.timeline import Timeline
from reelkit import templates
from reelkit.templates import Script, TEMPLATES, build, detail_points

ROOT = Path(__file__).resolve().parents[1]
S = ROOT / "samples"
W, H = PREVIEW.size

SHOP = ShopSpec(name="Gupta Boutique", name_local="गुप्ता बुटीक", area="Paschim Vihar, Delhi",
                whatsapp="+91 90000 00000", logo="logo_test.png", brand_color="#7A1F2B")
FACTS = OwnerFacts(prices=["Zari blouse ₹2,499"], offers=["Diwali: 15% off on blouses"])

IMAGES = {
    "T1": {"worn": "character_wearing_blouse.png", "surface": "blouse_detail_zari.png"},
    "T2": {"before": "character_plain_blouse.png", "product": "blouse_mannequin.png",
           "after": "character_wearing_blouse.png"},
    "T3": {"product": "blouse_detail_zari.png"},
    "T4": {"look1": "character_wearing_blouse.png", "look2": "character_holding_blouse.png",
           "look3": "character_waving.png"},
    "T5": {"product": "blouse_mannequin.png"},
}


def script_for(tid: str) -> Script:
    """A hand-written script of the shape the Gemini writer will produce (milestone 5)."""
    t = TEMPLATES[tid]
    lines = {"worn": "Pehna toh sab ne poocha", "surface": "Haath ki zari", "detail": "Har dhaaga gold",
             "turn": "Phir aayi Gupta Boutique", "product": "Ek din mein ready", "payoff": "Star of the party",
             "detail1": "Haath ki zari", "detail2": "Har motif alag", "hero": "Aapke size mein",
             "look1": "Office", "look2": "Shaadi", "look3": "Party", "offer": "Sirf Diwali tak",
             "intro": "Ek blouse, teen look"}
    scenes = [{"slot": s.id, "caption": lines[s.id], "accents": []} for s in t.slots]
    for sc in scenes:
        if sc["slot"] == "offer":
            sc["badge"] = "15% OFF"
    chat = [{"text": "Plain blouse hai bas...", "side": "in"},
            {"text": "Gupta Boutique chal, zari wala banwa lete hain", "side": "out"}] if t.chat else []
    return Script.model_validate({"template": tid, "hook": "Didi, Diwali pe kya pehnu?", "chat": chat,
                                  "scenes": scenes, "end_title": "Aaj hi aaiye",
                                  "post_caption": "Zari blouse, banwaiye Gupta Boutique se."})


def build_for(tid: str) -> Story:
    return build(script_for(tid), SHOP, FACTS, IMAGES[tid], S)


# ------------------------------------------------------------------ templates

@pytest.mark.parametrize("tid", sorted(TEMPLATES))
def test_every_template_builds_a_valid_story_of_reel_length(tid):
    story = build_for(tid)
    assert isinstance(story, Story) and story.template == tid
    assert 10.0 <= story.total <= 15.0
    assert story.scenes[-1].kind == "end_card"
    assert story.scenes[0].captions or story.scenes[0].chat, "the hook is on screen in the first scene"
    assert all(s.transition_in.name != "cut" for s in story.scenes[1:])


@pytest.mark.parametrize("tid", sorted(TEMPLATES))
def test_every_template_renders_without_jumps(tid):
    tl = Timeline(build_for(tid), S, PREVIEW, upscale="off")
    for t in np.linspace(0.05, tl.total - 0.05, 7):
        f = tl.frame_at(float(t))
        assert f.shape == (H, W, 3) and np.isfinite(f).all()
    no_jumps(tl)


def test_hook_lands_in_the_first_three_seconds():
    for tid in TEMPLATES:
        tl = Timeline(build_for(tid), S, PREVIEW, upscale="off")
        assert tl.hook_shown_by() <= 3.0, tid


def test_t1_opens_on_a_chat_that_starts_with_the_hook():
    story = build_for("T1")
    chat = story.scenes[0].chat
    assert story.scenes[0].kind == "brand" and chat.messages[0].text == story.hook
    assert [m.side for m in chat.messages] == ["in", "in", "out"]


def test_a_missing_image_role_is_refused():
    with pytest.raises(ValueError, match="surface"):
        build(script_for("T1"), SHOP, FACTS, {"worn": "character_wearing_blouse.png"}, S)


def test_a_script_for_the_wrong_slots_is_refused():
    sc = script_for("T3").model_dump()
    sc["scenes"] = sc["scenes"][:-1]
    with pytest.raises(ValueError, match="slots"):
        build(Script.model_validate(sc), SHOP, FACTS, IMAGES["T3"], S)


def test_t5_needs_an_offer_from_the_owner():
    with pytest.raises(ValueError, match="offer"):
        build(script_for("T5"), SHOP, OwnerFacts(), IMAGES["T5"], S)


def test_a_badge_the_owner_did_not_give_is_refused():
    sc = script_for("T5").model_dump()
    for s in sc["scenes"]:
        if s["slot"] == "offer":
            s["badge"] = "40% OFF"
    with pytest.raises(ValidationError, match="40"):
        build(Script.model_validate(sc), SHOP, FACTS, IMAGES["T5"], S)


def test_captions_too_long_for_a_slot_are_refused():
    sc = script_for("T4").model_dump()
    sc["scenes"][1]["caption"] = "A very long label that cannot fit under a small card at all"
    with pytest.raises(ValueError, match="long"):
        build(Script.model_validate(sc), SHOP, FACTS, IMAGES["T4"], S)


def test_detail_points_land_on_embroidery_not_on_plain_cloth():
    import cv2
    img = cv2.cvtColor(cv2.imread(str(S / "blouse_detail_zari.png")), cv2.COLOR_BGR2RGB)
    pts = detail_points(img, 2)
    assert len(pts) == 2
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32)
    energy = cv2.blur(np.abs(cv2.Laplacian(gray, cv2.CV_32F)), (41, 41))
    h, w = gray.shape
    for x, y in pts:
        assert 0.15 <= x <= 0.85 and 0.15 <= y <= 0.85
        assert energy[int(y * h), int(x * w)] > np.percentile(energy, 70)
    assert np.hypot(pts[0][0] - pts[1][0], pts[0][1] - pts[1][1]) > 0.2      # two different places


# ------------------------------------------------------------------ reflection, split screen, grid

def _cut():
    c = np.zeros((200, 100, 4), np.float32)
    c[20:200, 20:80] = (0.8, 0.2, 0.2, 1.0)            # opaque red block whose bottom touches the sprite's bottom
    return c


def test_reflection_mirrors_the_product_below_it_and_fades():
    frame = np.zeros((H, W, 3), np.float32)
    layer = ProductLayer(_cut(), (0.5, 0.4), 0.3, enter=0.0, float_amount=0.0, shadow=0.0, reflection=0.4)
    m = layer.draw(frame, 1.0)
    bottom = int(m[1, 2] + m[1, 1] * 200)
    x = int(W / 2)
    near, far = frame[bottom + 4, x, 0], frame[bottom + int(0.25 * 0.3 * H), x, 0]
    assert 0.1 < near <= 0.8 * 0.4 + 0.02 and far < near * 0.6
    assert frame[bottom + 4, x, 1] < near                 # it is the product's own colour (red), dimmed


def test_split_screen_fills_top_and_bottom_and_enters_one_after_the_other():
    import cv2
    a = cv2.cvtColor(cv2.imread(str(S / "character_plain_blouse.png")), cv2.COLOR_BGR2RGB)
    b = cv2.cvtColor(cv2.imread(str(S / "character_wearing_blouse.png")), cv2.COLOR_BGR2RGB)
    panels = Panels([a, b], [(0.5, 0.4)] * 2, [None, None], PREVIEW)
    bg = np.zeros((H, W, 3), np.float32)
    early, done = bg.copy(), bg.copy()
    panels.draw(early, 0.15)
    panels.draw(done, 2.0)
    top, bot = done[: H // 2 - 8], done[H // 2 + 8:]
    assert (top.max(axis=2) > 0.02).mean() > 0.97 and (bot.max(axis=2) > 0.02).mean() > 0.97
    assert (early[: H // 2].max(axis=2) > 0.02).mean() > (early[H // 2:].max(axis=2) > 0.02).mean()


def test_three_cards_stay_in_the_safe_zone_and_arrive_in_order():
    import cv2
    imgs = [cv2.cvtColor(cv2.imread(str(S / n)), cv2.COLOR_BGR2RGB) for n in
            ("character_wearing_blouse.png", "character_holding_blouse.png", "character_waving.png")]
    panels = Panels(imgs, [(0.5, 0.35)] * 3, ["Office", "Shaadi", "Party"], PREVIEW)
    lit = []
    for t in (0.25, 0.5, 0.75, 2.5):
        f = np.zeros((H, W, 3), np.float32)
        panels.draw(f, t)
        lit.append(f.max(axis=2) > 0.02)
    counts = [int(m.sum()) for m in lit]
    assert counts == sorted(counts) and counts[0] > 0
    ys, xs = np.nonzero(lit[-1])
    assert xs.min() >= SAFE_LEFT * W - 6 and xs.max() <= SAFE_RIGHT * W + 6
    assert ys.min() >= SAFE_TOP * H - 6 and ys.max() <= SAFE_BOTTOM * H + 6
