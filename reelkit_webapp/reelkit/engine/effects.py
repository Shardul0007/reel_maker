"""Looks and light effects.

Per-image work (grade, finding glints) runs once per scene, because frames are
stills. Per-frame effects are drawn at quarter size where they are soft.
"""
from __future__ import annotations

import math

import cv2
import numpy as np

from .util import clamp01, lut_curve

# ------------------------------------------------------------------ grading

_GRADES = {
    #            R curve                         G curve                         B curve                      sat
    "luxury":    ([(0, 6), (64, 58), (128, 134), (192, 208), (255, 250)],
                  [(0, 4), (64, 56), (128, 128), (192, 200), (255, 246)],
                  [(0, 8), (64, 52), (128, 118), (192, 186), (255, 236)], 1.06),
    "festive":   ([(0, 4), (64, 66), (128, 142), (192, 214), (255, 255)],
                  [(0, 2), (64, 60), (128, 132), (192, 204), (255, 250)],
                  [(0, 0), (64, 54), (128, 120), (192, 190), (255, 240)], 1.18),
    "minimal":   ([(0, 10), (64, 70), (128, 136), (192, 202), (255, 252)],
                  [(0, 10), (64, 70), (128, 136), (192, 202), (255, 252)],
                  [(0, 12), (64, 72), (128, 138), (192, 204), (255, 252)], 0.96),
    "editorial": ([(0, 2), (64, 54), (128, 126), (192, 204), (255, 252)],
                  [(0, 4), (64, 58), (128, 130), (192, 206), (255, 252)],
                  [(0, 10), (64, 66), (128, 136), (192, 208), (255, 250)], 0.92),
    "playful":   ([(0, 8), (64, 72), (128, 142), (192, 212), (255, 255)],
                  [(0, 8), (64, 70), (128, 140), (192, 210), (255, 255)],
                  [(0, 8), (64, 68), (128, 136), (192, 206), (255, 252)], 1.22),
}


def grade(img: np.ndarray, preset: str) -> np.ndarray:
    r, g, b, sat = _GRADES.get(preset, _GRADES["luxury"])
    lut = np.dstack([lut_curve(b), lut_curve(g), lut_curve(r)]).reshape(256, 1, 3)
    out = cv2.LUT(img, lut)
    if abs(sat - 1.0) > 0.01:
        hsv = cv2.cvtColor(out, cv2.COLOR_BGR2HSV)
        hsv[:, :, 1] = cv2.convertScaleAbs(hsv[:, :, 1], alpha=sat)
        out = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
    return out


# ------------------------------------------------------------------ global finish

class Finish:
    """Vignette + film grain applied to every output frame."""

    def __init__(self, W, H, vignette=0.32, grain=5, seed=11):
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.sqrt(((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H / 2) / (H * 0.62)) ** 2)
        v = 1.0 - vignette * np.clip(d - 0.35, 0, 1) ** 1.6
        self.vig = cv2.merge([(v * 255).astype(np.uint8)] * 3)
        rng = np.random.default_rng(seed)
        self.grain = []
        for _ in range(6):
            n = rng.normal(0, grain, (H // 2, W // 2)).astype(np.float32)
            n = cv2.resize(n, (W, H), interpolation=cv2.INTER_LINEAR)
            pos = np.clip(n, 0, 255).astype(np.uint8)
            neg = np.clip(-n, 0, 255).astype(np.uint8)
            self.grain.append((cv2.merge([pos] * 3), cv2.merge([neg] * 3)))

    def apply(self, frame: np.ndarray, fi: int) -> np.ndarray:
        frame = cv2.multiply(frame, self.vig, scale=1 / 255.0)
        pos, neg = self.grain[fi % len(self.grain)]
        cv2.add(frame, pos, dst=frame)
        cv2.subtract(frame, neg, dst=frame)
        return frame


# ------------------------------------------------------------------ scene effects

def _star(r: int) -> np.ndarray:
    s = 2 * r + 1
    img = np.zeros((s, s), np.float32)
    c = r
    cv2.line(img, (0, c), (s - 1, c), 1.0, 1, cv2.LINE_AA)
    cv2.line(img, (c, 0), (c, s - 1), 1.0, 1, cv2.LINE_AA)
    img = cv2.GaussianBlur(img, (0, 0), 0.8) * 1.6
    yy, xx = np.mgrid[0:s, 0:s].astype(np.float32)
    d = np.sqrt((xx - c) ** 2 + (yy - c) ** 2) / r
    img *= np.clip(1 - d, 0, 1) ** 1.2
    img += np.exp(-(d * 4) ** 2) * 1.2
    return np.clip(img, 0, 1)


def find_glints(src: np.ndarray, n: int = 14) -> list:
    """Bright small highlights (stones, metal) in source pixel coords."""
    gray = cv2.cvtColor(src, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray, (gray.shape[1] // 2, gray.shape[0] // 2), interpolation=cv2.INTER_AREA)
    th = cv2.morphologyEx(small, cv2.MORPH_TOPHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15)))
    score = th.astype(np.float32) + small.astype(np.float32) * 0.35
    thr = np.percentile(score, 99.6)
    ys, xs = np.where(score >= thr)
    if len(xs) == 0:
        return []
    order = np.argsort(-score[ys, xs])
    picked = []
    min_d = max(small.shape) * 0.06
    for i in order:
        x, y = xs[i], ys[i]
        if all((x - px) ** 2 + (y - py) ** 2 > min_d ** 2 for px, py in picked):
            picked.append((x, y))
        if len(picked) >= n:
            break
    return [(2.0 * x, 2.0 * y) for x, y in picked]


class SceneFX:
    def __init__(self, effects, rig, W, H, dur, seed=0.0):
        self.W, self.H, self.dur = W, H, max(dur, 0.01)
        self.fx = {e.kind.value: e.intensity for e in effects}
        self.rig = rig
        rng = np.random.default_rng(int(seed * 1000) % 2**31)
        self.rng = rng
        if "glints" in self.fx and rig is not None:
            self.glints = find_glints(rig.src, n=int(6 + 14 * self.fx["glints"]))
            self.glint_phase = rng.uniform(0, 6.28, len(self.glints))
            r = int(W * 0.035)
            self.star = cv2.merge([_star(r) * c for c in (0.85, 0.95, 1.0)])   # warm white, BGR
        if "particles" in self.fx:
            n = int(40 + 60 * self.fx["particles"])
            self.p = np.column_stack([rng.uniform(0, 1, n), rng.uniform(0, 1, n),
                                      rng.uniform(0.004, 0.012, n), rng.uniform(0, 6.28, n),
                                      rng.uniform(0.6, 1.0, n)])
        if "bokeh" in self.fx:
            n = 9
            self.bk = np.column_stack([rng.uniform(0, 1, n), rng.uniform(0, 1, n),
                                       rng.uniform(0.03, 0.08, n), rng.uniform(0, 6.28, n)])
        q = 4
        self.qw, self.qh = W // q, H // q
        yy, xx = np.mgrid[0:self.qh, 0:self.qw].astype(np.float32)
        self.u = (xx / self.qw * 0.7 + yy / self.qh * 0.45) / 1.15

    def apply(self, frame: np.ndarray, t: float, M: np.ndarray | None) -> np.ndarray:
        p = t / self.dur
        fx = self.fx
        if "darken" in fx:
            frame = cv2.convertScaleAbs(frame, alpha=1 - 0.4 * fx["darken"])
        if "light_sweep" in fx:
            c = -0.25 + 1.5 * clamp01((p - 0.15) / 0.7)
            band = np.exp(-((self.u - c) / 0.07) ** 2)
            small = cv2.resize(frame, (self.qw, self.qh), interpolation=cv2.INTER_AREA)
            lum = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
            m = band * lum ** 2 * (110 * fx["light_sweep"])
            layer = cv2.merge([(m * 0.78), (m * 0.92), m]).astype(np.uint8)
            cv2.add(frame, cv2.resize(layer, (self.W, self.H), interpolation=cv2.INTER_LINEAR), dst=frame)
        if "glints" in fx and M is not None and self.glints:
            r = self.star.shape[0] // 2
            for (gx, gy), ph in zip(self.glints, self.glint_phase):
                x, y = self.rig.project(gx, gy, t, M)
                tw = max(0.0, math.sin(t * 3.2 + ph)) ** 3 * fx["glints"]
                if tw < 0.04:
                    continue
                xi, yi = int(x) - r, int(y) - r
                if xi < 0 or yi < 0 or xi + 2 * r + 1 > self.W or yi + 2 * r + 1 > self.H:
                    continue
                roi = frame[yi:yi + 2 * r + 1, xi:xi + 2 * r + 1]
                cv2.add(roi, (self.star * (255 * tw)).astype(np.uint8), dst=roi)
        if "particles" in fx or "light_leak" in fx or "bokeh" in fx:
            layer = np.zeros((self.qh, self.qw, 3), np.uint8)
            if "particles" in fx:
                for x0, y0, sz, ph, br in self.p:
                    x = (x0 + math.sin(t * 0.5 + ph) * 0.02) * self.qw
                    y = ((y0 - t * 0.035 * (0.5 + br)) % 1.0) * self.qh
                    a = (0.5 + 0.5 * math.sin(t * 2.0 + ph)) * br * fx["particles"]
                    cv2.circle(layer, (int(x), int(y)), max(1, int(sz * self.qw * 0.35)),
                               (int(90 * a), int(190 * a), int(255 * a)), -1, cv2.LINE_AA)
                layer = cv2.GaussianBlur(layer, (0, 0), 1.0)
            if "bokeh" in fx:
                bl = np.zeros_like(layer)
                for x0, y0, sz, ph in self.bk:
                    x = (x0 + 0.03 * math.sin(t * 0.3 + ph)) * self.qw
                    y = (y0 + 0.02 * math.cos(t * 0.25 + ph)) * self.qh
                    a = 0.35 * fx["bokeh"] * (0.6 + 0.4 * math.sin(t + ph))
                    cv2.circle(bl, (int(x), int(y)), int(sz * self.qw), (int(110 * a), int(170 * a), int(230 * a)), -1, cv2.LINE_AA)
                layer = cv2.add(layer, cv2.GaussianBlur(bl, (0, 0), 2.5))
            if "light_leak" in fx:
                env = math.sin(clamp01(p) * math.pi) * fx["light_leak"]
                cx = (-0.1 + 0.6 * p) * self.qw
                yy, xx = np.ogrid[0:self.qh, 0:self.qw]
                blob = np.exp(-(((xx - cx) / (self.qw * 0.45)) ** 2 + ((yy - self.qh * 0.2) / (self.qh * 0.35)) ** 2))
                m = blob * 150 * env
                layer = cv2.add(layer, cv2.merge([m * 0.35, m * 0.6, m]).astype(np.uint8))
            cv2.add(frame, cv2.resize(layer, (self.W, self.H), interpolation=cv2.INTER_LINEAR), dst=frame)
        return frame
