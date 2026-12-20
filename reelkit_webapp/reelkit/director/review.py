"""Story checks the schema cannot make: would this storyboard look like a slideshow?

review()  lists what is wrong in plain words; the director gets the list and revises.
polish()  fixes the mechanical part in code: depth, easing, dead camera moves, soft fades.
"""
from __future__ import annotations

from typing import Dict, List

from ..schema import Storyboard

NANO = ("nano_edit", "nano_generate")
MIN_SHOTS = 7
MAX_SHOT_S = 2.2
MAX_UPLOADS = 6


def _shows_product(sb: Storyboard) -> Dict[str, bool]:
    """Scenes whose image comes from an owner photo, directly or through an earlier frame."""
    out: Dict[str, bool] = {}
    for s in sb.scenes:
        out[s.id] = any(r.startswith("photo:") or out.get(r[6:], False) for r in s.frame.refs)
    return out


def review(sb: Storyboard, photos: Dict[str, str]) -> List[str]:
    issues = []
    notes = {n.photo: n for n in sb.photo_notes}
    poor = {p for p, n in notes.items() if n.background == "poor"}
    owner = [p for p in photos if p != "photo:logo"]
    missing = [p for p in owner if p not in notes]
    if missing:
        issues.append(f"photo_notes has no entry for {', '.join(missing)}. Judge the background of every photo.")
    known = set(photos)
    for s in sb.scenes:
        for r in s.frame.refs:
            if r.startswith("photo:") and r not in known:
                issues.append(f"Scene '{s.id}' uses {r}, which does not exist.")

    product = _shows_product(sb)
    for s in sb.scenes:
        kind = s.frame.kind.value
        if kind in NANO and not product[s.id]:
            issues.append(f"Scene '{s.id}' does not show the owner's product. Attach the product photos in refs and "
                          "make the product the subject of the picture.")
        if kind == "source" and s.frame.refs[0] in poor:
            issues.append(f"Scene '{s.id}' shows {s.frame.refs[0]} as it is, but its background is poor. "
                          "Use nano_edit and say what the new background is.")
    made = [s for s in sb.scenes if s.frame.kind.value in NANO]
    if made and len(owner) > 1 and sum(r in owner for r in made[0].frame.refs) < 2:
        issues.append(f"Scene '{made[0].id}' is the first image and sets the product for all others. Attach every photo "
                      "that shows another side or detail of the same product, not just one.")
    loose = [s.id for s in made[1:] if not any(r.startswith("frame:") for r in s.frame.refs)]
    if loose:
        issues.append(f"Scenes {', '.join(loose)} will not match the others. Add 'frame:{made[0].id}' to their refs, next to "
                      "the product photos, so the model, room and light stay the same.")
    if sb.scenes[0].frame.kind.value != "design" and not product[sb.scenes[0].id]:
        issues.append("The first scene must already show the product.")
    if sum(s.frame.kind.value == "design" for s in sb.scenes) > 1:
        issues.append("Use at most one design scene.")

    if len(owner) > 1:
        used = {r for s in sb.scenes for r in s.frame.refs}
        unused = [p for p in owner if p not in used]
        if unused:
            issues.append(f"These photos are never used: {', '.join(unused)}. Attach them where they help.")

    uploads = sum(s.frame.kind.value in NANO for s in sb.scenes)
    if uploads > MAX_UPLOADS:
        issues.append(f"{uploads} images are too many to make by hand. Use at most {MAX_UPLOADS} and add cuts.")
    shots = sum(1 + len(s.cuts) for s in sb.scenes)
    if shots < MIN_SHOTS:
        issues.append(f"Only {shots} shots (scenes plus cuts), which plays like a slideshow. "
                      f"Reach at least {MIN_SHOTS} by adding cuts to close details.")
    for s in sb.scenes:
        times = [0.0] + [c.at for c in s.cuts] + [s.duration]
        longest = max(b - a for a, b in zip(times, times[1:]))
        if s.frame.kind.value != "design" and longest > MAX_SHOT_S + 0.01:
            issues.append(f"Scene '{s.id}' stays on one view for {longest:.1f} s. Keep every view under {MAX_SHOT_S} s: "
                          "shorten it or add a cut.")
        spots = [t.position.value for t in s.texts if t.end is None]
        if len(spots) > 1:
            issues.append(f"Scene '{s.id}' shows {len(spots)} texts at once. Give each text a start and end, one after the other.")
    return issues


_SWING = ("orbit_left", "push_in", "orbit_right", "pull_out")


def polish(sb: Storyboard) -> Storyboard:
    """Motion defaults a person would not want to think about. Story, text and images are untouched."""
    d = sb.model_dump(mode="json")
    fades, last = 0, None
    for i, s in enumerate(d["scenes"]):
        if s["frame"]["kind"] == "design":
            last = None
            continue
        cam = s["camera"]
        cam["depth"] = cam["depth"] or 0.7
        cam["intensity"] = max(cam["intensity"], 0.45)
        if cam["ease"] == "in_out":
            cam["ease"] = "ramp"
        if cam["move"] == "static" or cam["move"] == last:
            cam["move"] = next(m for k in range(4) if (m := _SWING[(i + k) % 4]) != last)
        last = cam["move"]
        for c in s["cuts"]:
            if c["move"] in ("static", last):
                c["move"] = "orbit_right" if last != "orbit_right" else "push_in"
            last = c["move"]
        tr = s["transition_in"]
        if i and tr["kind"] in ("crossfade", "dip"):
            fades += 1
            if fades > 1:    # one soft fade is a choice, a row of them is a slideshow
                s["transition_in"] = {"kind": ("cut", "whip_left", "zoom_blur")[fades % 3],
                                      "duration": (0.0, 0.3, 0.35)[fades % 3]}
    return Storyboard.model_validate(d)
