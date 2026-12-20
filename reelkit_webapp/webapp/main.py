"""reelkit web app. Run: uvicorn webapp.main:app --reload   ->  http://127.0.0.1:8000

Single user, local only. The browser makes nothing: it uploads frames made by hand and shows renders.
"""
from __future__ import annotations

import json
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Literal, Optional, Union
from urllib.parse import urlsplit

import cv2
from fastapi import FastAPI, File, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field, ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from reelkit import depth
from reelkit.director import direct, review
from reelkit.engine.timeline import SceneRenderer
from reelkit.frames import read_image
from reelkit.schema import Move, TransitionKind
from reelkit.shots import fixes_background, instructions_for, shot_list

from . import gemini, store
from .jobs import jobs
from .store import UserError

HERE = Path(__file__).parent
templates = Jinja2Templates(directory=HERE / "templates")
_directing: set = set()
_directing_lock = threading.Lock()


@asynccontextmanager
async def lifespan(_app):
    gemini.load_env()
    store.PROJECTS.mkdir(exist_ok=True)
    gemini.check_models()
    yield
    jobs.stop()


app = FastAPI(title="reelkit", lifespan=lifespan, docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
app.mount("/fonts", StaticFiles(directory=store.ROOT / "reelkit" / "fonts"), name="fonts")


@app.middleware("http")
async def same_origin_only(request: Request, call_next):
    """There is no login, so another website open in the browser must not be able to post here."""
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD") and origin and urlsplit(origin).netloc != request.headers.get("host"):
        return JSONResponse({"message": "Requests from other sites are not allowed.", "errors": []}, 403)
    response = await call_next(request)
    if request.url.path.startswith(("/static/", "/api/")):
        response.headers.setdefault("Cache-Control", "no-cache")
    return response


app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


@app.exception_handler(UserError)
async def user_error(request: Request, exc: UserError):
    if not request.url.path.startswith("/api/") and request.method == "GET" and exc.status == 404:
        return templates.TemplateResponse(request, "missing.html", {"message": str(exc)}, status_code=404)
    return JSONResponse(exc.body, exc.status)


@app.exception_handler(RequestValidationError)
async def bad_request(_request: Request, exc: RequestValidationError):
    errors = [f"{' '.join(str(x) for x in e['loc'][1:]).replace('_', ' ')}: {e['msg'].removeprefix('Value error, ')}"
              for e in exc.errors()]
    return JSONResponse({"message": "Some fields need fixing.", "errors": errors}, 422)


# ---------------------------------------------------------------- request bodies

class NewProject(BaseModel):
    name: str = Field(..., max_length=80)


class Shop(BaseModel):
    name: str = Field(..., min_length=1, max_length=40)
    category: Optional[str] = Field(None, max_length=80)
    area: Optional[str] = Field(None, max_length=60)
    whatsapp: Optional[str] = Field(None, max_length=20)
    tone: Optional[str] = Field(None, max_length=200)
    language: Literal["English", "Hinglish in Latin script", "Hindi in Devanagari"] = "Hinglish in Latin script"
    brand_colors: List[str] = Field(default_factory=list, max_length=4)


class OwnerFacts(BaseModel):
    product: Optional[str] = Field(None, max_length=500)
    price: Optional[str] = Field(None, max_length=100)
    offer: Optional[str] = Field(None, max_length=200)
    delivery: Optional[str] = Field(None, max_length=200)
    other: Optional[str] = Field(None, max_length=2000)


class Brief(BaseModel):
    """Same shape as examples/brief_example.json, which is what the director expects."""
    shop: Shop
    owner_facts: OwnerFacts = OwnerFacts()
    occasion: Optional[str] = Field(None, max_length=200)
    reference_reel: Optional[str] = Field(None, max_length=2000)
    notes: Optional[str] = Field(None, max_length=2000)


class RenamePhoto(BaseModel):
    new_id: str


class StoryboardIn(BaseModel):
    storyboard: Union[str, dict]
    origin: Literal["load", "edit"] = "load"
    base_version: Optional[int] = None


class AcceptIn(BaseModel):
    version: int


class TextEdit(BaseModel):
    index: Optional[int] = Field(None, ge=0)    # which existing text this is; None = a new line
    text: str
    speaker: Optional[str] = None


class SceneEdit(BaseModel):
    base_version: int
    texts: List[TextEdit]
    duration: float
    move: str
    intensity: float
    transition: str
    transition_duration: float


# ---------------------------------------------------------------- views

def media_url(pid: str, path) -> Optional[str]:
    if not path:
        return None
    p = Path(path)
    return f"/media/{pid}/{p.relative_to(store.project_dir(pid)).as_posix()}?v={p.stat().st_mtime_ns}"


def render_view(pid: str, state: dict, kind: str) -> Optional[dict]:
    r = next((r for r in reversed(state["renders"]) if r["kind"] == kind), None)
    if not r:
        return None
    base = store.project_dir(pid) / "renders" / f"{kind}_{r['n']}"
    files = {"video": f"{base}.mp4", "sheet": f"{base}_sheet.jpg", "report_url": f"{base}_report.json"}
    if not all(Path(f).exists() for f in files.values()):
        return None
    return {**r, **{k: media_url(pid, f) for k, f in files.items()},
            "report": store.read_json(Path(files["report_url"])), "outdated": r["revision"] != state["revision"]}


def project_view(pid: str, version: Optional[int] = None) -> dict:
    state = store.load_state(pid)
    version = version or state["version"]
    sb = store.load_storyboard(pid, version) if version else None
    latest = {k: jobs.latest(pid, k) for k in ("preview", "final")}
    return {
        "id": pid, "name": state["name"], "brief": store.read_json(store.project_dir(pid) / "brief.json"),
        "photos": [{"id": k[6:], "file": Path(p).name, "url": media_url(pid, p)} for k, p in store.photos(pid).items()],
        "version": version, "accepted": state["accepted"], "versions": state["versions"],
        "storyboard": sb.model_dump(mode="json") if sb else None,
        "total_duration": round(sb.total_duration(), 1) if sb else None,
        "problems": store.problems(pid, sb) if sb else [],
        "advice": review(sb, store.photos(pid)) if sb else [],
        "depth_ready": depth.available(),
        "director": state["director"][-1:], "gemini": gemini.status(),
        "renders": {k: render_view(pid, state, k) for k in ("preview", "final")},
        "jobs": {k: j.view() if j else None for k, j in latest.items()},
    }


def shots_view(pid: str) -> dict:
    state = store.load_state(pid)
    sb = store.accepted(pid)
    photos = store.photos(pid)
    shots = shot_list(sb, str(store.project_dir(pid) / "frames"), photos)
    nxt = next((s["scene_id"] for s in shots if s["needs_upload"] and not s["uploaded"] and not s["blocked_by"]), None)
    for s, sc in zip(shots, sb.scenes):
        info = state["frames"].get(sc.id, {})
        s["instructions"] = instructions_for(sc, photos)
        s["fixes_background"] = fixes_background(sc, sb)
        s["scene"] = sc.model_dump(mode="json")
        s["warnings"] = info.get("warnings", []) if s["uploaded"] else []
        s["changed_since_upload"] = bool(s["uploaded"] and info and info["spec"] != store.frame_spec(sc))
        s["thumb"] = (media_url(pid, s["path"]) if s["needs_upload"] else
                      f"/api/projects/{pid}/thumbs/{sc.id}?v={state['revision']}"
                      if s["path"] or s["kind"] == "design" else None)
        for r in s["refs"]:
            path = r.pop("path")
            r["url"] = media_url(pid, path)
            name = r["id"].split(":", 1)[1]
            r["download"] = (name + Path(path).suffix) if path else None
        s.pop("path")
    need = [s for s in shots if s["needs_upload"]]
    return {"version": state["accepted"], "shots": shots, "next": nxt, "total": len(need),
            "uploaded": sum(s["uploaded"] for s in need), "problems": store.problems(pid, sb)}


# ---------------------------------------------------------------- pages

def page(request: Request, template: str, **ctx):
    return templates.TemplateResponse(request, template, ctx)


@app.get("/")
def projects_page(request: Request):
    return page(request, "projects.html", projects=store.list_projects())


@app.get("/projects/{pid}/{step}")
def step_page(request: Request, pid: str, step: str):
    if step not in ("brief", "director", "shots", "final"):
        raise UserError("There is no such page.", 404)
    state = store.load_state(pid)
    return page(request, f"{step}.html", pid=pid, name=state["name"], step=step, accepted=state["accepted"],
                moves=[m.value for m in Move], transitions=[t.value for t in TransitionKind])


# ---------------------------------------------------------------- API: project, brief, photos

@app.post("/api/projects", status_code=201)
def create_project(body: NewProject):
    return {"id": store.create_project(body.name)}


@app.get("/api/projects/{pid}")
def get_project(pid: str, version: Optional[int] = None):
    return project_view(pid, version)


@app.put("/api/projects/{pid}/brief")
def put_brief(pid: str, body: Brief):
    store.write_json(store.project_dir(pid) / "brief.json", body.model_dump())
    return project_view(pid)


@app.post("/api/projects/{pid}/photos")
def post_photos(pid: str, files: List[UploadFile] = File(...)):
    store.project_dir(pid)
    added, errors = [], []
    for f in files:
        try:
            added.append(store.add_photo(pid, f.file, f.filename or ""))
        except UserError as e:    # one bad file must not lose the good ones
            errors.append(f"{(f.filename or 'file')[:60]}: {e}")
    if not added:
        raise UserError("No photo was added.", 415, errors)
    return {"added": added, "errors": errors, "project": project_view(pid)}


@app.patch("/api/projects/{pid}/photos/{photo_id}")
def rename_photo(pid: str, photo_id: str, body: RenamePhoto):
    store.rename_photo(pid, photo_id, body.new_id.strip())
    return project_view(pid)


@app.delete("/api/projects/{pid}/photos/{photo_id}")
def delete_photo(pid: str, photo_id: str):
    store.photo_path(pid, photo_id).unlink()
    return project_view(pid)


# ---------------------------------------------------------------- API: storyboard

@app.post("/api/projects/{pid}/direct")
def ask_director(pid: str):
    folder = store.project_dir(pid)
    status = gemini.status()
    if not status["ready"]:
        raise UserError(status["message"], 409)
    brief = store.read_json(folder / "brief.json")
    photos = store.photos(pid)
    if not brief or not photos:
        raise UserError("Save the brief and add at least one photo first (step 1).", 409)
    with _directing_lock:
        if pid in _directing:
            raise UserError("The director is already working on this project.", 409)
        _directing.add(pid)
    log_path = folder / "storyboards" / "director_log.json"
    log_path.unlink(missing_ok=True)
    try:
        sb = store.parse_storyboard(direct(brief, photos, mode="live", log_path=str(log_path)).model_dump(mode="json"))
    except (ValidationError, json.JSONDecodeError) as e:
        raw = (store.read_json(log_path, []) or [{}])[-1].get("rejected_answer", "")
        try:
            data = json.loads(raw)
        except ValueError:
            data = None
        raise UserError("The director tried several times, but the storyboard was not valid. "
                        "Ask again, or fix its last answer below.", 422, store.explain(e, data), answer=raw) from None
    except UserError:
        raise
    except Exception as e:  # noqa: BLE001 - network and API errors, in plain words
        raise UserError(gemini.explain(e), 502) from None
    finally:
        with _directing_lock:
            _directing.discard(pid)
        calls = [{k: c.get(k) for k in ("attempt", "model", "tokens_in", "tokens_out")}
                 for c in store.read_json(log_path, [])]
        with store.edit_state(pid) as state:
            state["director"].append({"at": store.now(), "calls": calls})
    store.add_version(pid, sb, "director")
    return project_view(pid)


@app.put("/api/projects/{pid}/storyboard")
def put_storyboard(pid: str, body: StoryboardIn):
    store.project_dir(pid)
    store.add_version(pid, store.parse_storyboard(body.storyboard), body.origin, body.base_version)
    return project_view(pid)


@app.post("/api/projects/{pid}/accept")
def accept_storyboard(pid: str, body: AcceptIn):
    already = store.load_state(pid)["accepted"] == body.version
    moved = [] if already else store.accept(pid, body.version)
    if not already:
        jobs.submit(pid, "preview")
    return {"accepted": body.version, "set_aside": moved}


@app.put("/api/projects/{pid}/scenes/{scene_id}")
def quick_edit(pid: str, scene_id: str, body: SceneEdit):
    if store.load_state(pid)["accepted"] != body.base_version:
        raise UserError("The storyboard changed in another tab. Reload the page and edit again.", 409)
    data = store.accepted(pid).model_dump(mode="json")
    scene = next((s for s in data["scenes"] if s["id"] == scene_id), None)
    if not scene:
        raise UserError("There is no such scene.", 404)
    texts = []
    for t in body.texts:
        if not t.text.strip():
            continue    # cleared = removed
        old = scene["texts"][t.index] if t.index is not None and t.index < len(scene["texts"]) else {}
        texts.append({**old, "text": t.text.strip(), "speaker": (t.speaker or "").strip() or None})
    scene.update(texts=texts, duration=body.duration,
                 transition_in={"kind": body.transition, "duration": body.transition_duration})
    scene["cuts"] = [c for c in scene["cuts"] if c["at"] <= body.duration - 0.3]    # cut off by a shorter scene
    scene["camera"].update(move=body.move, intensity=body.intensity)
    version = store.add_version(pid, store.parse_storyboard(data), "edit", body.base_version)
    store.accept(pid, version)
    return {"shots": shots_view(pid), "job": jobs.submit(pid, "preview").view()}


# ---------------------------------------------------------------- API: shots, frames, renders

@app.get("/api/projects/{pid}/shots")
def get_shots(pid: str):
    return shots_view(pid)


@app.get("/api/projects/{pid}/thumbs/{scene_id}")
def automatic_thumb(pid: str, scene_id: str):
    """One small still of a source/design scene, drawn by the engine itself."""
    sb = store.accepted(pid)
    shots = shot_list(sb, str(store.project_dir(pid) / "frames"), store.photos(pid))
    for i, (s, sc) in enumerate(zip(shots, sb.scenes)):
        if s["scene_id"] == scene_id and not s["needs_upload"] and (s["path"] or s["kind"] == "design"):
            image = read_image(s["path"]) if s["path"] else None
            still = SceneRenderer(sc, image, sb.style, 270, 480, seed=i * 1.37 + 0.5).render(sc.duration * 0.6)
            ok, buf = cv2.imencode(".jpg", still)
            return Response(buf.tobytes(), media_type="image/jpeg")
    raise UserError("There is no automatic frame for that scene.", 404)


@app.post("/api/projects/{pid}/frames/{scene_id}")
def upload_frame(pid: str, scene_id: str, file: UploadFile = File(...)):
    store.check_id(scene_id, "scene id")
    sb = store.accepted(pid)
    shot = next((s for s in shot_list(sb, str(store.project_dir(pid) / "frames"), store.photos(pid))
                 if s["scene_id"] == scene_id), None)
    if not shot or not shot["needs_upload"]:
        raise UserError("That scene does not take an upload.", 404)
    if shot["blocked_by"]:
        raise UserError(f"Upload the frame for '{shot['blocked_by'][0]}' first: this prompt uses it.", 409)
    warnings = store.save_frame(pid, sb.scenes[shot["order"] - 1], file.file)
    return {"warnings": warnings, "shots": shots_view(pid), "job": jobs.submit(pid, "preview").view()}


@app.post("/api/projects/{pid}/render", status_code=202)
def start_render(pid: str, quality: Literal["preview", "final"] = Query(...), allow_standins: bool = False):
    missing = store.missing_frames(pid, store.accepted(pid))
    if quality == "final" and missing and not allow_standins:
        raise UserError(f"Still waiting for: {', '.join(missing)}.", 409, missing=missing)
    return jobs.submit(pid, quality).view()


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    job = jobs.jobs.get(job_id)
    if not job:
        raise UserError("That render is no longer known. The app was probably restarted.", 404)
    return job.view()


@app.get("/media/{pid}/{path:path}")
def media(pid: str, path: str):
    root = store.project_dir(pid).resolve()
    target = (root / path).resolve()
    if not target.is_relative_to(root) or target.relative_to(root).parts[:1] not in [(d,) for d in store.MEDIA_DIRS] \
            or not target.is_file():
        raise UserError("There is no such file.", 404)
    return FileResponse(target, headers={"X-Content-Type-Options": "nosniff"})
