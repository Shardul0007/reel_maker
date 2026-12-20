"""Run: python -m pytest -q tests/"""
import copy
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from reelkit.schema import Storyboard  # noqa: E402

DEMO = os.path.join(ROOT, "examples", "aaradhya", "storyboard.json")


def demo():
    return json.load(open(DEMO))


def test_demo_valid():
    sb = Storyboard.model_validate(demo())
    assert sb.nano_frame_count() == 3
    assert 10 <= sb.total_duration() <= 20


def test_rejects_unknown_effect():
    d = demo()
    d["scenes"][1]["effects"] = [{"kind": "explode", "intensity": 0.5}]
    with pytest.raises(Exception):
        Storyboard.model_validate(d)


def test_rejects_unknown_field():
    d = demo()
    d["scenes"][1]["ffmpeg"] = "-vf something"
    with pytest.raises(Exception):
        Storyboard.model_validate(d)


def test_rejects_forward_frame_ref():
    d = demo()
    d["scenes"][1]["frame"]["refs"] = ["frame:detail"]
    with pytest.raises(Exception):
        Storyboard.model_validate(d)


def test_nano_needs_prompt():
    d = demo()
    d["scenes"][2]["frame"]["prompt"] = None
    with pytest.raises(Exception):
        Storyboard.model_validate(d)


def test_no_image_model_calls():
    banned = ("generate_content", "response_modalities", "ImageConfig", "from google")
    root = os.path.join(ROOT, "reelkit")
    hits, checked = [], 0
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d != "__pycache__" and os.path.join(folder, d) != os.path.join(root, "director")]
        for f in files:
            if f.endswith(".py"):
                checked += 1
                src = open(os.path.join(folder, f), encoding="utf-8").read()
                hits += [f"{f}: {word}" for word in banned if word in src]
    assert checked > 5
    assert hits == []


def test_director_never_requests_images(tmp_path, monkeypatch):
    from google import genai

    from reelkit.director import direct
    from reelkit.frames import load_photos
    calls = []

    class FakeClient:
        def __init__(self, **kw):
            assert kw["api_key"] == "placeholder-key"
            assert kw["http_options"].timeout    # never waits for ever
            self.models = self

        def generate_content(self, **kw):
            calls.append(kw)
            text = "{}" if len(calls) == 1 else json.dumps(demo())    # first answer fails validation
            return type("R", (), {"text": text, "usage_metadata": None})()

    monkeypatch.setattr(genai, "Client", FakeClient)
    monkeypatch.setenv("GEMINI_FREE_KEY", "placeholder-key")
    monkeypatch.setenv("GEMINI_TEXT_MODEL", "placeholder-text-model")
    log = tmp_path / "log.json"
    sb = direct({"shop": {"name": "x"}}, load_photos(os.path.join(ROOT, "examples", "aaradhya", "photos")),
                mode="live", log_path=str(log))
    assert sb.nano_frame_count() == 3 and len(calls) == 3    # invalid, then valid but reviewed, then the best is kept
    for kw in calls:
        cfg = kw["config"]
        assert kw["model"] == "placeholder-text-model"
        assert not cfg.response_modalities
        assert cfg.image_config is None
        assert cfg.response_mime_type == "application/json"
    assert len(json.loads(log.read_text())) == 3
    assert "placeholder-key" not in log.read_text()


def test_live_mode_is_gone(tmp_path):
    from reelkit.frames import FrameMaker
    with pytest.raises(ValueError):
        FrameMaker({}, str(tmp_path), mode="live")


def test_preview_render(tmp_path):
    out = tmp_path / "r.mp4"
    subprocess.run([sys.executable, "-m", "reelkit", "render", "--storyboard", DEMO,
                    "--photos", os.path.join(ROOT, "examples", "aaradhya", "photos"),
                    "--out", str(out), "--work", str(tmp_path / "w"), "--preview"],
                   cwd=ROOT, check=True, capture_output=True)
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height,nb_frames", "-of", "csv=p=0", str(out)],
                           capture_output=True, text=True).stdout.strip()
    w, h, n = probe.split(",")
    assert (w, h) == ("540", "960") and int(n) > 400
