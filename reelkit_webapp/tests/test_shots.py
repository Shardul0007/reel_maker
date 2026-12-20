"""Shot list and manual-mode stand-ins."""
import json
import os
import shutil

from reelkit.frames import FrameMaker, load_photos
from reelkit.schema import Storyboard
from reelkit.shots import instructions_for, shot_list

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = os.path.join(ROOT, "examples", "aaradhya")
PHOTOS = load_photos(os.path.join(DEMO, "photos"))
NECKLACE = PHOTOS["photo:necklace"]


def board(**frames):
    """Demo storyboard, with some scenes' frame specs replaced."""
    d = json.load(open(os.path.join(DEMO, "storyboard.json")))
    for s in d["scenes"]:
        s["frame"] = frames.get(s["id"], s["frame"])
    return Storyboard.model_validate(d)


def by_id(sb, frames_dir, photos=PHOTOS):
    return {s["scene_id"]: s for s in shot_list(sb, str(frames_dir), photos)}


def test_demo_shot_list(tmp_path):
    shots = shot_list(board(), str(tmp_path), PHOTOS)
    assert [s["scene_id"] for s in shots] == ["hook", "mirror", "worn", "hero", "detail"]
    assert [s["order"] for s in shots] == [1, 2, 3, 4, 5]
    assert [s["scene_id"] for s in shots if s["needs_upload"]] == ["mirror", "worn", "hero"]
    hook, worn, detail = shots[0], shots[2], shots[4]
    assert hook["path"] is None and not hook["uploaded"] and hook["texts"][0]["speaker"] == "Customer"
    assert detail["path"] == NECKLACE and not detail["uploaded"]
    assert [r["id"] for r in worn["refs"]] == ["photo:bride_front", "photo:necklace"]
    assert all(r["ready"] and r["kind"] == "photo" for r in worn["refs"])
    assert worn["blocked_by"] == [] and worn["duration"] == 2.7


def test_uploaded_status(tmp_path):
    shutil.copy(NECKLACE, tmp_path / "worn.png")
    shots = by_id(board(), tmp_path)
    assert shots["worn"]["uploaded"] and shots["worn"]["path"] == str(tmp_path / "worn.png")
    assert not shots["hero"]["uploaded"] and shots["hero"]["path"] is None


def test_frame_dependencies(tmp_path):
    sb = board(hero={"kind": "nano_edit", "prompt": "p", "refs": ["frame:worn", "photo:necklace"]},
               detail={"kind": "source", "refs": ["frame:hero"]})
    shots = by_id(sb, tmp_path)
    assert shots["hero"]["blocked_by"] == ["worn"]
    assert shots["hero"]["refs"][0] == {"id": "frame:worn", "kind": "frame", "path": None, "ready": False}
    assert shots["detail"]["blocked_by"] == ["hero"]
    shutil.copy(NECKLACE, tmp_path / "worn.png")
    shots = by_id(sb, tmp_path)
    assert shots["hero"]["blocked_by"] == [] and shots["hero"]["refs"][0]["ready"]


def test_automatic_frames_as_references(tmp_path):
    # a design frame has no file, but must not block for ever; a source frame passes its photo on
    sb = board(mirror={"kind": "source", "refs": ["photo:bride_mirror"]},
               worn={"kind": "nano_edit", "prompt": "p", "refs": ["frame:hook", "frame:mirror"]})
    shots = by_id(sb, tmp_path)
    assert shots["worn"]["blocked_by"] == []
    assert [r["ready"] for r in shots["worn"]["refs"]] == [False, True]
    made = FrameMaker(PHOTOS, str(tmp_path / "w"), mode="manual", frames_dir=str(tmp_path)).make_all(sb)
    assert set(made) == {"mirror", "worn", "hero", "detail"}


def test_missing_photo_is_not_ready(tmp_path):
    shots = by_id(board(), tmp_path, photos={})
    assert shots["detail"]["path"] is None and not shots["hero"]["refs"][0]["ready"]


def test_instructions():
    sb = board(hero={"kind": "nano_edit", "prompt": "p", "refs": ["photo:necklace", "frame:worn"]},
               mirror={"kind": "nano_generate", "prompt": "p"})
    hook, mirror, _, hero, _ = sb.scenes
    assert instructions_for(hero, PHOTOS) == ("Open the Gemini app, attach: necklace.png, frame 'worn'. "
                                              "Paste this prompt. Download the image full size as 9:16.")
    assert "attach: necklace, frame 'worn'" in instructions_for(hero)
    assert "nothing attached" in instructions_for(mirror)
    assert "automatically" in instructions_for(hook)


def test_manual_mode_records_standins(tmp_path):
    frames = tmp_path / "frames"
    frames.mkdir()
    shutil.copy(NECKLACE, frames / "worn.png")
    fm = FrameMaker(PHOTOS, str(tmp_path / "w"), mode="manual", frames_dir=str(frames))
    fm.make_all(board())
    assert fm.summary()["standins"] == ["mirror", "hero"]
