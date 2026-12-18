import { NextResponse } from "next/server";
import { db, handle, must, ownRow } from "@/lib/db";
import { env, HttpError } from "@/lib/env";
import { activeJobs } from "@/lib/jobs";

export const GET = handle(async (_req: Request, ctx: RouteContext<"/api/posts/[id]">) => {
  const { id } = await ctx.params;
  const post = await ownRow("posts", id);
  const idea = post.idea_id
    ? must(await db().from("ideas").select("id,title,brief,festival_id,offer_suggestion").eq("id", post.idea_id).limit(1), "idea")[0] ?? null
    : null;
  const jobs = await activeJobs("post_id", id);
  return NextResponse.json({ post, idea, job: jobs[0] ?? null, free_redos: env.freeRedos });
});

/**
 * PATCH {headline?, offer?, owner_confirmed_offer?, product_asset_id?, background_prompt?, posted?}.
 * Any change to the offer text clears the confirmation: the owner must tap confirm again (golden rule 3).
 */
export const PATCH = handle(async (req: Request, ctx: RouteContext<"/api/posts/[id]">) => {
  const { id } = await ctx.params;
  const post = await ownRow("posts", id);
  const b = await req.json();
  const text = { ...(post.text || {}) };
  const update: Record<string, unknown> = {};
  if (typeof b.headline === "string") text.headline = b.headline.slice(0, 60);
  if ("offer" in b) {
    const offer = typeof b.offer === "string" && b.offer.trim() ? b.offer.trim().slice(0, 60) : null;
    if (offer !== text.offer) text.owner_confirmed_offer = false;
    text.offer = offer;
  }
  if ("owner_confirmed_offer" in b) {
    if (b.owner_confirmed_offer && !text.offer) throw new HttpError(400, "Pehle offer likhein");
    text.owner_confirmed_offer = !!b.owner_confirmed_offer;
  }
  update.text = text;
  if (typeof b.product_asset_id === "string") {
    const a = must(await db().from("assets").select("id,kind,shop_id").eq("id", b.product_asset_id).limit(1), "asset");
    if (!a.length || a[0].shop_id !== post.shop_id || a[0].kind !== "photo") throw new HttpError(400, "Photo chunein");
    update.product_asset_id = b.product_asset_id;
  }
  if (typeof b.background_prompt === "string") update.background_prompt = b.background_prompt.slice(0, 300) || null;
  if (typeof b.posted === "boolean") {
    update.posted_at = b.posted ? new Date().toISOString() : null;
    update.status = b.posted ? "posted" : post.final_asset_id ? "ready" : "draft";
  }
  const rows = must(await db().from("posts").update(update).eq("id", id).select("*"), "post");
  return NextResponse.json({ post: rows[0] });
});

export const DELETE = handle(async (_req: Request, ctx: RouteContext<"/api/posts/[id]">) => {
  const { id } = await ctx.params;
  await ownRow("posts", id);
  must(await db().from("posts").delete().eq("id", id).select("id"), "post");
  return NextResponse.json({ ok: true });
});
