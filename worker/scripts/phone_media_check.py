"""Render scenes from awkward phone-style media and save a frame of each to look at. Spends nothing.

Real shop owners upload what their phone makes: photos rotated by an EXIF flag, vertical videos stored
sideways with a rotation flag, iPhone HEVC 10-bit HDR, variable frame rate, landscape clips, very short
clips, start times past the end. Run from worker/:
    python scripts/phone_media_check.py
Writes output/phone_check/<case>.png (one frame from the middle of each rendered scene) and a summary.
"""
from __future__ import annotations

import io
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image, ImageDraw  # noqa: E402

import storage  # noqa: E402
from config import REPO_ROOT  # noqa: E402
from models import ReelSpec  # noqa: E402
from providers import Providers  # noqa: E402
from providers.mock import MockImage, MockSTT, MockText, MockTTS, MockVideo  # noqa: E402
from render.ffmpeg import ffmpeg_bin, run  # noqa: E402
from render.scene import render_scene  # noqa: E402

OUT = REPO_ROOT / "output" / "phone_check"
SHOP = "phone-check"
W, H = 360, 640


def arrow_image(w: int, h: int) -> Image.Image:
    """An image whose correct orientation is obvious: an UP arrow and the word TOP at the top."""
    img = Image.new("RGB", (w, h), (30, 120, 200))
    d = ImageDraw.Draw(img)
    d.polygon([(w // 2, h // 10), (w // 3, h // 3), (2 * w // 3, h // 3)], fill=(255, 220, 0))
    d.rectangle([w // 2 - w // 20, h // 3, w // 2 + w // 20, int(h * 0.8)], fill=(255, 220, 0))
    d.text((10, 10), "TOP", fill=(255, 255, 255))
    return img


def exif_rotated_jpeg() -> bytes:
    """Portrait photo stored as landscape pixels plus EXIF Orientation=6, like most phones."""
    upright = arrow_image(600, 800)
    stored = upright.rotate(90, expand=True)          # pixels as the sensor wrote them
    exif = Image.Exif()
    exif[0x0112] = 6                                   # rotate 90 CW to display
    buf = io.BytesIO()
    stored.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def make_video(name: str, args: list[str]) -> Path:
    path = OUT / "src" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    run(["-y", *args, str(path)])
    return path


def cases() -> dict[str, dict]:
    src = OUT / "src"
    src.mkdir(parents=True, exist_ok=True)
    arrow = src / "arrow.png"
    arrow_image(720, 1280).save(arrow)
    arrow_land = src / "arrow_land.png"
    arrow_image(720, 1280).rotate(90, expand=True).save(arrow_land)   # sideways pixels

    base = make_video("upright.mp4", ["-loop", "1", "-i", str(arrow), "-t", "3", "-r", "30",
                                      "-c:v", "libx264", "-pix_fmt", "yuv420p"])
    sideways = make_video("sideways.mp4", ["-loop", "1", "-i", str(arrow_land), "-t", "3", "-r", "30",
                                           "-c:v", "libx264", "-pix_fmt", "yuv420p"])
    c = {
        "photo_exif_rotated": {"type": "photo_zoom", "file": exif_rotated_jpeg(), "ext": "jpg"},
        "video_rotation_flag": {"type": "real_clip", "file": make_video(
            "rot.mp4", ["-display_rotation", "-90", "-i", str(sideways), "-c", "copy"])},
        "video_landscape": {"type": "real_clip", "file": make_video(
            "land.mp4", ["-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=30:duration=3",
                         "-c:v", "libx264", "-pix_fmt", "yuv420p"])},
        "video_vfr_with_audio": {"type": "real_clip", "file": make_video(
            "vfr.mp4", ["-i", str(base), "-f", "lavfi", "-i", "sine=f=440:d=3",
                        "-vf", "setpts='if(lt(N,30),PTS,PTS*1.7)'", "-fps_mode", "vfr", "-shortest",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac"])},
        "video_too_short": {"type": "real_clip", "file": make_video(
            "short.mp4", ["-i", str(base), "-t", "0.8", "-c:v", "libx264", "-pix_fmt", "yuv420p"]),
            "duration_s": 3.0},
        "video_start_past_end": {"type": "real_clip", "file": base, "start_s": 7.0, "end_s": 9.0},
        "video_odd_size": {"type": "real_clip", "file": make_video(
            "odd.mp4", ["-f", "lavfi", "-i", "testsrc2=size=721x1279:rate=24:duration=3",
                        "-c:v", "libx264", "-pix_fmt", "yuv444p"])},
    }
    try:
        c["video_iphone_hevc_hdr"] = {"type": "real_clip", "file": make_video(
            "hevc.mov", ["-i", str(base), "-c:v", "libx265", "-pix_fmt", "yuv420p10le", "-tag:v", "hvc1",
                         "-vf", "setparams=color_primaries=bt2020:color_trc=arib-std-b67:colorspace=bt2020nc",
                         "-x265-params", "log-level=error:colorprim=bt2020:transfer=arib-std-b67:colormatrix=bt2020nc"])}
        c["video_hdr_tags_missing"] = {"type": "real_clip", "file": make_video(
            "hevc_half.mov", ["-i", str(base), "-c:v", "libx265", "-pix_fmt", "yuv420p10le", "-tag:v", "hvc1",
                              "-vf", "setparams=color_trc=arib-std-b67",
                              "-x265-params", "log-level=error:transfer=arib-std-b67"])}
    except Exception as exc:  # FFmpeg build without libx265
        print("skipping HEVC case:", str(exc)[-200:])
    return c


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    providers = Providers(text=MockText(), image=MockImage(), video=MockVideo(), stt=MockSTT(), tts=MockTTS())
    results = []
    for name, c in cases().items():
        data = c["file"] if isinstance(c["file"], bytes) else Path(c["file"]).read_bytes()
        ext = c.get("ext") or Path(c["file"]).suffix.lstrip(".")
        asset = storage.save_upload(SHOP, data, ext)
        src = {"asset_id": asset, **{k: c[k] for k in ("start_s", "end_s") if k in c}}
        spec = ReelSpec.model_validate({"id": "r", "shop_id": SHOP, "format": {"width": W, "height": H, "fps": 30},
                                        "scenes": [{"id": name, "type": c["type"], "source": src,
                                                    "duration_s": c.get("duration_s", 2.0)}]})
        try:
            scene = render_scene(spec.scenes[0], spec, providers)
            out = storage.asset_path(SHOP, scene.render.asset_id)
            frame = OUT / f"{name}.png"
            run(["-y", "-ss", "1.0", "-i", str(out), "-frames:v", "1", str(frame)])
            results.append((name, "ok", frame.name))
        except Exception as exc:
            results.append((name, "FAILED", str(exc).strip().splitlines()[-1][:200]))
            traceback.print_exc(limit=1)
    print("\ncase                      result  detail")
    for name, status, detail in results:
        print(f"{name:<26}{status:<8}{detail}")
    print("ffmpeg:", ffmpeg_bin())


if __name__ == "__main__":
    main()
