"""Milestone 1: transitions, the timeline and golden frames from the example story (old Nano Banana images).

Golden frames: preview frames at fixed times, compared with tests/golden/*.png. After an intended visual change,
look at the new frames and refresh them with:  REELKIT_UPDATE_GOLDEN=1 python -m pytest tests/test_render.py
"""
import os
import subprocess
from pathlib import Path

import cv2
import numpy as np
import pytest

from reelkit.director.schema import load
from reelkit.effects.transitions import TRANSITIONS
from reelkit.engine import compose
from reelkit.engine.encode import ffmpeg_exe
from reelkit.engine.format import PREVIEW
from reelkit.engine.timeline import Timeline

ROOT = Path(__file__).resolve().parents[1]
STORY = ROOT / "stories" / "blouse_story.json"
SHOWCASE = ROOT / "stories" / "m3_showcase.json"
GOLDEN = ROOT / "tests" / "golden"
GOLDEN_TIMES = (1.2, 4.0, 6.6, 9.0, 11.8)     # hook, zari detail, product + Hindi, payoff, end card


@pytest.fixture(scope="module")
def showcase():
    story, base = load(SHOWCASE)
    return Timeline(story, base, PREVIEW, upscale="off")


@pytest.fixture(scope="module")
def timeline(tmp_path_factory):
    story, base = load(STORY)
    return Timeline(story, base, PREVIEW, upscale="off")     # golden frames must not depend on what is cached


@pytest.mark.parametrize("name", list(TRANSITIONS))
def test_transitions_start_on_a_and_end_on_b(name):
    rng = np.random.default_rng(0)
    a = rng.random((96, 54, 3), dtype=np.float32)
    b = rng.random((96, 54, 3), dtype=np.float32)
    assert np.abs(TRANSITIONS[name](a, b, 0.0) - a).mean() < 1e-3
    assert np.abs(TRANSITIONS[name](a, b, 1.0) - b).mean() < 1e-3


def test_timeline_length_matches_the_story(timeline):
    assert timeline.total == pytest.approx(12.2)
    assert timeline.frame_count == 366


def _no_jumps(timeline):
    """Entering and leaving a transition is seamless, and inside it no single frame pops.

    Frames are taken on the render's own grid (frame n at n / fps), and change per frame is the mean absolute
    difference (0..1) between consecutive frames. A pop is one step far above the steps around it."""
    fps = PREVIEW.fps
    cache = {}

    def frame(n):
        if n not in cache:
            cache[n] = timeline.frame_at(n / fps)
        return cache[n]

    def change(n):
        return float(np.abs(frame(n + 1) - frame(n)).mean())

    mids = [(a + b) / 2 for a, b in zip(timeline.starts[:-1], timeline.starts[1:])]
    calm = max(change(int(m * fps)) for m in mids)          # ordinary motion, mid-scene
    for i, start in enumerate(timeline.starts[1:-1], start=1):
        d = timeline.d_in[i]
        n0, n1 = int(np.floor((start - d / 2) * fps)), int(np.ceil((start + d / 2) * fps))
        assert change(n0 - 1) < calm * 3 + 0.01, ("into the transition", round(start, 2))
        assert change(n1) < calm * 3 + 0.01, ("out of the transition", round(start, 2))
        steps = [change(n) for n in range(n0 - 1, n1 + 1)]
        for k in range(1, len(steps) - 1):
            around = max(steps[k - 1], steps[k + 1])
            assert steps[k] < around * 2.5 + 0.02, ("pop", round(start, 2), k, [round(x, 3) for x in steps])


def test_no_jumps_at_any_cut(timeline):
    _no_jumps(timeline)


def test_no_jumps_with_every_milestone_3_transition(showcase):
    names = {s.transition_in.name for s in showcase.story.scenes[1:]}
    assert {"whip_pan", "zoom_blur", "luma_wipe", "dip_to_color"} <= names
    _no_jumps(showcase)


def test_frames_stay_in_range(timeline):
    for t in (0.0, 2.6, 5.0, 12.1):
        f = timeline.frame_at(t)
        assert f.shape == (PREVIEW.height, PREVIEW.width, 3)
        assert np.isfinite(f).all() and f.min() >= -1e-4 and f.max() <= 1 + 1e-4


@pytest.mark.parametrize("t", GOLDEN_TIMES)
def test_golden_frames(timeline, t):
    frame = compose.to_u8(timeline.frame_at(t))
    path = GOLDEN / f"blouse_{t:.1f}s.png"
    if os.environ.get("REELKIT_UPDATE_GOLDEN") == "1" or not path.exists():
        GOLDEN.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(path), cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))
        if os.environ.get("REELKIT_UPDATE_GOLDEN") != "1":
            pytest.fail(f"no golden frame yet; wrote {path.name}: look at it, then run the tests again")
        return
    gold = cv2.cvtColor(cv2.imread(str(path)), cv2.COLOR_BGR2RGB)
    diff = np.abs(frame.astype(np.int16) - gold.astype(np.int16))
    assert diff.mean() < 1.5, f"frame at {t}s changed: mean diff {diff.mean():.2f}/255"


@pytest.mark.slow
def test_full_preview_render(tmp_path, timeline):
    out = tmp_path / "reel.mp4"
    res = timeline.render(out)
    assert res.frames == 366 and out.stat().st_size > 100_000
    probe = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", str(out)], capture_output=True, text=True).stderr
    assert "540x960" in probe and "30 fps" in probe and "Duration: 00:00:12.20" in probe
