"""Real background renders, started through the job queue."""
import json
import os
import shutil
import time

import pytest

from webapp import store
from webapp.jobs import ACTIVE, Jobs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = os.path.join(ROOT, "examples", "aaradhya")


@pytest.fixture
def pid(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "PROJECTS", tmp_path / "projects")
    pid = store.create_project("Render test")
    shutil.copytree(os.path.join(DEMO, "photos"), store.project_dir(pid) / "photos", dirs_exist_ok=True)
    sb = store.parse_storyboard(open(os.path.join(DEMO, "storyboard.json"), encoding="utf-8").read())
    store.accept(pid, store.add_version(pid, sb, "load"))
    return pid


@pytest.fixture
def jobs():
    j = Jobs()
    yield j
    j.stop()


def until(test, timeout=60):
    end = time.time() + timeout
    while not test():
        assert time.time() < end, "timed out"
        time.sleep(0.02)


def test_new_preview_replaces_the_running_one(pid, jobs):
    with open(os.path.join(DEMO, "photos", "bride_front.png"), "rb") as f:
        store.save_frame(pid, store.accepted(pid).scenes[2], f)
    first = jobs.submit(pid, "preview")
    until(lambda: first.progress > 0)
    second = jobs.submit(pid, "preview")
    assert first.status == "cancelled"
    until(lambda: second.status not in ACTIVE)
    assert (second.status, second.progress, second.error) == ("done", 1.0, None)
    assert first.proc.poll() is not None
    state = store.load_state(pid)
    assert [j["status"] for j in state["jobs"]] == ["cancelled", "done"]
    assert len(state["renders"]) == 1 and state["renders"][0]["standins"] == ["mirror", "hero"]
    renders = store.project_dir(pid) / "renders"
    assert sorted(f.name for f in renders.iterdir()) == [f"preview_{second.n}{x}" for x in
                                                         (".mp4", "_report.json", "_sheet.jpg")]
    report = json.loads((renders / f"preview_{second.n}_report.json").read_text())
    assert report["standins"] == ["mirror", "hero"] and report["size"] == "540x960"


def test_failed_render_says_why_and_leaves_nothing_behind(pid, jobs):
    (store.project_dir(pid) / "photos" / "necklace.png").unlink()
    job = jobs.submit(pid, "preview")
    until(lambda: job.status not in ACTIVE)
    assert job.status == "failed" and "photo:necklace" in job.error
    assert list((store.project_dir(pid) / "renders").iterdir()) == []
    assert store.load_state(pid)["renders"] == []
