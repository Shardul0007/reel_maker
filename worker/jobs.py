"""Job runner: takes queued jobs and runs the slow work. Owner: Shardul.

Job types and what they write: docs/contracts.md section 4.

    python jobs.py           # run forever, polling every 2 s
    python jobs.py --once    # run queued jobs until the queue is empty, then stop

Where jobs live:
- Supabase (`jobs`, `reels`, `reel_versions`, `assets`, `costs`, `shops`) when SUPABASE_URL and
  SUPABASE_SECRET_KEY are set. Talks to Supabase's REST API with the server key; never use it in a browser.
- Otherwise a local JSON store in LOCAL_MEDIA_DIR/.localdb, so the pipeline runs without any keys
  (golden rule 7). Tests and `scripts/` use this.

Each job:
1. Claim the oldest queued job (status queued -> running, started_at, attempts + 1).
2. Run its handler. Every paid model call goes through CostGuard:
   - checks the shop's spend this month against its limit first;
   - writes one `costs` row right after the call.
3. On success: status done, result, finished_at. On error: requeue if attempts < 2, otherwise status failed with
   the error. Running out of budget fails at once, with no retry.

Handlers here: scene_ai_still, scene_render, reel_render (the video engine).
The partner adds shop_memory, ideas_generate, post_generate and reel_plan, using the same pattern.
"""
from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from typing import Callable, Optional

from budget import BudgetExceeded
from config import LOCAL_MEDIA_DIR, MONTHLY_COST_LIMIT_INR, USD_TO_INR, env, has_key
from models import ReelSpec
from providers import ProviderResult, Providers, get_providers
from storage import find_key

POLL_SECONDS = 2
MAX_ATTEMPTS = 2


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def month_start() -> str:
    d = datetime.now(timezone.utc)
    return d.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()


# ----------------------------------------------------------------------------- stores

class LocalStore:
    """Tables as JSON files. Same method names as SupabaseStore."""

    def __init__(self, root=None) -> None:
        self.root = (root or LOCAL_MEDIA_DIR / ".localdb")
        self.root.mkdir(parents=True, exist_ok=True)

    def _load(self, table: str) -> list[dict]:
        f = self.root / f"{table}.json"
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []

    def _save(self, table: str, rows: list[dict]) -> None:
        (self.root / f"{table}.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")

    def select(self, table: str, **eq) -> list[dict]:
        return [r for r in self._load(table) if all(r.get(k) == v for k, v in eq.items())]

    def insert(self, table: str, row: dict) -> dict:
        rows = self._load(table)
        row = {"id": str(uuid.uuid4()), "created_at": now(), **row}
        rows.append(row)
        self._save(table, rows)
        return row

    def update(self, table: str, match: dict, values: dict) -> list[dict]:
        rows, changed = self._load(table), []
        for r in rows:
            if all(r.get(k) == v for k, v in match.items()):
                r.update(values)
                changed.append(r)
        self._save(table, rows)
        return changed

    def claim_next_job(self) -> Optional[dict]:
        queued = sorted(self.select("jobs", status="queued"), key=lambda r: r["created_at"])
        if not queued:
            return None
        job = queued[0]
        got = self.update("jobs", {"id": job["id"], "status": "queued"},
                          {"status": "running", "started_at": now(), "attempts": job.get("attempts", 0) + 1})
        return got[0] if got else None

    def month_spend(self, shop_id: str) -> float:
        start = month_start()
        return sum(float(r["cost_inr"]) for r in self.select("costs", shop_id=shop_id) if r["created_at"] >= start)


class SupabaseStore:
    """Supabase over its REST API (PostgREST), standard library only."""

    def __init__(self, url: str, key: str) -> None:
        self.base = url.rstrip("/") + "/rest/v1"
        self.headers = {"apikey": key, "Content-Type": "application/json", "Prefer": "return=representation"}
        if key.startswith("eyJ"):  # legacy service_role JWT also needs the bearer header
            self.headers["Authorization"] = f"Bearer {key}"

    def _req(self, method: str, path: str, body=None) -> list[dict]:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=self.headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"Supabase {method} {path.split('?')[0]}: {e.code} {e.read()[:300]!r}") from None
        return json.loads(raw) if raw else []

    @staticmethod
    def _filters(eq: dict) -> str:
        return "&".join(f"{k}=eq.{urllib.parse.quote(str(v))}" for k, v in eq.items())

    def select(self, table: str, **eq) -> list[dict]:
        return self._req("GET", f"/{table}?select=*&{self._filters(eq)}")

    def insert(self, table: str, row: dict) -> dict:
        return self._req("POST", f"/{table}", row)[0]

    def update(self, table: str, match: dict, values: dict) -> list[dict]:
        return self._req("PATCH", f"/{table}?{self._filters(match)}", values)

    def claim_next_job(self) -> Optional[dict]:
        rows = self._req("GET", "/jobs?select=*&status=eq.queued&order=created_at.asc&limit=1")
        if not rows:
            return None
        job = rows[0]
        # Only one worker wins: the update matches only while the job is still queued.
        got = self.update("jobs", {"id": job["id"], "status": "queued"},
                          {"status": "running", "started_at": now(), "attempts": (job.get("attempts") or 0) + 1})
        return got[0] if got else None

    def month_spend(self, shop_id: str) -> float:
        rows = self._req("GET", f"/costs?select=cost_inr&shop_id=eq.{shop_id}"
                                f"&created_at=gte.{urllib.parse.quote(month_start())}")
        return sum(float(r["cost_inr"]) for r in rows)


def get_store():
    if has_key("SUPABASE_URL") and has_key("SUPABASE_SECRET_KEY"):
        return SupabaseStore(env("SUPABASE_URL"), env("SUPABASE_SECRET_KEY"))
    return LocalStore()


# ----------------------------------------------------------------------------- costs

# Rough rupee estimate of a call before it is made, for the limit check (docs/models-and-costs.md).
def estimate_inr(kind: str, kwargs: dict) -> float:
    if kind == "video":
        return float(kwargs.get("duration_s", 5)) * 0.04 * USD_TO_INR
    if kind == "image":
        return 0.034 * USD_TO_INR
    if kind == "tts":
        return len(str(kwargs.get("text", ""))) * 2 / 1000
    return 0.5


class CostGuard:
    """Wraps the providers for one job: checks the shop's limit before a paid call, logs the cost after it."""

    def __init__(self, providers: Providers, store, shop_id: str, job_id: Optional[str]) -> None:
        self.providers, self.store, self.shop_id, self.job_id = providers, store, shop_id, job_id
        for name in ("text", "image", "video", "stt", "tts"):
            setattr(self, name, _Guarded(self, name, getattr(providers, name)))

    def limit(self) -> float:
        rows = self.store.select("shops", id=self.shop_id)
        return float((rows[0].get("monthly_cost_limit_inr") if rows else None) or MONTHLY_COST_LIMIT_INR)

    def before(self, kind: str, kwargs: dict) -> None:
        spent, limit = self.store.month_spend(self.shop_id), self.limit()
        if spent + estimate_inr(kind, kwargs) > limit:
            raise BudgetExceeded(f"monthly limit Rs {limit:.0f} reached (spent Rs {spent:.2f})")

    def after(self, result: ProviderResult) -> None:
        if not result.cost_inr:
            return  # mocks and free calls
        self.store.insert("costs", {"shop_id": self.shop_id, "job_id": self.job_id,
                                    "provider": result.provider or "unknown", "model": result.model or "unknown",
                                    "units": result.units, "cost_inr": round(float(result.cost_inr), 2)})


class _Guarded:
    def __init__(self, guard: CostGuard, kind: str, provider) -> None:
        self._guard, self._kind, self._p = guard, kind, provider

    def __getattr__(self, name):
        attr = getattr(self._p, name)
        if not callable(attr):
            return attr

        def call(*args, **kwargs):
            if name == "synthesize" and args:
                kwargs = {"text": args[0], **kwargs}
                args = ()
            self._guard.before(self._kind, kwargs)
            result = attr(*args, **kwargs)
            self._guard.after(result)
            return result
        return call


# ----------------------------------------------------------------------------- assets

def _kind_for(field: str) -> str:
    return {"voice": "voice", "still": "ai_still", "clip": "ai_clip", "scene": "scene_render",
            "reel": "reel_render"}[field]


def register_assets(store, spec: ReelSpec, final_asset_id: Optional[str] = None) -> None:
    """Make sure every generated file the spec points to has an `assets` row (the app reads storage_key)."""
    found: list[tuple[str, str]] = []
    for s in spec.scenes:
        found += [(s.voice.audio_asset_id, "voice"), (s.source.ai_still_asset_id, "still"),
                  (s.source.ai_clip_asset_id, "clip"), (s.render.asset_id, "scene")]
    found.append((final_asset_id, "reel"))
    for asset_id, field in found:
        if not asset_id or store.select("assets", id=asset_id):
            continue
        try:
            key = find_key(spec.shop_id, asset_id)
        except FileNotFoundError:
            continue  # an upload the app registered itself
        ext = key.rsplit(".", 1)[-1]
        mime = {"mp4": "video/mp4", "png": "image/png", "wav": "audio/wav"}.get(ext, "application/octet-stream")
        store.insert("assets", {"id": asset_id, "shop_id": spec.shop_id, "kind": _kind_for(field),
                                "storage_key": key, "mime": mime})


# ----------------------------------------------------------------------------- handlers

def _load_reel(store, reel_id: str) -> tuple[dict, ReelSpec]:
    rows = store.select("reels", id=reel_id)
    if not rows:
        raise ValueError(f"reel {reel_id} not found")
    reel = rows[0]
    spec = ReelSpec.model_validate({**reel["spec"], "id": reel_id, "shop_id": reel["shop_id"]})
    return reel, spec


def _save_spec(store, reel_id: str, spec: ReelSpec, **extra) -> None:
    store.update("reels", {"id": reel_id},
                 {"spec": spec.model_dump(mode="json"), "version": spec.version, "updated_at": now(), **extra})


def handle_scene_ai_still(job: dict, store, providers) -> dict:
    from render.scene import _ensure_ai_still

    reel_id, scene_id = job["payload"]["reel_id"], job["payload"]["scene_id"]
    _, spec = _load_reel(store, reel_id)
    scene = spec.scene(scene_id)
    _ensure_ai_still(scene, spec, providers, [])
    register_assets(store, spec)
    _save_spec(store, reel_id, spec)
    return {"scene_id": scene_id, "ai_still_asset_id": scene.source.ai_still_asset_id}


def handle_scene_render(job: dict, store, providers) -> dict:
    from render.scene import render_scene

    reel_id, scene_id = job["payload"]["reel_id"], job["payload"]["scene_id"]
    _, spec = _load_reel(store, reel_id)
    idx = next(i for i, s in enumerate(spec.scenes) if s.id == scene_id)
    spec.scenes[idx] = render_scene(spec.scenes[idx], spec, providers)
    register_assets(store, spec)
    _save_spec(store, reel_id, spec)
    r = spec.scenes[idx].render
    return {"scene_id": scene_id, "render_asset_id": r.asset_id, "note": r.error}


def handle_reel_render(job: dict, store, providers) -> dict:
    from render.reel import render_reel

    reel_id = job["payload"]["reel_id"]
    _, spec = _load_reel(store, reel_id)
    if job["payload"].get("text_style"):   # owner picked another style: only text is redrawn, nothing paid
        from render.styles import restyle
        spec = restyle(spec, job["payload"]["text_style"])
        spec.version += 1
    if job["payload"].get("copy_style"):   # 'format painter': {"from": scene_id, "to": [scene_ids]}
        from models import copy_text_style
        cs = job["payload"]["copy_style"]
        spec = copy_text_style(spec, cs["from"], list(cs.get("to") or [s.id for s in spec.scenes]))
    store.update("reels", {"id": reel_id}, {"status": "rendering"})
    try:
        spec, final_id, report = render_reel(spec, providers)
    except Exception:
        store.update("reels", {"id": reel_id}, {"status": "failed"})
        raise
    register_assets(store, spec, final_id)
    _save_spec(store, reel_id, spec, final_asset_id=final_id, status="ready")
    store.insert("reel_versions", {"reel_id": reel_id, "version": spec.version, "spec": spec.model_dump(mode="json")})
    notes = {s.id: s.render.error for s in spec.scenes if s.render.error}
    from render.checks import reel_tips
    from render.music import suggest_tracks
    shop = (store.select("shops", id=spec.shop_id) or [{}])[0]
    return {"final_asset_id": final_id, "rendered": report.rendered, "reused": report.reused,
            "seconds": report.seconds, "duration_s": report.duration_s, "notes": notes,
            "tips": reel_tips(spec, shop.get("name") or ""),          # quick fixes the app can offer
            "music_suggestions": suggest_tracks(spec, shop.get("category") or "")}


HANDLERS: dict[str, Callable[[dict, object, object], dict]] = {
    "scene_ai_still": handle_scene_ai_still,
    "scene_render": handle_scene_render,
    "reel_render": handle_reel_render,
    # partner: "shop_memory", "ideas_generate", "post_generate", "reel_plan" -> worker/ai_jobs.py
}

# The partner's handlers live in worker/ai_jobs.py (their file) as a dict HANDLERS with the same
# signature: handler(job, store, providers) -> result dict. Picked up here when the file exists.
try:
    import ai_jobs  # noqa: E402

    HANDLERS.update(ai_jobs.HANDLERS)
except ModuleNotFoundError as exc:
    if exc.name != "ai_jobs":
        raise


# ----------------------------------------------------------------------------- loop

def run_job(job: dict, store, providers: Providers) -> dict:
    """Run one claimed job and record the outcome. Returns the updated job row."""
    handler = HANDLERS.get(job["type"])
    try:
        if not handler:
            raise NotImplementedError(f"no handler for job type {job['type']}")
        shop_id = job.get("shop_id") or job["payload"].get("shop_id")
        if not shop_id and "reel_id" in job["payload"]:
            shop_id = _load_reel(store, job["payload"]["reel_id"])[0]["shop_id"]
        guard = CostGuard(providers, store, shop_id, job["id"])
        result = handler(job, store, guard)
        done = {"status": "done", "result": result, "error": None, "finished_at": now()}
    except BudgetExceeded as exc:
        done = {"status": "failed", "error": f"budget: {exc}", "finished_at": now()}
    except Exception as exc:
        retry = (job.get("attempts") or 1) < MAX_ATTEMPTS
        done = {"status": "queued" if retry else "failed", "error": f"{type(exc).__name__}: {exc}"[-2000:]}
        if not retry:
            done["finished_at"] = now()
    rows = store.update("jobs", {"id": job["id"]}, done)
    return rows[0] if rows else {**job, **done}


def run_pending(store=None, providers: Optional[Providers] = None) -> list[dict]:
    """Run queued jobs until none are left. Returns the finished job rows."""
    store = store or get_store()
    providers = providers or get_providers()
    finished = []
    while (job := store.claim_next_job()) is not None:
        row = run_job(job, store, providers)
        print(f"[job] {job['type']} {job['id'][:8]} -> {row['status']}"
              + (f" ({row.get('error')})" if row.get("error") else ""))
        if row["status"] != "queued":
            finished.append(row)
    return finished


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true", help="run queued jobs, then stop")
    args = ap.parse_args()
    store, providers = get_store(), get_providers()
    print(f"job runner: store={type(store).__name__} providers={providers.status()}")
    if args.once:
        run_pending(store, providers)
        return
    while True:
        if not run_pending(store, providers):
            time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
