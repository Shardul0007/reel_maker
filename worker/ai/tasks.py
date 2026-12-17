"""Gemini tasks built on prompts/. Owner: partner.

Each function fills a prompt from prompts/<name>.md, calls providers.text.generate_json with the
schema, validates, and returns (data, ProviderResult) so the caller can log the cost.
Until implemented, they pass a short prompt to the provider, so mock mode already returns the right shape.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from config import REPO_ROOT
from models import ReelSpec, Scene, SmartEditPatch, DEMO_EDIT_FIELDS
from providers import Providers

PROMPTS = REPO_ROOT / "prompts"
DATA = REPO_ROOT / "data"


def load_prompt(name: str) -> str:
    return (PROMPTS / f"{name}.md").read_text(encoding="utf-8")


def load_data(name: str) -> Any:
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


def shop_memory(p: Providers, shop: dict, images: list[bytes], videos: list[bytes], owner_notes: str):
    # TODO(partner): fill prompts/shop_memory.md, pass images/videos, validate output.
    r = p.text.generate_json("shop_memory", f"shop memory for {shop.get('name')}", schema={}, images=images, videos=videos)
    return r.data, r


def voice_summary(p: Providers, shop: dict, transcript: str, context: str = "setup"):
    # TODO(partner): fill prompts/voice_summary.md.
    r = p.text.generate_json("voice_summary", transcript, schema={})
    return r.data, r


def weekly_ideas(p: Providers, shop: dict, week_start: str, recent_titles: list[str]):
    # TODO(partner): pick festivals in the next 14 days for shop["region"], active templates,
    #   fill prompts/ideas_mediator.md.
    festivals = load_data("festivals")["events"]
    templates = [t for t in load_data("trend_templates")["templates"] if t.get("active")]
    r = p.text.generate_json("ideas", f"{len(festivals)} festivals, {len(templates)} templates", schema={})
    return r.data, r


def caption(p: Providers, shop: dict, item: dict, confirmed_offer: str | None = None):
    # TODO(partner): fill prompts/caption.md.
    r = p.text.generate_json("caption", json.dumps(item, ensure_ascii=False), schema={})
    return r.data, r


def reel_script(p: Providers, shop: dict, idea: dict, target_seconds: int = 15):
    # TODO(partner): fill prompts/reel_script.md; return scenes that parse as models.Scene.
    r = p.text.generate_json("reel_script", json.dumps(idea, ensure_ascii=False), schema={})
    scenes = [Scene(**s) for s in r.data.get("scenes", [])]
    return {"title": r.data.get("title", ""), "scenes": scenes}, r


def smart_edit(p: Providers, spec: ReelSpec, scene_id: str, instruction: str) -> tuple[SmartEditPatch, Any]:
    # TODO(partner): fill prompts/smart_edit.md with the scene JSON and DEMO_EDIT_FIELDS.
    scene = spec.scene(scene_id)
    r = p.text.generate_json("smart_edit", f"{scene.model_dump_json()}\n{instruction}\n{sorted(DEMO_EDIT_FIELDS)}", schema={})
    patch = SmartEditPatch(**{**r.data, "scene_id": scene_id})
    return patch, r
