"""Lip sync: the shop character talks with her voice line. Owner: Shardul.

Engines (LIPSYNC_ENGINE in .env), compared on the same line on 18-19 Dec 2026 (output/lips/compare_*.mp4):
- heygen (default): HeyGen Avatar 6 Turbo (`heygen/avatar-6/turbo/image-to-video`) animates the first frame with
  the voice: mouth, eyes and head move together, as natural as H3 in our test, 1080p, about 45 s. $0.05 per
  second of voice, no minimum: about Rs 17 for a 3.6 s line. Replaces the Turbo clip on talking shots.
- h3: MiniMax H3 Max Lip Sync (`minimax/h3-max/lip-sync/image-to-video`) makes the talking shot from
  its first frame and the voice: mouth, cheeks, eyes and head move together, the most natural of the four tried.
  Replaces the Turbo clip on talking shots. $0.05/s at 480P, $0.08/s at 768P, at least 5 s (the voice is padded
  with silence, the shot is trimmed back): about Rs 38 a talking shot at 768P, Rs 23 at 480P.
- latentsync: LatentSync (`fal-ai/latentsync`, $0.005/s, about Rs 2) redraws only the mouth on the Turbo clip;
  cheaper, stiffer. Sync Lipsync v2 ($3 a minute, needs uploaded files) looked similar to tuned LatentSync.
Used only on shots where source.lip_sync is true. If the engine fails, the shot falls back (h3 -> Turbo clip plus
LatentSync; LatentSync -> the plain clip), so the reel still finishes. Mock mode never calls either.
"""
from __future__ import annotations

import base64
import subprocess
import tempfile
from pathlib import Path

import requests

from config import USD_TO_INR, env, has_key
from providers import ProviderResult

from .ffmpeg import ffmpeg_bin, media_duration

ENDPOINT, USD_PER_S = "fal-ai/latentsync", 0.005
H3_ENDPOINT, H3_USD_PER_S, H3_MIN_S = "minimax/h3-max/lip-sync/image-to-video", {"480P": 0.05, "768P": 0.08}, 5.0


HEYGEN_ENDPOINT, HEYGEN_USD_PER_S = "heygen/avatar-6/turbo/image-to-video", 0.05
HEYGEN_PROMPT = "natural head movement and expressions that follow the words, {style}"


def engine() -> str:
    choice = (env("LIPSYNC_ENGINE") or "").strip().lower()
    return choice if choice in ("h3", "latentsync") else "heygen"


def _upload(path: Path, mime: str) -> str:
    """A URL fal can fetch: fal's file storage (some models refuse inline data), else a data URI."""
    try:
        import os

        import fal_client
        os.environ.setdefault("FAL_KEY", env("FAL_KEY") or "")
        return fal_client.upload_file(str(path))
    except Exception:
        return _data_uri(path, mime)


def _post(endpoint: str, body: dict) -> bytes:
    r = requests.post(f"https://fal.run/{endpoint}", headers={"Authorization": f"Key {env('FAL_KEY')}"},
                      json=body, timeout=900)
    if r.status_code >= 400:
        raise RuntimeError(f"{endpoint}: {r.status_code} {r.text[:300]}")
    url = (r.json().get("video") or {}).get("url")
    if not url:
        raise RuntimeError(f"{endpoint}: no video in the response")
    v = requests.get(url, timeout=120)
    v.raise_for_status()
    return v.content


def talking_clip(still: Path, voice: Path, resolution: str = "768P", style: str = "") -> ProviderResult:
    """MP4 of the character saying the voice line, made from the shot's first frame (HeyGen or H3 Max Lip Sync)."""
    if engine() == "heygen":
        seconds = media_duration(voice)
        data = _post(HEYGEN_ENDPOINT, {"image_url": _upload(still, "image/png"), "audio_url": _upload(voice, "audio/wav"),
                                       "prompt": HEYGEN_PROMPT.format(style=style or "warm and friendly")})
        return ProviderResult(data=data, cost_inr=seconds * HEYGEN_USD_PER_S * USD_TO_INR, model=HEYGEN_ENDPOINT,
                              units=seconds, provider="fal")
    seconds = max(H3_MIN_S, media_duration(voice))
    with tempfile.TemporaryDirectory() as tmp:
        padded = Path(tmp) / "voice.wav"
        subprocess.run([ffmpeg_bin(), "-y", "-loglevel", "error", "-i", str(voice), "-af",
                        f"apad=whole_dur={seconds + 0.1:.2f}", "-ar", "44100", str(padded)], check=True)
        data = _post(H3_ENDPOINT, {"image_url": _data_uri(still, "image/png"), "resolution": resolution,
                                   "audio_url": _data_uri(padded, "audio/wav"), "enable_transcription": True})
    usd = H3_USD_PER_S.get(resolution, 0.08)
    return ProviderResult(data=data, cost_inr=seconds * usd * USD_TO_INR, model=H3_ENDPOINT, units=seconds,
                          provider="fal")


def available(providers) -> bool:
    live_video = getattr(providers.video, "_live", providers.video)
    return has_key("FAL_KEY") and not type(live_video).__name__.startswith("Mock")


def _data_uri(path: Path, mime: str) -> str:
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


def lip_sync(clip: Path, voice: Path) -> ProviderResult:
    """MP4 bytes of the clip with the mouth synced to the voice (the clip's length is kept)."""
    data = _post(ENDPOINT, {"video_url": _data_uri(clip, "video/mp4"), "audio_url": _data_uri(voice, "audio/wav"),
                            "loop_mode": "pingpong", "guidance_scale": 1.8})   # 1.8: clearer mouth shapes than 1.0
    seconds = max(media_duration(clip), media_duration(voice))
    return ProviderResult(data=data, cost_inr=seconds * USD_PER_S * USD_TO_INR, model=ENDPOINT,
                          units=seconds, provider="fal")
