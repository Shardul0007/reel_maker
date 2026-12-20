"""Milestone 3: chat hook, badges and the logo reveal."""
from pathlib import Path

import numpy as np

from reelkit.effects import badges, endcard
from reelkit.effects.chat import ChatThread, Message
from reelkit.engine.format import PREVIEW, SAFE_BOTTOM, SAFE_LEFT, SAFE_RIGHT, SAFE_TOP

ROOT = Path(__file__).resolve().parents[1]
W, H = PREVIEW.size


def _blank():
    return np.full((H, W, 3), 0.3, np.float32)


def _lit(f):
    return (np.abs(f - 0.3).max(axis=2) > 0.05)


def test_chat_messages_arrive_in_order_after_typing():
    msgs = [Message("Didi, kya pehnu?"), Message("Plain blouse hai bas"), Message("Chal, banwa lete hain", "out")]
    chat = ChatThread(msgs, PREVIEW, start=0.2, gap=0.4)
    shows = [it["show"] for it in chat.items]
    assert shows == sorted(shows) and shows[0] >= 0.2 + 0.5          # typing dots come first
    assert chat.items[2]["show"] - chat.items[1]["show"] < 0.5         # an outgoing reply needs no typing
    seen = []
    for t in (0.3, shows[0] + 0.4, shows[1] + 0.4, shows[2] + 0.4):
        f = _blank()
        chat.draw(f, t)
        seen.append(int(_lit(f).sum()))
    assert seen == sorted(seen) and seen[0] > 0                        # dots, then more and more bubbles


def test_chat_stays_inside_the_safe_zone_even_when_long():
    msgs = [Message(f"Message number {i} with a few words", "in" if i % 2 else "out") for i in range(6)]
    chat = ChatThread(msgs, PREVIEW, start=0.0, gap=0.3)
    f = _blank()
    chat.draw(f, chat.done + 1.0)
    ys, xs = np.nonzero(_lit(f))
    assert ys.min() >= SAFE_TOP * H - 4 and ys.max() <= SAFE_BOTTOM * H + 4
    assert xs.min() >= SAFE_LEFT * W - 4 and xs.max() <= SAFE_RIGHT * W + 4


def test_badges_stamp_in_after_their_start():
    sprite = badges.price_tag("₹2,499", PREVIEW)
    b = badges.Badge(sprite, W * 0.7, H * 0.6, start=0.5)
    before, after = _blank(), _blank()
    b.draw(before, 0.4, 3.0)
    b.draw(after, 1.5, 3.0)
    assert not _lit(before).any() and _lit(after).sum() > 500
    rosette = badges.offer_badge("15% OFF", PREVIEW)
    assert rosette.shape[0] == rosette.shape[1] and rosette[..., 3].max() > 0.99


def test_logo_opens_from_the_centre_then_is_whole():
    card = endcard.EndCard(PREVIEW, "Gupta Boutique", logo=ROOT / "samples" / "logo_test.png")
    logo = [it for it in card.items if it.logo][0]
    early = card._logo_at(logo.sprite, 0.12)
    h, w = logo.sprite.shape[:2]
    assert early[h // 2, w // 2, 3] > 0.9 and early[2, w // 2, 3] < 0.05      # centre open, edge not yet
    late = card._logo_at(logo.sprite, 2.0)
    assert np.allclose(late, logo.sprite)                                    # finished: the owner's logo as is
