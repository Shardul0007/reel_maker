"""Light: shimmer sweep, star glints, gold dust (milestone 1) and colour grades.

Glints and the shimmer mask are found in the source image's own pixels (or the product cut-out's) and carried to the
frame through the camera matrix, so they stay on the zari or the stone while the camera moves.
"""
from __future__ import annotations

import math
from typing import Literal

import cv2
import numpy as np
from pydantic import BaseModel, ConfigDict, Field


class Params(BaseModel):
    """Effect parameters: unknown names are refused, so a typo in story.json fails loudly."""
    model_config = ConfigDict(extra="forbid")

from ..engine import camera, compose
from ..engine.easing import ease
from .registry import Ctx, effect

Target = Literal["auto", "image", "product"]


def _target(ctx: Ctx, on: str):
    """(source RGB, alpha or None, matrix) the effect works on."""
    use_product = on == "product" or (on == "auto" and ctx.product is not None)
    if use_product:
        if ctx.product is None:
            raise ValueError("effect asks for the product, but the scene has no product layer")
        a = ctx.product[..., 3]
        rgb = np.where(a[..., None] > 1e-4, ctx.product[..., :3] / np.maximum(a[..., None], 1e-4), 0)
        return rgb, a, ctx.product_m
    return ctx.image, None, ctx.image_m


def _luma(rgb: np.ndarray) -> np.ndarray:
    return rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114


# ------------------------------------------------------------------ shimmer sweep

class ShimmerParams(Params):
    on: Target = "auto"
    start: float = Field(0.15, ge=0, le=1, description="when the sweep starts, share of the scene")
    length: float = Field(0.55, gt=0, le=1, description="how long the sweep takes, share of the scene")
    width: float = Field(0.10, gt=0.01, le=0.5, description="band width, share of the frame diagonal")
    angle: float = Field(28, ge=-89, le=89, description="band tilt in degrees")
    strength: float = Field(0.55, ge=0, le=1.5)
    color: str = "#FFF3D6"
    threshold: float = Field(0.45, ge=0, le=0.95, description="only parts brighter than this shine")


@effect("shimmer", "light", ShimmerParams)
def shimmer(frame: np.ndarray, ctx: Ctx, prm: ShimmerParams) -> None:
    """A band of light sweeps across bright metal or embroidery."""
    local = (ctx.p - prm.start) / prm.length
    if local <= 0 or local >= 1:
        return
    H, W = frame.shape[:2]
    key = ("shimmer_mask", prm.on, prm.threshold)
    if key not in ctx.cache:
        rgb, alpha, _ = _target(ctx, prm.on)
        luma = _luma(rgb)
        m = np.clip((luma - prm.threshold) / max(1e-3, 0.95 - prm.threshold), 0, 1) ** 1.4
        if alpha is not None:
            m *= alpha
        ctx.cache[key] = m.astype(np.float32)
    _, _, mat = _target(ctx, prm.on)
    mask = cv2.warpAffine(ctx.cache[key], mat, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    gkey = ("shimmer_grid", W, H, prm.angle)
    if gkey not in ctx.cache:
        th = math.radians(prm.angle)
        ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
        d = (xs * math.cos(th) + ys * math.sin(th))
        ctx.cache[gkey] = (d - d.min()) / (d.max() - d.min())
    d = ctx.cache[gkey]
    c = -prm.width + (1 + 2 * prm.width) * ease("in_out_sine", local)
    band = np.exp(-(((d - c) / prm.width) ** 2) * 4.0)
    light = (band * mask * prm.strength)[..., None] * np.array(compose.hex_rgb(prm.color), np.float32)
    compose.screen(frame, np.clip(light, 0, 1))


# ------------------------------------------------------------------ star glints

class GlintParams(Params):
    on: Target = "auto"
    count: int = Field(6, ge=1, le=24)
    size: float = Field(0.07, gt=0.01, le=0.2, description="star width, share of the frame width")
    rate: float = Field(0.7, gt=0, le=3, description="twinkles per second per star")
    strength: float = Field(1.0, ge=0, le=2)
    color: str = "#FFF8E7"
    spacing: float = Field(0.10, ge=0.02, le=0.5, description="minimum gap between stars, share of the source width")


def _star(size_px: int, color) -> np.ndarray:
    """A 4-point star (2 long rays, 2 short diagonals, soft core) as premultiplied additive RGBA."""
    r = max(4, size_px // 2)
    ys, xs = np.mgrid[-r:r + 1, -r:r + 1].astype(np.float32)
    thin = max(0.8, r * 0.035)
    core = np.exp(-(xs ** 2 + ys ** 2) / (2 * (r * 0.07) ** 2))
    glow = 0.35 * np.exp(-(xs ** 2 + ys ** 2) / (2 * (r * 0.22) ** 2))
    rays = np.exp(-(ys / thin) ** 2) * np.exp(-np.abs(xs) / (r * 0.30)) + \
        np.exp(-(xs / thin) ** 2) * np.exp(-np.abs(ys) / (r * 0.30))
    u, v = (xs + ys) / math.sqrt(2), (xs - ys) / math.sqrt(2)
    diag = 0.45 * (np.exp(-(v / thin) ** 2) * np.exp(-np.abs(u) / (r * 0.13)) +
                   np.exp(-(u / thin) ** 2) * np.exp(-np.abs(v) / (r * 0.13)))
    a = np.clip(core + glow + rays + diag, 0, 1.5)
    out = np.zeros((*a.shape, 4), np.float32)
    out[..., :3] = a[..., None] * np.array(color, np.float32)
    out[..., 3] = np.clip(a, 0, 1)
    return out


def glint_points(rgb: np.ndarray, alpha, count: int, spacing: float) -> np.ndarray:
    """The brightest small highlights (local maxima of blurred luminance), at least spacing apart. (N, 2) px."""
    luma = _luma(rgb).astype(np.float32)
    h, w = luma.shape
    blur = cv2.GaussianBlur(luma, (0, 0), max(1.0, w / 400))
    peak = blur == cv2.dilate(blur, np.ones((9, 9), np.uint8))
    score = blur.copy()
    if alpha is not None:
        score *= (alpha > 0.6)
    margin = int(0.04 * w)
    score[:margin], score[-margin:], score[:, :margin], score[:, -margin:] = 0, 0, 0, 0
    ys, xs = np.nonzero(peak & (score > 0.5))
    order = np.argsort(-score[ys, xs])
    chosen, gap = [], spacing * w
    for i in order:
        p = np.array([xs[i], ys[i]], np.float64)
        if all(np.hypot(*(p - q)) >= gap for q in chosen):
            chosen.append(p)
            if len(chosen) == count:
                break
    return np.array(chosen).reshape(-1, 2)


@effect("glints", "light", GlintParams)
def glints(frame: np.ndarray, ctx: Ctx, prm: GlintParams) -> None:
    """Star glints twinkle on the brightest points (diamonds, zari)."""
    key = ("glints", prm.on, prm.count, prm.spacing)
    if key not in ctx.cache:
        rgb, alpha, _ = _target(ctx, prm.on)
        pts = glint_points(rgb, alpha, prm.count, prm.spacing)
        rng = np.random.default_rng(ctx.seed + 11)
        ctx.cache[key] = (pts, rng.uniform(0, 1, len(pts)), rng.uniform(0.75, 1.15, len(pts)))
    pts, phase, scale = ctx.cache[key]
    if len(pts) == 0:
        return
    size_px = int(prm.size * frame.shape[1])
    skey = ("star", size_px, prm.color)
    if skey not in ctx.cache:
        ctx.cache[skey] = _star(size_px, compose.hex_rgb(prm.color))
    star = ctx.cache[skey]
    _, _, mat = _target(ctx, prm.on)
    for (x, y), ph, sc in zip(camera.apply(pts, mat), phase, scale):
        wave = math.sin(2 * math.pi * (prm.rate * ctx.t + ph))
        k = max(0.0, wave) ** 3
        if k < 0.02:
            continue
        compose.place(frame, star, x, y, scale=sc * (0.6 + 0.4 * k), opacity=k * prm.strength,
                      angle_deg=12 * ctx.t, additive=True)


# ------------------------------------------------------------------ gold dust

class DustParams(Params):
    count: int = Field(45, ge=5, le=200)
    size: float = Field(0.006, gt=0.001, le=0.03, description="speck size, share of the frame width")
    speed: float = Field(0.035, ge=0, le=0.3, description="rise per second, share of the frame height")
    color: str = "#FFD27A"
    strength: float = Field(0.85, ge=0, le=2)


def _dot(r: float, color) -> np.ndarray:
    n = int(math.ceil(r * 4))
    ys, xs = np.mgrid[-n:n + 1, -n:n + 1].astype(np.float32)
    d2 = xs ** 2 + ys ** 2
    a = np.exp(-d2 / (2 * (r * 0.6) ** 2)) + 0.35 * np.exp(-d2 / (2 * (r * 1.8) ** 2))
    out = np.zeros((*a.shape, 4), np.float32)
    out[..., :3] = a[..., None] * np.array(color, np.float32)
    out[..., 3] = np.clip(a, 0, 1)
    return out


@effect("gold_dust", "light", DustParams)
def gold_dust(frame: np.ndarray, ctx: Ctx, prm: DustParams) -> None:
    """Floating gold specks with a soft glow, drifting upward."""
    H, W = frame.shape[:2]
    key = ("dust", prm.count)
    if key not in ctx.cache:
        rng = np.random.default_rng(ctx.seed + 23)
        n = prm.count
        ctx.cache[key] = dict(x=rng.uniform(0, 1, n), y=rng.uniform(0, 1, n), s=rng.choice([0.6, 1.0, 1.6], n, p=[.5, .35, .15]),
                              ph=rng.uniform(0, 1, n), amp=rng.uniform(0.005, 0.02, n), v=rng.uniform(0.6, 1.4, n))
    d = ctx.cache[key]
    color = compose.hex_rgb(prm.color)
    r0 = prm.size * W / 2
    for s in (0.6, 1.0, 1.6):
        if ("dot", s, r0) not in ctx.cache:
            ctx.cache[("dot", s, r0)] = _dot(r0 * s, color)
    t = ctx.t
    ys = (d["y"] - prm.speed * d["v"] * t) % 1.15 - 0.075        # wrap with a margin, so specks leave off-screen
    xs = d["x"] + d["amp"] * np.sin(2 * np.pi * (0.25 * t + d["ph"]))
    flick = 0.55 + 0.45 * np.sin(2 * np.pi * (0.9 * t + d["ph"] * 3))
    for x, y, s, f in zip(xs, ys, d["s"], flick):
        compose.place(frame, ctx.cache[("dot", s, r0)], x * W, y * H, opacity=f * prm.strength, additive=True)


# ------------------------------------------------------------------ colour grades (applied once to the source image)

def _curve(points) -> np.ndarray:
    xs, ys = zip(*points)
    return np.clip(np.interp(np.arange(256), xs, ys), 0, 255).astype(np.uint8)


GRADES = {
    "none": None,
    # warm, rich and slightly lifted: blacks not crushed, highlights soft, reds and golds a touch warmer
    "warm_luxury": dict(r=[(0, 10), (64, 66), (128, 136), (192, 204), (255, 250)],
                        g=[(0, 8), (64, 60), (128, 128), (192, 196), (255, 246)],
                        b=[(0, 12), (64, 56), (128, 118), (192, 182), (255, 236)], sat=1.06),
    # festive: warmer and more saturated, a little more contrast, for Diwali and wedding reels
    "festive": dict(r=[(0, 8), (64, 64), (128, 140), (192, 210), (255, 252)],
                    g=[(0, 6), (64, 56), (128, 126), (192, 196), (255, 244)],
                    b=[(0, 8), (64, 48), (128, 110), (192, 176), (255, 228)], sat=1.14),
    # clean white: brighter and neutral, slightly cool, less saturated, for jewellery on white and bakeries
    "clean_white": dict(r=[(0, 6), (64, 72), (128, 144), (192, 212), (255, 255)],
                        g=[(0, 6), (64, 73), (128, 145), (192, 213), (255, 255)],
                        b=[(0, 8), (64, 76), (128, 148), (192, 215), (255, 255)], sat=0.95),
    # emerald: teal-green shadows, warm highlights, for cafes and greenery
    "emerald": dict(r=[(0, 4), (64, 54), (128, 128), (192, 204), (255, 252)],
                    g=[(0, 14), (64, 70), (128, 134), (192, 198), (255, 248)],
                    b=[(0, 16), (64, 66), (128, 124), (192, 180), (255, 232)], sat=1.04),
}


def grade(img_u8: np.ndarray, preset: str) -> np.ndarray:
    """RGB uint8 image graded with a preset: per-channel tone curves, then a saturation change."""
    if preset not in GRADES:
        raise ValueError(f"unknown grade {preset!r}; known: {sorted(GRADES)}")
    g = GRADES[preset]
    if g is None:
        return img_u8
    out = np.stack([cv2.LUT(img_u8[..., i], _curve(g[c])) for i, c in enumerate("rgb")], axis=-1)
    if g.get("sat", 1.0) != 1.0:
        hsv = cv2.cvtColor(out, cv2.COLOR_RGB2HSV).astype(np.float32)
        hsv[..., 1] = np.clip(hsv[..., 1] * g["sat"], 0, 255)
        out = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB)
    return out


# ------------------------------------------------------------------ leaf-shadow gobo

class GoboParams(Params):
    strength: float = Field(0.38, ge=0, le=0.8, description="how dark the shadows are")
    scale: float = Field(1.0, ge=0.4, le=2.5, description="leaf size")
    drift: float = Field(0.025, ge=0, le=0.1, description="how far the shadows travel, share of the frame width")
    softness: float = Field(0.012, ge=0.002, le=0.05, description="shadow blur, share of the frame width")
    tint: str = Field("#2B3A55", description="colour the shadows lean to (cool, like shade)")


def _leaves(w: int, h: int, scale: float, seed: int) -> np.ndarray:
    """A pattern of leaf and branch shadows, 0..1, at the given size."""
    rng = np.random.default_rng(seed)
    m = np.zeros((h, w), np.float32)
    n = int(34 / scale)
    for _ in range(3):                                            # a few branches
        x0, y0 = rng.uniform(0, w), rng.uniform(-0.2 * h, 0.4 * h)
        ang = rng.uniform(0.6, 2.5)
        cv2.line(m, (int(x0), int(y0)), (int(x0 + math.cos(ang) * h), int(y0 + math.sin(ang) * h)), 1.0,
                 max(1, int(0.006 * w * scale)), cv2.LINE_AA)
    for _ in range(n):
        cx, cy = rng.uniform(0, w), rng.uniform(0, h * 0.75)     # leaves cluster in the upper part of the frame
        ax = rng.uniform(0.045, 0.10) * w * scale
        cv2.ellipse(m, (int(cx), int(cy)), (int(ax), int(ax * rng.uniform(0.3, 0.45))), rng.uniform(0, 180),
                    0, 360, 1.0, -1, cv2.LINE_AA)
    return np.clip(m, 0, 1)


@effect("gobo", "light", GoboParams)
def gobo(frame: np.ndarray, ctx: Ctx, prm: GoboParams) -> None:
    """Soft shadows of leaves drifting and swaying over the scene, as if sunlight came through a window plant."""
    H, W = frame.shape[:2]
    q = 4
    key = ("gobo", prm.scale, prm.softness)
    if key not in ctx.cache:
        mw, mh = int(W / q * (1 + 2 * prm.drift)) + 8, H // q + 8
        pat = _leaves(mw, mh, prm.scale, ctx.seed + 31)
        ctx.cache[key] = cv2.GaussianBlur(pat, (0, 0), prm.softness * W / q)
    pat = ctx.cache[key]
    sway = 0.25 * math.sin(2 * math.pi * 0.35 * ctx.t)
    shift = prm.drift * W / q * (ctx.p * 2 - 1 + sway)
    m = np.float32([[1, 0, -(pat.shape[1] - W / q) / 2 - shift], [0, 1, -4 + 2 * math.sin(2 * math.pi * 0.2 * ctx.t)]])
    small = cv2.warpAffine(pat, m, (W // q, H // q), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
    tint = np.array(compose.hex_rgb(prm.tint), np.float32)
    tint = tint / max(float(tint.max()), 1e-6)
    # shade keeps a little cool light, never flat black: frame *= 1 - a * (1 - 0.25 * tint), built small, then scaled
    factor = 1.0 - (small * prm.strength)[..., None] * (1.0 - 0.25 * tint)
    factor = cv2.resize(factor.astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR)
    cv2.multiply(frame, factor, dst=frame)


# ------------------------------------------------------------------ light leak

class LeakParams(Params):
    strength: float = Field(0.45, ge=0, le=1)
    colors: list[str] = Field(default_factory=lambda: ["#FF8A3D", "#FF4D2E", "#FFD27A"], min_length=1, max_length=4)
    side: Literal["left", "right", "top"] = "left"
    peak: float = Field(0.5, ge=0, le=1, description="when it is brightest, share of the scene")


@effect("light_leak", "light", LeakParams)
def light_leak(frame: np.ndarray, ctx: Ctx, prm: LeakParams) -> None:
    """Warm film-style light leaking in from one side, swelling and fading over the scene (screen blend)."""
    H, W = frame.shape[:2]
    q = 8
    w, h = W // q, H // q
    rng = np.random.default_rng(ctx.seed + 47)
    if "leak" not in ctx.cache:
        ctx.cache["leak"] = dict(off=rng.uniform(0.2, 0.8, len(prm.colors)), sz=rng.uniform(0.35, 0.6, len(prm.colors)))
    d = ctx.cache["leak"]
    life = math.exp(-((ctx.p - prm.peak) / 0.32) ** 2)
    if life < 0.01:
        return
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    light = np.zeros((h, w, 3), np.float32)
    for i, c in enumerate(prm.colors):
        travel = 0.15 + 0.5 * ctx.p
        if prm.side == "left":
            cx, cy = (travel - 0.35) * w, d["off"][i] * h
        elif prm.side == "right":
            cx, cy = (1.35 - travel) * w, d["off"][i] * h
        else:
            cx, cy = d["off"][i] * w, (travel - 0.35) * h
        r = d["sz"][i] * max(w, h)
        g = np.exp(-(((xs - cx) / r) ** 2 + ((ys - cy) / (r * 1.4)) ** 2))
        light += g[..., None] * np.array(compose.hex_rgb(c), np.float32)
    light = np.clip(light * prm.strength * life, 0, 1)
    compose.screen(frame, cv2.resize(light, (W, H), interpolation=cv2.INTER_LINEAR))


# ------------------------------------------------------------------ bokeh

class BokehParams(Params):
    count: int = Field(14, ge=3, le=60)
    size: float = Field(0.05, ge=0.01, le=0.15, description="disc diameter, share of the frame width")
    strength: float = Field(0.35, ge=0, le=1)
    colors: list[str] = Field(default_factory=lambda: ["#FFD27A", "#FFB36B", "#FFF1D0"], min_length=1, max_length=4)
    speed: float = Field(0.012, ge=0, le=0.1, description="drift per second, share of the frame width")


def _disc(r: float, color) -> np.ndarray:
    """An out-of-focus light: a soft disc with a slightly brighter rim."""
    n = int(math.ceil(r * 1.2)) + 2
    ys, xs = np.mgrid[-n:n + 1, -n:n + 1].astype(np.float32)
    d = np.sqrt(xs ** 2 + ys ** 2) / r
    edge = np.clip((1.0 - d) * r / 1.5, 0, 1)                    # anti-aliased edge, about 1.5 px wide
    a = edge * (0.55 + 0.45 * np.clip(d, 0, 1) ** 4)
    out = np.zeros((*a.shape, 4), np.float32)
    out[..., :3] = a[..., None] * np.array(color, np.float32)
    out[..., 3] = a
    return out


@effect("bokeh", "light", BokehParams)
def bokeh(frame: np.ndarray, ctx: Ctx, prm: BokehParams) -> None:
    """Soft out-of-focus lights drifting slowly in front of the scene (additive), for festive and evening shots."""
    H, W = frame.shape[:2]
    key = ("bokeh", prm.count, prm.size)
    if key not in ctx.cache:
        rng = np.random.default_rng(ctx.seed + 59)
        n = prm.count
        cols = [compose.hex_rgb(c) for c in prm.colors]
        sizes = rng.uniform(0.5, 1.3, n)
        ctx.cache[key] = dict(x=rng.uniform(-0.05, 1.05, n), y=rng.uniform(0.0, 1.0, n), ph=rng.uniform(0, 1, n),
                              dir=rng.uniform(-1, 1, n),
                              sprites=[_disc(prm.size * W / 2 * s, cols[i % len(cols)]) for i, s in enumerate(sizes)])
    d = ctx.cache[key]
    for x, y, ph, dr, sp in zip(d["x"], d["y"], d["ph"], d["dir"], d["sprites"]):
        px = (x + prm.speed * dr * ctx.t) * W
        py = (y - prm.speed * 0.5 * ctx.t) * H
        k = 0.6 + 0.4 * math.sin(2 * math.pi * (0.3 * ctx.t + ph))
        compose.place(frame, sp, px, py, opacity=k * prm.strength, additive=True)
