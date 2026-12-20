"""Pipeline: brief + photos -> storyboard -> frames -> video, with a report."""
from __future__ import annotations

import json
import os
import time
from typing import Callable, Optional

import cv2
import numpy as np

from . import depth
from .engine.timeline import render_video
from .frames import FrameMaker, load_photos, read_image
from .schema import Storyboard


def contact_sheet(stills: dict, path: str, cols: int = 6, width: int = 220):
    if not stills:
        return
    tiles = []
    for t, img in sorted(stills.items()):
        h = int(img.shape[0] * width / img.shape[1])
        tile = cv2.resize(img, (width, h), interpolation=cv2.INTER_AREA)
        cv2.putText(tile, f"{t:.1f}s", (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1, cv2.LINE_AA)
        tiles.append(tile)
    rows = []
    for i in range(0, len(tiles), cols):
        row = tiles[i:i + cols]
        while len(row) < cols:
            row.append(np.zeros_like(tiles[0]))
        rows.append(np.hstack(row))
    cv2.imwrite(path, np.vstack(rows))


def render(sb: Storyboard, photos_dir: str, out_path: str, work_dir: str, mode: str = "mock",
           frames_dir: Optional[str] = None, preview: bool = False, sheet: bool = True,
           progress: Optional[Callable[[float], None]] = None) -> dict:
    os.makedirs(work_dir, exist_ok=True)
    photos = load_photos(photos_dir)
    fm = FrameMaker(photos, work_dir, mode=mode, frames_dir=frames_dir)
    t0 = time.time()
    frame_paths = fm.make_all(sb)
    t_frames = time.time() - t0
    images = {sid: read_image(p) for sid, p in frame_paths.items()}
    wanted = [s.id for s in sb.scenes if s.camera.depth > 0 and s.id in images]
    by_path = {p: depth.estimate(images[sid]) for sid, p in frame_paths.items() if sid in wanted}
    depths = {sid: by_path[frame_paths[sid]] for sid in wanted}
    logo = None
    if sb.brand.logo and sb.brand.logo in photos:
        logo = cv2.imread(photos[sb.brand.logo], cv2.IMREAD_UNCHANGED)
    W, H = (540, 960) if preview else (1080, 1920)
    # stills: middle of every scene, the middle of each transition, and the end card
    stills_at, t = [], 0.0
    total = sb.total_duration()
    stills_at = [round(x * total / 17, 2) for x in range(18)]
    res = render_video(sb, images, out_path, W, H, 30, logo=logo, stills_at=stills_at,
                       crf=23 if preview else 19, progress=progress, depths=depths)
    stills = res.pop("stills")
    if sheet:
        contact_sheet(stills, os.path.splitext(out_path)[0] + "_sheet.jpg")
    report = {
        "title": sb.title, "size": f"{W}x{H}", "duration_s": res["duration"], "frames": res["frames"],
        "scenes": len(sb.scenes), "nano_frames_planned": sb.nano_frame_count(),
        "standins": list(fm.standins), "frame_maker": fm.summary(), "timings_s": {"frames": round(t_frames, 2),
                                                    "prep": res["prep_s"], "render_total": res["render_s"]},
        "shots": sum(1 + len(s.cuts) for s in sb.scenes),
        "depth_motion": "not used" if not wanted else "on" if depth.available() else "off (run: python -m reelkit setup)",
        "scene_starts": res["scene_starts"], "output": out_path,
    }
    with open(os.path.splitext(out_path)[0] + "_report.json", "w") as f:
        json.dump(report, f, indent=1, ensure_ascii=False)
    return report
