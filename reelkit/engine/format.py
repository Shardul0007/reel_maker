"""Output formats and the Instagram safe zone.

All sizes in a story are fractions of the frame (positions 0..1, text size as a share of frame height), so the same
story renders at preview (540x960) and final (1080x1920) size with the same layout.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Format:
    width: int
    height: int
    fps: int = 30

    @property
    def size(self) -> tuple[int, int]:
        return self.width, self.height


FINAL = Format(1080, 1920, 30)
PREVIEW = Format(540, 960, 30)

# Where text and key content may sit on a 9:16 reel: Instagram puts the header at the top, the like/comment/share
# column on the right and the caption and username at the bottom. Fractions of width (x) and height (y).
SAFE_LEFT, SAFE_RIGHT = 0.06, 0.86
SAFE_TOP, SAFE_BOTTOM = 0.12, 0.76
