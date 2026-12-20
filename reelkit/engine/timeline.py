"""The timeline: prepares every scene once, then renders frame by frame at 30 fps into the FFmpeg pipe.

Scene i starts at the sum of the earlier durations, so captions keep the times the writer gave them. A transition
into scene i is centred on its start: for d seconds both scenes render and are mixed. The camera of a scene moves over
the whole time the scene is on screen (its transitions included), so motion never stalls during a mix.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from ..director.schema import SceneSpec, Story
from ..effects import light, registry
from ..effects import badges as badgefx
from ..effects.chat import ChatThread, Message
from ..effects.endcard import EndCard
from ..effects.panels import Panels
from ..effects.product import ProductLayer
from ..effects.transitions import TRANSITIONS
from .. import paths
from ..prep import cutout, depth as depthmap, source, upscale as upscaler
from ..text import skia_text as st
from . import camera, compose
from .depthcam import DepthCamera, DepthMove
from .encode import Writer
from .format import FINAL, PREVIEW, Format


class PreparedScene:
    def __init__(self, spec: SceneSpec, story: Story, fmt: Format, base: Path, index: int, cache_dir: Path,
                 fallback_image: Optional[str], upscale: str = "cached"):
        self.spec, self.fmt, self.index = spec, fmt, index
        self.notes: list[str] = []
        W, H = fmt.size
        c = spec.camera
        flat = spec.background == "blur" or spec.kind == "end_card"
        depth_on = not flat and (c.parallax > 0 or c.focus_pull is not None)
        self.move = camera.Move(c.move, c.amount, tuple(c.focus), c.ease, rotate=c.rotate, handheld=c.handheld,
                                margin=2 * c.parallax if depth_on else 0.0, seed=index,
                                duration=spec.duration + 0.4)
        # cuts: closer views of the same picture, each with its own move; times are scene seconds
        self.views = [(0.0, self.move)]
        for k, cut in enumerate(spec.cuts):
            end = spec.cuts[k + 1].at if k + 1 < len(spec.cuts) else spec.duration + 0.2
            self.views.append((cut.at, camera.Move(cut.move, cut.amount, tuple(cut.focus), c.ease, rotate=0.0,
                                                   handheld=c.handheld, margin=self.move.margin, seed=index * 7 + k,
                                                   duration=end - cut.at, zoom=cut.zoom)))
        luxury_card = spec.kind == "end_card" and spec.end_style == "luxury"
        image = spec.image or (fallback_image if spec.kind == "end_card" and not luxury_card else None)
        self.src = None
        self.depthcam = None
        if image:
            original = source.load_rgb(base / image)
            rgb = original
            if not flat and upscale != "off":
                up = upscaler.cached(original, cache_dir / "upscale")
                if up is None and upscale == "esrgan":
                    up = upscaler.upscale(original, cache_dir / "upscale")
                if up is not None:
                    rgb = up
                else:
                    self.notes.append(f"{image}: no Real-ESRGAN upscale cached, used Lanczos (run reelkit prep)")
            rgb = light.grade(rgb, spec.grade)
            if flat:
                darken = 0.45 if spec.kind == "end_card" else 0.42 if spec.product else 0.25
                rgb = source.blurred_background(rgb, W, H, darken=darken)
            zoom = max(camera.max_zoom(mv, rgb.shape[1], rgb.shape[0], W, H) for _, mv in self.views)
            self.src = source.fit_for_camera(rgb, W, H, zoom)
            if depth_on:
                d = depthmap.depth(original, cache_dir / "depth")
                self.depthcam = DepthCamera(self.src, d, W, H, DepthMove(c.parallax, c.parallax_axis, c.focus_pull,
                                                                          ease=c.ease))
        self.image_f = compose.to_float(self.src) if self.src is not None else None
        self.bg = np.array(compose.hex_rgb(story.shop.brand_color), np.float32)
        self.brand_bg = brand_background(self.bg, W, H) if self.src is None else None
        self.product = None
        if spec.product:
            cut = cutout.cutout(source.load_rgb(base / spec.product.image), cache_dir / "cutouts")
            k = spec.product.height * H / cut.shape[0]               # keep the cut-out near the size it is drawn at
            if k < 0.9:
                cut = cv2.resize(cut, (max(1, int(cut.shape[1] * k * 1.1)), max(1, int(cut.shape[0] * k * 1.1))),
                                 interpolation=cv2.INTER_AREA)
            p = spec.product
            self.product = ProductLayer(cut, tuple(p.center), p.height, p.enter, p.float_amount, shadow=p.shadow,
                                        reflection=p.reflection)
        self.panels = None
        if spec.kind == "panels":
            imgs = []
            for pn in spec.panels:
                original = source.load_rgb(base / pn.image)
                up = upscaler.cached(original, cache_dir / "upscale") if upscale != "off" else None
                imgs.append(light.grade(up if up is not None else original, spec.grade))
            self.panels = Panels(imgs, [tuple(pn.focus) for pn in spec.panels], [pn.label for pn in spec.panels],
                                 fmt, line_color=(1.0, 1.0, 1.0))
        self.captions = []
        for c in spec.captions:
            style = st.TextStyle(family=c.font, size=c.size, color=c.color, accent_color=c.accent_color,
                                 stroke=c.stroke)
            block = st.layout(c.text, style, fmt, accents=c.accents,
                              accent_mode="bar" if c.animation == "slide_up" else "color")
            self.captions.append(st.Caption(block, st.anchor(block, fmt, c.position),
                                            st.Animation(style=c.animation, start=c.start, end=c.end), scrim=c.scrim))
        self.chat = None
        if spec.chat:
            self.chat = ChatThread([Message(m.text, m.side) for m in spec.chat.messages], fmt, spec.chat.start,
                                   spec.chat.gap)
        self.badges = []
        for b in spec.badges:
            make = badgefx.price_tag if b.kind == "price" else badgefx.offer_badge
            kw = {"colour": b.color} if b.color else {}
            sprite = make(b.text, fmt, **kw)
            self.badges.append(badgefx.Badge(sprite, b.position[0] * W, b.position[1] * H, b.start, b.angle))
        self.effects = [(registry.get(e.name), registry.get(e.name).params(**e.params)) for e in spec.effects]
        self.endcard = None
        if spec.kind == "end_card":
            s = story.shop
            self.endcard = EndCard(fmt, s.name, s.area, s.name_local, s.whatsapp,
                                   (base / s.logo) if s.logo else None, title=spec.title, style=spec.end_style,
                                   brand=s.brand_color)
        self.cache: dict = {}

    def frame(self, t: float, p_cam: float) -> np.ndarray:
        """The scene at scene time t (seconds; may be outside [0, duration] during transitions)."""
        frame, _, _ = self.picture(t, p_cam)
        if self.chat is not None:
            self.chat.draw(frame, t)
        for cap in self.captions:
            cap.draw(frame, t, self.spec.duration)
        for b in self.badges:
            b.draw(frame, t, self.spec.duration)
        if self.endcard is not None:
            self.endcard.draw(frame, t, self.spec.duration)
        return frame                                   # clipped once per output frame, in frame_at

    def _view(self, t: float, p_cam: float):
        """(move, progress) of the view on screen at scene time t. Without cuts: the scene's move at p_cam. With
        cuts: the first view runs from the scene's first visible moment to the first cut, each later view from its
        cut to the next."""
        if len(self.views) == 1:
            return self.move, p_cam
        k = max(i for i, (at, _) in enumerate(self.views) if t >= at or i == 0)
        at, mv = self.views[k]
        if k == 0:
            first = self.views[1][0]
            lead = 0.2                                    # the scene is on screen a little before t = 0 (transition)
            return mv, (t + lead) / (first + lead)
        return mv, (t - at) / mv.duration

    def picture(self, t: float, p_cam: float):
        """The scene without its words (no captions, chat, badges or end card): (frame, camera matrix or None,
        product matrix or None). QA reads it to see what a caption sits on."""
        W, H = self.fmt.size
        if self.src is not None:
            mv, p_view = self._view(t, p_cam)
            m = camera.matrix(mv, self.src.shape[1], self.src.shape[0], W, H, p_view)
            if self.depthcam is not None:
                frame = compose.to_float(self.depthcam.render(m, min(max(p_cam, 0.0), 1.0)))
            else:
                frame = compose.to_float(camera.warp(self.src, m, W, H))
        else:
            m = None
            frame = self.brand_bg.copy()
        tt = max(t, 0.0)
        if self.panels is not None:
            self.panels.draw(frame, t)
        pm = self.product.draw(frame, tt) if self.product is not None else None
        ctx = registry.Ctx(t=tt, duration=self.spec.duration, fmt=self.fmt, seed=1000 + 17 * self.index,
                           image=self.image_f, image_m=m, product=self.product.cut if self.product else None,
                           product_m=pm, cache=self.cache)
        for eff, prm in self.effects:
            eff.fn(frame, ctx, prm)
        return frame, m, pm


def brand_background(colour: np.ndarray, W: int, H: int) -> np.ndarray:
    """The brand colour as a backdrop: lighter at the top, deeper at the bottom, with a soft vignette."""
    ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
    v = 1.12 - 0.38 * ys / H
    r = np.sqrt(((xs - W / 2) / W) ** 2 + ((ys - H / 2) / H) ** 2)
    v *= 1.0 - 0.35 * np.clip(r - 0.25, 0, 1)
    return np.clip(colour[None, None, :] * v[..., None], 0, 1).astype(np.float32)


@dataclass
class RenderResult:
    path: Optional[Path]
    frames: int
    seconds: float
    duration_s: float
    fmt: Format


class Timeline:
    def __init__(self, story: Story, base: Path, fmt: Format = FINAL, cache_dir: Optional[Path] = None,
                 upscale: str = "cached"):
        """upscale: "cached" uses Real-ESRGAN results already made by `reelkit prep`, "esrgan" makes missing ones
        (slow: minutes per image), "off" uses Lanczos only."""
        self.story, self.fmt = story, fmt
        cache_dir = cache_dir or paths.cache_dir()
        last_image = None
        self.scenes = []
        for i, s in enumerate(story.scenes):
            self.scenes.append(PreparedScene(s, story, fmt, base, i, cache_dir, fallback_image=last_image,
                                             upscale=upscale))
            last_image = s.image or last_image
        self.notes = list(dict.fromkeys(n for s in self.scenes for n in s.notes))     # each note once
        self.starts = np.cumsum([0.0] + [s.duration for s in story.scenes])
        self.total = float(self.starts[-1])
        self.d_in = [0.0] + [s.transition_in.duration if s.transition_in.name != "cut" else 0.0
                             for s in story.scenes[1:]]

    def camera_progress(self, i: int, t: float) -> float:
        """Scene i's camera progress at reel time t (its move spans the time it is on screen, transitions too)."""
        d_out = self.d_in[i + 1] if i + 1 < len(self.scenes) else 0.0
        vis0, vis1 = self.starts[i] - self.d_in[i] / 2, self.starts[i + 1] + d_out / 2
        return (t - vis0) / (vis1 - vis0)

    def _scene_frame(self, i: int, t: float) -> np.ndarray:
        return self.scenes[i].frame(t - self.starts[i], self.camera_progress(i, t))

    def frame_at(self, t: float) -> np.ndarray:
        frame = self._frame_at(t)
        return np.clip(frame, 0.0, 1.0, out=frame)

    def _frame_at(self, t: float) -> np.ndarray:
        i = int(np.searchsorted(self.starts, t, side="right") - 1)
        i = min(max(i, 0), len(self.scenes) - 1)
        if i + 1 < len(self.scenes) and self.d_in[i + 1] > 0 and t >= self.starts[i + 1] - self.d_in[i + 1] / 2:
            j = i + 1
        elif i > 0 and self.d_in[i] > 0 and t < self.starts[i] + self.d_in[i] / 2:
            j = i
        else:
            return self._scene_frame(i, t)
        d = self.d_in[j]
        p = (t - (self.starts[j] - d / 2)) / d
        spec = self.story.scenes[j].transition_in
        return TRANSITIONS[spec.name](self._scene_frame(j - 1, t), self._scene_frame(j, t), p,
                                      color=tuple(self.scenes[j].bg))

    def hook_shown_by(self) -> float:
        """When the first words of the reel are on screen (seconds): its first chat message or caption."""
        for start, sc in zip(self.starts, self.scenes):
            times = []
            if sc.chat is not None and sc.chat.items:
                times.append(sc.chat.items[0]["show"])
            times += [c.anim.start for c in sc.captions]
            if times:
                return float(start + min(times))
        return float("inf")

    @property
    def frame_count(self) -> int:
        return int(round(self.total * self.fmt.fps))

    def render(self, out: Path, music: Optional[Path] = None) -> RenderResult:
        t0 = time.time()
        n = self.frame_count
        with Writer(out, self.fmt.width, self.fmt.height, self.fmt.fps, music=music, total_s=self.total) as w:
            for k in range(n):
                w.write(compose.to_u8(self.frame_at(k / self.fmt.fps)))
        return RenderResult(out, n, time.time() - t0, n / self.fmt.fps, self.fmt)


def render(story_path, out: Path, preview: bool = False, cache_dir: Optional[Path] = None) -> RenderResult:
    """Render a story.json to an MP4. preview: 540x960, for judging changes quickly."""
    from ..director.schema import load
    story, base = load(story_path)
    tl = Timeline(story, base, PREVIEW if preview else FINAL, cache_dir)
    music = (base / story.music) if story.music else None
    return tl.render(Path(out), music)
