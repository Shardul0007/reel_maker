"""Projects on disk: <REELKIT_PROJECTS>/<id>/project.json plus photos/, frames/, plan/ and render-<quality>/.

One user, many projects. Writes are atomic (a temporary file, then a rename) and each project has a lock, so a
render in the background and an edit in the browser never write the same file at once."""
from __future__ import annotations

import json
import os
import re
import secrets
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

PID = re.compile(r"^[a-f0-9]{10}$")
ROLE = re.compile(r"^[a-z][a-z0-9_]{0,15}$")
MAX_UPLOAD = 20 * 1024 * 1024
KINDS = {b"\x89PNG": ".png", b"\xff\xd8\xff": ".jpg", b"RIFF": ".webp"}
SERVED = ("photos", "frames", "plan", "render-preview", "render-final")

_locks: dict[str, threading.RLock] = {}
_locks_guard = threading.Lock()
_root: Optional[Path] = None


class UserError(Exception):
    def __init__(self, message: str, status: int = 422, errors: Optional[list] = None):
        super().__init__(message)
        self.status, self.errors = status, list(errors or [])

    @property
    def body(self) -> dict:
        return {"message": str(self), "errors": self.errors}


def root() -> Path:
    r = _root or Path(os.environ.get("REELKIT_PROJECTS") or Path.cwd() / "projects")
    r.mkdir(parents=True, exist_ok=True)
    return r


def set_root(path: Optional[Path]) -> None:
    global _root
    _root = Path(path) if path else None


def folder(pid: str) -> Path:
    if not PID.match(pid or "") or not (root() / pid / "project.json").exists():
        raise UserError("That project does not exist.", 404)
    return root() / pid


@contextmanager
def locked(pid: str):
    with _locks_guard:
        lock = _locks.setdefault(pid, threading.RLock())
    with lock:
        yield


def load(pid: str) -> dict:
    return json.loads((folder(pid) / "project.json").read_text(encoding="utf-8"))


def save(p: dict) -> dict:
    p["updated"] = time.time()
    path = root() / p["id"] / "project.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(p, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
    return p


def create(name: str) -> dict:
    pid = secrets.token_hex(5)
    (root() / pid).mkdir(parents=True)
    return save({"id": pid, "name": name.strip() or "Untitled reel", "created": time.time(), "brief": None,
                 "photos": [], "plan": None, "plan_version": 0, "plan_seed": 0, "shots": [], "problems": [],
                 "notes": []})


def all_projects() -> list[dict]:
    out = []
    for f in root().glob("*/project.json"):
        try:
            out.append(json.loads(f.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return sorted(out, key=lambda p: -p.get("updated", 0))


def image_kind(data: bytes) -> str:
    """The file extension for an upload that really is a picture; UserError otherwise."""
    if len(data) > MAX_UPLOAD:
        raise UserError(f"That file is over {MAX_UPLOAD // 1024 // 1024} MB.", 413)
    ext = next((e for magic, e in KINDS.items() if data.startswith(magic)), None)
    if ext == ".webp" and data[8:12] != b"WEBP":
        ext = None
    if ext is None or cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) is None:
        raise UserError("That file is not a PNG, JPEG or WebP picture.")
    return ext


def add_photo(p: dict, data: bytes) -> dict:
    ext = image_kind(data)
    n = max([int(x["id"][1:]) for x in p["photos"]] + [0]) + 1
    photo = {"id": f"p{n}", "file": f"photos/p{n}{ext}", "about": ""}
    (root() / p["id"] / "photos").mkdir(exist_ok=True)
    (root() / p["id"] / photo["file"]).write_bytes(data)
    p["photos"].append(photo)
    return photo


def frame_path(pid: str, role: str) -> Optional[Path]:
    d = folder(pid) / "frames"
    for ext in (".png", ".jpg", ".jpeg", ".webp"):
        if (d / f"{role}{ext}").exists():
            return d / f"{role}{ext}"
    return None


def put_frame(pid: str, role: str, data: bytes) -> Path:
    if not ROLE.match(role):
        raise UserError("No such picture.", 404)
    ext = image_kind(data)
    d = folder(pid) / "frames"
    d.mkdir(exist_ok=True)
    for old in d.glob(f"{role}.*"):
        old.unlink()
    (d / f"{role}{ext}").write_bytes(data)
    return d / f"{role}{ext}"


def media(pid: str, rel: str) -> Path:
    """A file the browser may see: inside the project, in one of the served folders."""
    base = folder(pid).resolve()
    path = (base / rel).resolve()
    if not path.is_relative_to(base) or path == base or path.relative_to(base).parts[0] not in SERVED \
            or not path.is_file():
        raise UserError("Not found.", 404)
    return path
