"""Render tests at a small size (360x640) in mock mode. Need FFmpeg (PATH or imageio-ffmpeg)."""
import io

import pytest
from PIL import Image

import config
import storage
from models import ReelSpec, Scene, SceneChange, SmartEditPatch, apply_patch
from providers.mock import MockImage, MockSTT, MockText, MockTTS, MockVideo
from providers import Providers
from render.ffmpeg import media_duration, run
from render.reel import render_reel, rerender_scene
from render.text_overlay import render_text_png


@pytest.fixture()
def media(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LOCAL_MEDIA_DIR", tmp_path)
    monkeypatch.setattr(storage, "LOCAL_MEDIA_DIR", tmp_path)
    import render.text_overlay as to
    monkeypatch.setattr(to, "LOCAL_MEDIA_DIR", tmp_path)
    return tmp_path


@pytest.fixture()
def providers():
    return Providers(text=MockText(), image=MockImage(), video=MockVideo(), stt=MockSTT(), tts=MockTTS())


def _photo() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (800, 1000), (20, 140, 140)).save(buf, format="JPEG")
    return buf.getvalue()


def _video(tmp_path) -> bytes:
    out = tmp_path / "v.mp4"
    run(["-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30:duration=4", "-c:v", "libx264",
         "-pix_fmt", "yuv420p", str(out)])
    return out.read_bytes()


def test_text_png_is_transparent_full_frame(media):
    img = Image.open(io.BytesIO(render_text_png("क्रिसमस स्पेशल", "top", "l", "bold_center", 360, 640)))
    assert img.mode == "RGBA" and img.size == (360, 640)
    assert img.getpixel((5, 630))[3] == 0          # corner stays transparent
    assert img.getbbox() is not None               # some text drawn


def test_reel_renders_and_single_scene_rerender_reuses_others(media, providers, tmp_path):
    photo = storage.save_upload("shop", _photo(), "jpg")
    video = storage.save_upload("shop", _video(tmp_path), "mp4")
    spec = ReelSpec(id="r", shop_id="shop", format={"width": 360, "height": 640, "fps": 30}, scenes=[
        Scene(id="s1", type="photo_zoom", duration_s=1.5, source={"asset_id": photo},
              text={"content": "Handwork blouses"}, voice={"line": "Naye blouses dekhiye"}),
        Scene(id="s2", type="real_clip", duration_s=1.5, source={"asset_id": video, "start_s": 0.5, "end_s": 2.0},
              transition="fade"),
        Scene(id="s3", type="ai_shot", duration_s=1.5, source={"ai_prompt": "festive lights"},
              text={"content": "क्रिसमस", "position": "top"}),
    ])

    spec, reel_id, rep = render_reel(spec, providers)
    assert rep.rendered == ["s1", "s2", "s3"]
    expected = sum(s.final_duration() for s in spec.scenes)
    assert media_duration(storage.asset_path("shop", reel_id)) == pytest.approx(expected, abs=0.25)
    assert all(s.render.status == "ready" for s in spec.scenes)
    assert spec.scene("s3").source.ai_clip_asset_id     # AI still and clip were made

    spec = apply_patch(spec, SmartEditPatch(scene_id="s2", changes=[SceneChange(field="text.content", value="Paschim Vihar")]))
    spec, _, rep2 = rerender_scene(spec, "s2", providers)
    assert rep2.rendered == ["s2"]
    assert rep2.reused == ["s1", "s3"]
