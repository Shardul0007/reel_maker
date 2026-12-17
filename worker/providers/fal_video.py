"""Hailuo 2.3 Fast (standard 768p, image-to-video) on fal. Owner: partner.

Model page: https://fal.ai/models/fal-ai/minimax/hailuo-2.3-fast/standard/image-to-video
Price (checked 17 Dec 2026): $0.19 per 6 s video, $0.32 per 10 s.
"""
from __future__ import annotations

from config import FAL_VIDEO_MODEL, USD_TO_INR, env

from .base import ProviderResult, VideoAI

USD_PER_CLIP = {6: 0.19, 10: 0.32}


class HailuoVideo(VideoAI):
    def __init__(self) -> None:
        self.key = env("FAL_KEY")
        self.model = FAL_VIDEO_MODEL

    def image_to_video(self, image, prompt, duration_s=6) -> ProviderResult:
        # TODO(partner): fal_client: upload the image (fal_client.upload / upload_file), then
        #   fal_client.subscribe(self.model, arguments={"prompt": prompt, "image_url": url, "duration": ...}).
        #   Check the exact argument names on the model page. Download result["video"]["url"] and return bytes.
        #   cost_inr = USD_PER_CLIP[duration_s] * USD_TO_INR. Clips take 1 to 2 minutes; this runs inside a job.
        raise NotImplementedError("HailuoVideo: partner to implement")
