"""Projects on disk: plain folders, one state.json each. No database.

projects/<id>/
  brief.json  photos/  frames/  storyboards/storyboard_v<n>.json  renders/  state.json
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import secrets
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import List, Optional, Tuple

from PIL import Image, ImageOps
from pydantic import ValidationError

from reelkit.frames import find_frame, load_photos
from reelkit.schema import Storyboard
from reelkit.shots import needs_upload

ROOT = Path(__file__).resolve().parent.parent
PROJECTS = ROOT / "projects"
ID_RE = re.compile(r"[a-z0-9_-]{1,40}")
MAX_UPLOAD = 25 * 1024 * 1024
MAX_PIXELS = 80_000_000
MEDIA_DIRS = ("photos", "frames", "renders")

_lock = threading.RLock()


class UserError(Exception):
    """Something the person can fix. Shown on screen as it is."""

    def __init__(self, message: str, status: int = 400, errors: Optional[List[str]] = None, **extra):
        super().__init__(message)
        self.status = status
        self.body = {"message": message, "errors": errors or [], **extra}


def now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def check_id(value: str, what: str = "id") -> str:
    if not ID_RE.fullmatch(value):
        raise UserError(f"That {what} is not valid. Use a-z, 0-9, _ and - (up to 40 characters).")
    return value


def slug(text: str, limit: int = 40) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:limit].strip("_")


def write_json(path: Path, data) -> None:
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def read_json(path: Path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


# ---------------------------------------------------------------- projects and state

def project_dir(pid: str) -> Path:
    p = PROJECTS / check_id(pid, "project id")
    if not (p / "state.json").is_file():
        raise UserError("There is no such project.", 404)
    return p


def create_project(name: str) -> str:
    name = name.strip()
    if not name:
        raise UserError("Give the project a name.")
    pid = f"{slug(name, 34) or 'reel'}-{secrets.token_hex(2)}"
    p = PROJECTS / pid
    for d in (*MEDIA_DIRS, "storyboards"):
        (p / d).mkdir(parents=True)
    write_json(p / "state.json", {
        "name": name[:80], "created": now(), "version": None, "accepted": None, "revision": 0,
        "versions": [], "frames": {}, "renders": [], "jobs": [], "director": []})
    return pid


def list_projects() -> List[dict]:
    out = []
    for f in PROJECTS.glob("*/state.json"):
        if ID_RE.fullmatch(f.parent.name):
            s = read_json(f)
            out.append({"id": f.parent.name, "name": s["name"], "created": s["created"],
                        "accepted": s["accepted"], "version": s["version"],
                        "final": any(r["kind"] == "final" for r in s["renders"])})
    return sorted(out, key=lambda p: p["created"], reverse=True)


def load_state(pid: str) -> dict:
    return read_json(project_dir(pid) / "state.json")


@contextmanager
def edit_state(pid: str):
    with _lock:
        state = load_state(pid)
        yield state
        write_json(project_dir(pid) / "state.json", state)


# ---------------------------------------------------------------- images

def read_upload(fileobj) -> Tuple[Image.Image, bool]:
    """Decode an untrusted upload: size cap, real image check, EXIF rotation fixed.

    Returns the image and whether it came as a JPEG.
    """
    data = fileobj.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise UserError("That image is over 25 MB. Export a smaller one.", 413)
    try:
        img = Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP"])
        if img.width * img.height > MAX_PIXELS:
            raise UserError("That image has too many pixels. Export a smaller one.", 413)
        was_jpeg = img.format in ("JPEG", "MPO")
        img = ImageOps.exif_transpose(img)
        alpha = img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info
        return img.convert("RGBA" if alpha else "RGB"), was_jpeg
    except UserError:
        raise
    except Exception:  # noqa: BLE001 - Pillow raises many types for broken files
        raise UserError("That file is not a readable PNG, JPG or WebP image.", 415) from None


def add_photo(pid: str, fileobj, client_name: str) -> str:
    """The client filename only suggests the id; it never becomes a path as it is."""
    img, was_jpeg = read_upload(fileobj)
    base = slug(os.path.splitext(os.path.basename(client_name or ""))[0], 34) or "photo"
    folder = project_dir(pid) / "photos"
    with _lock:
        taken = {f.stem for f in folder.iterdir()}
        photo_id, n = base, 2
        while photo_id in taken:
            photo_id, n = f"{base}_{n}", n + 1
        if was_jpeg:    # a phone photo as PNG would be huge
            img.save(folder / f"{photo_id}.jpg", quality=95, subsampling=0)
        else:
            img.save(folder / f"{photo_id}.png", compress_level=3)
    return photo_id


def photo_path(pid: str, photo_id: str) -> Path:
    check_id(photo_id, "photo id")
    p = photos(pid).get(f"photo:{photo_id}")
    if not p:
        raise UserError("There is no such photo.", 404)
    return Path(p)


def rename_photo(pid: str, photo_id: str, new_id: str) -> None:
    check_id(new_id, "photo name")
    with _lock:
        src = photo_path(pid, photo_id)
        if new_id == photo_id:
            return
        if f"photo:{new_id}" in photos(pid):
            raise UserError(f"Another photo is already called {new_id}.", 409)
        src.rename(src.with_name(new_id + src.suffix))


def photos(pid: str) -> dict:
    return load_photos(str(project_dir(pid) / "photos"))


def frame_spec(scene) -> str:
    """Fingerprint of what a frame should show, to spot uploads made for another prompt."""
    f = scene.frame
    return hashlib.sha256(json.dumps([f.kind.value, f.prompt, f.refs]).encode()).hexdigest()[:16]


def save_frame(pid: str, scene, fileobj) -> List[str]:
    img, _ = read_upload(fileobj)
    warnings = []
    if abs(img.width / img.height - 9 / 16) > 0.03:
        warnings.append(f"This image is {img.width}x{img.height}, not 9:16, so the sides or top will be cropped.")
    if img.height < 1000:
        warnings.append(f"This image is only {img.height} px tall. It may look soft in the final reel.")
    folder = project_dir(pid) / "frames"
    tmp = folder / f".{scene.id}.{secrets.token_hex(4)}.tmp"
    img.save(tmp, format="PNG", compress_level=3)
    with edit_state(pid) as state:
        dest = folder / f"{scene.id}.png"
        if dest.exists():
            os.replace(dest, folder / f"{scene.id}_prev.png")
        os.replace(tmp, dest)
        state["frames"][scene.id] = {"spec": frame_spec(scene), "size": list(img.size),
                                     "warnings": warnings, "at": now()}
        state["revision"] += 1
    return warnings


# ---------------------------------------------------------------- storyboards

def explain(err: Exception, data=None) -> List[str]:
    """Validation errors in plain words, naming the scene instead of its index."""
    if isinstance(err, json.JSONDecodeError):
        return [f"This is not valid JSON: {err.msg} at line {err.lineno}, column {err.colno}."]
    if not isinstance(err, ValidationError):
        return [str(err)]
    out = []
    for e in err.errors(include_url=False):
        loc, where = list(e["loc"]), []
        if len(loc) >= 2 and loc[0] == "scenes" and isinstance(loc[1], int):
            try:
                where.append(f"Scene '{data['scenes'][loc[1]]['id']}'")
            except (KeyError, TypeError, IndexError):
                where.append(f"Scene {loc[1] + 1}")
            loc = loc[2:]
        where += [f"item {x + 1}" if isinstance(x, int) else str(x).replace("_", " ") for x in loc]
        msg = e["msg"].removeprefix("Value error, ").replace("Input should be", "should be")
        msg = {"Field required": "is missing", "Extra inputs are not permitted": "is not a known field"}.get(msg, msg)
        given = e.get("input")
        if isinstance(given, (str, int, float)) and e["type"] != "extra_forbidden":
            msg += f" (it is {str(given)[:60]!r})"
        out.append(f"{', '.join(where)}: {msg}" if where else msg)
    return out


def parse_storyboard(raw) -> Storyboard:
    """Text or dict -> validated Storyboard, or a UserError with plain-word errors."""
    data = raw
    try:
        if isinstance(raw, str):
            data = json.loads(raw.lstrip("\ufeff"))
        sb = Storyboard.model_validate(data)
    except (ValidationError, json.JSONDecodeError) as e:
        raise UserError("The storyboard has problems, so it was not saved.", 422, explain(e, data)) from None
    ids = {s.id for s in sb.scenes}
    clash = [i for i in ids if i.endswith("_prev") and i[:-5] in ids]
    if clash:   # <scene>_prev.png is where a replaced upload is kept
        raise UserError("The storyboard has problems, so it was not saved.", 422,
                        [f"Scene '{clash[0]}': rename it, '_prev' is reserved for replaced uploads."])
    return sb


def load_storyboard(pid: str, version: int) -> Storyboard:
    data = read_json(project_dir(pid) / "storyboards" / f"storyboard_v{int(version)}.json")
    if data is None:
        raise UserError(f"There is no storyboard version {version}.", 404)
    return Storyboard.model_validate(data)


def accepted(pid: str) -> Storyboard:
    v = load_state(pid)["accepted"]
    if v is None:
        raise UserError("Accept a storyboard first (step 2).", 409)
    return load_storyboard(pid, v)


def _story_of(state: dict, version) -> Optional[int]:
    return next((v["story"] for v in state["versions"] if v["v"] == version), None)


def add_version(pid: str, sb: Storyboard, origin: str, base: Optional[int] = None) -> int:
    """Save a new version; old ones are never overwritten. Edits stay in the story of their base."""
    with edit_state(pid) as state:
        v = max((x["v"] for x in state["versions"]), default=0) + 1
        story = _story_of(state, base) if origin == "edit" else None
        write_json(project_dir(pid) / "storyboards" / f"storyboard_v{v}.json", sb.model_dump(mode="json"))
        state["versions"].append({"v": v, "origin": origin, "story": story or v, "title": sb.title, "at": now()})
        state["version"] = v
    return v


def accept(pid: str, version: int) -> List[str]:
    """Make a version the one that is filmed. Returns scene ids whose upload was set aside.

    A whole new story often reuses scene ids ('hook', 'worn') for different pictures, so uploads
    made for another prompt move to frames/old_v<n>/. Edits of the same story keep their uploads.
    """
    sb = load_storyboard(pid, version)
    moved = []
    with edit_state(pid) as state:
        old = state["accepted"]
        if old is not None and _story_of(state, old) != _story_of(state, version):
            folder = project_dir(pid) / "frames"
            specs = {s.id: frame_spec(s) for s in sb.scenes}
            for sid, info in list(state["frames"].items()):
                if specs.get(sid) == info["spec"]:
                    continue
                src = folder / f"{sid}.png"
                if src.exists():
                    aside = folder / f"old_v{old}"
                    aside.mkdir(exist_ok=True)
                    dest = aside / src.name
                    if dest.exists():
                        dest = aside / f"{sid}_{secrets.token_hex(3)}.png"
                    os.replace(src, dest)
                    moved.append(sid)
                del state["frames"][sid]
        state["accepted"] = state["version"] = version
        state["revision"] += 1
    return moved


def problems(pid: str, sb: Storyboard) -> List[str]:
    """Things the schema cannot see: refs to photos this project does not have."""
    have, out = photos(pid), []
    drawn = {s.id for s in sb.scenes if s.frame.kind.value == "design"}
    for s in sb.scenes:
        for r in s.frame.refs:
            if r.startswith("photo:") and r not in have:
                out.append(f"Scene '{s.id}' uses {r}, but there is no photo with that name. "
                           "Upload it or rename a photo in step 1.")
            if r.startswith("frame:") and r[6:] in drawn:
                out.append(f"Scene '{s.id}' refers to frame '{r[6:]}', which is drawn in code and has no image.")
    if sb.brand.logo and sb.brand.logo not in have:
        out.append(f"The end card uses {sb.brand.logo}, but there is no photo with that name, so no logo will show.")
    return out


def missing_frames(pid: str, sb: Storyboard) -> List[str]:
    frames = str(project_dir(pid) / "frames")
    return [s.id for s in sb.scenes if needs_upload(s) and not find_frame(frames, s.id)]
