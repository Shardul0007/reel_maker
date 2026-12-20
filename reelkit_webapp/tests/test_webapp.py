"""Web app API. Renders are faked here; tests/test_webapp_render.py does real ones."""
import io
import json
import os
import time

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from webapp import gemini, main, store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = os.path.join(ROOT, "examples", "aaradhya")


def demo():
    return json.load(open(os.path.join(DEMO, "storyboard.json"), encoding="utf-8"))


def image(w=1080, h=1920, fmt="PNG", **save):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (120, 30, 60)).save(buf, fmt, **save)
    return buf.getvalue()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "PROJECTS", tmp_path / "projects")
    monkeypatch.setattr(main.jobs, "submit", FakeJob)
    with TestClient(main.app, base_url="http://127.0.0.1:8000") as c:
        yield c


class FakeJob:
    submitted = []

    def __init__(self, pid, kind):
        self.pid, self.kind = pid, kind
        FakeJob.submitted.append(kind)

    def view(self):
        return {"id": "fake", "kind": self.kind, "status": "queued", "progress": 0.0, "error": None}


@pytest.fixture
def pid(client):
    return client.post("/api/projects", json={"name": "Aaradhya"}).json()["id"]


@pytest.fixture
def ready(client, pid):
    """A project with small photos named like the demo ones, and the demo storyboard accepted."""
    files = [("files", (f, image(300, 500))) for f in ("necklace.png", "bride_front.png", "bride_mirror.png")]
    assert client.post(f"/api/projects/{pid}/photos", files=files).json()["errors"] == []
    load(client, pid, demo())
    return pid


def load(client, pid, board, **kw):
    r = client.put(f"/api/projects/{pid}/storyboard", json={"storyboard": board, **kw})
    assert r.status_code == 200, r.text
    return client.post(f"/api/projects/{pid}/accept", json={"version": r.json()["version"]}).json()


def put_frame(client, pid, scene, data=None):
    return client.post(f"/api/projects/{pid}/frames/{scene}", files={"file": ("../../x.png", data or image())})


def shots(client, pid):
    return client.get(f"/api/projects/{pid}/shots").json()


def test_pages_open(client, ready):
    for url in ("/", *(f"/projects/{ready}/{s}" for s in ("brief", "director", "shots", "final"))):
        assert client.get(url).status_code == 200, url
    assert client.get("/projects/nope/brief").status_code == 404


def test_brief_saved_in_the_shape_the_director_reads(client, pid):
    example = json.load(open(os.path.join(ROOT, "examples", "brief_example.json"), encoding="utf-8"))
    r = client.put(f"/api/projects/{pid}/brief", json=example)
    assert r.status_code == 200
    saved = json.loads((store.PROJECTS / pid / "brief.json").read_text(encoding="utf-8"))
    assert saved["shop"] == example["shop"] and saved["owner_facts"]["price"] == "₹2,400"
    assert client.put(f"/api/projects/{pid}/brief", json={"shop": {"name": ""}}).status_code == 422


def test_photo_upload_rename_delete(client, pid):
    up = [("files", ("../../Neck Lace!.PNG", image(50, 50))), ("files", ("../../Neck Lace!.PNG", image(50, 50))),
          ("files", ("evil.png", b"<script>"))]
    r = client.post(f"/api/projects/{pid}/photos", files=up).json()
    assert r["added"] == ["neck_lace", "neck_lace_2"] and len(r["errors"]) == 1
    base = f"/api/projects/{pid}/photos"
    assert client.patch(f"{base}/neck_lace", json={"new_id": "../up"}).status_code == 400
    assert client.patch(f"{base}/neck_lace", json={"new_id": "neck_lace_2"}).status_code == 409
    p = client.patch(f"{base}/neck_lace", json={"new_id": "logo"}).json()
    assert [x["id"] for x in p["photos"]] == ["logo", "neck_lace_2"]
    assert [x["id"] for x in client.delete(f"{base}/logo").json()["photos"]] == ["neck_lace_2"]


def test_real_demo_photos_keep_their_ids(client, pid):
    names = sorted(os.listdir(os.path.join(DEMO, "photos")))
    files = [("files", (f, open(os.path.join(DEMO, "photos", f), "rb"))) for f in names]
    r = client.post(f"/api/projects/{pid}/photos", files=files).json()
    assert [p["file"] for p in r["project"]["photos"]] == names


def test_shot_list_of_the_demo(client, ready):
    s = shots(client, ready)
    assert [x["scene_id"] for x in s["shots"] if x["needs_upload"]] == ["mirror", "worn", "hero"]
    assert (s["uploaded"], s["total"], s["next"]) == (0, 3, "mirror")
    assert str(store.PROJECTS) not in json.dumps(s)
    for scene in ("hook", "detail"):
        r = client.get(f"/api/projects/{ready}/thumbs/{scene}")
        assert r.status_code == 200 and Image.open(io.BytesIO(r.content)).size == (270, 480)


def test_frame_upload(client, ready):
    FakeJob.submitted.clear()
    exif = Image.Exif()
    exif[0x0112] = 6    # rotate 90: stored landscape, meant to be 900x1600 portrait
    r = put_frame(client, ready, "worn", image(1600, 900, "JPEG", exif=exif)).json()
    assert r["warnings"] == [] and FakeJob.submitted == ["preview"]
    frames = store.PROJECTS / ready / "frames"
    assert Image.open(frames / "worn.png").size == (900, 1600) and Image.open(frames / "worn.png").format == "PNG"
    r = put_frame(client, ready, "worn", image(800, 800)).json()
    assert len(r["warnings"]) == 2
    assert Image.open(frames / "worn_prev.png").size == (900, 1600)
    assert (r["shots"]["uploaded"], r["shots"]["next"]) == (1, "mirror")


def test_bad_frame_uploads(client, ready, monkeypatch):
    assert put_frame(client, ready, "worn", b"not an image").status_code == 415
    assert put_frame(client, ready, "worn", image(20, 20, "GIF")).status_code == 415
    assert put_frame(client, ready, "hook").status_code == 404      # drawn in code
    assert put_frame(client, ready, "nope").status_code == 404
    assert put_frame(client, ready, "A.B").status_code == 400
    monkeypatch.setattr(store, "MAX_UPLOAD", 100)
    assert put_frame(client, ready, "worn").status_code == 413
    assert shots(client, ready)["uploaded"] == 0


def test_blocked_until_the_earlier_frame_is_uploaded(client, ready):
    d = demo()
    d["scenes"][3]["frame"]["refs"] = ["frame:worn", "photo:necklace"]
    load(client, ready, d)
    assert put_frame(client, ready, "hero").status_code == 409
    put_frame(client, ready, "worn")
    assert put_frame(client, ready, "hero").status_code == 200


def test_new_story_sets_old_uploads_aside(client, ready):
    put_frame(client, ready, "worn")
    put_frame(client, ready, "hero")
    d = demo()
    d["scenes"][2]["frame"]["prompt"] = "Another picture"
    # an edit of the same story keeps the upload and says the prompt changed
    load(client, ready, d, origin="edit", base_version=1)
    s = {x["scene_id"]: x for x in shots(client, ready)["shots"]}
    assert s["worn"]["uploaded"] and s["worn"]["changed_since_upload"] and not s["hero"]["changed_since_upload"]
    # a new story does not inherit an image made for another prompt
    d["scenes"][2]["frame"]["prompt"] = "A third picture"
    assert load(client, ready, d)["set_aside"] == ["worn"]
    s = {x["scene_id"]: x for x in shots(client, ready)["shots"]}
    assert not s["worn"]["uploaded"] and s["hero"]["uploaded"]
    assert (store.PROJECTS / ready / "frames" / "old_v2" / "worn.png").exists()


def test_storyboard_errors_in_plain_words(client, ready):
    url = f"/api/projects/{ready}/storyboard"
    d = demo()
    d["scenes"][2]["duration"] = 99
    r = client.put(url, json={"storyboard": json.dumps(d)})
    assert r.status_code == 422 and r.json()["errors"][0].startswith("Scene 'worn', duration: should be less than")
    assert "not valid JSON" in client.put(url, json={"storyboard": "{oops"}).json()["errors"][0]
    assert client.get(f"/api/projects/{ready}").json()["version"] == 1


def test_missing_photo_is_reported(client, pid):
    load(client, pid, demo())
    assert any("photo:necklace" in p for p in shots(client, pid)["problems"])


def test_quick_edit(client, ready):
    FakeJob.submitted.clear()
    body = {"base_version": 1, "duration": 4.0, "move": "static", "intensity": 0.2, "transition": "cut",
            "transition_duration": 0, "texts": [{"index": 0, "text": "Kuch *naya*", "speaker": "Customer"},
                                                {"index": 1, "text": " "}, {"text": "New line"}]}
    url = f"/api/projects/{ready}/scenes/hook"
    r = client.put(url, json=body).json()
    assert r["shots"]["version"] == 2 and FakeJob.submitted == ["preview"]
    scene = r["shots"]["shots"][0]["scene"]
    assert [t["text"] for t in scene["texts"]] == ["Kuch *naya*", "New line"]
    assert scene["texts"][0]["style"] == "chat" and scene["texts"][0]["end"] == 2.05    # kept
    assert scene["camera"]["move"] == "static" and scene["duration"] == 4.0
    books = store.PROJECTS / ready / "storyboards"
    assert json.loads((books / "storyboard_v1.json").read_text())["scenes"][0]["duration"] == 4.4
    assert client.put(url, json=body).status_code == 409                                     # stale tab
    bad = client.put(url, json={**body, "base_version": 2, "duration": 0.1})
    assert bad.status_code == 422 and "duration" in bad.json()["errors"][0]


def test_final_needs_every_frame_or_a_confirmation(client, ready):
    url = f"/api/projects/{ready}/render?quality=final"
    assert client.post(url).json()["missing"] == ["mirror", "worn", "hero"]
    assert client.post(url + "&allow_standins=true").status_code == 202
    assert client.post(f"/api/projects/{ready}/render?quality=huge").status_code == 422


def test_media_stays_inside_the_project(client, ready):
    assert client.get(f"/media/{ready}/photos/necklace.png").status_code == 200
    for path in ("state.json", "brief.json", "%2e%2e/%2e%2e/secret", "photos/%2e%2e/state.json",
                 "photos/..%2f..%2f..%2fsecret", "%2fetc%2fpasswd", "photos"):
        (store.PROJECTS.parent / "secret").write_text("x")
        assert client.get(f"/media/{ready}/{path}").status_code == 404, path
    assert client.get("/media/%2e%2e/secret").status_code in (400, 404)


def test_other_sites_cannot_post(client):
    r = client.post("/api/projects", json={"name": "x"}, headers={"Origin": "http://evil.example"})
    assert r.status_code == 403
    assert client.get("/", headers={"Host": "evil.example"}).status_code == 400


# ---------------------------------------------------------------- director

def ask(client, pid, monkeypatch, fake):
    monkeypatch.setenv("GEMINI_FREE_KEY", "placeholder-key")
    monkeypatch.setenv("GEMINI_TEXT_MODEL", "placeholder-text-model")
    monkeypatch.setattr(main, "direct", fake)
    client.put(f"/api/projects/{pid}/brief", json={"shop": {"name": "Aaradhya"}})
    return client.post(f"/api/projects/{pid}/direct")


def write_log(path, **extra):
    json.dump([{"attempt": 1, "model": "m", "tokens_in": 11, "tokens_out": 22, **extra}], open(path, "w"))


def test_director_without_a_key(client, ready):
    r = client.post(f"/api/projects/{ready}/direct")
    assert r.status_code == 409 and "GEMINI_FREE_KEY is not set" in r.json()["message"]


def test_director_makes_a_new_version_and_logs_tokens(client, ready, monkeypatch):
    def fake(brief, photos, mode, log_path):
        assert mode == "live" and "photo:necklace" in photos
        write_log(log_path)
        return store.Storyboard.model_validate(demo())
    r = ask(client, ready, monkeypatch, fake)
    assert r.status_code == 200 and r.json()["version"] == 2 and r.json()["accepted"] == 1
    assert "placeholder-key" not in r.text
    state = (store.PROJECTS / ready / "state.json").read_text()
    assert json.loads(state)["director"][-1]["calls"] == [
        {"attempt": 1, "model": "m", "tokens_in": 11, "tokens_out": 22}]
    assert "placeholder-key" not in state


def test_director_invalid_answer_is_returned_for_editing(client, ready, monkeypatch):
    def fake(brief, photos, mode, log_path):
        write_log(log_path, rejected_answer='{"title": "x"}')
        return store.Storyboard.model_validate({"title": "x"})
    r = ask(client, ready, monkeypatch, fake)
    assert r.status_code == 422 and r.json()["answer"] == '{"title": "x"}'
    assert "concept: is missing" in r.json()["errors"]


@pytest.mark.parametrize("code, words", [(404, "does not know the model"), (429, "quota"), (403, "refused the key"),
                                         (503, "having trouble"), (None, "failed: boom [key]")])
def test_director_api_errors(client, ready, monkeypatch, code, words):
    def fake(*a, **k):
        err = RuntimeError("boom placeholder-key")
        err.code = code
        raise err
    r = ask(client, ready, monkeypatch, fake)
    assert r.status_code == 502 and words in r.json()["message"] and "placeholder-key" not in r.text


def test_model_check(monkeypatch):
    from google import genai
    names = ["models/gemini-x-flash"]

    class Fake:
        def __init__(self, **kw):
            self.models = self

        def list(self):
            return [type("M", (), {"name": n}) for n in names]
    monkeypatch.setattr(genai, "Client", Fake)
    monkeypatch.setattr(gemini, "_models", {"state": "unchecked", "message": ""})
    monkeypatch.setenv("GEMINI_FREE_KEY", "placeholder-key")
    for model, want in (("gemini-x-flash", "ok"), ("gemini-typo", "missing")):
        monkeypatch.setenv("GEMINI_TEXT_MODEL", model)
        gemini.check_models()
        for _ in range(100):
            if gemini.status()["state"] != "checking":
                break
            time.sleep(0.02)
        assert gemini.status()["state"] == want


def test_env_file_only_gives_the_two_names(tmp_path, monkeypatch):
    for n in gemini.ENV_NAMES:
        monkeypatch.setenv(n, "x")      # restored after the test
        monkeypatch.delenv(n)
    f = tmp_path / ".env"
    f.write_text("GEMINI_FREE_KEY='placeholder'\nSOMETHING_ELSE_PAID=abc\n# GEMINI_TEXT_MODEL=no\n")
    gemini.load_env(f)
    assert gemini.key() == "placeholder" and "SOMETHING_ELSE_PAID" not in os.environ and not gemini.model()
