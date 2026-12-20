"""Milestone 6: a batch turns several briefs into checked reels, one folder, one summary."""
import json
from pathlib import Path

from reelkit import batch
from reelkit.director.llm import MockLLM
from reelkit.director.schema import load

ROOT = Path(__file__).resolve().parents[1]
BRIEF = ROOT / "stories" / "director_demo" / "brief.json"


def test_batch_writes_a_checked_reel_per_brief_and_a_summary(tmp_path):
    second = json.loads(BRIEF.read_text(encoding="utf-8"))
    second["theme"] = "Karva Chauth"
    second["recent_hooks"] = ["Ruko, pehle yeh dekho"]
    b2 = BRIEF.parent / "_batch_tmp_brief.json"
    b2.write_text(json.dumps(second, ensure_ascii=False), encoding="utf-8")
    try:
        out = tmp_path / "reels"
        rows = batch.run([BRIEF, b2], out, preview=True, llm_for=lambda i: MockLLM(seed=2 + i))
    finally:
        b2.unlink()
    assert [r["name"] for r in rows] == ["brief", "_batch_tmp_brief"]
    for r in rows:
        assert r["ok"], r
        assert (out / f"{r['name']}.mp4").stat().st_size > 10_000
        for part in ("story", "qa", "director"):
            assert (out / f"{r['name']}.{part}.json").exists()
        story, base = load(out / f"{r['name']}.story.json")          # the saved story renders from where it is
        for s in story.scenes:
            if s.image:
                assert (base / s.image).exists(), s.image
        assert r["calls"] == 2 and r["render_seconds"] > 0
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["reels"] == 2 and summary["ok"] == 2 and summary["mode"] == "mock"
    assert rows[0]["template"] != rows[1]["template"]                # seeds differ, so the reels do


def test_a_brief_the_director_cannot_satisfy_is_reported_not_rendered(tmp_path):
    bad = json.loads(BRIEF.read_text(encoding="utf-8"))
    bad["template"] = "T5"
    bad["facts"]["offers"] = []                                      # T5 needs an offer the owner did not give
    p = BRIEF.parent / "_batch_bad_brief.json"
    p.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
    try:
        rows = batch.run([p], tmp_path, preview=True, llm_for=lambda i: MockLLM(seed=0))
    finally:
        p.unlink()
    assert not rows[0]["ok"] and "offer" in rows[0]["error"]
    assert not (tmp_path / "_batch_bad_brief.mp4").exists()
