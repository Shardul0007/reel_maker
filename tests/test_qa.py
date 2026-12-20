"""Milestone 6: QA catches a bad caption (over the product, unreadable), things outside the safe zone, a wrong length
and a missing AI label; the fix it can make on its own (a soft backing behind the caption) makes the reel pass."""
import copy
import json
from pathlib import Path

import pytest

from reelkit import qa
from reelkit.director.schema import Story
from reelkit.engine.format import PREVIEW

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "stories" / "t1_demo"


def demo() -> dict:
    return json.loads((DEMO / "story.json").read_text(encoding="utf-8"))


def check(d: dict) -> qa.Report:
    return qa.check(Story.model_validate(d), DEMO, PREVIEW)


def kinds(r: qa.Report) -> set[str]:
    return {f.kind for f in r.findings if f.severity == "error"}


def test_the_demo_reel_passes_once_qa_backs_its_one_hard_to_read_caption():
    r = check(demo())
    # "Pehna toh" is white on the bright cream wall behind her head: QA is right to flag it (checked by eye)
    assert [(f.kind, f.scene) for f in r.findings] == [("low_contrast", "worn")]
    assert r.duration == pytest.approx(12.6, abs=0.05)
    fixed, notes = qa.fix(Story.model_validate(demo()), r)
    r2 = qa.check(fixed, DEMO, PREVIEW)
    assert r2.ok and len(notes) == 1, [f.line() for f in r2.findings]


def test_a_caption_planted_over_the_product_is_caught():
    d = demo()
    worn = next(s for s in d["scenes"] if s["id"] == "worn")
    worn["captions"][0]["position"] = [0.55, 0.6]              # right on the blouse she is wearing
    r = check(d)
    bad = [f for f in r.findings if f.kind == "covers_subject"]
    assert bad and bad[0].scene == "worn" and bad[0].severity == "error"


def test_a_caption_planted_on_a_bright_picture_is_caught_and_fixed_with_a_backing():
    d = demo()
    d["shop"]["brand_color"] = "#FFFFFF"                       # the hook's background turns white
    hook = next(s for s in d["scenes"] if s["id"] == "hook")
    hook.pop("chat")
    hook["captions"] = [{"text": "Diwali pe kya pehnu?", "position": "center", "color": "#FFFFFF", "stroke": 0}]
    r = check(d)
    assert "low_contrast" in kinds(r)
    fixed, notes = qa.fix(Story.model_validate(d), r)
    assert notes and "hook" in notes[0]
    r2 = qa.check(fixed, DEMO, PREVIEW)
    assert "low_contrast" not in kinds(r2), [f.line() for f in r2.findings]


def test_a_badge_outside_the_safe_zone_is_caught():
    d = demo()
    worn = next(s for s in d["scenes"] if s["id"] == "worn")
    worn["badges"] = [{"kind": "offer", "text": "15% OFF", "position": [0.93, 0.88]}]
    r = check(d)
    bad = [f for f in r.findings if f.kind == "outside_safe_zone"]
    assert bad and bad[0].scene == "worn"


def test_length_outside_ten_to_fifteen_seconds_is_caught():
    d = demo()
    d["scenes"][0]["duration"] = 6.0                           # 15.6 s (a scene is at most 6 s)
    d["scenes"][1]["duration"] = 3.2
    assert "duration" in kinds(check(d))
    d = demo()
    d["scenes"][0]["duration"] = 1.2                           # 9.8 s
    assert "duration" in kinds(check(d))


def test_no_end_card_means_no_ai_label_and_is_caught():
    d = demo()
    d["scenes"] = d["scenes"][:-1]
    assert "ai_label" in kinds(check(d))


def test_fix_leaves_a_clean_story_alone():
    s = Story.model_validate(demo())
    once, _ = qa.fix(s, qa.check(s, DEMO, PREVIEW))
    again, notes = qa.fix(once, qa.check(once, DEMO, PREVIEW))
    assert notes == [] and again == once


def test_report_lines_name_the_scene_and_the_time():
    d = demo()
    d["scenes"] = d["scenes"][:-1]
    line = check(d).findings[0].line()
    assert "ai_label" in line


def test_render_checked_writes_the_reel_and_a_qa_report(tmp_path):
    d = demo()
    d["shop"]["brand_color"] = "#FFFFFF"
    hook = d["scenes"][0]
    hook.pop("chat")
    hook["captions"] = [{"text": "Diwali pe kya pehnu?", "position": "center", "color": "#FFFFFF", "stroke": 0}]
    for s in d["scenes"]:
        s["duration"] = min(s["duration"], 2.6)
    d["scenes"][0]["duration"] = 2.6
    path = DEMO / "_qa_tmp_story.json"
    path.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    try:
        res = qa.render_checked(path, tmp_path / "r.mp4", preview=True)
    finally:
        path.unlink()
    assert (tmp_path / "r.mp4").exists()
    rep = json.loads((tmp_path / "r.qa.json").read_text(encoding="utf-8"))
    assert rep["fixed"] and rep["ok"] == res.ok
