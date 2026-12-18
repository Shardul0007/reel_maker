"""Motivated transitions between shots. Owner: Shardul.

Each scene still renders to its own file (golden rule 5). A scene with a blending transition takes the previous
scene's last rendered frame and blends it into its own first moments, so the reel still joins without re-encoding.
The previous scene's last frame is part of this scene's render hash: editing scene 2 re-renders scene 3's
transition too (FFmpeg only, no paid call).
"""
from __future__ import annotations

from pathlib import Path

from .ffmpeg import run

T = 0.35   # transition length in seconds
XFADE = {"whip_left": "slideleft", "whip_right": "slideright", "zoom": "zoomin", "slide_up": "slideup",
         "dissolve": "dissolve", "flash": "fadewhite"}


def blends(transition: str) -> bool:
    return transition in XFADE


def last_frame(video: Path, out: Path) -> Path:
    run(["-sseof", "-0.1", "-i", str(video), "-frames:v", "1", "-update", "1", str(out)])
    return out


def inputs(frame: Path, fps: int) -> list[str]:
    return ["-loop", "1", "-framerate", str(fps), "-t", f"{T + 0.1:.2f}", "-i", str(frame)]


def graph(transition: str, frame_input: int, w: int, h: int, fps: int, src: str = "v", out: str = "vx") -> list[str]:
    """Filters that blend the previous frame (input `frame_input`) into [src]; the result is [out], same length."""
    g = [f"[{frame_input}:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,fps={fps},"
         f"format=yuv420p,settb=AVTB[pv]",
         f"[{src}]fps={fps},settb=AVTB[cv]"]
    blur = ""
    if transition.startswith("whip"):   # a fast pan smears sideways: motion blur while it moves
        blur = f",gblur=sigma=45:sigmaV=0.5:enable='lt(t,{T - 0.05:.2f})'"
    elif transition == "zoom":
        blur = f",gblur=sigma=12:enable='lt(t,{T * 0.8:.2f})'"
    g.append(f"[pv][cv]xfade=transition={XFADE[transition]}:duration={T}:offset=0{blur},"
             f"setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv[{out}]")
    return g
