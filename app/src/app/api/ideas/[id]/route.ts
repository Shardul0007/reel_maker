import { NextResponse } from "next/server";
import { db, handle, must, ownRow } from "@/lib/db";
import { HttpError } from "@/lib/env";
import { queueJob } from "@/lib/jobs";

/**
 * POST {action: "approve" | "reject"}.
 * Approving a post idea makes a draft post (the owner still picks the photo and confirms any offer).
 * Approving a reel idea makes a reel and queues reel_plan (scenes from the idea).
 */
export const POST = handle(async (req: Request, ctx: RouteContext<"/api/ideas/[id]">) => {
  const { id } = await ctx.params;
  const idea = await ownRow("ideas", id);
  const { action } = await req.json();
  const sb = db();
  if (action === "reject") {
    must(await sb.from("ideas").update({ status: "rejected" }).eq("id", id).select("id"), "idea");
    return NextResponse.json({ ok: true });
  }
  if (action !== "approve") throw new HttpError(400, "bad action");

  if (idea.kind === "post") {
    const existing = must(await sb.from("posts").select("id").eq("idea_id", id).limit(1), "posts");
    if (existing.length) return NextResponse.json({ post_id: existing[0].id });
    const p = idea.payload || {};
    const rows = must(await sb.from("posts").insert({
      shop_id: idea.shop_id, idea_id: id, product_asset_id: p.product_asset_id || null,
      // The AI's offer is only a suggestion: it is NOT copied into the post (golden rule 3).
      text: { headline: p.headline || idea.title, offer: null, owner_confirmed_offer: false },
      background_prompt: p.background_idea || null, status: "draft",
    }).select("id"), "post");
    must(await sb.from("ideas").update({ status: "approved" }).eq("id", id).select("id"), "idea");
    return NextResponse.json({ post_id: rows[0].id });
  }

  const existing = must(await sb.from("reels").select("id").eq("idea_id", id).limit(1), "reels");
  if (existing.length) return NextResponse.json({ reel_id: existing[0].id });
  const rows = must(await sb.from("reels").insert({
    shop_id: idea.shop_id, idea_id: id, title: idea.title, spec: {}, status: "planning",
  }).select("id"), "reel");
  const job = await queueJob(idea.shop_id, "reel_plan", { reel_id: rows[0].id });
  must(await sb.from("ideas").update({ status: "approved" }).eq("id", id).select("id"), "idea");
  return NextResponse.json({ reel_id: rows[0].id, job });
});
