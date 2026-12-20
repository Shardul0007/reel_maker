"""Depth from a single photo, on this computer, so a still can move like a 3D shot.

Uses Depth Anything V2 Small (Apache-2.0) through onnxruntime. It only measures how near each
pixel is; it does not create or change pictures. Download it once: python -m reelkit setup
Without the file everything still renders, only flatter.
"""
from __future__ import annotations

import hashlib
import os
import urllib.request
from typing import Optional

import cv2
import numpy as np

MODEL_PATH = os.path.join(os.path.dirname(__file__), "models", "depth_anything_v2_small.onnx")
MODEL_URL = ("https://huggingface.co/onnx-community/depth-anything-v2-small/resolve/"
             "4472b7362082ad9968fee890ca0f1e5aca36b93d/onnx/model.onnx")
MODEL_SHA256 = "afb6a5c28f3b6bf1618c6e43f02073ef9dfdc70e937502d51603e57b0a1df10c"
_session = None


def available() -> bool:
    return os.path.exists(MODEL_PATH)


def download() -> None:
    """Fetch the model (99 MB) and check it is the exact file expected."""
    os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
    tmp, h = MODEL_PATH + ".part", hashlib.sha256()
    with urllib.request.urlopen(MODEL_URL, timeout=60) as r, open(tmp, "wb") as f:
        for chunk in iter(lambda: r.read(1 << 20), b""):
            h.update(chunk)
            f.write(chunk)
    if h.hexdigest() != MODEL_SHA256:
        os.remove(tmp)
        raise RuntimeError("the depth model download was damaged; run setup again")
    os.replace(tmp, MODEL_PATH)


def estimate(img: np.ndarray) -> Optional[np.ndarray]:
    """BGR image -> float32 map, 0 = far, 1 = near (about 518 px on the short side). None without the model."""
    global _session
    if not available():
        return None
    if _session is None:
        import onnxruntime as ort
        _session = ort.InferenceSession(MODEL_PATH, providers=["CPUExecutionProvider"])
    h, w = img.shape[:2]
    k = 518 / min(h, w)
    W, H = (min(1036, max(14, round(v * k / 14) * 14)) for v in (w, h))
    x = cv2.resize(img, (W, H), interpolation=cv2.INTER_AREA)[:, :, ::-1].astype(np.float32) / 255
    x = (x - np.float32([.485, .456, .406])) / np.float32([.229, .224, .225])
    d = _session.run(None, {_session.get_inputs()[0].name: x.transpose(2, 0, 1)[None]})[0][0]
    lo, hi = np.percentile(d, (2, 98))
    return np.clip((d - lo) / max(hi - lo, 1e-6), 0, 1).astype(np.float32)
