import { NextResponse } from "next/server";
import { handle } from "@/lib/db";
import { HttpError } from "@/lib/env";
import { queueJob } from "@/lib/jobs";
import { applyPatch, type SmartEditPatch } from "@/lib/reel";
import { assertIdle, loadReel, saveSpec } from "@/lib/reels-server";

/**
 * POST {patch, confirmed, render?} : apply a smart-edit patch the owner has seen.
 * A patch with needs_owner_confirmation (price or offer) needs confirmed=true (golden rule 3).
 * render=true queues reel_render: only the changed scene re-renders, then the reel re-joins.
 */
export const POST = handle(async (req: Request, ctx: RouteContext<"/api/reels/[id]/apply">) => {
  const { id } = await ctx.params;
  const { reel, spec } = await loadReel(id);
  await assertIdle(id);
  const { patch, confirmed, render } = (await req.json()) as { patch: SmartEditPatch; confirmed?: boolean; render?: boolean };
  if (!patch?.changes?.length) throw new HttpError(400, "Koi badlav nahi");
  if (patch.needs_owner_confirmation && !confirmed) throw new HttpError(400, "Price ya offer wala badlav: pehle confirm karein");
  let next;
  try {
    next = applyPatch(spec, patch);
  } catch (e) {
    throw new HttpError(400, e instanceof Error ? e.message : "bad patch");
  }
  const saved = await saveSpec(reel, next);
  const job = render !== false && reel.final_asset_id
    ? await queueJob(reel.shop_id, "reel_render", { reel_id: id })
    : render !== false ? await queueJob(reel.shop_id, "scene_render", { reel_id: id, scene_id: patch.scene_id }) : null;
  return NextResponse.json({ reel: saved, job });
});
