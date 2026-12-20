"""Renders run in the background, one at a time (a render uses every core). Jobs live in memory: a restart forgets
them, and the files they wrote stay in the project folder."""
from __future__ import annotations

import secrets
import threading
import time
import traceback
from typing import Callable

_jobs: dict[str, dict] = {}
_guard = threading.Lock()
_one_at_a_time = threading.Lock()


def start(project: str, kind: str, work: Callable[[], dict]) -> dict:
    with _guard:
        busy = [j for j in _jobs.values() if j["project"] == project and j["state"] in ("queued", "running")]
        if busy:
            return {**busy[0], "busy": True}
        jid = secrets.token_hex(6)
        job = {"id": jid, "project": project, "kind": kind, "state": "queued", "created": time.time(),
               "result": None, "error": None}
        _jobs[jid] = job

    def run():
        with _one_at_a_time:
            job["state"], job["started"] = "running", time.time()
            try:
                job["result"] = work()
                job["state"] = "done"
            except Exception as e:                    # shown to the owner; the trace goes to the server log
                traceback.print_exc()
                job["error"], job["state"] = f"{type(e).__name__}: {e}", "failed"
            job["finished"] = time.time()

    threading.Thread(target=run, name=f"render-{jid}", daemon=True).start()
    return job


def get(jid: str) -> dict | None:
    return _jobs.get(jid)


def running(project: str) -> bool:
    return any(j["project"] == project and j["state"] in ("queued", "running") for j in _jobs.values())


def latest(project: str) -> dict | None:
    mine = [j for j in _jobs.values() if j["project"] == project]
    return max(mine, key=lambda j: j["created"]) if mine else None


def clear() -> None:
    with _guard:
        _jobs.clear()
