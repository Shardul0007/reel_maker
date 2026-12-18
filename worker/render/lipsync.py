"""Lip sync: the shop character's mouth moves with her voice line. Owner: Shardul.

After a shot's AI clip and voice exist, LatentSync on fal (`fal-ai/latentsync`, video-to-video, $0.005 per
second: about Rs 2 for a 4 s shot) redraws only the mouth area of the clip to match the voice. The camera move
and everything else in the shot stay as H3 Max Turbo made them.
Chosen 18 Dec 2026 over MiniMax H3 Max Lip Sync ($0.05/s, needs at least 5 s of audio, replaces the whole shot
and its camera move) and Sync Lipsync v2 ($3 a minute).
Used only on shots where source.lip_sync is true (the character speaks on screen). If it fails, the shot keeps
its plain clip, so the reel still finishes. Mock mode never calls it.
"""
from __future__ import annotations

import base64
from pathlib import Path

import requests

from config import USD_TO_INR, env, has_key
from providers import ProviderResult

from .ffmpeg import media_duration

ENDPOINT, USD_PER_S = "fal-ai/latentsync", 0.005


def available(providers) -> bool:
    live_video = getattr(providers.video, "_live", providers.video)
    return has_key("FAL_KEY") and not type(live_video).__name__.startswith("Mock")


def _data_uri(path: Path, mime: str) -> str:
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


def lip_sync(clip: Path, voice: Path) -> ProviderResult:
    """MP4 bytes of the clip with the mouth synced to the voice (the clip's length is kept)."""
    r = requests.post(f"https://fal.run/{ENDPOINT}", headers={"Authorization": f"Key {env('FAL_KEY')}"},
                      json={"video_url": _data_uri(clip, "video/mp4"), "audio_url": _data_uri(voice, "audio/wav"),
                            "loop_mode": "pingpong"}, timeout=600)
    if r.status_code >= 400:
        raise RuntimeError(f"{ENDPOINT}: {r.status_code} {r.text[:300]}")
    url = (r.json().get("video") or {}).get("url")
    if not url:
        raise RuntimeError(f"{ENDPOINT}: no video in the response")
    v = requests.get(url, timeout=120)
    v.raise_for_status()
    seconds = max(media_duration(clip), media_duration(voice))
    return ProviderResult(data=v.content, cost_inr=seconds * USD_PER_S * USD_TO_INR, model=ENDPOINT,
                          units=seconds, provider="fal")
