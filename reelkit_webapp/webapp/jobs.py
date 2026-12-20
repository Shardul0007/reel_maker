"""Background renders: one worker thread, one render at a time, each in a subprocess."""
from __future__ import annotations

import json
import os
import secrets
import signal
import subprocess
import sys
import tempfile
import threading
from typing import Dict, List, Optional

from . import store

ACTIVE = ("queued", "running")


class Job:
    def __init__(self, project_id: str, kind: str):
        self.id = secrets.token_hex(6)
        self.project_id, self.kind = project_id, kind
        self.status, self.progress, self.error = "queued", 0.0, None
        self.n: Optional[int] = None
        self.proc: Optional[subprocess.Popen] = None

    def view(self) -> dict:
        return {"id": self.id, "project_id": self.project_id, "kind": self.kind, "status": self.status,
                "progress": self.progress, "error": self.error, "n": self.n}


class Jobs:
    def __init__(self):
        self.jobs: Dict[str, Job] = {}
        self.queue: List[Job] = []
        self.cond = threading.Condition(threading.RLock())
        self.thread: Optional[threading.Thread] = None
        self.stopping = False

    def submit(self, project_id: str, kind: str) -> Job:
        """Queue a render. It replaces a queued or running one of the same kind for this project."""
        job = Job(project_id, kind)
        with self.cond:
            for old in list(self.jobs.values()):
                if old.project_id == project_id and old.kind == kind and old.status in ACTIVE:
                    self._cancel(old)
            self.jobs[job.id] = job
            self.queue.append(job)
            if not self.thread:
                self.stopping = False
                self.thread = threading.Thread(target=self._loop, daemon=True, name="render-worker")
                self.thread.start()
            self.cond.notify_all()
        return job

    def latest(self, project_id: str, kind: str) -> Optional[Job]:
        with self.cond:
            return next((j for j in reversed(list(self.jobs.values()))
                         if j.project_id == project_id and j.kind == kind), None)

    def stop(self):
        with self.cond:
            self.stopping = True
            for job in self.jobs.values():
                if job.status in ACTIVE:
                    self._cancel(job)
            self.cond.notify_all()
            thread, self.thread = self.thread, None
        if thread:
            thread.join(timeout=10)

    # ---------------------------------------------------------------- internals
    def _cancel(self, job: Job):
        job.status = "cancelled"
        if job in self.queue:
            self.queue.remove(job)
        if job.proc and job.proc.poll() is None:
            try:
                os.killpg(job.proc.pid, signal.SIGKILL)    # the worker and its ffmpeg
            except ProcessLookupError:
                pass

    def _loop(self):
        while True:
            with self.cond:
                while not self.queue and not self.stopping:
                    self.cond.wait()
                if self.stopping:
                    return
                job = self.queue.pop(0)
                job.status = "running"
            try:
                self._run(job)
            except Exception as e:  # noqa: BLE001 - one bad job must not stop the worker
                self._finish(job, error=str(e))

    def _finish(self, job: Job, error: Optional[str] = None, render: Optional[dict] = None):
        with self.cond:
            cancelled = job.status == "cancelled"
            ok = not cancelled and not error
            try:
                with store.edit_state(job.project_id) as state:
                    if ok:
                        state["renders"].append(render)
                    state["jobs"] = (state["jobs"] + [{
                        "id": job.id, "kind": job.kind, "n": job.n, "at": store.now(), "error": error if not ok else None,
                        "status": "cancelled" if cancelled else "done" if ok else "failed"}])[-50:]
            except Exception as e:  # noqa: BLE001 - e.g. the project folder was deleted
                ok, error = False, error or str(e)
            if not cancelled:    # set last, so a page that sees 'done' also finds the render
                job.progress = 1.0 if ok else job.progress
                job.error = None if ok else error
                job.status = "done" if ok else "failed"

    def _run(self, job: Job):
        folder = store.project_dir(job.project_id)
        renders = folder / "renders"
        state = store.load_state(job.project_id)
        used = [int(f.stem.split("_")[1]) for f in renders.glob(f"{job.kind}_*.mp4")]
        job.n = max([r["n"] for r in state["renders"] if r["kind"] == job.kind] + used, default=0) + 1
        out = renders / f"{job.kind}_{job.n}.mp4"
        cmd = [sys.executable, "-m", "webapp.render_worker",
               "--storyboard", str(folder / "storyboards" / f"storyboard_v{state['accepted']}.json"),
               "--photos", str(folder / "photos"), "--frames", str(folder / "frames"), "--out", str(out)]
        if job.kind == "preview":
            cmd.append("--preview")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GEMINI_", "GOOGLE_"))}
        error, done = None, None
        with tempfile.TemporaryFile("w+", encoding="utf-8") as stderr, \
                tempfile.TemporaryDirectory(prefix="reelkit_") as work:
            with self.cond:
                if job.status == "cancelled":
                    return self._finish(job)
                job.proc = subprocess.Popen([*cmd, "--work", work], cwd=store.ROOT, env=env, stdout=subprocess.PIPE, stderr=stderr,
                                            text=True, start_new_session=True)
            for line in job.proc.stdout:
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                if "progress" in msg:
                    job.progress = msg["progress"]
                error, done = msg.get("error", error), msg.get("done", done)
            code = job.proc.wait()
            job.proc.stdout.close()
            if not done and not error:
                stderr.seek(0)
                tail = stderr.read().strip().splitlines()[-1:]
                error = f"The render stopped unexpectedly (exit code {code}). {' '.join(tail)}".strip()
        if done and job.status != "cancelled":
            self._finish(job, render={"kind": job.kind, "n": job.n, "version": state["accepted"],
                                      "revision": state["revision"], "standins": done["standins"], "at": store.now()})
        else:
            self._finish(job, error=error)
        if job.status != "done":
            for f in (out, out.with_name(out.stem + "_sheet.jpg"), out.with_name(out.stem + "_report.json")):
                f.unlink(missing_ok=True)


jobs = Jobs()
