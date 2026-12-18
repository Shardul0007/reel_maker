"""File storage. Same key layout locally and in the cloud (docs/contracts.md section 7).

Two modes, chosen by STORAGE_BACKEND in .env:
- `local` (default): files live in LOCAL_MEDIA_DIR. No keys needed (golden rule 7).
- `supabase`: files live in the Supabase Storage bucket SUPABASE_BUCKET (private). LOCAL_MEDIA_DIR is then a
  cache: every file the worker writes or reads is also kept there, so FFmpeg always gets a real path.

Supabase Storage replaced Cloudflare R2 on 18 Dec 2026 (R2 would not take an Indian card).
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from config import LOCAL_MEDIA_DIR, env, has_key

STORAGE_BACKEND = (env("STORAGE_BACKEND", "local") or "local").strip().lower()
USE_SUPABASE = STORAGE_BACKEND == "supabase" and has_key("SUPABASE_URL") and has_key("SUPABASE_SECRET_KEY")
BUCKET = env("SUPABASE_BUCKET", "reel-maker-media") or "reel-maker-media"
SIGNED_URL_SECONDS = 6 * 3600

_MIME = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp",
         "mp4": "video/mp4", "mov": "video/quicktime", "m4v": "video/mp4", "webm": "video/webm",
         "wav": "audio/wav", "mp3": "audio/mpeg", "m4a": "audio/mp4", "ogg": "audio/ogg", "opus": "audio/ogg"}


def mime_for(key: str) -> str:
    return _MIME.get(key.rsplit(".", 1)[-1].lower(), "application/octet-stream")


def new_asset_id() -> str:
    return str(uuid.uuid4())


def generated_key(shop_id: str, asset_id: str, ext: str) -> str:
    return f"shops/{shop_id}/generated/{asset_id}.{ext.lstrip('.')}"


def upload_key(shop_id: str, asset_id: str, ext: str) -> str:
    return f"shops/{shop_id}/uploads/{asset_id}.{ext.lstrip('.')}"


def local_path(key: str) -> Path:
    path = LOCAL_MEDIA_DIR / key
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


# ----------------------------------------------------------------------------- Supabase Storage (REST)

def _sb_headers(extra: dict | None = None) -> dict:
    key = env("SUPABASE_SECRET_KEY") or ""
    h = {"apikey": key}
    if key.startswith("eyJ"):          # legacy service_role JWT also needs the bearer header
        h["Authorization"] = f"Bearer {key}"
    return {**h, **(extra or {})}


def _sb(method: str, path: str, data: bytes | None = None, headers: dict | None = None,
        timeout: int = 120) -> bytes:
    url = env("SUPABASE_URL", "").rstrip("/") + path
    req = urllib.request.Request(url, data=data, method=method, headers=_sb_headers(headers))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        body = e.read()[:300]
        if method == "GET" and (e.code == 404 or b"not found" in body.lower()):
            raise FileNotFoundError(path) from None
        raise RuntimeError(f"Supabase storage {method} {path.split('?')[0]}: {e.code} {body!r}") from None


def _obj(key: str) -> str:
    return f"/storage/v1/object/{BUCKET}/{urllib.parse.quote(key)}"


def ensure_bucket() -> None:
    """Create the private bucket if it is missing (safe to call repeatedly)."""
    body = json.dumps({"id": BUCKET, "name": BUCKET, "public": False}).encode()
    try:
        _sb("POST", "/storage/v1/bucket", body, {"Content-Type": "application/json"})
    except RuntimeError as exc:
        if "409" not in str(exc) and "400" not in str(exc):
            raise


def signed_url(key: str, seconds: int = SIGNED_URL_SECONDS) -> str:
    raw = _sb("POST", f"/storage/v1/object/sign/{BUCKET}/{urllib.parse.quote(key)}",
              json.dumps({"expiresIn": seconds}).encode(), {"Content-Type": "application/json"})
    return env("SUPABASE_URL", "").rstrip("/") + "/storage/v1" + json.loads(raw)["signedURL"]


# ----------------------------------------------------------------------------- public API

def put_bytes(key: str, data: bytes) -> str:
    local_path(key).write_bytes(data)          # the file itself (local) or the cache copy (supabase)
    if USE_SUPABASE:
        _sb("POST", _obj(key), data, {"Content-Type": mime_for(key), "x-upsert": "true"}, timeout=600)
    return key


def get_bytes(key: str) -> bytes:
    return fetch_to_local(key).read_bytes()


def fetch_to_local(key: str) -> Path:
    """Path to a local copy of the file (FFmpeg needs real files). With Supabase, download it once."""
    path = local_path(key)
    if USE_SUPABASE and not path.exists():
        tmp = path.with_suffix(path.suffix + ".part")
        tmp.write_bytes(_sb("GET", _obj(key), timeout=600))
        tmp.replace(path)
    return path


def _key_from_db(asset_id: str) -> str | None:
    if not (has_key("SUPABASE_URL") and has_key("SUPABASE_SECRET_KEY")):
        return None
    try:
        raw = _sb("GET", f"/rest/v1/assets?select=storage_key&id=eq.{urllib.parse.quote(asset_id)}")
    except (RuntimeError, FileNotFoundError):
        return None
    rows = json.loads(raw or b"[]")
    return rows[0]["storage_key"] if rows else None


def find_key(shop_id: str, asset_id: str) -> str:
    """Storage key of an asset by id: on disk (local mode, or the cache), else assets.storage_key."""
    base = LOCAL_MEDIA_DIR / "shops" / shop_id
    for folder in ("uploads", "generated"):
        matches = sorted(p for p in (base / folder).glob(f"{asset_id}.*") if not p.name.endswith(".part"))
        if matches:
            return matches[0].relative_to(LOCAL_MEDIA_DIR).as_posix()
    if USE_SUPABASE and (key := _key_from_db(asset_id)):
        return key
    raise FileNotFoundError(f"asset {asset_id} not found for shop {shop_id}")


def save_generated(shop_id: str, data: bytes, ext: str) -> str:
    """Store generated bytes, return the new asset id. (The job runner adds the assets row.)"""
    asset_id = new_asset_id()
    put_bytes(generated_key(shop_id, asset_id, ext), data)
    return asset_id


def save_upload(shop_id: str, data: bytes, ext: str) -> str:
    asset_id = new_asset_id()
    put_bytes(upload_key(shop_id, asset_id, ext), data)
    return asset_id


def asset_path(shop_id: str, asset_id: str) -> Path:
    return fetch_to_local(find_key(shop_id, asset_id))


def public_url(key: str) -> str:
    """A link the browser can open: a signed URL (private bucket) or the local path."""
    if USE_SUPABASE:
        return signed_url(key)
    return str(local_path(key))
