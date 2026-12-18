import { NextResponse } from "next/server";
import { db, handle, must, ownRow } from "@/lib/db";
import { env, HttpError } from "@/lib/env";
import { queueJob } from "@/lib/jobs";

/**
 * Make the post (first time) or redo it (new background). The first FREE_REDOS_PER_ITEM redos are free for
 * the owner; after that each one costs about Rs 3 and needs {pay_ok: true}.
 */
export const POST = handle(async (req: Request, ctx: RouteContext<"/api/posts/[id]/generate">) => {
  const { id } = await ctx.params;
  const post = await ownRow("posts", id);
  const { pay_ok } = await req.json().catch(() => ({}));
  if (!post.product_asset_id) throw new HttpError(400, "Pehle product ki photo chunein");
  if (!post.text?.headline?.trim()) throw new HttpError(400, "Headline likhein");
  if (post.text?.offer && !post.text?.owner_confirmed_offer) {
    throw new HttpError(400, "Offer confirm karein ya hata dein. Bina confirm kiye offer post mein nahi jayega.");
  }
  const isRedo = !!post.final_asset_id;
  const used = Number(post.redos_used || 0);
  if (isRedo && used >= env.freeRedos && !pay_ok) {
    throw new HttpError(402, `Free redo khatam (${env.freeRedos}). Ek aur redo lagbhag ₹3 ka hoga.`);
  }
  const job = await queueJob(post.shop_id, "post_generate", { post_id: id });
  if (isRedo) must(await db().from("posts").update({ redos_used: used + 1 }).eq("id", id).select("id"), "post");
  return NextResponse.json({ job });
});
