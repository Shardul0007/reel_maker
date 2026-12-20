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
