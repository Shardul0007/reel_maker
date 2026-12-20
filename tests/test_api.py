"""Milestone 7: render_reel(shop, images, template) -> mp4, the one call the reel_maker worker makes.
Uploaded photos in, a posted-ready reel out, and every model call as a cost row for the costs table."""
import json
from pathlib import Path

import pytest

from reelkit import api
from test_stage import KEY, LIVE, PHOTO, S, FakeClient

SHOP = {"name": "Gupta Boutique", "name_local": "गुप्ता बुटीक", "area": "Paschim Vihar, Delhi",
        "whatsapp": "+91 90000 00000", "logo": str(S / "logo_test.png")}
FACTS = {"prices": ["Zari blouse ₹2,499"], "offers": ["Diwali: 15% off on blouses"]}


def test_uploaded_photo_to_posted_ready_reel_in_mock_mode(tmp_path):
    rows = []
    r = api.render_reel(SHOP, [PHOTO], "T1", product="maroon zari blouse", facts=FACTS, theme="Diwali",
                        out_dir=tmp_path, preview=True, env={}, on_cost=rows.append)
    assert r.ok, r.problems
    assert r.mp4.exists() and r.mp4.stat().st_size > 10_000
    assert 10 <= r.duration <= 15.5
    assert r.paid_calls == 0 and r.cost_inr == 0
    nb = [c for c in r.costs if c["model"] == "gemini-nano-banana-3"]
    assert [c["what"] for c in nb] == ["stage worn", "stage surface"] and all(c["mode"] == "mock" for c in nb)
    assert any(c["what"] == "director" and c["units"] == 2 for c in r.costs)
    assert rows == r.costs                                            # the worker gets every row as it happens
    saved = json.loads((tmp_path / "result.json").read_text(encoding="utf-8"))
    assert saved["ok"] and saved["paid_calls"] == 0 and Path(tmp_path / saved["mp4"]).exists()
    assert (tmp_path / "story.json").exists() and (tmp_path / "qa.json").exists()


def test_live_staging_counts_and_prices_each_paid_image(tmp_path):
    fc = FakeClient()
    cache = tmp_path / "cache"                       # fake "paid" images must never land in the real cache
    r = api.render_reel(SHOP, [PHOTO], "T1", product="maroon zari blouse", facts=FACTS, out_dir=tmp_path / "1",
                        preview=True, env=LIVE, image_client=fc, cache_dir=cache)
    assert r.ok, r.problems
    assert r.paid_calls == 2 == len(fc.calls)
    assert r.cost_inr == pytest.approx(2 * (0.0336 + 1500 * 1.5e-6 + 400 * 7.5e-6) * 92, abs=0.02)
    staged = {Path(p).name for p in r.images.values()}
    assert all(name.startswith("stage-") for name in staged)          # the reel uses the staged pictures
    again = api.render_reel(SHOP, [PHOTO], "T1", product="maroon zari blouse", facts=FACTS, out_dir=tmp_path / "2",
                            preview=True, env=LIVE, image_client=fc, cache_dir=r.cache_dir)
    assert again.paid_calls == 0 and len(fc.calls) == 2              # a re-render never pays twice


def test_no_template_given_picks_the_offer_template_when_there_is_an_offer(tmp_path):
    r = api.render_reel(SHOP, [PHOTO], None, product="maroon zari blouse", facts=FACTS, out_dir=tmp_path,
                        preview=True, env={})
    assert r.template == "T5" and r.ok and r.paid_calls == 0


def test_paid_calls_off_means_no_paid_call_even_in_live_mode(tmp_path):
    fc = FakeClient()
    r = api.render_reel(SHOP, [PHOTO], "T1", product="maroon zari blouse", facts=FACTS, out_dir=tmp_path,
                        preview=True, env={"PROVIDER_MODE": "live", "GEMINI_API_KEY": KEY}, image_client=fc)
    assert fc.calls == [] and r.paid_calls == 0 and any("ALLOW_PAID_CALLS" in n for n in r.notes)


def test_hand_made_frames_make_a_free_reel(tmp_path):
    frames = tmp_path / "frames"
    frames.mkdir()
    for role, src in (("worn", "character_wearing_blouse.png"), ("surface", "blouse_detail_zari.png")):
        (frames / f"{role}.png").write_bytes((S / src).read_bytes())
    fc = FakeClient()
    r = api.render_reel(SHOP, [PHOTO], "T1", product="maroon zari blouse", facts=FACTS, out_dir=tmp_path / "o",
                        preview=True, env=LIVE, image_client=fc, frames_dir=frames)
    assert r.ok, r.problems
    assert fc.calls == [] and r.paid_calls == 0 and r.cost_inr == 0
    assert {Path(p).parent for p in r.images.values() if Path(p).name in ("worn.png", "surface.png")} == {frames}


def test_missing_hand_made_frames_render_a_preview_with_stand_ins_but_not_a_finished_reel(tmp_path):
    r = api.render_reel(SHOP, [PHOTO], "T1", product="maroon zari blouse", facts=FACTS, out_dir=tmp_path,
                        preview=True, env={}, frames_dir=tmp_path / "frames")
    assert not r.ok and r.mp4.exists()
    assert any("stand-in" in p and "worn" in p for p in r.problems)
    shots = json.loads((tmp_path / "shots.json").read_text(encoding="utf-8"))
    assert [s["role"] for s in shots] == ["worn", "surface"] and all(s["prompt"] for s in shots)
