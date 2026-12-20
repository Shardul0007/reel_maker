"""Free-form storyboards ("F"), ported from the partner's director (20 Dec 2026): the writer decides how many shots
there are (3 to 8), what each shows, the camera, cuts to closer views inside a shot, the transitions and the words. A
shot shows one of the owner's photos, or asks for a new picture made from the product photo (Nano Banana, by hand,
or a stand-in in mock mode). Everything still goes through the same checks, critic, QA and renderer."""
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from reelkit import api
from reelkit.director import checks, freeform, run
from reelkit.director.brief import Brief, ImageInfo
from reelkit.director.llm import MockLLM
from test_stage import KEY, LIVE, PHOTO, S, FakeClient

ROOT = Path(__file__).resolve().parents[1]
SHOP = {"name": "Gupta Boutique", "name_local": "गुप्ता बुटीक", "area": "Paschim Vihar, Delhi",
        "whatsapp": "+91 90000 00000"}


def brief(*photos, **kw):
    imgs = [ImageInfo(path=str(S / p), about=a) for p, a in photos]
    return Brief(shop=SHOP, product="maroon zari blouse", category="clothing", images=imgs, template="F", **kw)


ONE = ("blouse_mannequin.png", "the maroon zari blouse on a dress form")
WORN = ("character_wearing_blouse.png", "a woman wearing the blouse at a party")
DETAIL = ("blouse_detail_zari.png", "close-up detail of the zari work")


def shot(**kw):
    return {"id": "s1", "purpose": "show it", "photo": 0, "duration": 2.5, "move": "push_in"} | kw


def out(shots, **kw):
    return {"hook": "Diwali pe kya pehnu?", "shots": shots, "end_title": "Aaj hi aaiye",
            "post_caption": "Zari blouse at Gupta Boutique.", "why": "test"} | kw


def test_a_shot_shows_an_owner_photo_or_asks_for_a_new_picture_never_both():
    freeform.FreeShot.model_validate(shot())
    freeform.FreeShot.model_validate(shot(photo=None, make="a woman wearing it at a party"))
    for bad in (shot(make="also a new one"), shot(photo=None)):
        with pytest.raises(ValidationError):
            freeform.FreeShot.model_validate(bad)


def test_the_reel_length_is_kept_between_10_and_15_seconds():
    ok = [shot(id=f"s{i}", duration=2.5) for i in range(4)]              # 10 s + end card 2.4
    freeform.FreeformOutput.model_validate(out(ok))
    with pytest.raises(ValidationError, match="seconds"):
        freeform.FreeformOutput.model_validate(out([shot(id=f"s{i}", duration=4.0) for i in range(4)]))
    with pytest.raises(ValidationError, match="seconds"):
        freeform.FreeformOutput.model_validate(out([shot(id=f"s{i}", duration=1.5) for i in range(3)]))


def test_one_photo_gives_several_shots_with_cuts_inside(tmp_path):
    b = brief(ONE)
    d = run.direct(b, tmp_path, MockLLM(seed=0))
    assert d.ok, [p.line() for p in d.problems]
    image_scenes = [s for s in d.story.scenes if s.kind == "image"]
    assert len(image_scenes) >= 3 and any(s.cuts for s in image_scenes)
    assert d.story.scenes[-1].kind == "end_card" and 9.5 <= d.story.total <= 15.5
    assert checks.hook_time(d.story) <= checks.HOOK_BY


@pytest.mark.parametrize("seed", range(6))
def test_mock_storyboards_are_valid_and_vary(seed, tmp_path):
    d = run.direct(brief(ONE, WORN, DETAIL), tmp_path, MockLLM(seed=seed))
    assert d.ok, [p.line() for p in d.problems]
    assert d.story.template == "F"


def test_the_writer_prompt_lists_the_photos_and_the_free_form_rules():
    p = freeform.prompt(brief(ONE, WORN))
    assert "0: the maroon zari blouse on a dress form" in p and "1: a woman wearing" in p
    assert "make" in p and "cuts" in p and "15" in p


def test_reel_from_one_photo_in_mock_mode(tmp_path):
    r = api.render_reel(SHOP, [{"path": S / ONE[0], "about": ONE[1]}], "F", product="maroon zari blouse",
                        out_dir=tmp_path, preview=True, env={})
    assert r.ok, r.problems
    assert r.template == "F" and r.paid_calls == 0 and r.mp4.exists() and 9.5 <= r.duration <= 15.5


def test_a_new_picture_is_staged_and_paid_once_in_live_mode(tmp_path):
    fc = FakeClient()
    r = api.render_reel(SHOP, [{"path": S / ONE[0], "about": ONE[1]}], "F", product="maroon zari blouse",
                        out_dir=tmp_path / "o", preview=True, env=LIVE, image_client=fc, cache_dir=tmp_path / "c")
    made = [s for s in r.shots if s.get("make")]
    assert made, "the mock storyboard for a single product photo asks for a worn picture"
    assert r.ok, r.problems
    assert r.paid_calls == len(made) == len(fc.calls)
    assert all("Keep it exactly the same" in c.contents[-1] for c in fc.calls)


def test_a_new_picture_can_be_made_by_hand(tmp_path):
    r0 = api.render_reel(SHOP, [{"path": S / ONE[0], "about": ONE[1]}], "F", product="maroon zari blouse",
                         out_dir=tmp_path / "a", preview=True, env={}, frames_dir=tmp_path / "frames")
    shots = json.loads((tmp_path / "a" / "shots.json").read_text(encoding="utf-8"))
    assert shots and not r0.ok and any("stand-in" in p for p in r0.problems)
    (tmp_path / "frames").mkdir()
    for s in shots:
        (tmp_path / "frames" / s["file"]).write_bytes((S / "character_wearing_blouse.png").read_bytes())
    r1 = api.render_reel(SHOP, [{"path": S / ONE[0], "about": ONE[1]}], "F", product="maroon zari blouse",
                         out_dir=tmp_path / "b", preview=True, env={}, frames_dir=tmp_path / "frames")
    assert r1.ok, r1.problems
    assert r1.paid_calls == 0


def test_the_hook_always_opens_the_reel_even_when_the_first_shot_has_a_caption(tmp_path):
    b = brief(ONE)
    o = freeform.FreeformOutput.model_validate(out([shot(id="a", caption="Naya design aaya", duration=3.0),
                                                    shot(id="b", duration=3.0), shot(id="c", duration=3.0),
                                                    shot(id="d", duration=2.5)]))
    story = freeform.build(o, b.shop, b.facts, b, {})
    first = story.scenes[0].captions
    assert [c.text for c in first] == ["Diwali pe kya pehnu?", "Naya design aaya"]
    assert first[0].end is not None and first[1].start >= first[0].end
    assert checks.hook_time(story) <= checks.HOOK_BY


def test_on_a_person_the_hook_goes_where_the_shot_puts_its_caption_not_over_the_face(tmp_path):
    b = brief(ONE, WORN)
    o = freeform.FreeformOutput.model_validate(out([shot(id="a", photo=1, position="lower", duration=3.0),
                                                    shot(id="b", duration=3.0), shot(id="c", duration=3.0),
                                                    shot(id="d", duration=2.5)]))
    first = freeform.build(o, b.shop, b.facts, b, {}).scenes[0].captions
    assert [(c.text, c.position) for c in first] == [("Diwali pe kya pehnu?", "lower")]


def test_on_a_product_the_hook_stays_at_the_top(tmp_path):
    b = brief(ONE)
    o = freeform.FreeformOutput.model_validate(out([shot(id="a", position="lower", duration=3.0),
                                                    shot(id="b", duration=3.0), shot(id="c", duration=3.0),
                                                    shot(id="d", duration=2.5)]))
    assert freeform.build(o, b.shop, b.facts, b, {}).scenes[0].captions[0].position == "top"
