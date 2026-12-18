"""Caption markup, karaoke pages and that every style renders with Hindi. Mock mode, no paid calls."""
import re

from render.captions import ALIASES, LOOKS, build_ass, sfx_cues, split_kicker, split_sticker, word_groups, _tokens


def test_markup():
    assert split_sticker("सिर्फ़ इस हफ़्ते [[20% OFF]]") == ("सिर्फ़ इस हफ़्ते", "20% OFF")
    assert split_kicker("नया | इस दिवाली") == ("नया", "इस दिवाली")
    assert _tokens("इस *दिवाली* चमकिए") == [("इस", False), ("दिवाली", True), ("चमकिए", False)]
    assert _tokens("Haath ki *zari*, ekdum")[2] == ("zari,", True)       # punctuation sticks to the word


def test_karaoke_pages_and_one_event_per_word():
    pages = word_groups("Is Diwali kaunsa blouse pehnogi? Aaj hi aaiye")
    assert [len(p) for p in pages] == [3, 2, 3]                            # new page after "?"
    ass = build_ass("Is Diwali kaunsa blouse pehnogi?", 1080, 1920, 3.0, style="karaoke", voice_s=2.5)
    events = [l for l in ass.splitlines() if l.startswith("Dialogue: 1,")]
    assert len(events) == 5 and all("fscx115" in e for e in events)        # current word is bigger


def test_every_style_builds_and_old_names_still_work():
    for style in [*LOOKS, *ALIASES]:
        ass = build_ass("नया | इस *दिवाली* चमकिए [[20% OFF]]", 1080, 1920, 2.5, "l", "top", style)
        assert "Dialogue: 3," in ass and "20% OFF" in ass                  # sticker shape + label
        assert re.search(r"Style: Main,(Baloo 2 ExtraBold|Rozha One|Mukta ExtraBold),", ass)
    still = build_ass("इस *दिवाली*", 1080, 1350, 1.0, style="pop", still=True)
    assert "\\t(" not in still                                              # posts: no animation


def test_sfx_cues():
    assert sfx_cues("इस दिवाली [[20% OFF]]", "pop", hook=True) == [(0.0, "whoosh"), (0.05, "pop"), (0.3, "pop")]
    assert sfx_cues("words only", "karaoke", hook=False) == []


def test_poster_layout_has_every_layer():
    from render.poster import poster_ass, split_poster
    assert split_poster("Diwali Special | Is Diwali *Alag* Dikho | Haath ki zari") == \
        ("Diwali Special", "Is Diwali *Alag* Dikho", "Haath ki zari")
    assert split_poster("Sirf headline") == (None, "Sirf headline", None)
    doc = poster_ass("Diwali Special | Is Diwali *Alag* Dikho | Haath ki zari", 1080, 1350, 1.0,
                     brand="Gupta Boutique", brand_local="गुप्ता बुटीक", still=True)
    for part in (",Brand,", ",Kick,", ",Head,", ",Sub,", "Gupta Boutique", "गुप्ता बुटीक", "Haath ki zari"):
        assert part in doc
    assert "\\fscx40" not in doc            # a still poster has no pop animation
