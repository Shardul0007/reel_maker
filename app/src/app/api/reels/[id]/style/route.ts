import { NextResponse } from "next/server";
import { handle } from "@/lib/db";
import { HttpError } from "@/lib/env";
import { queueJob } from "@/lib/jobs";
import { assertIdle, loadReel } from "@/lib/reels-server";
import { loadStyles } from "@/lib/styles";

/**
 * POST {text_style}: the owner picked another style (P4b). Queues reel_render with the style in the payload;
 * the worker switches spec.text_style and redraws only the text (voice and AI clips reused): free, about 5 s.
 */
export const POST = handle(async (req: Request, ctx: RouteContext<"/api/reels/[id]/style">) => {
  const { id } = await ctx.params;
  const { reel, spec } = await loadReel(id);
  await assertIdle(id);
  const { text_style } = await req.json();
  if (!loadStyles().styles.some((s) => s.id === text_style)) throw new HttpError(400, "Ye style nahi hai");
  if (!spec.scenes.length) throw new HttpError(400, "Reel mein koi scene nahi hai");
  return NextResponse.json({ job: await queueJob(reel.shop_id, "reel_render", { reel_id: id, text_style }) });
});
