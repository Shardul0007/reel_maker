"""The "luxury" end card, ported from the partner's engine (20 Dec 2026): serif capitals with wide letter spacing, the
Hindi name in the accent colour (never letter-spaced: spacing breaks the joined letters), a gold rule that opens,
the offer line, the area, a gold WhatsApp pill and the AI label, all inside the safe zone."""
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from reelkit.director.schema import SceneSpec
from reelkit.effects import endcard
from reelkit.engine.format import FINAL, PREVIEW, SAFE_BOTTOM, SAFE_TOP
from reelkit.text import fonts, skia_text as st

ROOT = Path(__file__).resolve().parents[1]
LOGO = ROOT / "samples" / "logo_test.png"


def test_the_new_fonts_ship_with_their_licences():
    assert {"Playfair Display", "Poppins"} <= set(fonts.FAMILIES)
    assert (fonts.FONT_DIR / "OFL-Playfair.txt").exists() and (fonts.FONT_DIR / "OFL-Poppins.txt").exists()
    assert fonts.missing_glyphs("GUPTA BOUTIQUE ₹2,499", "Playfair Display") == []


def test_letter_spacing_widens_a_word_without_changing_its_height():
    plain = st.word_sprite("BOUTIQUE", st.TextStyle(family="Playfair Display"), 60)
    wide = st.word_sprite("BOUTIQUE", st.TextStyle(family="Playfair Display", letter_spacing=0.12), 60)
    assert wide[1] > plain[1] * 1.12 and wide[2] == pytest.approx(plain[2], abs=1)


def test_hindi_is_never_letter_spaced():
    """Spacing pulls the parts of a conjunct apart (the partner's card showed गुप्ता in pieces)."""
    s = st.TextStyle(family="Rozha One", letter_spacing=0.2)
    assert st.word_sprite("गुप्ता", s, 60)[1] == pytest.approx(st.word_sprite("गुप्ता", st.TextStyle(family="Rozha One"), 60)[1])


@pytest.mark.parametrize("fmt", [PREVIEW, FINAL])
def test_luxury_card_fits_the_safe_zone_with_everything_on_it(fmt):
    card = endcard.EndCard(fmt, "Shri Radhe Krishna Boutique", "Paschim Vihar, Delhi", "गुप्ता बुटीक", "+91 90000 00000",
                           LOGO, title="Diwali: 15% off on blouses", style="luxury")
    assert SAFE_TOP <= card.top and card.bottom <= SAFE_BOTTOM
    assert card.rule is not None


def test_luxury_card_draws_the_ai_label_and_a_gold_rule():
    card = endcard.EndCard(PREVIEW, "Gupta Boutique", "Paschim Vihar", None, "+91 90000 00000", None,
                           title="Diwali offer", style="luxury")
    W, H = PREVIEW.size
    frame = np.zeros((H, W, 3), np.float32)
    card.draw(frame, 2.0, 2.4)
    y = int(card.rule[1])
    row = frame[y - 1:y + 2, W // 2 - 20:W // 2 + 20]
    assert row[..., 0].max() > 0.6 and row[..., 0].max() > row[..., 2].max() + 0.2      # gold, not white
    assert any(it.caption is not None and it.caption.block.words[0].text.startswith("AI") for it in card.items)


def test_the_style_is_chosen_on_the_end_card_scene():
    assert SceneSpec.model_validate({"kind": "end_card", "duration": 2.5}).end_style == "luxury"
    assert SceneSpec.model_validate({"kind": "end_card", "duration": 2.5, "end_style": "pop"}).end_style == "pop"
    with pytest.raises(ValidationError):
        SceneSpec.model_validate({"kind": "end_card", "duration": 2.5, "end_style": "neon"})
