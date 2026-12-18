import { NextResponse } from "next/server";
import { db, handle, must } from "@/lib/db";
import { HttpError } from "@/lib/env";
import { queueJob } from "@/lib/jobs";
import { validateSpec } from "@/lib/reel";
import { assertIdle, loadReel, saveSpec } from "@/lib/reels-server";

/**
 * POST {} : render the whole reel (only scenes whose hash changed are rebuilt, then joined).
 * POST {scene_id, ai_use_still?} : render one scene. For an AI scene the owner chooses:
 *   ai_use_still=false "Video banao (about Rs 19)" or ai_use_still=true "Photo hi theek hai (free)".
 */
export const POST = handle(async (req: Request, ctx: RouteContext<"/api/reels/[id]/render">) => {
  const { id } = await ctx.params;
  const { reel, spec } = await loadReel(id);
  await assertIdle(id);
  const b = await req.json().catch(() => ({}));
  const err = validateSpec(spec);
  if (err) throw new HttpError(400, err);
  if (!spec.scenes.length) throw new HttpError(400, "Reel mein koi scene nahi hai");

  if (!b.scene_id) {
    must(await db().from("reels").update({ status: "rendering" }).eq("id", id).select("id"), "reel");
    return NextResponse.json({ job: await queueJob(reel.shop_id, "reel_render", { reel_id: id }) });
  }
  const scene = spec.scenes.find((s) => s.id === b.scene_id);
  if (!scene) throw new HttpError(404, "Scene nahi mila");
  if (typeof b.ai_use_still === "boolean" && scene.type === "ai_shot" && scene.source.ai_use_still !== b.ai_use_still) {
    scene.source.ai_use_still = b.ai_use_still;
    await saveSpec(reel, spec);
  }
  return NextResponse.json({ job: await queueJob(reel.shop_id, "scene_render", { reel_id: id, scene_id: scene.id }) });
});
