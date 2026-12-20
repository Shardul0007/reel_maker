"""Timeline: lays scenes on a clock with overlapping transitions and renders frames.

Deterministic: the same storyboard, frames and settings give the same video.
The engine makes no creative decisions and calls no model.
"""
from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

import cv2
import numpy as np

from . import design
from .camera import CameraRig
from .effects import Finish, SceneFX, grade
from .endcard import EndCardRenderer
from .text import TextBlock
from .transitions import Transitioner
from .util import clamp01, cover, ease


def _crop(img: Optional[np.ndarray], box) -> Optional[np.ndarray]:
    if img is None:
        return None
    ih, iw = img.shape[:2]
    x, y, w, h = box
    return img[int(y * ih):int((y + h) * ih), int(x * iw):int((x + w) * iw)]


class SceneRenderer:
    def __init__(self, scene, image: Optional[np.ndarray], style, W, H, seed: float, exit_at: Optional[float] = None,
                 depth: Optional[np.ndarray] = None):
        self.scene = scene
        self.dur = scene.duration
        self.W, self.H = W, H
        fr = scene.frame
        self.gobo = None
        self.rig = None
        preset = style.preset.value
        if fr.kind.value == "design":
            dk = fr.design.value
            c1 = fr.color or style.brand_color
            if dk == "gobo_leaves":
                self.gobo = design.GoboLeaves(W, H, c1, seed=int(seed * 10) + 3)
            else:
                img = {"gradient": lambda: design.gradient(W, H, c1, fr.color2 or "#000000"),
                       "velvet": lambda: design.velvet(W, H, c1),
                       "solid": lambda: design.solid(W, H, c1)}[dk]()
                self.rig = CameraRig(img, scene.camera, W, H, self.dur, seed)
        else:
            img = image
            if fr.crop:
                ih, iw = img.shape[:2]
                x, y, w, h = fr.crop
                img = img[int(y * ih):int((y + h) * ih), int(x * iw):int((x + w) * iw)]
                depth = _crop(depth, fr.crop)
            img = grade(img, preset)
            first = scene.cuts[0].at if scene.cuts else self.dur
            self.rig = CameraRig(img, scene.camera, W, H, first, seed, depth)
        self.fx = SceneFX(scene.effects, self.rig, W, H, scene.cuts[0].at if scene.cuts and fr.kind.value != "design" else self.dur,
                          seed)
        # views: (start, rig, effects). Cuts jump to another part of the same image.
        self.views = [(0.0, self.rig, self.fx)]
        self.view = self.views[0]
        if scene.cuts and fr.kind.value != "design":
            ends = [c.at for c in scene.cuts[1:]] + [self.dur]
            for k, (c, end) in enumerate(zip(scene.cuts, ends), 1):
                cam = scene.camera.model_copy(update={"move": c.move, "intensity": c.intensity, "focus": (0.5, 0.5)})
                rig = CameraRig(_crop(img, c.crop), cam, W, H, end - c.at, seed + k * 0.7, _crop(depth, c.crop))
                self.views.append((c.at, rig, SceneFX(scene.effects, rig, W, H, end - c.at, seed + k * 0.7)))
        self.focus_pull = next((e.intensity for e in scene.effects if e.kind.value == "focus_pull"), None)
        self.texts = [TextBlock(ov, style, W, H, self.dur) for ov in scene.texts]
        if exit_at is not None:   # text leaves before the next transition starts
            for tb in self.texts:
                tb.end = min(tb.end, max(tb.start + 0.6, exit_at))

    def render(self, t: float) -> np.ndarray:
        t = min(max(t, 0.0), self.dur)
        M = None
        if self.gobo is not None:
            frame = self.gobo.render(t)
        else:
            view = next(v for v in reversed(self.views) if t >= v[0])
            start, rig, fx = view
            if view is not self.view:      # new picture behind the text: decide its shading again
                self.view = view
                for tb in self.texts:
                    tb.scrim, tb._scrim_checked = None, False
            if start > 0:
                frame = rig.render(t - start)
                frame = fx.apply(frame, t - start, rig.matrix(t - start))
                for tb in self.texts:
                    tb.draw(frame, t)
                return frame
            M = self.rig.matrix(t)
            frame = self.rig.render(t, M=M)
            if self.focus_pull:
                k = 1 - ease("in_out", clamp01(t / (self.dur * 0.55)))
                if k > 0.01:
                    blur = self.rig.render(t, src=self.rig.blurred(), M=M)
                    frame = cv2.addWeighted(frame, 1 - k * self.focus_pull, blur, k * self.focus_pull, 0)
        frame = self.fx.apply(frame, t, M)
        for tb in self.texts:
            tb.draw(frame, t)
        return frame


class EndSegment:
    def __init__(self, ec: EndCardRenderer):
        self.ec = ec
        self.dur = ec.dur

    def render(self, t):
        return self.ec.render(min(max(t, 0.0), self.dur))


@dataclass
class Slot:
    seg: object
    start: float
    dur: float
    trans: str
    tdur: float


class Encoder:
    def __init__(self, path, W, H, fps, crf=19, preset="veryfast"):
        self.p = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
             "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
             "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p",
             "-movflags", "+faststart", path],
            stdin=subprocess.PIPE)

    def write(self, frame):
        self.p.stdin.write(frame.tobytes())

    def close(self):
        self.p.stdin.close()
        if self.p.wait() != 0:
            raise RuntimeError("ffmpeg failed")


def build_slots(sb, images: Dict[str, np.ndarray], W, H, logo=None, depths=None) -> List[Slot]:
    slots: List[Slot] = []
    t = 0.0
    prev_dur = None
    for i, sc in enumerate(sb.scenes):
        if i + 1 < len(sb.scenes):
            nt = sb.scenes[i + 1].transition_in
            nxt = 0.0 if nt.kind.value == "cut" else min(nt.duration, 0.9 * min(sc.duration, sb.scenes[i + 1].duration))
        else:
            nxt = min(0.45, 0.9 * sc.duration) if sb.end_card else 0.0
        seg = SceneRenderer(sc, images.get(sc.id), sb.style, W, H, seed=i * 1.37 + 0.5, exit_at=sc.duration - nxt,
                            depth=(depths or {}).get(sc.id))
        tk, td = sc.transition_in.kind.value, sc.transition_in.duration
        if i == 0 or tk == "cut":
            td = 0.0
        else:
            td = min(td, 0.9 * min(sc.duration, prev_dur))
            t -= td
        slots.append(Slot(seg, t, sc.duration, tk if i else "cut", td))
        t += sc.duration
        prev_dur = sc.duration
    if sb.end_card:
        ec = EndCardRenderer(sb, W, H, logo)
        td = min(0.45, 0.9 * prev_dur)
        t -= td
        slots.append(Slot(EndSegment(ec), t, ec.dur, "crossfade", td))
    return slots


def render_video(sb, images, out_path, W=1080, H=1920, fps=30, logo=None,
                 progress: Optional[Callable[[float], None]] = None, crf=19, stills_at=None,
                 depths: Optional[Dict[str, np.ndarray]] = None):
    t0 = time.time()
    slots = build_slots(sb, images, W, H, logo, depths)
    prep = time.time() - t0
    total = slots[-1].start + slots[-1].dur
    n = int(round(total * fps))
    trans = Transitioner(W, H, sb.style.brand_color)
    finish = Finish(W, H)
    enc = Encoder(out_path, W, H, fps, crf=crf) if out_path else None
    stills = {}
    want = set(int(round(s * fps)) for s in (stills_at or []))
    for fi in range(n):
        t = fi / fps
        active = [s for s in slots if s.start - 1e-6 <= t < s.start + s.dur]
        if not active:
            active = [slots[-1]]
        if len(active) >= 2:
            a, b = active[-2], active[-1]
            p = clamp01((t - b.start) / max(b.tdur, 1e-6))
            fa = a.seg.render(t - a.start)
            fb = b.seg.render(t - b.start)
            frame = trans(b.trans, fa, fb, p)
        else:
            s = active[0]
            frame = s.seg.render(t - s.start)
        frame = finish.apply(frame, fi)
        if fi in want:
            stills[fi / fps] = frame.copy()
        if enc:
            enc.write(frame)
        if progress and fi % 30 == 0:
            progress(fi / n)
    if enc:
        enc.close()
    return {"frames": n, "duration": round(total, 2), "prep_s": round(prep, 2),
            "render_s": round(time.time() - t0, 2), "stills": stills,
            "scene_starts": [(getattr(s.seg, 'scene', None).id if hasattr(s.seg, 'scene') else 'end_card', round(s.start, 2)) for s in slots]}
