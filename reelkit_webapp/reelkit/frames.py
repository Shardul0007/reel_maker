"""Frame maker: turns each scene's FrameSpec into an image. It never calls a model.

Modes
  mock    (default) nano frames become a stand-in made from their first reference
          (photo or earlier frame), so the whole pipeline can be tested free.
  manual  use images you made yourself (e.g. in the Gemini app): frames_dir/<scene_id>.png|jpg.
          Missing ones fall back to the same stand-in as mock; summary() lists them.

Frames are made in story order, so a scene can reference an earlier frame ('frame:s2')
to keep the same character, outfit and light.
"""
from __future__ import annotations

import os
from typing import Dict, Optional

import cv2
import numpy as np

MODES = ("mock", "manual")
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp")


def load_photos(photos_dir: str) -> Dict[str, str]:
    """Map 'photo:<file stem>' -> path for every image in a folder."""
    out = {}
    for f in sorted(os.listdir(photos_dir)):
        stem, ext = os.path.splitext(f)
        if ext.lower() in IMAGE_EXTS:
            out[f"photo:{stem}"] = os.path.join(photos_dir, f)
    return out


def find_frame(frames_dir: Optional[str], scene_id: str) -> Optional[str]:
    """Path of the hand-made frame for a scene, or None when it is not there yet."""
    for ext in IMAGE_EXTS if frames_dir else ():
        p = os.path.join(frames_dir, scene_id + ext)
        if os.path.exists(p):
            return p
    return None


def read_image(path: str) -> np.ndarray:
    img = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if img is None:
        raise FileNotFoundError(path)
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    if img.shape[2] == 4:   # flatten transparency on dark grey
        a = img[:, :, 3:4].astype(np.float32) / 255
        img = (img[:, :, :3] * a + 30 * (1 - a)).astype(np.uint8)
    return img


class FrameMaker:
    def __init__(self, photos: Dict[str, str], work_dir: str, mode: str = "mock",
                 frames_dir: Optional[str] = None):
        if mode not in MODES:
            raise ValueError(f"unknown mode {mode!r}; use one of {MODES}")
        self.photos = photos
        self.mode = mode
        self.frames_dir = frames_dir
        self.out_dir = os.path.join(work_dir, "frames")
        os.makedirs(self.out_dir, exist_ok=True)
        self.log = []
        self.standins = []

    # ---------------------------------------------------------------- public
    def make_all(self, sb) -> Dict[str, str]:
        made: Dict[str, str] = {}
        for sc in sb.scenes:
            fr = sc.frame
            kind = fr.kind.value
            if kind == "design":
                continue
            if kind == "source":
                made[sc.id] = self._ref_path(fr.refs[0], made)
                self.log.append({"scene": sc.id, "kind": kind, "source": fr.refs[0]})
                continue
            made[sc.id] = self._nano(sc, made)
        return made

    def summary(self) -> dict:
        return {"mode": self.mode, "standins": list(self.standins), "frames": self.log}

    # ---------------------------------------------------------------- internals
    def _ref_path(self, ref: str, made: Dict[str, str]) -> str:
        if ref.startswith("frame:"):
            if ref[6:] not in made:
                raise KeyError(f"{ref} is drawn in code, so it has no image to reuse")
            return made[ref[6:]]
        if ref not in self.photos:
            raise KeyError(f"unknown photo {ref}; have {sorted(self.photos)}")
        return self.photos[ref]

    def _nano(self, sc, made) -> str:
        fr = sc.frame
        if self.mode == "manual":
            p = find_frame(self.frames_dir, sc.id)
            if p:
                self.log.append({"scene": sc.id, "kind": fr.kind.value, "manual": p})
                return p
        # stand-in from the first reference that has an image (or a dark card when there is none)
        out = os.path.join(self.out_dir, f"mock_{sc.id}.png")
        refs = [r for r in fr.refs if not r.startswith("frame:") or r[6:] in made]
        if refs:
            img = read_image(self._ref_path(refs[0], made))
        else:
            img = np.full((1920, 1080, 3), 40, np.uint8)
        cv2.imwrite(out, img)
        self.standins.append(sc.id)
        self.log.append({"scene": sc.id, "kind": fr.kind.value, "mock_from": refs[:1], "prompt": fr.prompt})
        return out
