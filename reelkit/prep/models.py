"""Where the ONNX models live, and one cached onnxruntime session per model.

All models are commercial-use: BiRefNet general lite (MIT), Depth Anything V2 Small (Apache-2.0, never Base, Large
or Giant: those are CC-BY-NC), Real-ESRGAN x4plus (BSD-3, Qualcomm AI Hub ONNX export v0.70.0). See
reelkit/models/README.md for where each file comes from.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

MODELS_DIR = Path(__file__).resolve().parents[1] / "models"

FILES = {
    "birefnet": ("REELKIT_BIREFNET", "birefnet-general-lite.onnx"),
    "depth": ("REELKIT_DEPTH", "depth_anything_v2_small.onnx"),
    "esrgan": ("REELKIT_ESRGAN", "real_esrgan_x4plus.onnx"),
}


def path(name: str) -> Path:
    """The env variable if set, else reelkit/models/, else rembg's folder (~/.u2net) for BiRefNet."""
    env, filename = FILES[name]
    if os.environ.get(env):
        return Path(os.environ[env])
    candidates = [MODELS_DIR / filename, Path.home() / ".u2net" / filename]
    for c in candidates:
        if c.exists():
            return c
    raise FileNotFoundError(f"{filename} not found; put it in {MODELS_DIR} or set {env} (see models/README.md)")


def available(name: str) -> bool:
    try:
        return path(name).exists()
    except FileNotFoundError:
        return False


def threads() -> int:
    """REELKIT_THREADS caps the CPU threads a model may use (the worker has 2 cores); 0 means all."""
    return int(os.environ.get("REELKIT_THREADS", "0"))


@lru_cache(maxsize=None)
def session(name: str):
    import onnxruntime as ort
    so = ort.SessionOptions()
    so.intra_op_num_threads = threads()
    so.log_severity_level = 3
    return ort.InferenceSession(str(path(name)), so, providers=["CPUExecutionProvider"])
