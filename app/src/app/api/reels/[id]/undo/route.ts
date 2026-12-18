import { NextResponse } from "next/server";
import { db, handle, must } from "@/lib/db";
import { HttpError } from "@/lib/env";
import type { ReelSpec } from "@/lib/reel";
import { assertIdle, loadReel, saveSpec } from "@/lib/reels-server";

/** Go back to the previous saved version (the current one is kept in reel_versions too). */
export const POST = handle(async (_req: Request, ctx: RouteContext<"/api/reels/[id]/undo">) => {
  const { id } = await ctx.params;
  const { reel, spec } = await loadReel(id);
  await assertIdle(id);
  const current = Number(spec.version || 1);
  const prev = must(await db().from("reel_versions").select("version,spec").eq("reel_id", id).lt("version", current)
    .order("version", { ascending: false }).limit(1), "versions")[0];
  if (!prev) throw new HttpError(400, "Isse pehle ka version nahi hai");
  const restored: ReelSpec = { ...(prev.spec as ReelSpec), id, shop_id: reel.shop_id, version: current };
  const saved = await saveSpec(reel, restored);
  return NextResponse.json({ reel: saved, restored_from: prev.version });
});
