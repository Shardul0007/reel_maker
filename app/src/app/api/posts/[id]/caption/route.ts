import { NextResponse } from "next/server";
import { handle, ownRow } from "@/lib/db";
import { callWorker } from "@/lib/worker";

/** A fresh caption and hashtags (quick worker call). */
export const POST = handle(async (_req: Request, ctx: RouteContext<"/api/posts/[id]/caption">) => {
  const { id } = await ctx.params;
  const post = await ownRow("posts", id);
  const out = await callWorker("/ai/caption", { shop_id: post.shop_id, post_id: id });
  return NextResponse.json(out);
});
