"""File storage. Same key layout locally and in R2 (docs/contracts.md section 7).

Local mode works now. R2 mode: partner fills in `_r2_client` and the R2 branches.
"""
from __future__ import annotations

import uuid
from pathlib import Path

from config import LOCAL_MEDIA_DIR, env, has_key

USE_R2 = all(has_key(k) for k in ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY"))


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


def put_bytes(key: str, data: bytes) -> str:
    if USE_R2:
        raise NotImplementedError("R2 upload: partner, use boto3 with the R2 endpoint")
    local_path(key).write_bytes(data)
    return key


def get_bytes(key: str) -> bytes:
    if USE_R2:
        raise NotImplementedError("R2 download: partner")
    return local_path(key).read_bytes()


def fetch_to_local(key: str) -> Path:
    """Path to a local copy of the file (FFmpeg needs real files). In R2 mode, download first."""
    if USE_R2:
        raise NotImplementedError("R2 download to cache: partner")
    return local_path(key)


def public_url(key: str) -> str:
    base = env("R2_PUBLIC_BASE_URL", "")
    if USE_R2 and has_key("R2_PUBLIC_BASE_URL"):
        return f"{base.rstrip('/')}/{key}"
    return str(local_path(key))
