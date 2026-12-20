"""Shot list: what the person has to make by hand, in story order. No web code, no model calls."""
from __future__ import annotations

import os
import re
from typing import Dict, List, Optional, Tuple

from .frames import find_frame
from .schema import Scene, Storyboard

UPLOAD_KINDS = ("nano_edit", "nano_generate")


def needs_upload(scene: Scene) -> bool:
    return scene.frame.kind.value in UPLOAD_KINDS


def full_prompt(scene: Scene, sb: Storyboard) -> Optional[str]:
    """The director's prompt plus the rules every product image needs, ready to paste."""
    if not needs_upload(scene):
        return scene.frame.prompt
    refs = scene.frame.refs
    text = scene.frame.prompt.strip()
    for i, r in enumerate(refs, 1):     # Gemini sees attachments in order, not our ids
        text = re.sub(re.escape(r) + r"(?![\w-])", f"attached image {i}", text)
    lines = [text]
    photos = [str(i) for i, r in enumerate(refs, 1) if r.startswith("photo:")]
    frames = [str(i) for i, r in enumerate(refs, 1) if r.startswith("frame:")]
    if photos:
        lines.append(f"The product is in attached image {' and '.join(photos)}. Copy it exactly: same fabric and colour, "
                     "same embroidery motifs in the same places, same shape, borders and trims. Do not redesign or simplify it.")
        problems = [(n.problem or n.shows).rstrip(". ") for n in sb.photo_notes if n.photo in refs and n.background == "poor"]
        lines.append("Take only the product from the photos. Remove their background completely" +
                     (f" ({'; '.join(dict.fromkeys(problems))})" if problems else "") +
                     ", show the product upright, clean and well lit in the new setting.")
    if frames:
        lines.append(f"Keep the same person, room, light and colours as attached image {' and '.join(frames)}.")
    lines.append("Photoreal vertical 9:16 photo, sharp product, background softly out of focus. No text, logo or watermark.")
    return "\n\n".join(lines)


def fixes_background(scene: Scene, sb: Storyboard) -> bool:
    poor = {n.photo for n in sb.photo_notes if n.background == "poor"}
    return needs_upload(scene) and any(r in poor for r in scene.frame.refs)


def instructions_for(scene: Scene, photos: Optional[Dict[str, str]] = None) -> str:
    """One plain line telling the person how to make this frame.

    Pass `photos` (id -> path) to name the real files; without it the photo ids are used.
    """
    if not needs_upload(scene):
        return "Nothing to do: this frame is made automatically."
    names = []
    for ref in scene.frame.refs:
        kind, name = ref.split(":", 1)
        if kind == "frame":
            names.append(f"frame '{name}'")
        else:
            names.append(os.path.basename((photos or {}).get(ref, name)))
    attach = f"attach: {', '.join(names)}. Paste" if names else "with nothing attached. Paste"
    return f"Open the Gemini app, {attach} this prompt. Download the image full size as 9:16."


def shot_list(sb: Storyboard, frames_dir: str, photos: Dict[str, str]) -> List[dict]:
    """One entry per scene, in story order:
    {scene_id, order, purpose, kind, prompt, refs: [{id, kind: 'photo'|'frame', path|None, ready: bool}],
     needs_upload: bool, uploaded: bool, path|None, blocked_by: [scene_ids], duration, texts: [...]}"""
    shots: List[dict] = []
    # scene id -> (image path or None, scenes whose upload it is waiting for)
    made: Dict[str, Tuple[Optional[str], List[str]]] = {}
    for order, sc in enumerate(sb.scenes, 1):
        refs, blocked_by = [], []
        for ref in sc.frame.refs:
            kind, name = ref.split(":", 1)
            if kind == "frame":
                path, waiting = made[name]
                blocked_by += [w for w in waiting if w not in blocked_by]
            else:
                path = photos.get(ref)
            refs.append({"id": ref, "kind": kind, "path": path, "ready": path is not None})

        upload = needs_upload(sc)
        if upload:
            path = find_frame(frames_dir, sc.id)
            made[sc.id] = (path, [] if path else [sc.id])
        elif sc.frame.kind.value == "source":
            path = refs[0]["path"]
            made[sc.id] = (path, blocked_by)
        else:   # design: drawn in code, so there is no file and nothing to wait for
            path = None
            made[sc.id] = (None, [])
        shots.append({
            "scene_id": sc.id, "order": order, "purpose": sc.purpose, "kind": sc.frame.kind.value,
            "prompt": full_prompt(sc, sb), "refs": refs, "needs_upload": upload,
            "uploaded": upload and path is not None, "path": path, "blocked_by": blocked_by,
            "duration": sc.duration, "texts": [t.model_dump(mode="json") for t in sc.texts],
        })
    return shots
