"""Backgrounds drawn in code: no image model needed.

gobo_leaves : sunlight through leaves on a coloured wall, shadows swaying (Kkuber hook)
gradient    : soft two-colour gradient with a glow
velvet      : draped fabric folds in one colour
solid       : flat colour with fine texture
"""
from __future__ import annotations

import math

import cv2
import numpy as np

from .util import hex_bgr, noise_field


def _texture(W, H, seed, amount=6):
    rng = np.random.default_rng(seed)
    n = rng.normal(0, amount, (H, W)).astype(np.float32)
    n = cv2.GaussianBlur(n, (0, 0), 0.7)
    return n


class GoboLeaves:
    """Animated: call render(t) every frame."""

    def __init__(self, W, H, color="#5E8C3A", seed=3):
        self.W, self.H = W, H
        q = 4
        self.qw, self.qh = W // q, H // q
        rng = np.random.default_rng(seed)
        # frond shadows (long stems with narrow leaflets), drawn larger than the frame so they can sway
        mw, mh = int(self.qw * 1.5), int(self.qh * 1.5)
        mask = np.zeros((mh, mw), np.float32)
        for f in range(5):
            # stems enter from the left or top edge and run diagonally down-right across the frame
            if f % 2 == 0:
                x, y = 0.0, rng.uniform(-0.1, 0.9) * mh
            else:
                x, y = rng.uniform(0.0, 0.9) * mw, 0.0
            ang = rng.uniform(0.45, 0.95)
            steps = int(rng.integers(20, 28))
            for i in range(steps):
                ang += rng.normal(0, 0.04)
                nx, ny = x + math.cos(ang) * mw * 0.04, y + math.sin(ang) * mw * 0.04
                cv2.line(mask, (int(x), int(y)), (int(nx), int(ny)), 1.0, max(1, int(mw * 0.007)), cv2.LINE_AA)
                x, y = nx, ny
                if i % 2:
                    continue
                L = mw * rng.uniform(0.12, 0.2)
                for side in (-1, 1):
                    la = ang + side * rng.uniform(0.6, 0.95)
                    c = (int(x + math.cos(la) * L * 0.5), int(y + math.sin(la) * L * 0.5))
                    cv2.ellipse(mask, c, (int(L * 0.5), max(2, int(L * 0.1))), math.degrees(la), 0, 360, 1.0, -1, cv2.LINE_AA)
        self.leaves_sharp = cv2.GaussianBlur(mask, (0, 0), 1.0)
        self.leaves_soft = cv2.GaussianBlur(mask, (0, 0), 3.5)
        b, g, r = [c / 255.0 for c in hex_bgr(color)]
        base = np.array([b, g, r], np.float32)
        # light falls in a diagonal band from top-left
        yy, xx = np.mgrid[0:self.qh, 0:self.qw].astype(np.float32)
        u = (xx / self.qw * 0.6 + yy / self.qh * 0.8)
        light = 0.8 + 0.35 * np.exp(-((u - 0.5) / 0.4) ** 2)
        warm = np.array([0.0, 0.03, 0.06], np.float32)
        self.lit = np.clip(base[None, None] * light[..., None] + warm * light[..., None], 0, 1)
        self.shadow = base[None, None] * (0.42 + 0.1 * light[..., None])
        self.tex = _texture(W, H, seed, 5)

    def render(self, t: float) -> np.ndarray:
        sway = math.sin(t * 0.9) * 1.4 + math.sin(t * 2.3 + 1.0) * 0.5
        dx = math.sin(t * 0.6) * self.qw * 0.02
        dy = math.cos(t * 0.5) * self.qh * 0.012
        mh, mw = self.leaves_sharp.shape
        M = cv2.getRotationMatrix2D((mw / 2, mh / 2), sway, 1.0)
        M[0, 2] += dx - (mw - self.qw) / 2
        M[1, 2] += dy - (mh - self.qh) / 2
        sharp = cv2.warpAffine(self.leaves_sharp, M, (self.qw, self.qh))
        soft = cv2.warpAffine(self.leaves_soft, M, (self.qw, self.qh))
        shade = np.clip(sharp * 0.45 + soft * 0.55, 0, 1)[..., None] * 0.62
        img = self.lit * (1 - shade) + self.shadow * shade
        big = cv2.resize((img * 255).astype(np.float32), (self.W, self.H), interpolation=cv2.INTER_CUBIC)
        big += self.tex[..., None]
        return np.clip(big, 0, 255).astype(np.uint8)


def gradient(W, H, c1="#1B3A2B", c2="#0B1A13", seed=5) -> np.ndarray:
    a = np.array(hex_bgr(c1), np.float32)
    b = np.array(hex_bgr(c2), np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    v = (yy / H)[..., None]
    img = a * (1 - v) + b * v
    glow = np.exp(-(((xx - W * 0.5) / (W * 0.6)) ** 2 + ((yy - H * 0.38) / (H * 0.35)) ** 2))[..., None]
    img = img * (0.85 + 0.35 * glow)
    img += _texture(W, H, seed, 3)[..., None]
    return np.clip(img, 0, 255).astype(np.uint8)


def velvet(W, H, color="#0F3B2A", seed=7) -> np.ndarray:
    """Broad diagonal drapes with soft highlights on the crests."""
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    n = noise_field(W, H, 420, seed)
    u = xx / W * 2.2 + yy / H * 1.1 + n * 0.9
    folds = 0.5 + 0.5 * np.sin(u * math.pi * 2)
    folds = cv2.GaussianBlur(folds, (0, 0), W * 0.01)
    light = 0.38 + 0.75 * folds ** 1.4
    glow = np.exp(-(((xx - W * 0.35) / (W * 0.8)) ** 2 + ((yy - H * 0.3) / (H * 0.6)) ** 2))
    light *= 0.75 + 0.4 * glow
    base = np.array(hex_bgr(color), np.float32)
    img = base[None, None] * light[..., None]
    img += (np.clip(folds - 0.9, 0, 1) * 10 * 30)[..., None]
    img += _texture(W, H, seed, 4)[..., None]
    return np.clip(img, 0, 255).astype(np.uint8)


def solid(W, H, color="#0F3B2A", seed=9) -> np.ndarray:
    base = np.array(hex_bgr(color), np.float32)
    img = np.broadcast_to(base, (H, W, 3)).copy()
    img += _texture(W, H, seed, 3)[..., None]
    return np.clip(img, 0, 255).astype(np.uint8)
