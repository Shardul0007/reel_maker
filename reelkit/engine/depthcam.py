"""Per-pixel camera moves that need depth: 2.5D parallax and a depth focus pull.

Both start from the affine view of engine/camera.py and then sample each frame pixel through a backward map:

- parallax: each pixel shifts in proportion to how near it is (Depth Anything V2 Small), so the foreground slides
  past the background as if the camera moved sideways. Depth is dilated and then blurred before use, so the
  foreground's edge carries a soft band of its surroundings with it instead of tearing away from them.
- focus pull: a blurred copy of the source is mixed in where the depth is far from the plane in focus, and that plane
  travels over the shot (to the near subject, or away to the background).

The affine view's margin (camera.Move.margin) leaves room so a shifted sample never reaches the image edge.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np

from .easing import ease


@dataclass
class DepthMove:
    parallax: float = 0.0                 # share of frame width the nearest layer travels against the farthest
    axis: str = "x"                       # "x" sideways, "y" up and down
    focus_pull: Optional[str] = None      # "to_near" | "to_far" | None
    focus_blur: float = 0.0045            # blur of the out-of-focus parts, share of frame height
    ease: str = "in_out_sine"


def soften(depth: np.ndarray, radius_px: float) -> np.ndarray:
    """Dilate the near side by about the largest shift, then blur by as much: the edges move as soft bands."""
    r = max(1, int(round(radius_px)))
    d = cv2.dilate(depth, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
    return cv2.GaussianBlur(d, (0, 0), r)


class DepthCamera:
    """Holds the source, its depth (source pixels, 1 = near) and the per-frame grid; renders frames."""

    def __init__(self, src_u8: np.ndarray, depth: np.ndarray, out_w: int, out_h: int, move: DepthMove):
        if depth.shape[:2] != src_u8.shape[:2]:
            depth = cv2.resize(depth, (src_u8.shape[1], src_u8.shape[0]), interpolation=cv2.INTER_LINEAR)
        self.src, self.move, self.W, self.H = src_u8, move, out_w, out_h
        self.depth_raw = depth.astype(np.float32)
        self.ref = float(np.median(depth))     # the plane that stays still: the scene's middle distance
        # largest shift in source pixels ~ parallax * frame width / zoom; zoom is about the cover scale
        cover = max(out_w / src_u8.shape[1], out_h / src_u8.shape[0])
        self.depth = soften(self.depth_raw, move.parallax * out_w / cover)
        self.blurred = None
        if move.focus_pull:
            sigma = move.focus_blur * out_h / cover
            self.blurred = cv2.GaussianBlur(src_u8, (0, 0), sigma)
        # the maps are smooth (depth is softened), so they are worked out on a half-size grid and scaled up.
        # Grid point i sits at full-frame x = 2i + 0.5; one extra point on each side keeps the linear resize exact up
        # to the frame's edge (it would otherwise clamp there), and the scaled-up map is cropped back to the frame.
        w2, h2 = (out_w + 1) // 2 + 2, (out_h + 1) // 2 + 2
        gx, gy = np.meshgrid(np.arange(-1, w2 - 1, dtype=np.float32) * 2 + 0.5,
                             np.arange(-1, h2 - 1, dtype=np.float32) * 2 + 0.5)
        self.gx, self.gy = gx, gy

    def maps(self, m: np.ndarray, p: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(map_x, map_y, depth at each frame pixel) for affine view m at progress p."""
        inv = cv2.invertAffineTransform(m).astype(np.float32)
        sx = inv[0, 0] * self.gx + inv[0, 1] * self.gy + inv[0, 2]
        sy = inv[1, 0] * self.gx + inv[1, 1] * self.gy + inv[1, 2]
        d = cv2.remap(self.depth, sx, sy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
        if self.move.parallax > 0:
            # frame-space shift, from -half to +half of the travel over the shot; near pixels move the most
            amp = self.move.parallax * self.W * (ease(self.move.ease, p) - 0.5)
            for _ in range(2):          # refine: the depth that matters is the one the pixel comes from
                off = amp * (d - self.ref)
                ox, oy = (off, 0.0) if self.move.axis == "x" else (0.0, off)
                qx = sx - (inv[0, 0] * ox + inv[0, 1] * oy)
                qy = sy - (inv[1, 0] * ox + inv[1, 1] * oy)
                d = cv2.remap(self.depth, qx, qy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
            sx, sy = qx, qy
        return self._full(sx), self._full(sy), self._full(d)

    def _full(self, half: np.ndarray) -> np.ndarray:
        """A half-grid map (with its one-point border) scaled up to the frame: padded point i lands at x = 2i - 2."""
        h2, w2 = half.shape
        big = cv2.resize(half, (2 * w2, 2 * h2), interpolation=cv2.INTER_LINEAR)
        return np.ascontiguousarray(big[2:2 + self.H, 2:2 + self.W])

    def focus_weight(self, d_frame: np.ndarray, p: float) -> np.ndarray:
        """How much of the blurred copy to show (0 = sharp) at each pixel."""
        hi, lo = float(np.percentile(self.depth_raw, 95)), float(np.percentile(self.depth_raw, 10))
        e = ease(self.move.ease, p)
        plane = lo + (hi - lo) * e if self.move.focus_pull == "to_near" else hi + (lo - hi) * e
        return np.clip((np.abs(d_frame - plane) - 0.08) * 4.0, 0.0, 1.0)

    def render(self, m: np.ndarray, p: float) -> np.ndarray:
        """uint8 RGB frame."""
        sx, sy, d = self.maps(m, p)
        frame = cv2.remap(self.src, sx, sy, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT_101)
        if self.blurred is not None:
            # the blurred copy uses the raw depth (sharp-edged) for its weight: focus follows the true outline
            draw = cv2.remap(self.depth_raw, sx, sy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
            w = self.focus_weight(draw, p)[..., None]
            soft = cv2.remap(self.blurred, sx, sy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
            frame = (frame.astype(np.float32) * (1 - w) + soft.astype(np.float32) * w + 0.5).astype(np.uint8)
        return frame
