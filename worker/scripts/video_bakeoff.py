"""Compare image-to-video models on the same stills, cheaply. Owner: Shardul.

Models (prices checked 18 Dec 2026):
  pika   Pika H3 Flex      pika/pika-h3-flex/image-to-video    Pika API  $0.02/s at 768p (launch), $0.01/s 480p
  turbo  H3 Max Turbo      minimax/h3-max-turbo/image-to-video fal       $0.04/s at 768p, $0.025/s 480p
  h3     MiniMax H3        minimax/h3/image-to-video           fal       $0.06/s at 768p, $0.05/s 480p

Steps (run from worker/):
  python scripts/video_bakeoff.py stills            # 2 stills with Nano Banana 3 (about Rs 6 in total)
  python scripts/video_bakeoff.py estimate          # prints what `run` would cost; spends nothing
  python scripts/video_bakeoff.py run [--models pika,turbo,h3] [--seconds 5] [--res 768p]
  python scripts/video_bakeoff.py measure           # frames, fps, unique frames, first-frame match, drift
  python scripts/video_bakeoff.py sheet             # contact sheets for looking at the clips

Keys come from ../.env: GEMINI_API_KEY, FAL_KEY (format "id:secret"), PIKA_API_KEY.
Only the standard library is used, so nothing extra needs installing.
Results go to output/bakeoff/ (gitignored); results.json keeps every request, time and cost.
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import REPO_ROOT, env  # noqa: E402
from render.ffmpeg import ffmpeg_bin  # noqa: E402

OUT = REPO_ROOT / "output" / "bakeoff"
STILLS = OUT / "stills"
RESULTS = OUT / "results.json"

# Gentle motion, as the real app will ask for. No people, no text.
STILL_PROMPTS = {
    "festive": (
        "Vertical 9:16 photo inside a small Indian clothing boutique at dusk during Diwali: a wooden counter "
        "with a row of lit clay diyas, warm fairy lights hanging behind, folded silk fabrics in rich colours "
        "on shelves, marigold garlands. Photorealistic, warm light, shallow depth of field, no people, no text."
    ),
    "product": (
        "Vertical 9:16 photo of a single embroidered maroon silk blouse with gold zari work displayed on a "
        "dress form in a softly lit boutique, plain cream wall, a few fairy lights blurred in the background. "
        "Photorealistic product photo, sharp embroidery detail, no people, no text."
    ),
}
MOTION_PROMPTS = {
    "festive": "Slow gentle camera push-in. Diya flames flicker softly, fairy lights twinkle. "
               "Everything else stays still and unchanged. No people appear.",
    "product": "Very slow camera orbit to the right around the blouse. Fabric stays exactly the same, "
               "embroidery keeps its shape, fairy lights twinkle softly in the background. No people appear.",
}

MODELS = {
    "pika": {"name": "Pika H3 Flex", "usd_per_s": {"480p": 0.01, "768p": 0.02}},
    "turbo": {"name": "H3 Max Turbo (fal)", "endpoint": "minimax/h3-max-turbo/image-to-video",
              "usd_per_s": {"480p": 0.025, "768p": 0.04}},
    "h3": {"name": "MiniMax H3 (fal)", "endpoint": "minimax/h3/image-to-video",
           "usd_per_s": {"480p": 0.05, "768p": 0.06}},
}


# ----------------------------------------------------------------------------- http

def http(method: str, url: str, headers: dict | None = None, body: bytes | dict | None = None,
         timeout: int = 120) -> tuple[int, dict | bytes]:
    data = body
    headers = dict(headers or {})
    if isinstance(body, dict):
        data = json.dumps(body).encode()
        headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw, code = r.read(), r.status
    except urllib.error.HTTPError as e:
        raw, code = e.read(), e.code
    try:
        return code, json.loads(raw)
    except ValueError:
        return code, raw


def download(url: str, dest: Path) -> None:
    code, raw = http("GET", url, timeout=300)
    if code != 200 or not isinstance(raw, bytes):
        raise RuntimeError(f"download failed {code}: {str(raw)[:200]}")
    dest.write_bytes(raw)


def load_results() -> list[dict]:
    return json.loads(RESULTS.read_text(encoding="utf-8")) if RESULTS.exists() else []


def save_results(rows: list[dict]) -> None:
    RESULTS.write_text(json.dumps(rows, indent=2), encoding="utf-8")


# ----------------------------------------------------------------------------- stills

def make_stills() -> None:
    STILLS.mkdir(parents=True, exist_ok=True)
    key = env("GEMINI_API_KEY")
    model = env("GEMINI_IMAGE_MODEL", "gemini-nano-banana-3")
    for name, prompt in STILL_PROMPTS.items():
        dest = STILLS / f"{name}.png"
        if dest.exists():
            print(f"{dest.name}: exists, skipped")
            continue
        body = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseModalities": ["IMAGE"],
                                 "imageConfig": {"aspectRatio": "9:16", "imageSize": "1K"}},
        }
        code, resp = http("POST", f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                          {"x-goog-api-key": key}, body, timeout=180)
        if code != 200:
            raise SystemExit(f"Nano Banana 3 failed {code}: {str(resp)[:400]}")
        parts = resp["candidates"][0]["content"]["parts"]
        img = next(p["inlineData"]["data"] for p in parts if "inlineData" in p)
        dest.write_bytes(base64.b64decode(img))
        print(f"{dest.name}: saved ({dest.stat().st_size // 1024} KB)")


# ----------------------------------------------------------------------------- providers

def fal_submit(endpoint: str, still: Path, prompt: str, seconds: float, res: str) -> str:
    uri = "data:image/png;base64," + base64.b64encode(still.read_bytes()).decode()
    body = {"prompt": prompt, "image_url": uri, "duration": seconds, "resolution": res.upper(),
            "prompt_expansion_mode": "disabled", "enable_safety_checker": True}
    code, resp = http("POST", f"https://queue.fal.run/{endpoint}", {"Authorization": f"Key {env('FAL_KEY')}"}, body)
    if code not in (200, 201, 202):
        raise RuntimeError(f"fal submit {code}: {str(resp)[:300]}")
    return resp["request_id"], resp.get("status_url"), resp.get("response_url")


def fal_wait(status_url: str, response_url: str) -> str:
    auth = {"Authorization": f"Key {env('FAL_KEY')}"}
    while True:
        code, st = http("GET", status_url, auth)
        if isinstance(st, dict) and st.get("status") == "COMPLETED":
            break
        if code >= 400:
            raise RuntimeError(f"fal status {code}: {str(st)[:300]}")
        time.sleep(5)
    code, res = http("GET", response_url, auth)
    if code != 200:
        raise RuntimeError(f"fal result {code}: {str(res)[:300]}")
    return res["video"]["url"]


def pika_upload(still: Path) -> str:
    key = {"X-API-Key": env("PIKA_API_KEY")}
    data = still.read_bytes()
    code, up = http("POST", "https://api.dev.pika.art/v1/media/uploads", key,
                    {"content_type": "image/png", "size_bytes": len(data)})
    if code != 200:
        raise RuntimeError(f"pika upload url {code}: {str(up)[:300]}")
    code, _ = http("PUT", up["upload_url"], up.get("headers") or {}, data)
    if code not in (200, 201, 204):
        raise RuntimeError(f"pika upload put {code}")
    return up["url"]


def pika_run(still: Path, prompt: str, seconds: int, res: str) -> tuple[str, float | None]:
    key = {"X-API-Key": env("PIKA_API_KEY")}
    body = {"prompt": prompt, "image": pika_upload(still), "duration": int(seconds), "resolution": res,
            "aspect_ratio": "9:16", "rewrite": False, "output_mode": "video"}
    code, job = http("POST", "https://api.dev.pika.art/v1/media/pika/pika-h3-flex/image-to-video", key, body)
    if not isinstance(job, dict) or "id" not in job:
        raise RuntimeError(f"pika submit {code}: {str(job)[:300]}")
    while job.get("status") not in ("completed", "failed", "cancelled"):
        time.sleep(5)
        _, job = http("GET", f"https://api.dev.pika.art/v1/media/jobs/{job['id']}", key)
    if job["status"] != "completed":
        raise RuntimeError(f"pika job {job['status']}: {job.get('error')}")
    charge = None
    for _ in range(4):
        b = job.get("billing") or {}
        if b.get("state") == "settled":
            charge = b["charge_micro_usd"] / 1e6
            break
        time.sleep(2)
        _, job = http("GET", f"https://api.dev.pika.art/v1/media/jobs/{job['id']}", key)
    return job["output"]["video"]["url"], charge


def check_keys(models: list[str]) -> None:
    problems = []
    if "pika" in models:
        code, resp = http("GET", "https://api.dev.pika.art/billing/balance", {"X-API-Key": env("PIKA_API_KEY") or ""})
        if code != 200:
            problems.append(f"PIKA_API_KEY rejected ({code}): {str(resp)[:120]}")
        else:
            print(f"Pika balance: ${resp.get('balance_micro_usd', 0) / 1e6:.2f}")
    if {"turbo", "h3"} & set(models):
        code, resp = http("GET", "https://queue.fal.run/minimax/requests/00000000-0000-0000-0000-000000000000/status",
                          {"Authorization": f"Key {env('FAL_KEY') or ''}"})
        if code in (401, 403):
            problems.append(f"FAL_KEY rejected ({code}): {str(resp)[:120]}. A fal key looks like 'id:secret'.")
    if problems:
        raise SystemExit("Key problems, nothing was spent:\n  " + "\n  ".join(problems))


def estimate(models: list[str], seconds: float, res: str) -> float:
    stills = sorted(STILLS.glob("*.png")) or [Path(n) for n in STILL_PROMPTS]
    total = 0.0
    for m in models:
        cost = MODELS[m]["usd_per_s"][res] * seconds * len(stills)
        total += cost
        print(f"  {MODELS[m]['name']:<22} {len(stills)} clips x {seconds:g}s at {res}: ${cost:.2f}")
    print(f"  total: ${total:.2f}")
    return total


def run(models: list[str], seconds: float, res: str) -> None:
    stills = sorted(STILLS.glob("*.png"))
    if not stills:
        raise SystemExit("No stills yet: run `stills` first.")
    check_keys(models)
    estimate(models, seconds, res)
    rows = load_results()
    for m in models:
        for still in stills:
            tag = f"{m}_{still.stem}_{res}_{seconds:g}s"
            dest = OUT / f"{tag}.mp4"
            if dest.exists():
                print(f"{tag}: exists, skipped (no spend)")
                continue
            prompt = MOTION_PROMPTS.get(still.stem, MOTION_PROMPTS["festive"])
            t0 = time.time()
            print(f"{tag}: submitting...", flush=True)
            try:
                if m == "pika":
                    url, charge = pika_run(still, prompt, int(seconds), res)
                else:
                    _, status_url, response_url = fal_submit(MODELS[m]["endpoint"], still, prompt, seconds, res)
                    url, charge = fal_wait(status_url, response_url), None
                download(url, dest)
                took = time.time() - t0
                est = MODELS[m]["usd_per_s"][res] * seconds
                rows.append({"tag": tag, "model": m, "still": still.stem, "res": res, "seconds": seconds,
                             "latency_s": round(took, 1), "charge_usd": charge, "estimate_usd": round(est, 3)})
                print(f"{tag}: done in {took:.0f}s, charge {charge if charge is not None else f'~${est:.2f}'}")
            except Exception as e:  # keep going with the other models
                rows.append({"tag": tag, "model": m, "still": still.stem, "error": str(e)[:300]})
                print(f"{tag}: FAILED {e}")
            save_results(rows)


# ----------------------------------------------------------------------------- measure

def ff(args: list[str]) -> str:
    p = subprocess.run([ffmpeg_bin(), "-hide_banner", *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.stderr


def probe(path: Path) -> dict:
    err = ff(["-i", str(path)])
    m = re.search(r"Stream.*Video: (\w+).*?, (\d+)x(\d+).*?, ([\d.]+) fps", err)
    d = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    info = {"codec": m.group(1), "w": int(m.group(2)), "h": int(m.group(3)), "fps": float(m.group(4))} if m else {}
    if d:
        info["duration"] = round(int(d.group(1)) * 3600 + int(d.group(2)) * 60 + float(d.group(3)), 2)
    info["has_audio"] = "Audio:" in err
    return info


def count_frames(path: Path, extra: str = "") -> int:
    vf = f"{extra},showinfo" if extra else "showinfo"
    err = ff(["-i", str(path), "-vf", vf, "-an", "-f", "null", "-"])
    return len(re.findall(r"\bn:\s*\d+", err))


def ssim(a_args: list[str], b_args: list[str], w: int, h: int) -> float | None:
    err = ff([*a_args, *b_args, "-lavfi",
              f"[0:v]scale={w}:{h},format=yuv420p[a];[1:v]scale={w}:{h},format=yuv420p[b];[a][b]ssim",
              "-frames:v", "1", "-f", "null", "-"])
    m = re.search(r"All:([\d.]+)", err)
    return round(float(m.group(1)), 3) if m else None


def measure() -> None:
    rows = load_results()
    by_tag = {r["tag"]: r for r in rows if "error" not in r}
    print(f"{'clip':<34}{'size':>10}{'fps':>6}{'dur':>6}{'frames':>8}{'unique':>8}{'1st=still':>10}{'drift':>7}{'sec':>6}")
    for clip in sorted(OUT.glob("*.mp4")):
        info = probe(clip)
        frames = count_frames(clip)
        unique = count_frames(clip, "mpdecimate")
        still = STILLS / f"{clip.stem.split('_')[1]}.png"
        w, h = 432, 768
        first = ssim(["-i", str(clip)], ["-i", str(still)], w, h) if still.exists() else None
        last = ssim(["-sseof", "-0.2", "-i", str(clip)], ["-i", str(clip)], w, h)
        r = by_tag.setdefault(clip.stem, {"tag": clip.stem})
        r.update({"probe": info, "frames": frames, "unique_frames": unique, "first_frame_ssim": first,
                  "last_vs_first_ssim": last})
        print(f"{clip.stem:<34}{info.get('w', 0)}x{info.get('h', 0):<5}{info.get('fps', 0):>6g}"
              f"{info.get('duration', 0):>6g}{frames:>8}{unique:>8}{first or 0:>10}{last or 0:>7}"
              f"{r.get('latency_s', 0):>6g}")
    save_results(list(by_tag.values()) + [r for r in rows if "error" in r])


def sheet() -> None:
    for clip in sorted(OUT.glob("*.mp4")):
        dest = OUT / f"{clip.stem}_sheet.jpg"
        dur = probe(clip).get("duration", 5) or 5
        ff(["-y", "-i", str(clip), "-vf", f"fps={8 / dur},scale=240:-2,tile=8x1", "-frames:v", "1", str(dest)])
        print(dest.name)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["stills", "estimate", "run", "measure", "sheet"])
    ap.add_argument("--models", default="pika,turbo,h3")
    ap.add_argument("--seconds", type=float, default=5)
    ap.add_argument("--res", default="768p", choices=["480p", "768p"])
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    models = [m.strip() for m in a.models.split(",") if m.strip()]
    if a.step == "stills":
        make_stills()
    elif a.step == "estimate":
        estimate(models, a.seconds, a.res)
    elif a.step == "run":
        run(models, a.seconds, a.res)
    elif a.step == "measure":
        measure()
    else:
        sheet()


if __name__ == "__main__":
    main()
