"""Google AI Studio providers: Gemini text and Nano Banana 3 images. Owner: partner.

Docs:
- Text and JSON output: https://aistudio.google.com/docs (google-genai SDK, response_mime_type="application/json")
- Nano Banana 3 guide: https://aistudio.google.com/learn/nano-banana-3-developer-guide

Prices (17 Dec 2026, see docs/models-and-costs.md):
- gemini-3.1-flash-lite: free tier; paid $0.25 in / $1.50 out per million tokens
- gemini-nano-banana-3: $0.0336 per 1K image (1,120 output tokens at $30/M) + input $1.50/M + thinking $7.50/M

GEMINI_FREE_TIER=true in .env logs text calls at Rs 0 (only with our own test data, golden rule 6).
"""
from __future__ import annotations

import json
from typing import Optional

from config import GEMINI_IMAGE_MODEL, GEMINI_TEXT_MODEL, USD_TO_INR, env

from .base import ImageAI, ProviderResult, TextAI

NB3_USD_PER_1K_IMAGE = 0.0336
NB3_USD_PER_M_INPUT = 1.50
NB3_USD_PER_M_THINKING = 7.50
TEXT_USD_PER_M_INPUT = 0.25
TEXT_USD_PER_M_OUTPUT = 1.50   # thinking tokens are billed as output


_CLIENT = None


def _client():
    """One long-lived client: a temporary one is closed when it is garbage-collected mid-request."""
    global _CLIENT
    if _CLIENT is None:
        from google import genai

        _CLIENT = genai.Client(api_key=env("GEMINI_API_KEY"))
    return _CLIENT


def _sniff_mime(data: bytes, default: str) -> str:
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[4:8] == b"ftyp":
        return "video/quicktime" if data[8:10] == b"qt" else "video/mp4"
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return "video/webm"
    return default


def _usage(resp) -> tuple[int, int, int]:
    u = getattr(resp, "usage_metadata", None)
    if not u:
        return 0, 0, 0
    return (u.prompt_token_count or 0, u.candidates_token_count or 0, u.thoughts_token_count or 0)


def _is_free_tier() -> bool:
    return (env("GEMINI_FREE_TIER", "false") or "").strip().lower() in ("1", "true", "yes")


class GeminiText(TextAI):
    def __init__(self) -> None:
        self.api_key = env("GEMINI_API_KEY")
        self.model = GEMINI_TEXT_MODEL

    def generate_json(self, task, prompt, schema, images=None, videos=None) -> ProviderResult:
        from google.genai import types

        parts: list = []
        for img in images or []:
            parts.append(types.Part.from_bytes(data=img, mime_type=_sniff_mime(img, "image/jpeg")))
        for vid in videos or []:
            parts.append(types.Part.from_bytes(data=vid, mime_type=_sniff_mime(vid, "video/mp4")))
        parts.append(prompt)

        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            response_json_schema=schema or None,
            temperature=0.7,
        )
        resp = _client().models.generate_content(model=self.model, contents=parts, config=config)
        text = resp.text or ""
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Gemini {task}: response was not JSON: {text[:300]!r}") from exc

        tin, tout, tthink = _usage(resp)
        cost_usd = 0.0 if _is_free_tier() else (
            tin * TEXT_USD_PER_M_INPUT + (tout + tthink) * TEXT_USD_PER_M_OUTPUT) / 1e6
        return ProviderResult(data=data, cost_inr=cost_usd * USD_TO_INR, model=self.model,
                              units=tin + tout + tthink, provider="google")


class NanoBanana3(ImageAI):
    def __init__(self) -> None:
        self.api_key = env("GEMINI_API_KEY")
        self.model = GEMINI_IMAGE_MODEL

    def generate_background(self, prompt, reference: Optional[bytes] = None, aspect="4:5") -> ProviderResult:
        from google.genai import types

        contents: list = []
        if reference:
            contents.append(types.Part.from_bytes(data=reference, mime_type=_sniff_mime(reference, "image/jpeg")))
            prompt = prompt + "\nUse the attached photo only as a reference for the shop's look and light."
        contents.append(prompt)

        config = types.GenerateContentConfig(
            response_modalities=["IMAGE"],
            image_config=types.ImageConfig(aspect_ratio=aspect, image_size="1K"),
            thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.MINIMAL),
        )
        resp = _client().models.generate_content(model=self.model, contents=contents, config=config)

        png = None
        for cand in resp.candidates or []:
            for part in (cand.content.parts if cand.content else None) or []:
                if part.inline_data and part.inline_data.data:
                    png = part.inline_data.data
                    break
            if png:
                break
        if not png:
            reason = (resp.candidates[0].finish_reason if resp.candidates else None) or resp.prompt_feedback
            raise RuntimeError(f"Nano Banana 3 returned no image ({reason})")
        png = _to_png(png)

        tin, _, tthink = _usage(resp)
        cost_usd = NB3_USD_PER_1K_IMAGE + tin * NB3_USD_PER_M_INPUT / 1e6 + tthink * NB3_USD_PER_M_THINKING / 1e6
        return ProviderResult(data=png, cost_inr=cost_usd * USD_TO_INR, model=self.model, units=1, provider="google")


def _to_png(data: bytes) -> bytes:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return data
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.open(io.BytesIO(data)).convert("RGB").save(buf, format="PNG")
    return buf.getvalue()
