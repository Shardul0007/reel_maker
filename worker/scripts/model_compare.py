"""Compare H3 Max Turbo, H3 Max and Hailuo 2.3 Fast on the same stills: cost, time and picture. Owner: partner.

    cd worker
    python scripts/model_compare.py run        # 2 Nano Banana stills (~Rs 7) + 3 models x 2 clips x 6 s at 768p (~$1.82)
    python scripts/model_compare.py measure    # frames, unique frames, first-frame match, drift, sheets (free)

Same stills and motion prompts as scripts/video_bakeoff.py (Shardul's test of 18 Dec 2026), so results line up.
6 s is the only length all three accept (Hailuo: 6 or 10 s). Output: output/compare/ (gitignored); results.json
keeps every request, time and cost.
"""
from __future__ import annotations

import base64
import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import REPO_ROOT, USD_TO_INR  # noqa: E402
from providers.fal_video import _download, _http  # noqa: E402
from providers.gemini import NanoBanana3  # noqa: E402
from render.ffmpeg import ffmpeg_bin  # noqa: E402
from scripts.video_bakeoff import MOTION_PROMPTS, STILL_PROMPTS  # noqa: E402

OUT = REPO_ROOT / "output" / "compare"
RESULTS = OUT / "results.json"
SECONDS = 6
MODELS = {
    "turbo": {"name": "H3 Max Turbo", "endpoint": "minimax/h3-max-turbo/image-to-video", "usd": 0.04 * SECONDS,
              "body": lambda p, img: {"prompt": p, "image_url": img, "duration": float(SECONDS), "resolution": "768P",
                                      "prompt_expansion_mode": "disabled", "enable_safety_checker": True}},
    "h3max": {"name": "H3 Max", "endpoint": "minimax/h3-max/image-to-video", "usd": 0.08 * SECONDS,
              "body": lambda p, img: {"prompt": p, "image_url": img, "duration": float(SECONDS), "resolution": "768P",
                                      "prompt_expansion_mode": "disabled", "enable_safety_checker": True}},
    "hailuo": {"name": "Hailuo 2.3 Fast", "endpoint": "fal-ai/minimax/hailuo-2.3-fast/standard/image-to-video",
               "usd": 0.19, "body": lambda p, img: {"prompt": p, "image_url": img, "duration": str(SECONDS),
                                                     "prompt_optimizer": False}},
}


def load() -> list[dict]:
    return json.loads(RESULTS.read_text()) if RESULTS.exists() else []


def save(rows: list[dict]) -> None:
    RESULTS.write_text(json.dumps(rows, indent=1))


def make_still(name: str) -> Path:
    path = OUT / "stills" / f"{name}.png"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        r = NanoBanana3().generate_background(STILL_PROMPTS[name], aspect="9:16")
        path.write_bytes(r.data)
        print(f"still {name}: Rs {r.cost_inr:.2f}")
    return path


def one_clip(key: str, still_name: str, still: Path) -> dict:
    m = MODELS[key]
    dest = OUT / "clips" / f"{key}_{still_name}.mp4"
    row = {"model": key, "name": m["name"], "endpoint": m["endpoint"], "still": still_name, "seconds": SECONDS,
           "usd": m["usd"], "file": str(dest.relative_to(OUT))}
    img = "data:image/png;base64," + base64.b64encode(still.read_bytes()).decode()
    t0 = time.monotonic()
    code, resp = _http("POST", f"https://queue.fal.run/{m['endpoint']}", m["body"](MOTION_PROMPTS[still_name], img))
    if code not in (200, 201, 202) or not isinstance(resp, dict):
        return {**row, "error": f"submit {code}: {str(resp)[:300]}", "usd": 0}
    started = None
    while True:
        code, st = _http("GET", resp["status_url"])
        status = st.get("status") if isinstance(st, dict) else None
        if status == "IN_PROGRESS" and started is None:
            started = time.monotonic()
        if status == "COMPLETED":
            break
        if code >= 400 or time.monotonic() - t0 > 900:
            return {**row, "error": f"status {code}: {str(st)[:300]}", "usd": 0}
        time.sleep(3)
    done = time.monotonic()
    code, res = _http("GET", resp["response_url"])
    if code != 200 or not isinstance(res, dict) or "video" not in res:
        return {**row, "error": f"result {code}: {str(res)[:300]}", "usd": 0}
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(_download(res["video"]["url"]))
    return {**row, "total_s": round(done - t0, 1), "queue_s": round((started or done) - t0, 1),
            "render_s": round(done - (started or t0), 1), "inr": round(m["usd"] * USD_TO_INR, 2)}


def run() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rows = [r for r in load() if not r.get("error")]
    have = {(r["model"], r["still"]) for r in rows}
    for still_name in ("festive", "product"):
        still = make_still(still_name)
        todo = [k for k in MODELS if (k, still_name) not in have]
        with ThreadPoolExecutor(len(todo) or 1) as pool:
            for row in pool.map(lambda k: one_clip(k, still_name, still), todo):
                print(json.dumps(row))
                rows.append(row)
                save(rows)


def ff(args: list[str]) -> str:
    return subprocess.run([ffmpeg_bin(), "-hide_banner", *args], capture_output=True, text=True).stderr


def probe(path: Path) -> dict:
    log = ff(["-i", str(path)])
    dur = re.search(r"Duration: (\d+):(\d+):([\d.]+)", log)
    vid = re.search(r"Video: .*?, (\d{2,5})x(\d{2,5}).*?, ([\d.]+) fps", log)
    return {"duration": round(int(dur[1]) * 3600 + int(dur[2]) * 60 + float(dur[3]), 2) if dur else None,
            "width": int(vid[1]) if vid else None, "height": int(vid[2]) if vid else None,
            "fps": float(vid[3]) if vid else None, "has_audio": "Audio:" in log}


def frames(path: Path, extra: str = "") -> int:
    log = ff(["-i", str(path), "-map", "0:v:0", *(["-vf", extra] if extra else []), "-f", "null", "-"])
    m = re.findall(r"frame=\s*(\d+)", log)
    return int(m[-1]) if m else 0


def ssim(a: list[str], b: list[str], w: int, h: int) -> float | None:
    log = ff([*a, *b, "-lavfi", f"[0:v]scale={w}:{h},format=gray[x];[1:v]scale={w}:{h},format=gray[y];[x][y]ssim",
              "-frames:v", "1", "-f", "null", "-"])
    m = re.search(r"All:([\d.]+)", log)
    return round(float(m[1]), 3) if m else None


def measure() -> None:
    rows = load()
    for r in rows:
        if r.get("error"):
            continue
        clip = OUT / r["file"]
        still = OUT / "stills" / f"{r['still']}.png"
        p = probe(clip)
        w, h = 432, 768
        r.update(p)
        r["frames"] = frames(clip)
        r["unique_frames"] = frames(clip, "mpdecimate=hi=64*4:lo=64*2:frac=0.1")
        r["first_vs_still"] = ssim(["-i", str(still)], ["-i", str(clip)], w, h)
        last = max(0.0, (p["duration"] or SECONDS) - 0.1)
        r["last_vs_first"] = ssim(["-i", str(clip)], ["-ss", f"{last:.2f}", "-i", str(clip)], w, h)
        sheet = OUT / "sheets" / f"{r['model']}_{r['still']}.jpg"
        sheet.parent.mkdir(exist_ok=True)
        n = 5
        ff(["-y", "-i", str(clip), "-vf",
            f"fps={n}/{p['duration'] or SECONDS},scale=216:-2,tile={n}x1:padding=4:color=white", "-frames:v", "1",
            "-q:v", "4", str(sheet)])
        poster = OUT / "posters" / f"{r['model']}_{r['still']}.jpg"
        poster.parent.mkdir(exist_ok=True)
        ff(["-y", "-ss", "0", "-i", str(clip), "-frames:v", "1", "-vf", "scale=432:-2", "-q:v", "4", str(poster)])
        print(r["model"], r["still"], {k: r[k] for k in ("duration", "fps", "frames", "unique_frames",
                                                         "first_vs_still", "last_vs_first", "render_s", "inr")})
    save(rows)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    {"run": run, "measure": measure}.get(cmd, lambda: print(__doc__))()
