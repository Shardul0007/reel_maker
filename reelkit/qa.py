"""QA: look at what the reel actually shows before anyone posts it.

Errors (the reel should not go out as it is):
    covers_subject     a caption sits on the product (or the person wearing it) in a shot where it has a clear outline
                       and a plainer spot exists (only a warning when the subject fills the shot)
    low_contrast       a caption would be hard to read on the picture behind it
    outside_safe_zone  a caption or badge runs under Instagram's buttons or header
    duration           the reel is not 10 to 15 seconds long (the plan's length; 15.5 s allowed for rounding)
    ai_label           no end card, so no "AI-generated images" label

check() measures each caption on the picture it is drawn over (the scene without its words, at the moment the
caption has landed), in frame pixels. fix() makes the one change QA can make safely on its own: a soft dark backing
behind a low-contrast caption, and a caption on the product moved to where the shot is plain (its words unchanged).
Anything else goes back to the writer or the owner. render_checked() checks, fixes, checks again, renders and writes
the report next to the reel.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from . import paths
from .director.schema import Story, load
from .effects.endcard import AI_LABEL
from .engine import compose
from .engine.format import FINAL, PREVIEW, SAFE_BOTTOM, SAFE_LEFT, SAFE_RIGHT, SAFE_TOP, Format
from .engine.timeline import PreparedScene, RenderResult, Timeline
from .prep import cutout, source
from .text import skia_text as st

MIN_S, MAX_S = 10.0, 15.5
COVER_MAX = 0.30          # share of a caption's box that may sit on the subject
HEAD_MAX = 0.08           # ... and on the head of a person (scenes marked subject: person)
HEAD_SHARE = 0.3          # the top 30% of a person's outline: hair to chin in a three-quarter portrait
CLEAR_SUBJECT = (0.08, 0.6)   # the subject's share of the photo: outside this it is a close-up or a scene, not a subject
CONTRAST_MIN = 2.6        # text against the brightest (or darkest) tenth of what is behind it; captions have a shadow
SCRIM = 0.55              # the backing fix() adds


@dataclass
class Finding:
    kind: str
    scene: str
    detail: str
    severity: str = "error"           # "error" or "warn"
    t: Optional[float] = None         # reel seconds where it shows
    caption: Optional[int] = None     # index in the scene's captions
    move_to: Optional[tuple[float, float]] = None   # covers_subject: the caption centre (frame fractions) that covers least

    def line(self) -> str:
        at = f" at {self.t:.1f}s" if self.t is not None else ""
        return f"{self.severity} {self.kind} in {self.scene}{at}: {self.detail}"


@dataclass
class Report:
    findings: list[Finding] = field(default_factory=list)
    duration: float = 0.0
    measures: list[dict] = field(default_factory=list)   # per caption: cover and contrast, for tuning and the record

    @property
    def ok(self) -> bool:
        return not any(f.severity == "error" for f in self.findings)

    def to_dict(self) -> dict:
        return {"ok": self.ok, "duration": round(self.duration, 2), "findings": [asdict(f) for f in self.findings],
                "measures": self.measures}


def _luminance(rgb: np.ndarray) -> np.ndarray:
    """WCAG relative luminance of float sRGB in [0, 1]."""
    c = np.clip(rgb, 0, 1)
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return lin @ np.array([0.2126, 0.7152, 0.0722], np.float32)


def _ratio(a: float, b: float) -> float:
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def _head(sub: np.ndarray) -> np.ndarray:
    """The top HEAD_SHARE of the subject's height, inside its outline: where a standing person's face is. Used only
    for scenes whose template says the photo shows a person (there is no face detector here)."""
    rows = np.nonzero(sub.mean(axis=1) > 0.01)[0]
    head = np.zeros_like(sub)
    if len(rows):
        top, bottom = rows[0], rows[-1]
        cut = top + int(HEAD_SHARE * (bottom - top + 1))
        head[top:cut] = sub[top:cut]
    return head


def _subject_mask(sc: PreparedScene, base: Path, cache_dir: Path, m, pm, W: int, H: int):
    """(subject, head) in the frame as 0/1 float masks, or None when the shot has no clear subject to keep clear.
    A floating product cut-out has no head."""
    if sc.product is not None and pm is not None:
        a = cv2.warpAffine(np.ascontiguousarray(sc.product.cut[..., 3]), pm, (W, H), flags=cv2.INTER_LINEAR)
        sub = (a > 0.5).astype(np.float32)
        return sub, np.zeros_like(sub)
    if sc.src is None or m is None or not sc.spec.image or sc.spec.background == "blur" or sc.spec.kind != "image":
        return None
    alpha = cutout.full_mask(source.load_rgb(base / sc.spec.image), cache_dir / "cutouts")
    share = float((alpha > 0.5).mean())
    if not CLEAR_SUBJECT[0] <= share <= CLEAR_SUBJECT[1]:
        return None
    a = cv2.resize(alpha, (sc.src.shape[1], sc.src.shape[0]), interpolation=cv2.INTER_LINEAR)
    sub = (cv2.warpAffine(a, m, (W, H), flags=cv2.INTER_LINEAR) > 0.5).astype(np.float32)
    return sub, (_head(sub) if sc.spec.subject == "person" else np.zeros_like(sub))


def _visible_box(sprite: np.ndarray, cx: float, cy: float):
    """The box of a sprite's visible pixels (its margin for shadow and rotation does not count), centred at cx, cy."""
    ys, xs = np.nonzero(sprite[..., 3] > 0.05)
    h, w = sprite.shape[:2]
    if len(xs) == 0:
        return cx, cy, cx, cy
    return cx - w / 2 + xs.min(), cy - h / 2 + ys.min(), cx - w / 2 + xs.max() + 1, cy - h / 2 + ys.max() + 1


def _score(cover: float, head: float) -> float:
    return cover + 2.0 * head                  # a head pixel counts three times


def _best_place(sub: np.ndarray, head: np.ndarray, bw: float, bh: float, cx: float, cy: float, W: int, H: int):
    """Where in the safe zone a bw x bh caption covers the least subject, the head weighing most:
    (cover, head cover, x, y) in frame fractions. Same column first (the layout keeps its shape), then left and right;
    ties go to the nearest."""
    integ, hinteg = cv2.integral(sub), cv2.integral(head)
    best = None
    xs = [cx] + [x for x in np.arange(SAFE_LEFT + bw / W / 2, SAFE_RIGHT - bw / W / 2 + 1e-6, 0.04) if abs(x - cx) > 0.02]
    for x in xs:
        for y in np.arange(SAFE_TOP + bh / H / 2, SAFE_BOTTOM - bh / H / 2 + 1e-6, 0.01):
            x0, y0 = int(round(x * W - bw / 2)), int(round(y * H - bh / 2))
            x1, y1 = min(x0 + int(bw), W), min(y0 + int(bh), H)
            x0, y0 = max(x0, 0), max(y0, 0)
            area = max((x1 - x0) * (y1 - y0), 1)
            cover = (integ[y1, x1] - integ[y0, x1] - integ[y1, x0] + integ[y0, x0]) / area
            hc = (hinteg[y1, x1] - hinteg[y0, x1] - hinteg[y1, x0] + hinteg[y0, x0]) / area
            key = (round(_score(cover, hc), 2), abs(x - cx) * 2 + abs(y - cy))
            if best is None or key < best[0]:
                best = (key, float(cover), float(hc), float(x), float(y))
    return best[1:]


def _box_ok(x0, y0, x1, y1, W, H) -> bool:
    tol = 1.0
    return (x0 >= SAFE_LEFT * W - tol and x1 <= SAFE_RIGHT * W + tol and
            y0 >= SAFE_TOP * H - tol and y1 <= SAFE_BOTTOM * H + tol)


def check(story: Story, base: Path, fmt: Format = PREVIEW, cache_dir: Optional[Path] = None,
          timeline: Optional[Timeline] = None) -> Report:
    base = Path(base)
    cache_dir = cache_dir or paths.cache_dir()
    tl = timeline or Timeline(story, base, fmt, cache_dir=cache_dir)
    W, H = tl.fmt.size
    rep = Report(duration=tl.total)
    if not MIN_S <= tl.total <= MAX_S:
        rep.findings.append(Finding("duration", "reel", f"{tl.total:.1f}s; a reel should be {MIN_S:.0f} to 15 s"))
    if not any(s.endcard is not None for s in tl.scenes):
        rep.findings.append(Finding("ai_label", "reel", f"no end card, so the '{AI_LABEL}' label is missing"))

    for i, sc in enumerate(tl.scenes):
        sid = sc.spec.id or f"scene {i + 1}"
        for b in sc.badges:
            if not _box_ok(*_visible_box(b.sprite, b.x, b.y), W, H):
                rep.findings.append(Finding("outside_safe_zone", sid, "a badge runs outside the safe zone",
                                            t=float(tl.starts[i] + b.start)))
        for k, cap in enumerate(sc.captions):
            x0, y0, x1, y1 = cap.box()
            end = cap.anim.end if cap.anim.end is not None else sc.spec.duration
            t_local = min(cap.anim.start + 0.8, (cap.anim.start + end) / 2)
            t_reel = float(tl.starts[i] + t_local)
            if not _box_ok(x0, y0, x1, y1, W, H):
                rep.findings.append(Finding("outside_safe_zone", sid, "the caption runs outside the safe zone",
                                            t=t_reel, caption=k))
            frame, m, pm = sc.picture(t_local, tl.camera_progress(i, t_reel))
            if cap.scrim > 0:                                  # measure what the viewer gets: with the backing
                compose.place(frame, st.scrim_sprite(cap.block, cap.scrim), (x0 + x1) / 2, (y0 + y1) / 2)
            ix0, iy0 = max(int(x0), 0), max(int(y0), 0)
            ix1, iy1 = min(int(np.ceil(x1)), W), min(int(np.ceil(y1)), H)
            text = sc.spec.captions[k]
            l_text = float(_luminance(np.array(compose.hex_rgb(text.color), np.float32)))
            # contrast is measured behind the words drawn straight on the picture: words on a highlight bar carry
            # their own background
            bare = [w for w in cap.block.words if not (w.accent and cap.block.accent_mode == "bar")]
            parts = []
            for w in bare:
                h, wd = w.sprite.shape[:2]
                cx, cy = x0 + w.x, y0 + w.y
                a0, b0 = max(int(cx - wd / 2), 0), max(int(cy - h / 2), 0)
                a1, b1 = min(int(cx + wd / 2) + 1, W), min(int(cy + h / 2) + 1, H)
                if a1 > a0 and b1 > b0:
                    parts.append(_luminance(frame[b0:b1, a0:a1]).ravel())
            lum = np.concatenate(parts) if parts else np.zeros(0, np.float32)
            l_bg = float(np.percentile(lum, 90 if l_text > 0.4 else 10)) if lum.size else (0.0 if l_text > 0.4 else 1.0)
            contrast = _ratio(l_text, l_bg)
            masks = _subject_mask(sc, base, cache_dir, m, pm, W, H)
            cover = hcover = 0.0
            if masks is not None and iy1 > iy0 and ix1 > ix0:
                cover = float(masks[0][iy0:iy1, ix0:ix1].mean())
                hcover = float(masks[1][iy0:iy1, ix0:ix1].mean())
            rep.measures.append({"scene": sid, "caption": k, "text": text.text, "cover": round(cover, 3),
                                 "head": round(hcover, 3), "contrast": round(contrast, 2), "scrim": cap.scrim})
            if cover > COVER_MAX or hcover > HEAD_MAX:
                c2, h2, mx, my = _best_place(*masks, x1 - x0, y1 - y0, (x0 + x1) / 2 / W, (y0 + y1) / 2 / H, W, H)
                better = (c2 <= COVER_MAX and h2 <= HEAD_MAX) or _score(c2, h2) < _score(cover, hcover) - 0.2
                what = f"{hcover:.0%} of its box on the head" if hcover > HEAD_MAX else f"{cover:.0%} of its box"
                rep.findings.append(Finding(
                    "covers_subject", sid, f"'{text.text}' covers {what} of the subject"
                    + (f"; at ({mx:.2f}, {my:.2f}) it would cover {c2:.0%}" if better else "; no clear spot in this shot"),
                    # an error when a plainer spot exists (fix moves it there); a warning when the subject fills the
                    # shot and no spot is better: the owner sees it, the reel can still go out
                    severity="error" if better else "warn",
                    t=t_reel, caption=k, move_to=(round(mx, 3), round(my, 3)) if better else None))
            if contrast < CONTRAST_MIN:
                rep.findings.append(Finding("low_contrast", sid, f"'{text.text}' has contrast {contrast:.1f} "
                                            f"against the picture (needs {CONTRAST_MIN})", t=t_reel, caption=k))
    return rep


def fix(story: Story, report: Report) -> tuple[Story, list[str]]:
    """The changes QA can make on its own; the words never change. A caption on the product moves to where it covers
    the least; a caption that is hard to read gets a soft dark backing. Moving comes first: the new spot may read
    fine without a backing, so the backing waits for the next check. Returns the new story and what changed."""
    moves = {(f.scene, f.caption): f.move_to for f in report.findings
             if f.kind == "covers_subject" and f.move_to is not None}
    dark = {(f.scene, f.caption) for f in report.findings if f.kind == "low_contrast" and f.caption is not None}
    if not moves and not dark:
        return story, []
    d = story.model_dump()
    notes = []
    for i, s in enumerate(d["scenes"]):
        sid = s.get("id") or f"scene {i + 1}"
        for k, c in enumerate(s.get("captions") or []):
            if (sid, k) in moves:
                c["position"] = list(moves[(sid, k)])
                notes.append(f"{sid}: moved '{c['text']}' off the product")
            elif (sid, k) in dark and c.get("scrim", 0) < SCRIM:
                c["scrim"] = SCRIM
                notes.append(f"{sid}: backing behind '{c['text']}' for contrast")
    return Story.model_validate(d), notes


def check_and_fix(story: Story, base: Path, cache_dir: Optional[Path] = None, rounds: int = 3):
    """check, fix, check again until nothing more can be fixed. Returns (story, report, notes)."""
    notes: list[str] = []
    rep = check(story, base, PREVIEW, cache_dir)
    for _ in range(rounds):
        story, more = fix(story, rep)
        if not more:
            break
        notes += more
        rep = check(story, base, PREVIEW, cache_dir)
    return story, rep, notes


@dataclass
class Checked:
    ok: bool
    report: Report
    render: RenderResult
    fixed: list[str]


def render_checked(story_path, out: Path, preview: bool = False, cache_dir: Optional[Path] = None) -> Checked:
    """Check, fix what can be fixed, check again, render, and write <out>.qa.json. The reel is rendered either way
    (the owner sees it), and the report says whether it should go out."""
    story, base = load(story_path)
    fmt = PREVIEW if preview else FINAL
    cache_dir = cache_dir or paths.cache_dir()
    story, rep, fixed = check_and_fix(story, base, cache_dir)   # QA at preview size: the layout scales with the frame
    res = Timeline(story, base, fmt, cache_dir=cache_dir).render(Path(out))
    data = rep.to_dict() | {"fixed": fixed, "rendered": str(out), "render_seconds": round(res.seconds, 1)}
    Path(out).with_suffix(".qa.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return Checked(rep.ok, rep, res, fixed)
