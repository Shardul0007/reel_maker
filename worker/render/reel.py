"""Join scenes into the final reel, re-rendering only scenes that changed. Owner: Shardul."""
from __future__ import annotations

import json

import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from config import REPO_ROOT
from models import ReelSpec
from providers import ProviderResult, Providers
from storage import asset_path, save_generated

from .ffmpeg import media_duration, run
from .hashing import needs_render
from .music import MUSIC_DIR, library
from .scene import render_scene


@dataclass
class RenderReport:
    rendered: list[str] = field(default_factory=list)   # scene ids rendered this time
    reused: list[str] = field(default_factory=list)     # scene ids whose cached file was reused
    seconds: float = 0.0                                 # wall time
    duration_s: float = 0.0                              # reel length
    costs: list[ProviderResult] = field(default_factory=list)

    @property
    def cost_inr(self) -> float:
        return round(sum(c.cost_inr for c in self.costs), 2)


def _music_path(spec: ReelSpec) -> Optional[Path]:
    track = spec.music.track
    if not track:
        return None
    for t in library():                     # a library track id
        if t["id"] == track:
            return MUSIC_DIR / t["file"]
    candidate = Path(track)
    if not candidate.is_absolute():
        candidate = REPO_ROOT / track
    if candidate.exists():
        return candidate
    return asset_path(spec.shop_id, track)  # treat as an asset id


def _concat_line(path: Path) -> str:
    return "file '" + path.as_posix().replace("'", r"'\''") + "'"


def render_reel(spec: ReelSpec, providers: Providers,
                force_scene_ids: Optional[set[str]] = None) -> tuple[ReelSpec, str, RenderReport]:
    """Render scenes whose hash changed (or are forced), join them, mix music.

    Returns (updated spec, final reel asset id, report)."""
    started = time.perf_counter()
    report = RenderReport()
    spec = spec.model_copy(deep=True)
    if not spec.scenes:
        raise ValueError("reel has no scenes")

    for i, scene in enumerate(spec.scenes):
        if needs_render(scene, spec) or (force_scene_ids and scene.id in force_scene_ids):
            spec.scenes[i] = render_scene(scene, spec, providers, report.costs)
            report.rendered.append(scene.id)
        else:
            report.reused.append(scene.id)

    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        listing = tmpdir / "scenes.txt"
        listing.write_text("\n".join(_concat_line(asset_path(spec.shop_id, s.render.asset_id))
                                     for s in spec.scenes) + "\n", encoding="utf-8")
        joined = tmpdir / "joined.mp4"
        run(["-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", "-movflags", "+faststart", str(joined)])
        total = media_duration(joined)

        music = _music_path(spec)
        if music:
            final = tmpdir / "final.mp4"
            fade_start = max(total - 1.0, 0)
            # Music is loudness-matched first (every track lands at the same level), so the volume slider means
            # the same for every track; the voice has its own volume. Then the music ducks under the voice.
            bed = (f"[1:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,atrim=0:{total + 1:.3f},"
                   f"loudnorm=I=-16:TP=-2:LRA=11,aresample=44100,volume={spec.music.volume * 2.2:.3f},"
                   f"atrim=0:{total:.3f},afade=t=in:d=0.4,afade=t=out:st={fade_start:.3f}:d=1[bed];")
            vo = f"[0:a]volume={spec.voice.volume:.3f}"
            if spec.music.duck:   # lower the music while someone speaks
                graph = (vo + ",asplit=2[voice][key];" + bed +
                         "[bed][key]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[ducked];"
                         "[voice][ducked]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]")
            else:
                graph = (vo + "[voice];" + bed +
                         "[voice][bed]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]")
            run(["-i", str(joined), "-stream_loop", "-1", "-ss", f"{spec.music.start_s:.3f}", "-i", str(music),
                 "-filter_complex", graph,
                 "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                 "-ar", "44100", "-ac", "2", "-t", f"{total:.3f}", "-movflags", "+faststart", str(final)])
        else:
            final = joined
        reel_asset_id = save_generated(spec.shop_id, final.read_bytes(), "mp4")

    report.duration_s = round(total, 2)
    report.seconds = round(time.perf_counter() - started, 2)
    return spec, reel_asset_id, report


def rerender_scene(spec: ReelSpec, scene_id: str, providers: Providers) -> tuple[ReelSpec, str, RenderReport]:
    """After an edit to one scene: render that scene only, then re-join (other scenes reuse their files)."""
    spec.scene(scene_id)  # raises KeyError if unknown
    return render_reel(spec, providers, force_scene_ids={scene_id})
