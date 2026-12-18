import { NextResponse } from "next/server";
import { handle } from "@/lib/db";
import { HttpError } from "@/lib/env";
import type { SmartEditPatch } from "@/lib/reel";
import { loadReel } from "@/lib/reels-server";
import { callWorker } from "@/lib/worker";

/** POST {scene_id, instruction} -> a patch to SHOW the owner (nothing is changed until /apply). */
export const POST = handle(async (req: Request, ctx: RouteContext<"/api/reels/[id]/smart-edit">) => {
  const { id } = await ctx.params;
  await loadReel(id);
  const { scene_id, instruction } = await req.json();
  if (typeof instruction !== "string" || !instruction.trim()) throw new HttpError(400, "Kya badalna hai, likhein ya bolein");
  const patch = await callWorker<SmartEditPatch>("/ai/smart-edit", { reel_id: id, scene_id, instruction: instruction.slice(0, 300) });
  return NextResponse.json({ patch });
});
