"""AI video on fal: H3 Max Turbo image-to-video, MiniMax H3 as fallback. Owner: partner.

Picked by the test on 18 Dec 2026 (docs/video-model-test.md):
  minimax/h3-max-turbo/image-to-video   $0.04/s at 768P, $0.025/s at 480P, about 25 s per 5 s clip
  minimax/h3/image-to-video (fallback)  $0.06/s at 768P, $0.05/s at 480P, 2 to 3 minutes per clip
Output: 768x1344 (9:16 follows the input image), 24 fps, every frame distinct, about 0.2 s longer than asked,
with its own audio track (the engine drops it).

The exact request that worked in the test is in worker/scripts/video_bakeoff.py (fal_submit / fal_wait,
on branch shardul/video-engine). Standard library only; no fal_client needed.
"""
from __future__ import annotations

from config import FAL_VIDEO_FALLBACK_MODEL, FAL_VIDEO_MODEL, FAL_VIDEO_RESOLUTION, USD_TO_INR, env

from .base import ProviderResult, VideoAI

USD_PER_SECOND = {
    "minimax/h3-max-turbo/image-to-video": {"480P": 0.025, "768P": 0.04},
    "minimax/h3/image-to-video": {"480P": 0.05, "768P": 0.06},
}


class FalVideo(VideoAI):
    def __init__(self) -> None:
        self.key = env("FAL_KEY")
        self.model = FAL_VIDEO_MODEL
        self.fallback = FAL_VIDEO_FALLBACK_MODEL
        self.resolution = FAL_VIDEO_RESOLUTION

    def image_to_video(self, image, prompt, duration_s=5.0) -> ProviderResult:
        # TODO(partner):
        #   1. POST https://queue.fal.run/{self.model}  header "Authorization: Key {FAL_KEY}"
        #      body {"prompt": prompt, "image_url": "data:image/png;base64,...", "duration": duration_s,
        #            "resolution": self.resolution, "prompt_expansion_mode": "disabled",
        #            "enable_safety_checker": True}
        #   2. Poll the returned status_url every 5 s until status == "COMPLETED"; GET response_url;
        #      download result["video"]["url"] and return its bytes in ProviderResult.data.
        #   3. On an error or a 4-minute timeout, retry once with self.fallback.
        #   4. cost_inr = USD_PER_SECOND[model][resolution] * duration_s * USD_TO_INR; units = duration_s;
        #      model = the model that actually made the clip.
        #   Until this is done, the mock clip is used so the pipeline (golden rule 7) keeps running.
        from .mock import MockVideo

        print("FalVideo not implemented yet: using the mock clip")
        return MockVideo().image_to_video(image, prompt, duration_s)
