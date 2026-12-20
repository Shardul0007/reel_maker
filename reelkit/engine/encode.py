"""Writing the MP4: raw RGB frames piped into one FFmpeg process (libx264), music added in the same pass."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Optional

import numpy as np

CRF = 20


def ffmpeg_exe() -> str:
    """REELKIT_FFMPEG, else ffmpeg on PATH, else the one bundled with imageio-ffmpeg."""
    if os.environ.get("REELKIT_FFMPEG"):
        return os.environ["REELKIT_FFMPEG"]
    found = shutil.which("ffmpeg")
    if found:
        return found
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


class Writer:
    def __init__(self, out: Path, width: int, height: int, fps: int, music: Optional[Path] = None,
                 total_s: Optional[float] = None, crf: int = CRF):
        out.parent.mkdir(parents=True, exist_ok=True)
        cmd = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-r", str(fps), "-i", "-"]
        if music:
            cmd += ["-i", str(music), "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "192k", "-shortest"]
            if total_s:
                cmd += ["-af", f"afade=t=in:d=0.3,afade=t=out:st={max(0.0, total_s - 0.8):.2f}:d=0.8"]
        cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", str(crf), "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", str(out)]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        self.shape = (height, width, 3)

    def write(self, frame_u8: np.ndarray) -> None:
        if frame_u8.shape != self.shape or frame_u8.dtype != np.uint8:
            raise ValueError(f"frame must be uint8 {self.shape}, got {frame_u8.dtype} {frame_u8.shape}")
        self.proc.stdin.write(np.ascontiguousarray(frame_u8).tobytes())

    def close(self) -> None:
        self.proc.stdin.close()
        err = self.proc.stderr.read().decode("utf-8", "replace")
        if self.proc.wait() != 0:
            raise RuntimeError(f"ffmpeg failed: {err[-2000:]}")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            self.close()
        else:
            self.proc.kill()
