"""Job runner: polls the jobs table and runs slow work. Owner: Shardul.

Job types and what they write: docs/contracts.md section 4.

Loop:
1. Claim the oldest queued job (update status to running where status='queued', set started_at).
2. Dispatch by type to a handler below.
3. On success: status done, result, finished_at. On error: attempts += 1; requeue if attempts < 2,
   else status failed with the error.
4. Every paid provider call writes a costs row (provider, model, units, cost_inr).
5. Before a paid call, check the shop's spend this month against shops.monthly_cost_limit_inr.

Until Supabase is set up (partner), run handlers directly from a test script with a ReelSpec in memory.
"""
from __future__ import annotations

import time
from typing import Callable

from providers import ProviderResult, get_providers

POLL_SECONDS = 2


def log_cost(shop_id: str, job_id: str | None, result: ProviderResult) -> None:
    # TODO(Shardul): insert into costs (provider, model, units, cost_inr). Print for now.
    if result.cost_inr:
        print(f"[cost] shop={shop_id} job={job_id} {result.provider}/{result.model} Rs {result.cost_inr:.2f}")


def handle_shop_memory(job: dict) -> dict: raise NotImplementedError        # partner's ai task + Shardul's plumbing
def handle_ideas_generate(job: dict) -> dict: raise NotImplementedError
def handle_post_generate(job: dict) -> dict: raise NotImplementedError      # render/post.py
def handle_reel_plan(job: dict) -> dict: raise NotImplementedError
def handle_scene_ai_still(job: dict) -> dict: raise NotImplementedError
def handle_scene_render(job: dict) -> dict: raise NotImplementedError       # render/reel.rerender_scene
def handle_reel_render(job: dict) -> dict: raise NotImplementedError        # render/reel.render_reel


HANDLERS: dict[str, Callable[[dict], dict]] = {
    "shop_memory": handle_shop_memory,
    "ideas_generate": handle_ideas_generate,
    "post_generate": handle_post_generate,
    "reel_plan": handle_reel_plan,
    "scene_ai_still": handle_scene_ai_still,
    "scene_render": handle_scene_render,
    "reel_render": handle_reel_render,
}


def claim_next_job() -> dict | None:
    # TODO: Supabase query once the project exists.
    return None


def main() -> None:
    providers = get_providers()
    print("worker job runner started; providers:", providers.status())
    while True:
        job = claim_next_job()
        if not job:
            time.sleep(POLL_SECONDS)
            continue
        handler = HANDLERS[job["type"]]
        handler(job)


if __name__ == "__main__":
    main()
