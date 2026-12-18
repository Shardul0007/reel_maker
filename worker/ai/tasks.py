"""Gemini tasks built on prompts/. Owner: partner.

Each function fills the "## Prompt" section of prompts/<name>.md, calls providers.text.generate_json with a
JSON Schema, cleans and validates the result, and returns (data, ProviderResult) so the caller can log the cost.
Mock mode returns canned data in the same shapes, so everything runs without keys.
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Optional

from config import REPO_ROOT
from models import DEMO_EDIT_FIELDS, ReelSpec, Scene, SceneChange, SmartEditPatch
from providers import Providers

PROMPTS = REPO_ROOT / "prompts"
DATA = REPO_ROOT / "data"

MAX_AI_SHOTS = 2
AI_PROMPT_COST_INR = 21          # new Nano Banana 3 still + H3 Max Turbo clip (docs/contracts.md section 3)
PRICE_WORDS = re.compile(r"(₹|rs\.?\s?\d|\d+\s?%|\bpercent\b|\boff\b|discount|offer|sale|price|daam|keemat|rupe?y?e?s?\b|\d{3,})",
                         re.IGNORECASE)


# ----------------------------------------------------------------------------- prompt files

def load_prompt(name: str) -> str:
    return (PROMPTS / f"{name}.md").read_text(encoding="utf-8")


def prompt_section(name: str, heading: str = "Prompt") -> str:
    """The text under '## <heading>' in prompts/<name>.md (code fences removed)."""
    text = load_prompt(name)
    m = re.search(rf"^## {re.escape(heading)}\s*$(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    body = (m.group(1) if m else text).strip()
    return re.sub(r"^```\w*\s*$", "", body, flags=re.MULTILINE).strip()


def fill(_text: str, /, **values: Any) -> str:
    def render(v: Any) -> str:
        if v is None:
            return "none"
        if isinstance(v, (dict, list)):
            return json.dumps(v, ensure_ascii=False, indent=1)
        return str(v)

    out = _text
    for k, v in values.items():
        out = out.replace("{{" + k + "}}", render(v))
    return out


def load_data(name: str) -> Any:
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


def language_rule(shop: dict) -> str:
    lang = (shop.get("language") or "hinglish").lower()
    if lang in ("hindi", "hi"):
        return "Write all owner-facing text in Hindi (Devanagari script)."
    return "Write all owner-facing text in Hinglish (Hindi in Roman script, mixed with simple English)."


def _rules(shop: dict) -> str:
    return ("\n\nRules: never invent prices, discounts, phone numbers or addresses. " + language_rule(shop)
            + " Return JSON only, matching the schema.")


# ----------------------------------------------------------------------------- JSON Schemas

def _nullable(t: str) -> dict:
    return {"type": [t, "null"]}


_STR, _NUM = {"type": "string"}, {"type": "number"}
_STR_LIST = {"type": "array", "items": _STR}

SHOP_MEMORY_SCHEMA = {
    "type": "object",
    "properties": {
        "summary_line": _STR,
        "products": {"type": "array", "items": {"type": "object", "properties": {
            "type": _STR, "colours": _STR_LIST, "details": _STR}, "required": ["type", "colours", "details"]}},
        "colours": _STR_LIST,
        "interior": _STR,
        "style": _STR_LIST,
        "price_range": _nullable("string"),
        "best_clips": {"type": "array", "items": {"type": "object", "properties": {
            "asset_id": _STR, "start_s": _NUM, "end_s": _NUM, "shows": _STR},
            "required": ["asset_id", "start_s", "end_s", "shows"]}},
        "best_photos": {"type": "array", "items": {"type": "object", "properties": {
            "asset_id": _STR, "shows": _STR}, "required": ["asset_id", "shows"]}},
        "audience_guess": _nullable("string"),
        "do_not_say": _STR_LIST,
    },
    "required": ["summary_line", "products", "colours", "interior", "style", "best_clips", "best_photos",
                 "do_not_say"],
}

VOICE_SUMMARY_SCHEMA = {
    "type": "object",
    "properties": {
        "facts": {"type": "array", "items": {"type": "object", "properties": {
            "kind": {"type": "string", "enum": ["product", "price", "offer", "timing", "request", "other"]},
            "value": _STR}, "required": ["kind", "value"]}},
        "spoken_summary": _STR,
        "questions": _STR_LIST,
    },
    "required": ["facts", "spoken_summary", "questions"],
}

_SCENE_TYPE = {"type": "string", "enum": ["real_clip", "photo_zoom", "ai_shot"]}

IDEAS_SCHEMA = {
    "type": "object",
    "properties": {
        "posts": {"type": "array", "items": {"type": "object", "properties": {
            "title": _STR, "brief": _STR, "festival_id": _nullable("string"),
            "product_asset_id": _nullable("string"), "background_idea": _STR, "headline": _STR,
            "offer_suggestion": _nullable("string")},
            "required": ["title", "brief", "background_idea", "headline"]}},
        "reels": {"type": "array", "items": {"type": "object", "properties": {
            "title": _STR, "brief": _STR, "festival_id": _nullable("string"), "template_id": _STR,
            "offer_suggestion": _nullable("string"),
            "scenes": {"type": "array", "items": {"type": "object", "properties": {
                "type": _SCENE_TYPE, "asset_id": _nullable("string"), "start_s": _nullable("number"),
                "end_s": _nullable("number"), "ai_prompt": _nullable("string"), "text": _STR,
                "voice_line": _nullable("string"), "duration_s": _NUM},
                "required": ["type", "text", "duration_s"]}}},
            "required": ["title", "brief", "template_id", "scenes"]}},
    },
    "required": ["posts", "reels"],
}

CAPTION_SCHEMA = {
    "type": "object",
    "properties": {"caption": _STR, "hashtags": _STR_LIST},
    "required": ["caption", "hashtags"],
}

STYLE_IDS = ["pop", "karaoke", "festive", "box", "clean"]   # data/styles.json; render/styles.py normalises

REEL_SCRIPT_SCHEMA = {
    "type": "object",
    "properties": {
        "title": _STR,
        "text_style": {"type": "string", "enum": STYLE_IDS},
        "style_reason": _STR,
        "scenes": {"type": "array", "items": {"type": "object", "properties": {
            "id": _STR, "type": _SCENE_TYPE,
            "source": {"type": "object", "properties": {
                "asset_id": _nullable("string"), "start_s": _nullable("number"), "end_s": _nullable("number"),
                "zoom": {"type": "string", "enum": ["in", "out", "pan_left", "pan_right"]},
                "ai_prompt": _nullable("string")}},
            "text": {"type": "object", "properties": {
                "content": _STR, "position": {"type": "string", "enum": ["top", "center", "bottom"]},
                "size": {"type": "string", "enum": ["s", "m", "l"]}}, "required": ["content"]},
            "voice": {"type": "object", "properties": {"line": _nullable("string")}},
            "duration_s": _NUM,
            "transition": {"type": "string", "enum": ["cut", "fade"]}},
            "required": ["id", "type", "source", "text", "duration_s"]}},
    },
    "required": ["title", "scenes"],
}

SMART_EDIT_SCHEMA = {
    "type": "object",
    "properties": {
        "scene_id": _STR,
        "changes": {"type": "array", "items": {"type": "object", "properties": {
            "field": _STR, "value": {"type": ["string", "number", "boolean"]}}, "required": ["field", "value"]}},
        "needs_owner_confirmation": {"type": "boolean"},
        "cost_estimate_inr": _NUM,
        "explanation": _STR,
    },
    "required": ["scene_id", "changes", "needs_owner_confirmation", "cost_estimate_inr", "explanation"],
}


# ----------------------------------------------------------------------------- tasks

def shop_memory(p: Providers, shop: dict, photos: list[tuple[str, bytes]], videos: list[tuple[str, bytes]],
                owner_notes: str):
    """photos/videos: (asset_id, bytes). The prompt lists the ids in attachment order so Gemini can cite them."""
    order = [f"{i + 1}. photo asset_id={aid}" for i, (aid, _) in enumerate(photos)]
    order += [f"{len(photos) + i + 1}. video asset_id={aid}" for i, (aid, _) in enumerate(videos)]
    prompt = fill(prompt_section("shop_memory"), shop_name=shop.get("name"), category=shop.get("category"),
                  area=shop.get("area") or "Paschim Vihar", owner_notes=owner_notes or "nothing yet")
    prompt += "\n\nAttachments, in order (use these exact asset ids):\n" + "\n".join(order) + _rules(shop)
    r = p.text.generate_json("shop_memory", prompt, SHOP_MEMORY_SCHEMA,
                             images=[b for _, b in photos] or None, videos=[b for _, b in videos] or None)
    data = dict(r.data or {})
    known_photos = {aid for aid, _ in photos}
    known_videos = {aid for aid, _ in videos}
    data["best_photos"] = [x for x in data.get("best_photos", []) if x.get("asset_id") in known_photos] \
        or [{"asset_id": aid, "shows": "product photo"} for aid, _ in photos[:5]]
    data["best_clips"] = [x for x in data.get("best_clips", []) if x.get("asset_id") in known_videos] \
        or [{"asset_id": aid, "start_s": 0, "end_s": 4, "shows": "shop video"} for aid, _ in videos[:4]]
    return data, r


def voice_summary(p: Providers, shop: dict, transcript: str, context: str = "setup"):
    prompt = fill(prompt_section("voice_summary"), shop_name=shop.get("name"), transcript=transcript,
                  context=context) + _rules(shop)
    r = p.text.generate_json("voice_summary", prompt, VOICE_SUMMARY_SCHEMA)
    data = dict(r.data or {})
    data.setdefault("facts", [])
    data.setdefault("questions", [])
    if not data.get("spoken_summary"):
        data["spoken_summary"] = f"Maine samjha: {transcript[:200]}"
    return data, r


def upcoming_festivals(region: str, week_start: str, days: int = 14) -> list[dict]:
    start = date.fromisoformat(week_start)
    end = start + timedelta(days=days)
    regions = {region or "west-delhi", "delhi", "india"}
    out = []
    for ev in load_data("festivals")["events"]:
        ev_start, ev_end = date.fromisoformat(ev["start"]), date.fromisoformat(ev.get("end") or ev["start"])
        if ev_end >= start and ev_start <= end and regions & set(ev.get("regions", [])):
            out.append(ev)
    return out


def active_templates() -> list[dict]:
    return [t for t in load_data("trend_templates")["templates"] if t.get("active")]


def weekly_ideas(p: Providers, shop: dict, week_start: str, recent_titles: list[str]):
    festivals = upcoming_festivals(shop.get("region") or "west-delhi", week_start)
    category = (shop.get("category") or "").lower()
    for ev in festivals:   # keep only what this kind of shop sells
        sells = ev.get("sells") or {}
        ev["sells"] = {category: sells[category]} if category in sells else sells
    templates = active_templates()
    prompt = fill(prompt_section("ideas_mediator"), shop_memory=shop.get("memory") or {"name": shop.get("name")},
                  festivals=festivals or "none in the next 14 days", trend_templates=templates,
                  recent_titles=recent_titles or "none", week_start=week_start) + _rules(shop)
    r = p.text.generate_json("ideas", prompt, IDEAS_SCHEMA)
    data = dict(r.data or {})
    valid_fest = {e["id"] for e in festivals}
    valid_tpl = {t["id"] for t in templates}
    posts, reels = [], []
    for idea in (data.get("posts") or [])[:5]:
        if idea.get("festival_id") not in valid_fest:
            idea["festival_id"] = None
        posts.append(idea)
    for idea in (data.get("reels") or [])[:2]:
        if idea.get("festival_id") not in valid_fest:
            idea["festival_id"] = None
        if idea.get("template_id") not in valid_tpl:
            idea["template_id"] = templates[0]["id"] if templates else None
        ai = 0
        for s in idea.get("scenes") or []:
            if s.get("type") == "ai_shot":
                ai += 1
                if ai > MAX_AI_SHOTS:
                    s["type"] = "photo_zoom"
        reels.append(idea)
    return {"posts": posts, "reels": reels, "festivals": [e["id"] for e in festivals]}, r


def caption(p: Providers, shop: dict, item: dict, confirmed_offer: Optional[str] = None, item_kind: str = "post"):
    prompt = fill(prompt_section("caption"), item_kind=item_kind, shop_name=shop.get("name"),
                  area=shop.get("area") or "Paschim Vihar", item=item, confirmed_offer=confirmed_offer,
                  shop_memory=shop.get("memory")) + _rules(shop)
    r = p.text.generate_json("caption", prompt, CAPTION_SCHEMA)
    data = dict(r.data or {})
    tags = []
    for t in data.get("hashtags") or []:
        t = "#" + re.sub(r"[^\w]", "", str(t).lstrip("#"))
        if len(t) > 1 and t.lower() not in {x.lower() for x in tags}:
            tags.append(t)
    data["hashtags"] = tags[:12]
    data["caption"] = (data.get("caption") or "").strip()
    return data, r


def _media_pool(shop: dict) -> tuple[list[dict], list[dict]]:
    mem = shop.get("memory") or {}
    return list(mem.get("best_clips") or []), list(mem.get("best_photos") or [])


def reel_script(p: Providers, shop: dict, idea: dict, target_seconds: int = 15,
                template: Optional[dict] = None, uploads: Optional[dict] = None):
    """uploads: {"photos": [asset_id...], "videos": [asset_id...]} used to fill scenes with no usable asset."""
    if template is None and idea.get("template_id"):
        template = next((t for t in load_data("trend_templates")["templates"] if t["id"] == idea["template_id"]), None)
    prompt = fill(prompt_section("reel_script"), idea=idea, shop_memory=shop.get("memory") or {},
                  template=template or "none", target_seconds=target_seconds,
                  language=shop.get("language") or "hinglish")
    prompt += ("\n\nFor ai_shot scenes, `ai_prompt` is a visual description for a 9:16 image of a mood scene: "
               "setting, light, decor, camera. Never the product, no people, no text, no logos.")
    prompt += "\n\nText styles to choose `text_style` from:\n" + json.dumps(
        [{k: st.get(k) for k in ("id", "looks_like", "best_for")} for st in load_styles()], ensure_ascii=False)
    prompt += _rules(shop)
    r = p.text.generate_json("reel_script", prompt, REEL_SCRIPT_SCHEMA)
    data = r.data or {}
    scenes = clean_scenes(data.get("scenes", []), shop, uploads or {})
    return {"title": data.get("title") or idea.get("title", ""), "scenes": scenes,
            "text_style": data.get("text_style"), "style_reason": data.get("style_reason") or ""}, r


def load_styles() -> list[dict]:
    try:
        return load_data("styles")["styles"]
    except (FileNotFoundError, KeyError):
        return [{"id": i} for i in STYLE_IDS]


STICKER = re.compile(r"\[\[.*?\]\]")


def strip_stickers(text: str) -> str:
    """Remove [[offer]] stickers: at plan time no offer is owner-confirmed (golden rule 3)."""
    return re.sub(r"\s{2,}", " ", STICKER.sub("", text or "")).strip(" |")


def clean_scenes(raw: list[dict], shop: dict, uploads: dict) -> list[Scene]:
    """Make model output safe for the renderer: known asset ids, at most 2 AI shots, sane lengths."""
    clips, photos = _media_pool(shop)
    clip_ids = {c["asset_id"] for c in clips} | set(uploads.get("videos", []))
    photo_ids = {ph["asset_id"] for ph in photos} | set(uploads.get("photos", []))
    clip_cycle = [c for c in clips] or [{"asset_id": a, "start_s": 0, "end_s": 4} for a in uploads.get("videos", [])]
    photo_cycle = [ph["asset_id"] for ph in photos] or list(uploads.get("photos", []))
    out: list[Scene] = []
    ai_count = 0
    for i, s in enumerate(raw[:6]):
        s = dict(s)
        s["id"] = f"s{i + 1}"
        src = dict(s.get("source") or {})
        src = {k: v for k, v in src.items() if v is not None}
        s.pop("render", None)
        typ = s.get("type")
        if typ == "ai_shot":
            ai_count += 1
            if ai_count > MAX_AI_SHOTS or not src.get("ai_prompt"):
                typ = "photo_zoom"
                src.pop("ai_prompt", None)
        if typ == "real_clip" and src.get("asset_id") not in clip_ids:
            if clip_cycle:
                c = clip_cycle[i % len(clip_cycle)]
                src.update(asset_id=c["asset_id"], start_s=c.get("start_s", 0), end_s=c.get("end_s", 4))
            else:
                typ = "photo_zoom"
        if typ == "real_clip":
            st, en = float(src.get("start_s") or 0), src.get("end_s")
            src["start_s"], src["end_s"] = st, float(en) if en and float(en) > st else st + 3
        if typ == "photo_zoom" and src.get("asset_id") not in photo_ids:
            if photo_cycle:
                src["asset_id"] = photo_cycle[i % len(photo_cycle)]
            else:
                continue   # nothing to show
        s["type"] = typ
        s["source"] = src
        text = dict(s.get("text") or {})
        text["content"] = strip_stickers(str(text.get("content") or ""))
        s["text"] = text
        s["duration_s"] = max(2.0, min(8.0, float(s.get("duration_s") or 3)))
        voice = s.get("voice") or {}
        s["voice"] = {"line": (voice.get("line") or None)}
        out.append(Scene(**s))
    for i, sc in enumerate(out):     # ids stay s1..sN after any dropped scenes
        sc.id = f"s{i + 1}"
    return out


def mentions_price(text: str) -> bool:
    return bool(PRICE_WORDS.search(text or ""))


def smart_edit(p: Providers, spec: ReelSpec, scene_id: str, instruction: str) -> tuple[SmartEditPatch, Any]:
    scene = spec.scene(scene_id)
    allowed = set(DEMO_EDIT_FIELDS)
    if scene.type != "ai_shot":
        allowed -= {"source.ai_prompt", "source.ai_use_still"}
    scene_json = scene.model_dump(exclude={"render"}, mode="json")
    prompt = fill(prompt_section("smart_edit"), scene=scene_json, instruction=instruction,
                  allowed_fields=sorted(allowed))
    prompt += ("\n\nValues: text.size is s, m or l; text.position is top, center or bottom; duration_s is a number "
               f"of seconds (2 to 8); source.ai_use_still is true or false. scene_id is \"{scene_id}\".")
    prompt += _rules({"language": spec.language})
    r = p.text.generate_json("smart_edit", prompt, SMART_EDIT_SCHEMA)
    patch = clean_patch(r.data or {}, scene, allowed, instruction)
    return patch, r


_ENUMS = {"text.size": {"s", "m", "l"}, "text.position": {"top", "center", "bottom"}}


def clean_patch(data: dict, scene: Scene, allowed: set[str], instruction: str) -> SmartEditPatch:
    """Keep only allowed, well-typed changes; enforce the price and cost rules ourselves."""
    changes: list[SceneChange] = []
    dropped = []
    for ch in data.get("changes") or []:
        field, value = ch.get("field"), ch.get("value")
        if field not in allowed:
            dropped.append(field)
            continue
        if field in _ENUMS:
            value = str(value).strip().lower()
            value = {"center": "center", "centre": "center", "middle": "center", "large": "l", "big": "l",
                     "small": "s", "medium": "m"}.get(value, value)
            if value not in _ENUMS[field]:
                dropped.append(field)
                continue
        elif field == "duration_s":
            try:
                value = max(2.0, min(8.0, float(value)))
            except (TypeError, ValueError):
                dropped.append(field)
                continue
        elif field == "source.ai_use_still":
            value = value if isinstance(value, bool) else str(value).strip().lower() in ("true", "1", "yes")
        else:
            value = str(value).strip()
            if field == "text.content" and not value:
                dropped.append(field)
                continue
        changes.append(SceneChange(field=field, value=value))

    texts = [instruction] + [str(c.value) for c in changes if isinstance(c.value, str)]
    needs_conf = (bool(data.get("needs_owner_confirmation")) or any(mentions_price(t) for t in texts)
                  or any(STICKER.search(t) for t in texts))
    cost = AI_PROMPT_COST_INR if any(c.field == "source.ai_prompt" for c in changes) else 0
    if any(c.field == "source.ai_use_still" and c.value is False for c in changes) and not cost:
        cost = 19   # switching back to a real AI clip
    explanation = (data.get("explanation") or "").strip()
    if not changes and not explanation:
        explanation = "Ye badlav yahan se nahi ho sakta. Neeche ke buttons se scene badlein."
    return SmartEditPatch(scene_id=scene.id, changes=changes, needs_owner_confirmation=needs_conf,
                          cost_estimate_inr=cost, explanation=explanation)
