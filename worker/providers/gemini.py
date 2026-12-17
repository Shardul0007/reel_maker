"""Google AI Studio providers: Gemini text and Nano Banana 3 images. Owner: partner.

Docs:
- Text and JSON output: https://aistudio.google.com/docs (google-genai SDK, response_mime_type="application/json")
- Nano Banana 3 guide: https://aistudio.google.com/learn/nano-banana-3-developer-guide

Prices (17 Dec 2026, see docs/models-and-costs.md):
- gemini-3.1-flash-lite: free tier; paid $0.25 in / $1.50 out per million tokens
- gemini-nano-banana-3: $0.0336 per 1K image (1,120 output tokens at $30/M) + input $1.50/M + thinking $7.50/M
"""
from __future__ import annotations

from typing import Optional

from config import GEMINI_IMAGE_MODEL, GEMINI_TEXT_MODEL, USD_TO_INR, env

from .base import ImageAI, ProviderResult, TextAI

NB3_USD_PER_1K_IMAGE = 0.0336


class GeminiText(TextAI):
    def __init__(self) -> None:
        self.api_key = env("GEMINI_API_KEY")
        self.model = GEMINI_TEXT_MODEL

    def generate_json(self, task, prompt, schema, images=None, videos=None) -> ProviderResult:
        # TODO(partner): google-genai client.models.generate_content with
        #   config=GenerateContentConfig(response_mime_type="application/json", response_schema=schema)
        #   attach images/videos as Part.from_bytes. Compute cost from response.usage_metadata
        #   (0 on the free tier). Validate the result before returning.
        raise NotImplementedError("GeminiText: partner to implement")


class NanoBanana3(ImageAI):
    def __init__(self) -> None:
        self.api_key = env("GEMINI_API_KEY")
        self.model = GEMINI_IMAGE_MODEL

    def generate_background(self, prompt, reference: Optional[bytes] = None, aspect="4:5") -> ProviderResult:
        # TODO(partner): generate_content(model=self.model, contents=[prompt, reference image?],
        #   config with image_config(aspect_ratio=aspect, image_size="1K"), thinking level "minimal").
        #   Return the first inline image part as PNG bytes.
        #   cost_inr = NB3_USD_PER_1K_IMAGE * USD_TO_INR (+ small input/thinking cost from usage_metadata)
        raise NotImplementedError("NanoBanana3: partner to implement")
