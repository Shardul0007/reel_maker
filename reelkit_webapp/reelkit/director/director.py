"""Story director: Gemini reads the shop brief + photos and writes a Storyboard.

mock  (default) read a storyboard JSON you already have; no API call.
live  call the Gemini text model GEMINI_TEXT_MODEL with GEMINI_FREE_KEY (a project with
      no billing linked). Photos are
      sent as 512 px previews only. The answer is validated and then reviewed
      (review.py: does it show the product, does it play like a slideshow?). Gemini gets
      the complaints and revises, at most ATTEMPTS calls in all.
"""
from __future__ import annotations

import io
import json
import os
from typing import Dict, Optional

import cv2

from ..schema import Storyboard
from .review import polish, review

ATTEMPTS = 3
PROMPT_PATH = os.path.join(os.path.dirname(__file__), "prompt.md")


def _preview_bytes(path: str, side: int = 512) -> bytes:
    img = cv2.imread(path)
    h, w = img.shape[:2]
    s = side / max(h, w)
    if s < 1:
        img = cv2.resize(img, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return buf.tobytes()


def direct(brief: dict, photos: Dict[str, str], mode: str = "mock",
           storyboard_path: Optional[str] = None, log_path: Optional[str] = None,
           timeout_s: float = 120) -> Storyboard:
    if mode == "mock":
        if not storyboard_path:
            raise ValueError("mock mode needs a storyboard JSON")
        with open(storyboard_path) as f:
            return Storyboard.model_validate(json.load(f))

    key = os.environ.get("GEMINI_FREE_KEY")
    if not key:
        raise RuntimeError("live director needs GEMINI_FREE_KEY")
    model = os.environ.get("GEMINI_TEXT_MODEL")
    if not model:
        raise RuntimeError("live director needs GEMINI_TEXT_MODEL")
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=int(timeout_s * 1000)))
    system = open(PROMPT_PATH).read()
    schema = json.dumps(Storyboard.model_json_schema())
    parts = [types.Part.from_text(text=
        "SHOP BRIEF:\n" + json.dumps(brief, ensure_ascii=False, indent=1) +
        "\n\nPHOTOS (ids in order):\n" + "\n".join(photos.keys()) +
        "\n\nSTORYBOARD JSON SCHEMA:\n" + schema)]
    for pid, path in photos.items():
        parts.append(types.Part.from_text(text=f"Photo {pid}:"))
        parts.append(types.Part.from_bytes(data=_preview_bytes(path), mime_type="image/jpeg"))
    history = [types.Content(role="user", parts=parts)]
    log, best, fewest = [], None, None
    try:
        for attempt in range(ATTEMPTS):
            try:
                resp = client.models.generate_content(
                    model=model, contents=history,
                    config=types.GenerateContentConfig(system_instruction=system,
                                                       response_mime_type="application/json",
                                                       temperature=0.9))
            except Exception:  # noqa: BLE001 - a failed revision must not lose a usable storyboard
                if best is None:
                    raise
                break
            text = resp.text or ""
            usage = getattr(resp, "usage_metadata", None)
            log.append({"attempt": attempt + 1, "model": model,
                        "tokens_in": getattr(usage, "prompt_token_count", None),
                        "tokens_out": getattr(usage, "candidates_token_count", None)})
            try:
                sb = Storyboard.model_validate(json.loads(text))
            except Exception as e:  # noqa: BLE001 - feed the error back
                log[-1]["rejected_answer"] = text
                if attempt == ATTEMPTS - 1 and best is None:
                    raise
                feedback = f"That JSON failed validation:\n{e}\nReturn the corrected JSON only."
            else:
                issues = review(polish(sb), photos)
                log[-1]["review"] = issues
                if best is None or len(issues) < fewest:
                    best, fewest = sb, len(issues)
                if not issues:
                    break
                feedback = ("The JSON is valid, but the reel is not good enough yet:\n- " + "\n- ".join(issues) +
                            "\nFix all of these and return the whole storyboard as JSON only.")
            history.append(types.Content(role="model", parts=[types.Part.from_text(text=text or "(empty)")]))
            history.append(types.Content(role="user", parts=[types.Part.from_text(text=feedback)]))
        return polish(best)
    finally:
        if log_path:
            with open(log_path, "w") as f:
                json.dump(log, f, indent=1, ensure_ascii=False)
