"""Anti-slideshow review, polish, prompts, cuts and depth motion."""
import copy
import json
import os

import numpy as np
import pytest

from reelkit.director import polish, review
from reelkit.engine.timeline import SceneRenderer
from reelkit.schema import Storyboard
from reelkit.shots import shot_list

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = json.load(open(os.path.join(ROOT, "examples", "aaradhya", "storyboard.json"), encoding="utf-8"))
PHOTOS = {"photo:front": "front.jpg", "photo:sleeve": "sleeve.jpg"}


def scene(i, **kw):
    s = {"id": i, "purpose": "p", "duration": 3.0,
         "frame": {"kind": "nano_edit", "prompt": "Worn by a model, see photo:front.", "refs": ["photo:front", "photo:sleeve"]},
         "cuts": [{"at": 1.0, "crop": [0.2, 0.2, 0.5, 0.4]}, {"at": 2.0, "crop": [0.0, 0.4, 0.5, 0.4]}]}
    s.update(kw)
    return s


def board(*scenes, notes=True):
    d = copy.deepcopy(DEMO)
    d["scenes"] = list(scenes)
    if notes:
        d["photo_notes"] = [{"photo": p, "shows": "x", "background": "poor", "problem": "patterned bed sheet"} for p in PHOTOS]
    return Storyboard.model_validate(d)


def test_good_board_passes():
    linked = {"kind": "nano_edit", "prompt": "p", "refs": ["photo:front", "photo:sleeve", "frame:a"]}
    assert review(board(scene("a"), scene("b", frame=linked), scene("c", frame=linked)), PHOTOS) == []
    assert "'frame:a'" in review(board(scene("a"), scene("b")), PHOTOS)[0]


def test_review_catches_the_slideshow():
    """The first real reel: a bride in other clothes, a raw photo on a bed sheet, four long stills."""
    sb = board(
        scene("s1", cuts=[], frame={"kind": "nano_generate", "prompt": "A bride at a mirror"}),
        scene("s2", cuts=[], duration=2.0), scene("s3", cuts=[], frame={"kind": "source", "refs": ["photo:sleeve"]}),
        scene("s4", cuts=[], duration=2.0, frame={"kind": "nano_generate", "prompt": "Gift box"}))
    text = "\n".join(review(sb, PHOTOS))
    for words in ("'s1' does not show", "'s4' does not show", "first scene", "'s3' shows photo:sleeve as it is",
                  "Only 4 shots", "'s1' stays on one view for 3.0 s"):
        assert words in text, words
    assert "photo_notes has no entry" in "\n".join(review(board(scene("a"), scene("b"), notes=False), PHOTOS))


def test_polish_adds_motion_but_keeps_the_story():
    still = {"move": "static", "intensity": 0.1}
    sb = board(*[scene(i, camera=still, transition_in={"kind": "crossfade", "duration": 0.4}) for i in "abcd"])
    out = polish(sb)
    moves = [s.camera.move.value for s in out.scenes]
    assert "static" not in moves and all(x != y for x, y in zip(moves, moves[1:]))
    assert all(s.camera.depth > 0 and s.camera.ease.value == "ramp" for s in out.scenes)
    assert sum(s.transition_in.kind.value == "crossfade" for s in out.scenes[1:]) == 1
    assert [s.frame for s in out.scenes] == [s.frame for s in sb.scenes]


def test_prompt_protects_the_product_and_replaces_the_background(tmp_path):
    later = scene("b", frame={"kind": "nano_generate", "prompt": "She turns.", "refs": ["photo:front", "frame:a"]})
    a, b = shot_list(board(scene("a"), later), str(tmp_path), PHOTOS)
    assert "see attached image 1." in a["prompt"] and "photo:" not in a["prompt"]
    assert "attached image 1 and 2. Copy it exactly" in a["prompt"]
    assert "Remove their background completely (patterned bed sheet)" in a["prompt"]
    assert "same person, room, light and colours as attached image 2" in b["prompt"]


@pytest.mark.parametrize("cuts", [[{"at": 2.9, "crop": [0, 0, 0.5, 0.5]}],
                                  [{"at": 1.0, "crop": [0, 0, 0.1, 0.1]}],
                                  [{"at": 2.0, "crop": [0, 0, 0.5, 0.5]}, {"at": 1.0, "crop": [0, 0, 0.5, 0.5]}]])
def test_bad_cuts_are_rejected(cuts):
    with pytest.raises(ValueError):
        board(scene("a", cuts=cuts), scene("b"))


def _render(camera, depth, t, cuts=()):
    sb = board(scene("a", camera=camera, cuts=list(cuts)), scene("b"))
    img = np.full((960, 540, 3), 30, np.uint8)
    img[:, ::20] = 120                    # striped background
    img[300:700, 180:360] = (60, 60, 220)  # red subject
    return SceneRenderer(sb.scenes[0], img, sb.style, 270, 480, seed=0.5, depth=depth).render(t).astype(int)


def _red_x(frame):
    red = (frame[:, :, 2] - frame[:, :, 0]) > 80
    return np.where(red)[1].mean()


def test_depth_moves_the_subject_against_the_background():
    depth = np.zeros((960, 540), np.float32)
    depth[300:700, 180:360] = 1
    cam = {"move": "orbit_right", "intensity": 0, "drift": False, "ease": "linear", "depth": 1.0}
    with_depth = _red_x(_render(cam, depth, 2.9)) - _red_x(_render(cam, depth, 0.1))
    flat = _red_x(_render(cam, None, 2.9)) - _red_x(_render(cam, None, 0.1))
    assert with_depth - flat > 8    # of 270 px


def test_cut_jumps_to_the_detail():
    cut = [{"at": 1.0, "crop": [0.3, 0.3, 0.4, 0.4]}]
    share = [((f := _render({"depth": 0}, None, t, cut))[:, :, 2] - f[:, :, 0] > 80).mean() for t in (0.9, 1.1)]
    assert share[1] > share[0] * 2
