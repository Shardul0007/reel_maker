"""Virtual camera over a still: eased push, pull, pan, roll and handheld drift.

The still is prepared once at the largest zoom the move needs (source width =
W * zsrc), so at the tightest point the warp samples close to 1:1 and stays
sharp. Every frame is one sub-pixel cv2.warpAffine, so there is no zoompan shake.

Zoom z: output pixels per source pixel s = z / zsrc. Window shown, in source
pixels, is (W / s) x (H / s).
"""
from __future__ import annotations

import math

import cv2
import numpy as np

from .util import cover, ease, sharpen, smooth_wobble


def _plan(move: str, I: float):
    """Return (z0, z1, angle0_deg, angle1_deg, pan_axis, pan_dir)."""
    if move == "push_in":
        return 1.0, 1.08 + 0.27 * I, 0.0, 0.0, None, 0
    if move == "pull_out":
        return 1.08 + 0.27 * I, 1.0, 0.0, 0.0, None, 0
    if move in ("pan_left", "pan_right"):
        z = 1.14 + 0.12 * I
        return z, z, 0.0, 0.0, "x", (-1 if move == "pan_left" else 1)
    if move in ("pan_up", "pan_down"):
        z = 1.1 + 0.1 * I
        return z, z, 0.0, 0.0, "y", (-1 if move == "pan_up" else 1)
    if move in ("rotate_cw", "rotate_ccw"):
        a = (2.0 + 3.0 * I) * (1 if move == "rotate_cw" else -1)
        return 1.14 + 0.06 * I, 1.18 + 0.1 * I, 0.0, a, None, 0
    if move == "push_rotate":
        return 1.06, 1.2 + 0.12 * I, 0.0, -(1.5 + 2.5 * I), None, 0
    if move in ("orbit_left", "orbit_right"):
        return 1.1, 1.1 + 0.1 * I, 0.0, (0.6 if move == "orbit_left" else -0.6), None, 0
    return 1.05, 1.07, 0.0, 0.0, None, 0   # static: a breath of motion


class CameraRig:
    def __init__(self, img: np.ndarray, cam, W: int, H: int, dur: float, seed: float = 0.0,
                 depth: np.ndarray | None = None):
        self.W, self.H, self.dur = W, H, max(dur, 0.01)
        self.cam = cam
        self.z0, self.z1, self.a0, self.a1, self.axis, self.dir = _plan(cam.move.value, cam.intensity)
        zmax = max(self.z0, self.z1)
        roll = math.radians(max(abs(self.a0), abs(self.a1)) + (0.3 if cam.drift else 0.0))
        # room so a rolled window still fits inside the source
        self.zsrc = zmax * (math.cos(roll) + math.sin(roll) * H / W) * (1.02 if cam.drift else 1.0)
        self.SW, self.SH = int(W * self.zsrc), int(H * self.zsrc)
        self.src = sharpen(cover(img, self.SW, self.SH), 0.25)
        self.ease_name = cam.ease.value
        self.seed = seed
        self.blur_src = None
        self.depth = None
        if depth is not None and cam.depth > 0:
            self._init_depth(depth)

    # ------------------------------------------------------------- 3D parallax
    def _init_depth(self, depth):
        """Keep depth at quarter size: edges are widened and softened so nothing tears."""
        d = cover(depth, self.SW, self.SH)
        d = cv2.resize(d, (self.SW // 4, self.SH // 4), interpolation=cv2.INTER_AREA)
        k = max(3, self.W // 180) | 1
        e = max(3, self.W // 4 // 40) | 1      # let the subject slide over the background at its edges
        d = cv2.dilate(d, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * e + 1, 2 * e + 1)))
        self.depth = cv2.GaussianBlur(d, (0, 0), k * 0.6)
        W, H, move = self.W, self.H, self.cam.move.value
        orbit = move.startswith("orbit")
        self.sway = (0.055 if orbit else 0.028) * W * self.cam.depth
        self.sway *= {"orbit_left": -1, "orbit_right": 1, "pan_left": -1, "pan_right": 1}.get(
            move, 1 if math.sin(self.seed * 9.7) >= 0 else -1)
        self.bulge = (0.0 if orbit else 0.11) * self.cam.depth * (-1 if move == "pull_out" else 1)
        yy, xx = np.mgrid[0:H // 2, 0:W // 2].astype(np.float32)
        self.gx, self.gy = xx * 2 + 0.5, yy * 2 + 0.5

    def _shift(self, d, x, y, t):
        """How far a point at output position x, y and depth d moves on screen."""
        p = ease(self.ease_name, t / self.dur)
        near = d - 0.5
        k = self.bulge * p if self.bulge >= 0 else -self.bulge * (1 - p)
        return near * (self.sway * (2 * p - 1) + (x - self.W / 2) * k), near * (y - self.H / 2) * k

    def project(self, sx, sy, t, M):
        """Source pixel -> output position, with parallax (used to pin effects to the subject)."""
        x = M[0, 0] * sx + M[0, 1] * sy + M[0, 2]
        y = M[1, 0] * sx + M[1, 1] * sy + M[1, 2]
        if self.depth is None:
            return x, y
        h, w = self.depth.shape
        dx, dy = self._shift(float(self.depth[min(h - 1, int(sy / 4)), min(w - 1, int(sx / 4))]), x, y, t)
        return x + dx, y + dy

    def _render_depth(self, t, src, M):
        W, H = self.W, self.H
        inv = cv2.invertAffineTransform(M)
        to_depth = M.copy().astype(np.float64)      # depth pixel -> half-size output pixel
        to_depth[:, :2] *= 4 * 0.5
        to_depth[:, 2] *= 0.5
        d = cv2.warpAffine(self.depth, to_depth, (W // 2, H // 2), flags=cv2.INTER_LINEAR,
                           borderMode=cv2.BORDER_REPLICATE)
        dx, dy = self._shift(d, self.gx, self.gy, t)
        ox, oy = self.gx - dx, self.gy - dy
        mx = (inv[0, 0] * ox + inv[0, 1] * oy + inv[0, 2]).astype(np.float32)
        my = (inv[1, 0] * ox + inv[1, 1] * oy + inv[1, 2]).astype(np.float32)
        return cv2.remap(src, cv2.resize(mx, (W, H)), cv2.resize(my, (W, H)), cv2.INTER_LINEAR,
                         borderMode=cv2.BORDER_REFLECT_101)

    def matrix(self, t: float) -> np.ndarray:
        W, H, SW, SH = self.W, self.H, self.SW, self.SH
        p = ease(self.ease_name, t / self.dur)
        z = self.z0 + (self.z1 - self.z0) * p
        s = z / self.zsrc
        ang = self.a0 + (self.a1 - self.a0) * p
        win_w, win_h = W / s, H / s
        fx, fy = self.cam.focus
        if self.axis is None:
            # drift toward the focus point as the frame tightens
            tight = p if self.z1 >= self.z0 else 1.0 - p
            pull = 0.35 + 0.65 * tight
            cx = SW / 2 + (fx * SW - SW / 2) * pull
            cy = SH / 2 + (fy * SH - SH / 2) * pull
        else:
            cx, cy = fx * SW, fy * SH
            frac = min(1.0, 0.55 + 0.45 * self.cam.intensity)
            if self.axis == "x":
                cx = SW / 2 + self.dir * (p - 0.5) * max(0.0, SW - win_w) * frac
            else:
                cy = SH / 2 + self.dir * (p - 0.5) * max(0.0, SH - win_h) * frac
        if self.cam.drift:
            cx += smooth_wobble(t, self.seed) * win_w * 0.006
            cy += smooth_wobble(t, self.seed + 3.1, 0.28) * win_h * 0.004
            ang += smooth_wobble(t, self.seed + 7.7, 0.22) * 0.18
        cx = min(max(cx, win_w / 2), SW - win_w / 2)
        cy = min(max(cy, win_h / 2), SH - win_h / 2)
        th = math.radians(ang)
        a, b = s * math.cos(th), s * math.sin(th)
        tx = W / 2 - (a * cx + b * cy)
        ty = H / 2 - (-b * cx + a * cy)
        return np.array([[a, b, tx], [-b, a, ty]], np.float32)

    def render(self, t: float, src: np.ndarray | None = None, M: np.ndarray | None = None) -> np.ndarray:
        if M is None:
            M = self.matrix(t)
        if self.depth is not None:
            return self._render_depth(t, self.src if src is None else src, M)
        return cv2.warpAffine(self.src if src is None else src, M, (self.W, self.H),
                              flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)

    def blurred(self) -> np.ndarray:
        if self.blur_src is None:
            small = cv2.resize(self.src, (self.SW // 4, self.SH // 4), interpolation=cv2.INTER_AREA)
            small = cv2.GaussianBlur(small, (0, 0), 6)
            self.blur_src = cv2.resize(small, (self.SW, self.SH), interpolation=cv2.INTER_LINEAR)
        return self.blur_src
