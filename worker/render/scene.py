"""Render one scene to its own MP4. Owner: Shardul. The hardest part of the demo.

Input: a Scene plus the ReelSpec (format, text style) and Providers (for voice and AI shots).
Output: asset key of an MP4 with: 1080x1920, 30 fps, H.264 yuv420p, AAC 44.1 kHz stereo, +faststart,
        length = scene.final_duration(). Identical settings for every scene so the reel can be joined
        with the concat demuxer without re-encoding.

Steps:
1. Voice: if scene.voice.line and no audio_asset_id -> providers.tts.synthesize -> save WAV,
   set audio_asset_id and audio_duration_s (log cost).
2. Visual by type:
   - real_clip: trim source video start_s..end_s, scale and crop to 9:16 (cover), stretch slightly or
     hold last frame if shorter than the final length.
   - photo_zoom: Ken Burns with zoompan (in, out, pan_left, pan_right), cover-fit to 1080x1920.
   - ai_shot: if no ai_still_asset_id -> providers.image.generate_background(prompt, aspect="9:16");
     if no ai_clip_asset_id -> providers.video.image_to_video(still, motion prompt); then scale/crop.
3. Text: render_text_png(...) and overlay it (fade in over 0.3 s).
4. Audio: the voice track padded with silence to the final length (silent track if no voice), so every
   scene file has an audio stream.
5. Save to storage as kind scene_render; set scene.render.asset_id, hash (render/hashing.py), status.
"""
from __future__ import annotations

from models import ReelSpec, Scene
from providers import Providers


def render_scene(scene: Scene, spec: ReelSpec, providers: Providers) -> Scene:
    """Return the scene with render.asset_id/hash/status set (and voice/AI asset ids filled)."""
    # TODO(Shardul)
    raise NotImplementedError
