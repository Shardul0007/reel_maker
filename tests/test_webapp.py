"""The web app (ported from the partner's reelkit_webapp, 20 Dec 2026), on top of render_reel.

Brief and photos -> the director's plan (editable, versioned, checked by the same free checks) -> the pictures to
make by hand (prompts, uploads) -> preview and final renders in the background. Local only: one user, no login, so
other sites may not post to it and only localhost may reach it."""
import time
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("multipart")
from fastapi.testclient import TestClient  # noqa: E402

from test_stage import S  # noqa: E402

BRIEF = {"shop": {"name": "Gupta Boutique", "name_local": "गुप्ता बुटीक", "area": "Paschim Vihar, Delhi",
                  "whatsapp": "+91 90000 00000"},
         "facts": {"prices": [], "offers": [], "claims": []}, "product": "maroon zari blouse", "theme": "Diwali",
         "notes": None, "category": "clothing", "language": "hinglish", "template": "T1", "pictures": "hand-made"}


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("REELKIT_PROJECTS", str(tmp_path / "projects"))
    for k in ("PROVIDER_MODE", "ALLOW_PAID_CALLS", "GEMINI_API_KEY", "GEMINI_FREE_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    from reelkit.webapp import main
    main.reset_for_tests(tmp_path / "projects")
    with TestClient(main.app, base_url="http://127.0.0.1:8000") as c:
        yield c


def project(app, **brief):
    pid = app.post("/api/projects", json={"name": "Diwali blouse"}).json()["id"]
    assert app.put(f"/api/projects/{pid}/brief", json=BRIEF | brief).status_code == 200
    with open(S / "blouse_mannequin.png", "rb") as f:
        r = app.post(f"/api/projects/{pid}/photos", files=[("files", ("blouse.png", f, "image/png"))])
    assert r.status_code == 200, r.text
    photo = r.json()["photos"][0]
    app.patch(f"/api/projects/{pid}/photos/{photo['id']}", json={"about": "the maroon zari blouse on a dress form"})
    return pid


def plan(app, pid):
    r = app.post(f"/api/projects/{pid}/plan")
    assert r.status_code == 200, r.text
    return r.json()


def wait(app, job_id, timeout=300):
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = app.get(f"/api/jobs/{job_id}").json()
        if j["state"] in ("done", "failed"):
            return j
        time.sleep(0.5)
    raise AssertionError("job did not finish")


def test_pages_load(app):
    assert "reelkit" in app.get("/").text
    pid = project(app)
    for step in ("brief", "plan", "pictures", "final"):
        r = app.get(f"/projects/{pid}/{step}")
        assert r.status_code == 200 and "Gupta" in r.text or "Diwali blouse" in r.text
    assert app.get("/projects/nope/brief").status_code == 404


def test_a_brief_is_checked(app):
    pid = app.post("/api/projects", json={"name": "x"}).json()["id"]
    bad = BRIEF | {"shop": {"name": ""}}
    r = app.put(f"/api/projects/{pid}/brief", json=bad)
    assert r.status_code == 422 and r.json()["errors"]


def test_plan_then_edit_with_versions_and_checks(app):
    pid = project(app)
    p = plan(app, pid)
    assert p["ok"] and p["version"] == 1 and p["plan"]["template"] == "T1"
    assert [s["role"] for s in p["shots"]] == ["worn", "surface"]
    edited = p["plan"]
    edited["plan"]["hook"] = "Diwali ka look ready?"
    r = app.put(f"/api/projects/{pid}/plan", json={"plan": edited, "base_version": 1})
    assert r.status_code == 200 and r.json()["version"] == 2
    stale = app.put(f"/api/projects/{pid}/plan", json={"plan": edited, "base_version": 1})
    assert stale.status_code == 409
    edited["plan"]["scenes"][0].update(caption="Best silk in Delhi", accents=[])
    r = app.put(f"/api/projects/{pid}/plan", json={"plan": edited, "base_version": 2})
    assert r.status_code == 422 and any("unconfirmed_claim" in e for e in r.json()["errors"])
    assert app.get(f"/api/projects/{pid}").json()["plan_version"] == 2      # the bad edit was not saved


def test_pictures_are_uploaded_by_role(app):
    pid = project(app)
    plan(app, pid)
    with open(S / "character_wearing_blouse.png", "rb") as f:
        assert app.post(f"/api/projects/{pid}/frames/worn", files={"file": ("w.png", f, "image/png")}).status_code == 200
    with open(S / "character_wearing_blouse.png", "rb") as f:
        assert app.post(f"/api/projects/{pid}/frames/nope", files={"file": ("w.png", f, "image/png")}).status_code == 404
    r = app.post(f"/api/projects/{pid}/frames/surface", files={"file": ("x.png", b"not a picture", "image/png")})
    assert r.status_code == 422
    shots = app.get(f"/api/projects/{pid}/pictures").json()["shots"]
    assert {s["role"]: s["uploaded"] for s in shots} == {"worn": True, "surface": False}


def test_render_in_the_background_with_stand_ins_then_finished(app):
    pid = project(app)
    plan(app, pid)
    j = wait(app, app.post(f"/api/projects/{pid}/render?quality=preview").json()["job"])
    assert j["state"] == "done" and not j["result"]["ok"]
    assert any("stand-in" in p for p in j["result"]["problems"])
    assert app.get(j["result"]["video"]).status_code == 200
    for role, src in (("worn", "character_wearing_blouse.png"), ("surface", "blouse_detail_zari.png")):
        with open(S / src, "rb") as f:
            app.post(f"/api/projects/{pid}/frames/{role}", files={"file": (src, f, "image/png")})
    j = wait(app, app.post(f"/api/projects/{pid}/render?quality=preview").json()["job"])
    assert j["state"] == "done" and j["result"]["ok"], j["result"]["problems"]
    assert j["result"]["cost_inr"] == 0


def test_rendering_needs_a_plan(app):
    pid = project(app)
    assert app.post(f"/api/projects/{pid}/render?quality=preview").status_code == 409


def test_only_this_site_on_localhost(app):
    r = app.post("/api/projects", json={"name": "x"}, headers={"Origin": "http://evil.example"})
    assert r.status_code == 403
    from reelkit.webapp import main
    with TestClient(main.app, base_url="http://evil.example") as c:
        assert c.get("/").status_code == 400


def test_media_stays_inside_the_project(app):
    pid = project(app)
    assert app.get(f"/media/{pid}/../../secret.txt").status_code == 404
    assert app.get(f"/media/{pid}/project.json").status_code == 404
