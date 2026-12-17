"""FFmpeg helpers. Uses ffmpeg on PATH, or the binary bundled with the imageio-ffmpeg package.

No ffprobe needed: durations come from ffmpeg's own output, WAV lengths from the wave module.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import wave
from functools import lru_cache
from pathlib import Path

from config import env


class FFmpegError(RuntimeError):
    pass


@lru_cache(maxsize=1)
def ffmpeg_bin() -> str:
    override = env("FFMPEG_BIN")
    if override:
        return override
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:  # pragma: no cover
        raise FFmpegError("FFmpeg not found: install it or `pip install imageio-ffmpeg`") from exc


def run(args: list[str], cwd: str | Path | None = None) -> str:
    """Run ffmpeg with args (without the binary). Returns stderr text. Raises FFmpegError with the tail of the log."""
    cmd = [ffmpeg_bin(), "-hide_banner", "-y", *args]
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        tail = "\n".join(proc.stderr.strip().splitlines()[-15:])
        raise FFmpegError(f"ffmpeg failed ({proc.returncode}):\n{tail}")
    return proc.stderr


_DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")


def media_duration(path: str | Path) -> float:
    path = Path(path)
    if path.suffix.lower() == ".wav":
        with wave.open(str(path), "rb") as w:
            return w.getnframes() / float(w.getframerate())
    proc = subprocess.run([ffmpeg_bin(), "-hide_banner", "-i", str(path)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = _DURATION_RE.search(proc.stderr)
    if not m:
        raise FFmpegError(f"could not read duration of {path}")
    h, mi, s = m.groups()
    return int(h) * 3600 + int(mi) * 60 + float(s)


def wav_duration_bytes(data: bytes) -> float:
    import io

    with wave.open(io.BytesIO(data), "rb") as w:
        return w.getnframes() / float(w.getframerate())


# Encoding shared by every scene file so the reel joins without re-encoding (docs/contracts.md).
def scene_output_args(width: int, height: int, fps: int, duration: float) -> list[str]:
    return [
        "-t", f"{duration:.3f}",
        "-r", str(fps),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-profile:v", "high",
        "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
        "-movflags", "+faststart",
    ]
