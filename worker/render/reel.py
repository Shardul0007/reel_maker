"""Join scenes into the final reel. Owner: Shardul.

render_reel(spec, providers):
1. For each scene: if render/hashing.needs_render(scene, spec) -> render/scene.render_scene(...).
   Only changed scenes re-render; the rest reuse their files.
2. Join scene files with the concat demuxer (no re-encode).
3. Mix the music track (spec.music) under the whole reel at spec.music.volume, ducking under voice
   (sidechaincompress), fade music out over the last 1 s.
4. Save as kind reel_render; return (updated spec, final asset key).

rerender_scene(spec, scene_id, providers): render that one scene, then steps 2 to 4.
"""
from __future__ import annotations

from models import ReelSpec
from providers import Providers


def render_reel(spec: ReelSpec, providers: Providers) -> tuple[ReelSpec, str]:
    # TODO(Shardul)
    raise NotImplementedError


def rerender_scene(spec: ReelSpec, scene_id: str, providers: Providers) -> tuple[ReelSpec, str]:
    # TODO(Shardul)
    raise NotImplementedError
