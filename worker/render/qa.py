"""AI check of every first frame before video money is spent (partner's plan: "an AI check looks at every
picture"). Owner: Shardul.

Gemini looks at the still and the prompt it was made from and answers ok / problems: broken hands or faces,
extra limbs, garbled text or logos in the image, people who don't look Indian when the shot is in Delhi, or the
frame not matching the prompt. render/scene.py re-makes the still once with the problems named.
Mock mode (and STILL_QA=0) always says ok, so it costs nothing there.
"""
from __future__ import annotations

from config import env

SCHEMA = {
    "type": "object",
    "properties": {"ok": {"type": "boolean"}, "problems": {"type": "array", "items": {"type": "string"}},
                   "details": {"type": "array", "items": {"type": "object", "properties": {
                       "what": {"type": "string"}, "box_2d": {"type": "array", "items": {"type": "integer"}}}}}},
    "required": ["ok", "problems"],
}

PROMPT = """You check AI-generated first frames for an Instagram reel before they are animated.
The frame was made from this description: {prompt}

Answer ok=false only for a clear, visible problem a viewer would notice:
- deformed hands or fingers, extra or missing limbs, a broken or melted face, two heads, a twisted body;
- text, letters, numbers, logos or watermarks drawn in the image (our app adds all text itself);
- the main subject of the description missing, or clearly the wrong kind of thing;
- for scenes in Delhi: people who clearly do not look South Asian.
Small imperfections, style and lighting choices are fine. List each problem in a few words.

Also return `details`: the 1 or 2 most eye-catching details in the frame worth a quick close-up cut in a reel
(a face showing emotion, hands at work, embroidery or texture, the product's best part), each with `what` and
`box_2d` [ymin, xmin, ymax, xmax] on a 0 to 1000 scale. Make each box a tall region at least 40% of the image
width, fully inside the image. Leave `details` empty if nothing stands out."""


def check_still(providers, png: bytes, prompt: str, costs: list) -> dict:
    """{"ok": bool, "problems": [...], "details": [[ymin, xmin, ymax, xmax] 0..1 floats, ...]}.
    Never raises: if the check itself fails, the still is accepted (with no detail cuts)."""
    live = getattr(providers.text, "_live", providers.text)
    if env("STILL_QA") == "0" or type(live).__name__.startswith("Mock"):
        return {"ok": True, "problems": [], "details": []}
    try:
        r = providers.text.generate_json("still_check", PROMPT.format(prompt=prompt[:1500]), SCHEMA, images=[png])
    except Exception as exc:
        print(f"[qa] check failed, accepting the still: {str(exc)[:200]}")
        return {"ok": True, "problems": [], "details": []}
    costs.append(r)
    data = r.data if isinstance(r.data, dict) else {}
    return {"ok": bool(data.get("ok", True)), "problems": [str(p) for p in data.get("problems") or []][:5],
            "details": _boxes(data.get("details"))}


def _boxes(details) -> list[list[float]]:
    out = []
    for d in details or []:
        b = d.get("box_2d") if isinstance(d, dict) else None
        if isinstance(b, list) and len(b) == 4 and all(isinstance(v, (int, float)) for v in b):
            y0, x0, y1, x1 = (max(0.0, min(1.0, v / 1000)) for v in b)
            if y1 - y0 > 0.08 and x1 - x0 > 0.08:
                out.append([round(y0, 3), round(x0, 3), round(y1, 3), round(x1, 3)])
    return out[:2]
