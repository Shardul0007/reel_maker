import { NextResponse } from "next/server";
import { db, handle, must } from "@/lib/db";
import { env, HttpError } from "@/lib/env";
import { queueJob } from "@/lib/jobs";
import { assertIdle, loadReel, saveSpec } from "@/lib/reels-server";

/**
 * POST {scene_id, redo?, pay_ok?} : make the Nano Banana 3 still for an AI scene (about Rs 3), shown before any
 * video is paid for. redo=true throws away the current still (and clip) and counts against the reel's free redos.
 */
export const POST = handle(async (req: Request, ctx: RouteContext<"/api/reels/[id]/ai-still">) => {
  const { id } = await ctx.params;
  const { reel, spec } = await loadReel(id);
  await assertIdle(id);
  const { scene_id, redo, pay_ok } = await req.json();
  const scene = spec.scenes.find((s) => s.id === scene_id);
  if (!scene || scene.type !== "ai_shot") throw new HttpError(400, "Ye AI scene nahi hai");
  if (!scene.source.ai_prompt) throw new HttpError(400, "AI scene ka description likhein");

  if (redo && scene.source.ai_still_asset_id) {
    const used = Number(reel.redos_used || 0);
    if (used >= env.freeRedos && !pay_ok) {
      throw new HttpError(402, `Free redo khatam (${env.freeRedos}). Naya AI photo lagbhag ₹3 ka hoga.`);
    }
    scene.source.ai_still_asset_id = null;
    scene.source.ai_clip_asset_id = null;
    const saved = await saveSpec(reel, spec);
    must(await db().from("reels").update({ redos_used: used + 1 }).eq("id", id).select("id"), "reel");
    reel.spec = saved.spec;
  } else if (scene.source.ai_still_asset_id) {
    return NextResponse.json({ ai_still_asset_id: scene.source.ai_still_asset_id });
  }
  return NextResponse.json({ job: await queueJob(reel.shop_id, "scene_ai_still", { reel_id: id, scene_id }) });
});
