"""Reel tips: hook, reading time, Instagram safe zones, music over voice."""
from models import ReelSpec
from render.checks import reel_tips


def make(**kw):
    base = {"id": "r", "shop_id": "s", "scenes": [
        {"id": "s1", "type": "photo_zoom", "duration_s": 2.5, "text": {"content": "इस *दिवाली* चमकिए"}},
        {"id": "s2", "type": "photo_zoom", "duration_s": 3.0, "text": {"content": "आज ही आइए"}}]}
    base.update(kw)
    return ReelSpec.model_validate(base)


def test_good_reel_has_no_tips():
    assert reel_tips(make()) == []


def test_problems_are_found():
    spec = make()
    spec.scenes[0].text.content = "Gupta Boutique mein aaj se naya collection aaya hai sabke liye"
    spec.scenes[1].text.y, spec.scenes[1].text.x = 0.9, 0.95
    spec.scenes[1].voice.line = "Aaj hi aaiye"
    spec.music.track, spec.music.volume = "x", 0.6
    fields = [t["field"] for t in reel_tips(spec, shop_name="Gupta Boutique")]
    assert fields.count("text.content") >= 3          # long hook, shop name first, too many words for 2.5 s
    assert "text.y" in fields and "text.x" in fields and "music.volume" in fields
    assert all(t["hi"] for t in reel_tips(spec))
