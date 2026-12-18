"""AI video on fal: H3 Max Turbo image-to-video, MiniMax H3 as fallback. Owner: partner.

Picked by the test on 18 Dec 2026 (docs/video-model-test.md):
  minimax/h3-max-turbo/image-to-video   $0.04/s at 768P, $0.025/s at 480P, about 25 s per 5 s clip
  minimax/h3/image-to-video (fallback)  $0.06/s at 768P, $0.05/s at 480P, 2 to 3 minutes per clip
Output: 768x1344 (9:16 follows the input image), 24 fps, every frame distinct, about 0.2 s longer than asked,
with its own audio track (the engine drops it).

Same request as fal_submit / fal_wait in worker/scripts/video_bakeoff.py. Standard library only.
"""
from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.request

from config import FAL_VIDEO_FALLBACK_MODEL, FAL_VIDEO_MODEL, FAL_VIDEO_RESOLUTION, USD_TO_INR, env

from .base import ProviderResult, VideoAI

USD_PER_SECOND = {
    "minimax/h3-max-turbo/image-to-video": {"480P": 0.025, "768P": 0.04},
    "minimax/h3/image-to-video": {"480P": 0.05, "768P": 0.06},
}
# Shortest clip each model accepts (fal returns 422 below it). Longer is fine: the engine trims the clip.
MIN_SECONDS = {"minimax/h3/image-to-video": 5.0}
POLL_SECONDS = 5
TIMEOUT_SECONDS = 240     # then retry once on the fallback model


class FalError(RuntimeError):
    pass


def _http(method: str, url: str, body: dict | None = None, timeout: int = 60) -> tuple[int, dict | bytes]:
    headers = {"Authorization": f"Key {env('FAL_KEY')}"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            code, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        code, raw = e.code, e.read()
    try:
        return code, json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return code, raw


def _download(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=120) as r:
        return r.read()


class FalVideo(VideoAI):
    def __init__(self) -> None:
        self.key = env("FAL_KEY")
        self.model = FAL_VIDEO_MODEL
        self.fallback = FAL_VIDEO_FALLBACK_MODEL
        self.resolution = (FAL_VIDEO_RESOLUTION or "768P").upper()

    def _run(self, model: str, image: bytes, prompt: str, duration_s: float) -> bytes:
        uri = "data:image/png;base64," + base64.b64encode(image).decode()
        body = {"prompt": prompt, "image_url": uri, "duration": round(float(duration_s), 2),
                "resolution": self.resolution, "prompt_expansion_mode": "disabled", "enable_safety_checker": True}
        code, resp = _http("POST", f"https://queue.fal.run/{model}", body)
        if code not in (200, 201, 202) or not isinstance(resp, dict):
            raise FalError(f"fal submit {model} {code}: {str(resp)[:300]}")
        status_url, response_url = resp["status_url"], resp["response_url"]

        deadline = time.monotonic() + TIMEOUT_SECONDS
        while True:
            code, st = _http("GET", status_url)
            if isinstance(st, dict) and st.get("status") == "COMPLETED":
                break
            if code >= 400:
                raise FalError(f"fal status {model} {code}: {str(st)[:300]}")
            if time.monotonic() > deadline:
                raise FalError(f"fal {model}: no clip after {TIMEOUT_SECONDS} s")
            time.sleep(POLL_SECONDS)

        code, res = _http("GET", response_url)
        if code != 200 or not isinstance(res, dict) or "video" not in res:
            raise FalError(f"fal result {model} {code}: {str(res)[:300]}")
        return _download(res["video"]["url"])

    def image_to_video(self, image, prompt, duration_s=5.0) -> ProviderResult:
        duration_s = max(2.0, min(15.0, float(duration_s)))
        errors = []
        for model in dict.fromkeys([self.model, self.fallback]):   # each once, in order
            if not model:
                continue
            seconds = max(duration_s, MIN_SECONDS.get(model, 2.0))
            try:
                mp4 = self._run(model, image, prompt, seconds)
            except Exception as exc:  # noqa: BLE001 - retry once on the fallback, then give up
                errors.append(f"{model}: {exc}")
                print(f"[fal] {exc}")
                continue
            price = USD_PER_SECOND.get(model, {}).get(self.resolution, 0.06)
            return ProviderResult(data=mp4, cost_inr=price * seconds * USD_TO_INR, model=model,
                                  units=seconds, provider="fal")
        raise FalError("; ".join(errors) or "no fal model configured")
