"""The web app's routes. Single user, local only: no login, so only localhost may reach it and other sites may not
post to it. The browser never calls a model; the server does, through render_reel, with keys from .env.

Pages: /  (projects)   /projects/<id>/brief | plan | pictures | final
API:   the same steps under /api/projects/<id>/..., renders as background jobs under /api/jobs/<id>.
"""
from __future__ import annotations

import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Literal, Optional
from urllib.parse import urlsplit

from fastapi import FastAPI, File, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .. import api, config
from ..director.llm import real_key
from ..director.freeform import TRANSITIONS
from ..director.schema import OwnerFacts
from ..engine.camera import MOVES
from ..stage import NB_IMAGE_USD
from ..templates import TEMPLATES
from . import jobs, store
from .store import UserError

HERE = Path(__file__).parent
FONTS = HERE.parent / "fonts"
views = Jinja2Templates(directory=HERE / "templates")
STEPS = (("brief", "1 Brief and photos"), ("plan", "2 Plan"), ("pictures", "3 Pictures"), ("final", "4 Reel"))
TEMPLATE_CHOICES = [("", "Let the app choose (T5 with an offer, else T1)"),
                    ("F", "F  Free-form: the director plans every shot")] + \
                   [(t.id, f"{t.id}  {t.name}: {t.use}") for t in TEMPLATES.values()]


@asynccontextmanager
async def lifespan(_app):
    store.root()
    yield


app = FastAPI(title="reelkit", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
app.mount("/fonts", StaticFiles(directory=FONTS), name="fonts")


@app.middleware("http")
async def same_origin_only(request: Request, call_next):
    """No login, so another website open in the same browser must not be able to post here."""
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
    if request.method == "GET" and not request.url.path.startswith(("/api/", "/media/")) and exc.status == 404:
        return views.TemplateResponse(request, "missing.html", {"message": str(exc), "pid": None, "p": None,
                                                                "steps": STEPS, "modes": modes()}, status_code=404)
    return JSONResponse(exc.body, exc.status)


@app.exception_handler(RequestValidationError)
async def bad_request(_request: Request, exc: RequestValidationError):
    errors = [f"{' '.join(str(x) for x in e['loc'][1:]).replace('_', ' ')}: {e['msg'].removeprefix('Value error, ')}"
              for e in exc.errors()]
    return JSONResponse({"message": "Some fields need fixing.", "errors": errors}, 422)


def reset_for_tests(root: Path) -> None:
    store.set_root(root)
    jobs.clear()


# ---------------------------------------------------------------- request bodies

class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NewProject(Body):
    name: str = Field("", max_length=80)


class ShopIn(Body):
    """The shop, without a logo path: the browser never names files on the server."""
    name: str = Field(min_length=1, max_length=40)
    name_local: Optional[str] = Field(None, max_length=40)
    area: Optional[str] = Field(None, max_length=50)
    whatsapp: Optional[str] = Field(None, max_length=20)
    brand_color: str = Field("#7A1F2B", pattern=r"^#[0-9A-Fa-f]{6}$")


class BriefIn(Body):
    shop: ShopIn
    facts: OwnerFacts = Field(default_factory=OwnerFacts)
    product: str = Field(min_length=1, max_length=80)
    theme: Optional[str] = Field(None, max_length=30)
    notes: Optional[str] = Field(None, max_length=300)
    category: Literal["clothing", "jewellery", "sweets", "cafe", "salon", "other"] = "clothing"
    language: Literal["hinglish", "hindi", "english"] = "hinglish"
    template: Optional[Literal["F", "T1", "T2", "T3", "T4", "T5"]] = None
    pictures: Literal["hand-made", "auto"] = "hand-made"


class AboutIn(Body):
    about: str = Field(min_length=3, max_length=200)


class PlanIn(Body):
    plan: dict
    base_version: int


# ---------------------------------------------------------------- helpers

def modes() -> dict:
    """What a render would use right now: mock or live director, and whether pictures could cost money."""
    env = config.env()
    live = env.get("PROVIDER_MODE") == "live"
    paid = live and env.get("ALLOW_PAID_CALLS") == "true" and real_key(env.get("GEMINI_API_KEY"))
    return {"director": "live (free key)" if live and real_key(env.get("GEMINI_FREE_API_KEY")) else "mock",
            "nano_banana": "live (paid)" if paid else "mock",
            "rupees_per_picture": round(NB_IMAGE_USD * float(env.get("USD_TO_INR") or 92), 1)}


def require_brief(p: dict) -> dict:
    if not p.get("brief"):
        raise UserError("Fill in the brief first.", 409)
    if not p["photos"]:
        raise UserError("Add at least one photo of the product first.", 409)
    missing = [x["id"] for x in p["photos"] if len(x.get("about") or "") < 3]
    if missing:
        raise UserError("Say in a few words what each photo shows.", 422,
                        [f"photo {m}: what does it show?" for m in missing])
    return p["brief"]


def reel_args(p: dict) -> dict:
    b = require_brief(p)
    base = store.folder(p["id"])
    return dict(shop=b["shop"], images=[{"path": base / x["file"], "about": x["about"]} for x in p["photos"]],
                product=b["product"], facts=b["facts"], theme=b.get("theme"), notes=b.get("notes"),
                category=b["category"], language=b["language"])


def tidy_accents(plan: dict) -> dict:
    """Highlights must be words of their caption; an owner who rewrites a caption drops the old ones."""
    for s in (plan.get("plan") or {}).get("scenes", []) + (plan.get("plan") or {}).get("shots", []):
        cap = (s.get("caption") or "").lower()
        if "accents" in s:
            s["accents"] = [a for a in s["accents"] if a and a.lower() in cap]
    return plan


def media_url(pid: str, path: Path) -> str:
    rel = Path(path).resolve().relative_to(store.folder(pid).resolve()).as_posix()
    return f"/media/{pid}/{rel}?v={int(Path(path).stat().st_mtime)}"


def pictures_view(p: dict) -> list[dict]:
    out = []
    for s in p.get("shots") or []:
        f = store.frame_path(p["id"], s["role"])
        out.append(s | {"uploaded": f is not None, "url": media_url(p["id"], f) if f else None})
    return out


def project_view(p: dict) -> dict:
    v = {k: p.get(k) for k in ("id", "name", "brief", "plan", "plan_version", "problems", "notes")}
    v["photos"] = [x | {"url": media_url(p["id"], store.folder(p["id"]) / x["file"])} for x in p["photos"]]
    v["shots"] = pictures_view(p)
    j = jobs.latest(p["id"])
    v["job"] = j and {k: j.get(k) for k in ("id", "state", "kind", "result", "error")}
    return v


# ---------------------------------------------------------------- pages

def page(request: Request, name: str, **ctx):
    return views.TemplateResponse(request, name, {"steps": STEPS, "pid": None, "modes": modes()} | ctx)


@app.get("/")
def projects_page(request: Request):
    return page(request, "projects.html", projects=store.all_projects())


@app.get("/projects/{pid}/{step}")
def step_page(request: Request, pid: str, step: str):
    if step not in dict(STEPS):
        raise UserError("No such page.", 404)
    p = store.load(pid)
    return page(request, f"{step}.html", pid=pid, step=step, p=project_view(p), templates=TEMPLATE_CHOICES,
                moves=MOVES, transitions=TRANSITIONS)


# ---------------------------------------------------------------- API

@app.post("/api/projects", status_code=201)
def create_project(body: NewProject):
    return project_view(store.create(body.name))


@app.get("/api/projects/{pid}")
def get_project(pid: str):
    return project_view(store.load(pid))


@app.put("/api/projects/{pid}/brief")
def put_brief(pid: str, body: BriefIn):
    with store.locked(pid):
        p = store.load(pid)
        p["brief"] = body.model_dump(mode="json")
        return project_view(store.save(p))


@app.post("/api/projects/{pid}/photos")
def post_photos(pid: str, files: List[UploadFile] = File(...)):
    with store.locked(pid):
        p = store.load(pid)
        if len(p["photos"]) + len(files) > 8:
            raise UserError("At most 8 photos per reel.")
        for f in files:
            store.add_photo(p, f.file.read(store.MAX_UPLOAD + 1))
        return project_view(store.save(p))


@app.patch("/api/projects/{pid}/photos/{photo_id}")
def about_photo(pid: str, photo_id: str, body: AboutIn):
    with store.locked(pid):
        p = store.load(pid)
        photo = next((x for x in p["photos"] if x["id"] == photo_id), None)
        if photo is None:
            raise UserError("No such photo.", 404)
        photo["about"] = body.about.strip()
        return project_view(store.save(p))


@app.delete("/api/projects/{pid}/photos/{photo_id}")
def delete_photo(pid: str, photo_id: str):
    with store.locked(pid):
        p = store.load(pid)
        photo = next((x for x in p["photos"] if x["id"] == photo_id), None)
        if photo is None:
            raise UserError("No such photo.", 404)
        if p.get("plan"):
            raise UserError("The plan uses these photos: ask the director again after changing them.", 409)
        p["photos"].remove(photo)
        (store.folder(pid) / photo["file"]).unlink(missing_ok=True)
        return project_view(store.save(p))


@app.post("/api/projects/{pid}/plan")
def ask_director(pid: str):
    """The director plans the reel (free: the free Gemini key or the mock). Asking again gives a new plan."""
    with store.locked(pid):
        p = store.load(pid)
        if jobs.running(pid):
            raise UserError("A render is running; wait for it to finish.", 409)
        args = reel_args(p)
        p["plan_seed"] += 1
        r = api.render_reel(**args, template=p["brief"].get("template"), out_dir=store.folder(pid) / "plan",
                            plan_only=True, seed=p["plan_seed"])
        if not r.ok:
            store.save(p)
            raise UserError("The director could not make a plan that passes the checks.", 422, r.problems)
        p.update(plan=r.plan, plan_version=p["plan_version"] + 1, shots=r.shots, problems=[], notes=r.notes)
        return {"ok": True, "version": p["plan_version"], **project_view(store.save(p))}


@app.put("/api/projects/{pid}/plan")
def edit_plan(pid: str, body: PlanIn):
    """The owner's edits: the same free checks as the director's plan, or nothing is saved."""
    with store.locked(pid):
        p = store.load(pid)
        if body.base_version != p["plan_version"]:
            raise UserError("The plan changed in another tab; reload to see it.", 409)
        if not p.get("plan"):
            raise UserError("Ask the director for a plan first.", 409)
        plan = tidy_accents(body.plan)
        r = api.render_reel(**reel_args(p), template=p["plan"]["template"], out_dir=store.folder(pid) / "plan",
                            plan_only=True, plan=plan)
        if not r.ok:
            raise UserError("This edit breaks a rule; nothing was saved.", 422, r.problems)
        p.update(plan=r.plan, plan_version=p["plan_version"] + 1, shots=r.shots)
        return {"ok": True, "version": p["plan_version"], **project_view(store.save(p))}


@app.get("/api/projects/{pid}/pictures")
def get_pictures(pid: str):
    return {"shots": pictures_view(store.load(pid))}


@app.post("/api/projects/{pid}/frames/{role}")
def upload_frame(pid: str, role: str, file: UploadFile = File(...)):
    with store.locked(pid):
        p = store.load(pid)
        if role not in {s["role"] for s in p.get("shots") or []}:
            raise UserError("This plan has no such picture.", 404)
        store.put_frame(pid, role, file.file.read(store.MAX_UPLOAD + 1))
        return {"shots": pictures_view(p)}


@app.post("/api/projects/{pid}/render", status_code=202)
def start_render(pid: str, quality: Literal["preview", "final"] = Query(...)):
    with store.locked(pid):
        p = store.load(pid)
        if not p.get("plan"):
            raise UserError("Ask the director for a plan first.", 409)
        args = reel_args(p)
        plan, template = p["plan"], p["plan"]["template"]
        hand_made = p["brief"]["pictures"] == "hand-made"
    out_dir = store.folder(pid) / f"render-{quality}"

    def work() -> dict:
        r = api.render_reel(**args, template=template, out_dir=out_dir, plan=plan, preview=quality == "preview",
                            frames_dir=store.folder(pid) / "frames" if hand_made else None, env=config.env())
        return {"ok": r.ok, "problems": r.problems, "notes": r.notes, "duration": r.duration,
                "cost_inr": r.cost_inr, "paid_calls": r.paid_calls, "render_seconds": r.render_seconds,
                "video": media_url(pid, r.mp4) if r.mp4 else None, "quality": quality, "finished": time.time()}

    job = jobs.start(pid, f"render-{quality}", work)
    if job.get("busy"):
        raise UserError("A render is already running for this reel.", 409)
    return {"job": job["id"]}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    j = jobs.get(job_id)
    if j is None:
        raise UserError("No such job.", 404)
    return {k: j.get(k) for k in ("id", "project", "kind", "state", "result", "error")}


@app.get("/media/{pid}/{path:path}")
def media(pid: str, path: str):
    return FileResponse(store.media(pid, path))
