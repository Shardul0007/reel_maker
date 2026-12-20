"""Ported from the partner's reelkit_webapp (20 Dec 2026): cuts inside one image (one picture gives several shots),
the "ramp" ease that carries motion through a cut, and the crossfade, flash, slide-up and right-whip transitions."""
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from reelkit.director.schema import SceneSpec, Story
from reelkit.effects.transitions import TRANSITIONS
from reelkit.engine import camera, easing
from reelkit.engine.format import PREVIEW
from reelkit.engine.timeline import Timeline

ROOT = Path(__file__).resolve().parents[1]
SHOP = {"name": "Gupta Boutique"}
IMG = "samples/blouse_detail_zari.png"


def scene(**kw):
    return {"image": IMG, "duration": 3.0, "camera": {"move": "static", "amount": 0.0}} | kw


def story(*scenes):
    return Story.model_validate({"shop": SHOP, "hook": "x", "scenes": list(scenes)})


def test_new_transitions_are_there():
    assert {"crossfade", "flash", "slide_up", "whip_pan_right"} <= set(TRANSITIONS)


def test_ramp_is_a_camera_ease_that_moves_fast_at_both_ends():
    assert "ramp" in easing.MONOTONIC
    e = [easing.ease("ramp", p) for p in (0, 0.1, 0.45, 0.55, 0.9, 1)]
    assert e[1] - e[0] > e[3] - e[2] < e[5] - e[4]          # fast in, slow drift in the middle, fast out


def test_a_cut_must_come_in_order_inside_the_scene():
    SceneSpec.model_validate(scene(cuts=[{"at": 1.0, "zoom": 1.8}, {"at": 2.0, "zoom": 2.2}]))
    for bad in ([{"at": 2.0, "zoom": 1.8}, {"at": 1.0, "zoom": 2}],        # out of order
                [{"at": 1.0, "zoom": 1.8}, {"at": 1.1, "zoom": 2}],        # under 0.3 s apart
                [{"at": 2.9, "zoom": 1.8}],                                # under 0.3 s before the end
                [{"at": 1.0, "zoom": 3.5}]):                               # closer than the picture allows
        with pytest.raises(ValidationError):
            SceneSpec.model_validate(scene(cuts=bad))
    with pytest.raises(ValidationError, match="image"):
        SceneSpec.model_validate({"kind": "brand", "duration": 3.0, "cuts": [{"at": 1.0, "zoom": 1.8}]})


@pytest.mark.parametrize("zoom", [1.0, 1.6, 2.5])
@pytest.mark.parametrize("kind", camera.MOVES)
def test_a_closer_view_never_shows_an_edge(kind, zoom):
    from test_engine import _covers
    for focus in [(0.0, 0.0), (0.5, 0.5), (1.0, 1.0)]:
        mv = camera.Move(kind, 0.15, focus, zoom=zoom)
        for i in range(11):
            assert _covers(camera.matrix(mv, 756, 1344, 1080, 1920, i / 10), 756, 1344, 1080, 1920)


def test_the_cut_jumps_to_a_closer_view_of_the_same_picture():
    s = story(scene(cuts=[{"at": 1.5, "zoom": 2.0, "focus": [0.5, 0.5], "move": "static", "amount": 0.0}]),
              scene(image="samples/blouse_mannequin.png"))
    tl = Timeline(s, ROOT, PREVIEW, upscale="off")
    W, H = PREVIEW.size
    before, after = tl.frame_at(1.40), tl.frame_at(1.60)
    centre = before[H // 4:3 * H // 4, W // 4:3 * W // 4]                 # the middle half, seen at 2x
    up = np.repeat(np.repeat(centre, 2, 0), 2, 1)[:H, :W]
    assert np.abs(after - up).mean() < 0.05                               # same picture, twice as close
    assert np.abs(after - before).mean() > 0.04                           # and visibly a new shot
    assert np.abs(tl.frame_at(1.0) - tl.frame_at(1.1)).mean() < 0.01      # steady before the cut


def test_a_cut_sizes_the_picture_for_its_closest_view():
    s = story(scene(cuts=[{"at": 1.5, "zoom": 2.0}]), scene(image="samples/blouse_mannequin.png"))
    plain = story(scene(), scene(image="samples/blouse_mannequin.png"))
    a = Timeline(s, ROOT, PREVIEW, upscale="off").scenes[0].src.shape
    b = Timeline(plain, ROOT, PREVIEW, upscale="off").scenes[0].src.shape
    assert a[0] >= 1.9 * b[0]                                            # sharp at 2x, not a blurry enlargement
