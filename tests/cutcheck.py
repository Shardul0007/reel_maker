"""Shared check: no visible jump at any transition of a timeline (used by render and template tests)."""
import numpy as np

from reelkit.engine.format import PREVIEW


def no_jumps(timeline):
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
        if timeline.story.scenes[i].transition_in.name == "cut":
            continue                                          # a hard cut is meant to switch at once
        d = timeline.d_in[i]
        n0, n1 = int(np.floor((start - d / 2) * fps)), int(np.ceil((start + d / 2) * fps))
        assert change(n0 - 1) < calm * 3 + 0.01, ("into the transition", round(start, 2))
        assert change(n1) < calm * 3 + 0.01, ("out of the transition", round(start, 2))
        steps = [change(n) for n in range(n0 - 1, n1 + 1)]
        for k in range(1, len(steps) - 1):
            around = max(steps[k - 1], steps[k + 1])
            assert steps[k] < around * 2.5 + 0.02, ("pop", round(start, 2), k, [round(x, 3) for x in steps])


