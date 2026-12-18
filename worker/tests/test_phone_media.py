"""Awkward phone media renders upright, with the right colour tags, and never fails the scene. Mock mode."""
import io
import re
import subprocess

import pytest
from PIL import Image, ImageDraw

import config
import storage
from models import ReelSpec
from providers import Providers
from providers.mock import MockImage, MockSTT, MockText, MockTTS, MockVideo
from render.ffmpeg import ffmpeg_bin, hdr_transfer, run
from render.scene import render_scene


@pytest.fixture()
def media(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LOCAL_MEDIA_DIR", tmp_path)
    monkeypatch.setattr(storage, "LOCAL_MEDIA_DIR", tmp_path)
    import render.text_overlay as to
    monkeypatch.setattr(to, "LOCAL_MEDIA_DIR", tmp_path)
    return tmp_path


PROVIDERS = Providers(text=MockText(), image=MockImage(), video=MockVideo(), stt=MockSTT(), tts=MockTTS())


def upright() -> Image.Image:
    """Top half yellow, bottom half blue: easy to check which way up a frame is."""
    img = Image.new("RGB", (360, 640), (20, 60, 220))
    ImageDraw.Draw(img).rectangle([0, 0, 360, 320], fill=(250, 220, 0))
    return img


def render(shop: str, data: bytes, ext: str, kind: str, **src) -> Image.Image:
    asset = storage.save_upload(shop, data, ext)
    spec = ReelSpec.model_validate({"id": "r", "shop_id": shop, "format": {"width": 180, "height": 320, "fps": 30},
                                    "scenes": [{"id": "s", "type": kind, "duration_s": 1.5,
                                                "source": {"asset_id": asset, **src}}]})
    scene = render_scene(spec.scenes[0], spec, PROVIDERS)
    out = storage.asset_path(shop, scene.render.asset_id)
    frame = out.with_suffix(".png")
    run(["-y", "-ss", "0.5", "-i", str(out), "-frames:v", "1", str(frame)])
    info = subprocess.run([ffmpeg_bin(), "-hide_banner", "-i", str(out)], capture_output=True, text=True).stderr
    assert re.search(r"yuv420p\(tv, bt709", info), info   # every scene tagged BT.709
    return Image.open(frame).convert("RGB")


def is_upright(img: Image.Image) -> bool:
    top, bottom = img.getpixel((90, 40)), img.getpixel((90, 280))
    return top[0] > 200 and top[2] < 100 and bottom[2] > 150 and bottom[0] < 100


def video_from(img: Image.Image, tmp_path, name: str, extra_in: list[str] = (), extra_out: list[str] = ()) -> bytes:
    still = tmp_path / f"{name}.png"
    img.save(still)
    raw = tmp_path / f"{name}_raw.mp4"
    run(["-y", "-loop", "1", "-i", str(still), "-t", "2", "-r", "30", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         str(raw)])
    out = tmp_path / f"{name}.mp4"
    run(["-y", *extra_in, "-i", str(raw), *(extra_out or ["-c", "copy"]), str(out)])
    return out.read_bytes()


def test_photo_with_exif_rotation_shows_upright(media):
    exif = Image.Exif()
    exif[0x0112] = 6                                     # phone: pixels stored sideways, show rotated 90
    buf = io.BytesIO()
    upright().rotate(90, expand=True).save(buf, format="JPEG", exif=exif.tobytes())
    assert is_upright(render("p1", buf.getvalue(), "jpg", "photo_zoom", zoom="in"))


def test_video_with_rotation_flag_shows_upright(media, tmp_path):
    data = video_from(upright().rotate(90, expand=True), tmp_path, "rot", extra_in=["-display_rotation", "-90"])
    assert is_upright(render("p2", data, "mp4", "real_clip"))


def test_start_past_the_end_uses_the_last_part(media, tmp_path):
    data = video_from(upright(), tmp_path, "short")
    assert is_upright(render("p3", data, "mp4", "real_clip", start_s=8.0, end_s=9.5))


def test_hdr_video_is_detected_and_renders(media, tmp_path):
    data = video_from(upright(), tmp_path, "hdr", extra_out=[
        "-c:v", "libx265", "-pix_fmt", "yuv420p10le", "-tag:v", "hvc1",
        "-vf", "setparams=color_primaries=bt2020:color_trc=arib-std-b67:colorspace=bt2020nc",
        "-x265-params", "log-level=error:colorprim=bt2020:transfer=arib-std-b67:colormatrix=bt2020nc"])
    path = tmp_path / "hdr_check.mov"
    path.write_bytes(data)
    assert hdr_transfer(path) == "arib-std-b67"
    render("p4", data, "mov", "real_clip")              # tone-mapped, tagged BT.709, no failure
