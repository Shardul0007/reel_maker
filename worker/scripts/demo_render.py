"""End-to-end demo of the video engine (works in mock mode, no keys).

    cd worker
    python scripts/demo_render.py                       # sample photos and video are generated
    python scripts/demo_render.py --photos ../shop/photos --videos ../shop/videos --music ../data/music/x.mp3

It renders a 4-scene reel, applies a smart-edit patch to one scene and re-renders only that scene,
then makes a post with the product pasted back. Results go to output/ at the repo root.
"""
from __future__ import annotations

import argparse
import io
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image, ImageDraw  # noqa: E402

from config import REPO_ROOT  # noqa: E402
from models import ReelSpec, Scene, SceneChange, SmartEditPatch, apply_patch  # noqa: E402
from providers import get_providers  # noqa: E402
from render.ffmpeg import run  # noqa: E402
from render.post import make_post  # noqa: E402
from render.reel import render_reel, rerender_scene  # noqa: E402
from storage import asset_path, save_upload  # noqa: E402

PHOTO_EXT = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXT = {".mp4", ".mov", ".m4v"}


def sample_photo(colour: tuple[int, int, int], label: str) -> bytes:
    """A stand-in 'product' (a blouse-like shape) on a plain backdrop."""
    img = Image.new("RGB", (1200, 1500), (236, 232, 226))
    d = ImageDraw.Draw(img)
    d.polygon([(380, 330), (820, 330), (980, 520), (880, 600), (840, 520), (840, 1150),
               (360, 1150), (360, 520), (320, 600), (220, 520)], fill=colour)
    d.ellipse([520, 300, 680, 420], fill=(236, 232, 226))
    for i in range(8):
        d.ellipse([430 + i * 45, 900, 460 + i * 45, 930], fill=(230, 190, 90))
    d.text((40, 40), label, fill=(80, 80, 80))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def sample_video(tmp: Path) -> bytes:
    out = tmp / "sample.mp4"
    run(["-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=8",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=8",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(out)])
    return out.read_bytes()


def sample_music(tmp: Path) -> Path:
    """A soft synthetic pad so the ducking path is exercised. Replace with a royalty-free track."""
    out = tmp / "pad.m4a"
    expr = "0.08*sin(2*PI*220*t)+0.06*sin(2*PI*277.18*t)+0.05*sin(2*PI*329.63*t)"
    run(["-f", "lavfi", "-i", f"aevalsrc={expr}:s=44100:d=30", "-c:a", "aac", str(out)])
    return out


def frame_at(video: Path, seconds: float, out: Path) -> None:
    run(["-ss", f"{seconds:.2f}", "-i", str(video), "-frames:v", "1", "-vf", "scale=360:-2", str(out)])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shop", default="demo-shop")
    ap.add_argument("--photos", type=Path)
    ap.add_argument("--videos", type=Path)
    ap.add_argument("--music", type=Path)
    ap.add_argument("--out", type=Path, default=REPO_ROOT / "output")
    ap.add_argument("--frames", action="store_true", help="save a still from the middle of each scene")
    args = ap.parse_args()

    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    tmp = out / "_tmp"
    tmp.mkdir(exist_ok=True)
    providers = get_providers()
    print("providers:", providers.status())

    # --- uploads (owner's photos and videos) ---
    photos = sorted(p for p in (args.photos.iterdir() if args.photos else []) if p.suffix.lower() in PHOTO_EXT)
    videos = sorted(p for p in (args.videos.iterdir() if args.videos else []) if p.suffix.lower() in VIDEO_EXT)
    photo_ids = [save_upload(args.shop, p.read_bytes(), p.suffix) for p in photos[:2]]
    while len(photo_ids) < 2:
        colour = [(20, 140, 140), (150, 20, 40)][len(photo_ids)]
        photo_ids.append(save_upload(args.shop, sample_photo(colour, f"sample product {len(photo_ids) + 1}"), "jpg"))
    video_id = save_upload(args.shop, videos[0].read_bytes(), videos[0].suffix) if videos \
        else save_upload(args.shop, sample_video(tmp), "mp4")
    music = args.music or sample_music(tmp)

    spec = ReelSpec(
        id="demo-reel", shop_id=args.shop, title="Christmas Blouse Showcase",
        music={"track": str(music.resolve()), "volume": 0.2},
        scenes=[
            Scene(id="s1", type="ai_shot", duration_s=3,
                  source={"ai_prompt": "warm fairy lights and red Christmas decor in a cosy boutique corner"},
                  text={"content": "क्रिसमस स्पेशल", "position": "top", "size": "l"},
                  voice={"line": "Christmas aa gaya hai, apne look mein thoda sparkle laaiye!"}),
            Scene(id="s2", type="photo_zoom", duration_s=3, source={"asset_id": photo_ids[0], "zoom": "in"},
                  text={"content": "Handwork blouses", "position": "bottom", "size": "m"},
                  voice={"line": "Naye handwork blouses, turquoise aur emerald mein."}),
            Scene(id="s3", type="real_clip", duration_s=3, transition="fade",
                  source={"asset_id": video_id, "start_s": 1.0, "end_s": 4.0},
                  text={"content": "Paschim Vihar", "position": "center", "size": "m"}),
            Scene(id="s4", type="photo_zoom", duration_s=3, source={"asset_id": photo_ids[1], "zoom": "pan_left"},
                  text={"content": "Aaj hi visit karein", "position": "bottom", "size": "m"},
                  voice={"line": "Aaj hi visit karein."}),
        ],
    )

    # --- 1. full render ---
    spec, reel_v1, rep1 = render_reel(spec, providers)
    v1 = out / "reel_v1.mp4"
    shutil.copyfile(asset_path(args.shop, reel_v1), v1)
    print(f"\nreel v1: {v1}  {rep1.duration_s}s, rendered {rep1.rendered} in {rep1.seconds}s, cost Rs {rep1.cost_inr}")

    # --- 2. smart edit on one scene, re-render only that scene ---
    patch = SmartEditPatch(scene_id="s2", changes=[
        SceneChange(field="text.content", value="नया कलेक्शन आया है"),
        SceneChange(field="text.size", value="l"),
    ], explanation="Text badal diya aur bada kiya.")
    spec = apply_patch(spec, patch)
    t = time.perf_counter()
    spec, reel_v2, rep2 = rerender_scene(spec, "s2", providers)
    v2 = out / "reel_v2.mp4"
    shutil.copyfile(asset_path(args.shop, reel_v2), v2)
    print(f"reel v2: {v2}  rendered {rep2.rendered}, reused {rep2.reused} in {time.perf_counter() - t:.1f}s")

    # --- 3. post with the original product pasted back ---
    product = asset_path(args.shop, photo_ids[0]).read_bytes()
    result = make_post(product, "soft festive boutique backdrop, warm lights, marble surface",
                       "क्रिसमस स्पेशल", providers, offer="Flat 10% off (owner confirmed)")
    (out / "post.png").write_bytes(result["post"])
    print(f"post: {out / 'post.png'}  cut-out with rembg: {result['cutout_ok']}")

    if args.frames:
        frames = out / "frames"
        frames.mkdir(exist_ok=True)
        t0 = 0.0
        for s in spec.scenes:
            d = s.final_duration()
            frame_at(v2, t0 + d / 2, frames / f"{s.id}.png")
            t0 += d
        print(f"frames: {frames}")
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
