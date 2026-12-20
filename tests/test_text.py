"""Milestone 1: Skia text. Hindi must be shaped (conjuncts joined, matras placed), not drawn letter by letter."""
import numpy as np
import pytest
import skia

from reelkit.engine import compose
from reelkit.engine.format import FINAL, PREVIEW, SAFE_BOTTOM, SAFE_LEFT, SAFE_RIGHT, SAFE_TOP
from reelkit.text import fonts
from reelkit.text import skia_text as st

HINDI = "हर दुल्हन का सपना"


def _ink(img):
    return img[..., 3] if img.ndim == 3 and img.shape[2] == 4 else img


def _shaped(word, family="Baloo 2", size=80):
    sprite, _, _ = st.word_sprite(word, st.TextStyle(family=family, shadow=0), size)
    return sprite[..., 3]


def _unshaped(word, family="Baloo 2", size=80, shape=None):
    """The same word drawn glyph by glyph from the font's character map, with no shaping."""
    h, w = shape
    info = skia.ImageInfo.Make(w, h, skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType)
    surf = skia.Surface.MakeRaster(info)
    c = surf.getCanvas()
    c.clear(skia.ColorTRANSPARENT)
    font = skia.Font(fonts.typeface(family), size)
    pad = (h - _shaped(word, family, size).shape[0]) // 2
    c.drawString(word, 2, 2 + size * 1.0, font, skia.Paint(AntiAlias=True, Color=skia.ColorWHITE))
    return surf.makeImageSnapshot().toarray()[..., 3].astype(np.float32) / 255


def _profile(a):
    """Column ink profile, trimmed: compares two renderings without caring about where they start."""
    cols = a.sum(0)
    nz = np.nonzero(cols > 0.5)[0]
    return cols[nz[0]:nz[-1] + 1] if len(nz) else cols


@pytest.mark.parametrize("family", ["Baloo 2", "Mukta", "Rozha One"])
def test_hindi_conjunct_is_shaped_not_drawn_letter_by_letter(family):
    shaped = _profile(_shaped("दुल्हन", family))
    plain = _profile(_unshaped("दुल्हन", family, shape=(200, 600)))
    # unshaped, the halant shows as its own mark and the half-letter does not join: a wider word
    assert abs(len(shaped) - len(plain)) > 8, (len(shaped), len(plain))


def test_latin_is_the_same_shaped_or_not():
    shaped = _profile(_shaped("Diwali"))
    plain = _profile(_unshaped("Diwali", shape=(200, 600)))
    assert abs(len(shaped) - len(plain)) <= 3


@pytest.mark.parametrize("family", [f for f in fonts.FAMILIES if f not in fonts.LATIN_ONLY])
def test_shipped_fonts_cover_hinglish_and_hindi(family):
    assert fonts.missing_glyphs(HINDI + " Diwali ka blouse, 50% off! ₹999", family) == []


@pytest.mark.parametrize("family", fonts.LATIN_ONLY)
def test_latin_only_fonts_cover_hinglish_and_refuse_hindi(family):
    assert fonts.missing_glyphs("Diwali ka blouse, 50% off! ₹999", family) == []
    assert fonts.missing_glyphs(HINDI, family) != []


def test_missing_glyphs_are_reported():
    assert fonts.missing_glyphs("blouse 漢", "Baloo 2") == ["漢"]


def test_unknown_font_is_refused():
    with pytest.raises(ValueError):
        fonts.typeface("Comic Sans MS")


def test_hindi_caption_lays_out_and_renders(tmp_path):
    style = st.TextStyle(family="Rozha One", size=0.064)
    block = st.layout(HINDI, style, FINAL)
    assert [w.text for w in block.words] == HINDI.split()
    assert block.width <= (SAFE_RIGHT - SAFE_LEFT) * FINAL.width + 1


def test_long_captions_wrap_inside_the_safe_width():
    block = st.layout("Diwali kal hai, blouse abhi tak plain? Aaj hi aaiye Gupta Boutique", st.TextStyle(), PREVIEW)
    assert block.lines >= 2
    assert block.width <= (SAFE_RIGHT - SAFE_LEFT) * PREVIEW.width + 1


def test_accents_mark_the_right_words():
    block = st.layout("Diwali kal hai, blouse abhi tak plain?", st.TextStyle(), PREVIEW, accents=["Diwali", "plain"])
    assert [w.text for w in block.words if w.accent] == ["Diwali", "plain?"]


@pytest.mark.parametrize("pos", list(st.POSITIONS) + [(0.5, 0.95), (0.0, 0.0)])
def test_captions_are_kept_inside_the_safe_zone(pos):
    block = st.layout("Haath ki zari, aapke size mein", st.TextStyle(), FINAL)
    x, y = st.anchor(block, FINAL, pos)
    assert x >= SAFE_LEFT * FINAL.width - 1 and x + block.width <= SAFE_RIGHT * FINAL.width + 1
    assert y >= SAFE_TOP * FINAL.height - 1 and y + block.height <= SAFE_BOTTOM * FINAL.height + 1


def test_word_pop_brings_words_in_one_by_one():
    block = st.layout("one two three", st.TextStyle(shadow=0), PREVIEW)
    origin = st.anchor(block, PREVIEW, "center")
    anim = st.Animation(start=0.0, stagger=0.2, pop=0.3)
    seen = []
    for t in (0.05, 0.25, 0.45, 1.0):
        f = np.zeros((PREVIEW.height, PREVIEW.width, 3), np.float32)
        st.draw(f, block, origin, t, anim, scene_end=3.0)
        seen.append(sum(f[:, int(origin[0] + w.x - 3):int(origin[0] + w.x + 3)].max() > 0.5 for w in block.words))
    assert seen == sorted(seen) and seen[0] < seen[-1] == 3


# milestone 3: typewriter and slide-up

from reelkit.text.graphemes import clusters


def test_clusters_keep_hindi_syllables_whole():
    assert clusters("दुल्हन") == ["दु", "ल्ह", "न"]
    assert clusters("क्षमा") == ["क्ष", "मा"]
    assert clusters("सपना") == ["स", "प", "ना"]
    assert clusters("Diwali!") == list("Diwali!")
    assert "".join(clusters("हर दुल्हन का सपना")) == "हर दुल्हन का सपना"


def _ink_columns(f):
    return int((f.max(axis=2) > 0.5).any(axis=0).sum())


@pytest.mark.parametrize("text", ["Diwali sale shuru", "हर दुल्हन का सपना"])
def test_typewriter_reveals_text_left_to_right_and_ends_complete(text):
    block = st.layout(text, st.TextStyle(shadow=0, family="Rozha One"), PREVIEW)
    origin = st.anchor(block, PREVIEW, "center")
    anim = st.Animation(style="typewriter", start=0.0, rate=10)
    widths = []
    for t in (0.05, 0.4, 0.8, 1.2, 4.0):
        f = np.zeros((PREVIEW.height, PREVIEW.width, 3), np.float32)
        st.draw(f, block, origin, t, anim, scene_end=6.0)
        widths.append(_ink_columns(f))
    assert widths[:4] == sorted(widths[:4]) and widths[0] < widths[3]      # grows while typing (cursor included)
    full = np.zeros((PREVIEW.height, PREVIEW.width, 3), np.float32)
    st.draw(full, block, origin, 4.0, st.Animation(style="fade", start=0.0), scene_end=6.0)
    assert abs(widths[-1] - _ink_columns(full)) <= 2          # the cursor is gone and every letter is there


def test_slide_up_draws_a_bar_behind_accent_words():
    block = st.layout("Sirf aaj ka offer", st.TextStyle(shadow=0), PREVIEW, accents=["offer"], accent_mode="bar")
    origin = st.anchor(block, PREVIEW, "center")
    f = np.zeros((PREVIEW.height, PREVIEW.width, 3), np.float32)
    st.draw(f, block, origin, 3.0, st.Animation(style="slide_up", start=0.0), scene_end=6.0)
    word = [w for w in block.words if w.accent][0]
    x, y = int(origin[0] + word.x), int(origin[1] + word.y)
    yellow = np.array(compose.hex_rgb(block.style.accent_color))
    patch = f[y - 4:y + 4, x - int(word.adv / 2) + 2:x + int(word.adv / 2) - 2].reshape(-1, 3)
    assert (np.abs(patch - yellow).sum(axis=1) < 0.1).mean() > 0.3       # the bar is behind the word
    assert (patch.sum(axis=1) < 0.5).mean() > 0.05                       # and the word is dark on it


def test_a_highlighted_phrase_keeps_normal_word_spacing():
    style = st.TextStyle(size=0.06)
    plain = st.layout("sab ne poocha", style, PREVIEW)
    barred = st.layout("sab ne poocha", style, PREVIEW, accents=["sab ne poocha"], accent_mode="bar")
    gaps = lambda b: [b.words[i + 1].x - b.words[i].x for i in range(len(b.words) - 1)]
    assert np.allclose(gaps(plain), gaps(barred), atol=1.0)              # inside the phrase: same spacing
    assert barred.width > plain.width + 2 * st.BAR_PAD * barred.size_px * 0.9   # padding at its two ends
