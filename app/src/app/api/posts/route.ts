import { NextResponse } from "next/server";
import { currentShopId, db, handle, must } from "@/lib/db";

export const GET = handle(async () => {
  const shopId = await currentShopId();
  const posts = must(await db().from("posts").select("id,idea_id,product_asset_id,final_asset_id,text,caption,status,posted_at,created_at")
    .eq("shop_id", shopId).order("created_at", { ascending: false }), "posts");
  return NextResponse.json({ posts });
});

/** A blank post (no idea): the owner picks a photo and writes the headline. */
export const POST = handle(async (req: Request) => {
  const shopId = await currentShopId();
  const b = await req.json().catch(() => ({}));
  const rows = must(await db().from("posts").insert({
    shop_id: shopId, product_asset_id: b.product_asset_id || null,
    text: { headline: "", offer: null, owner_confirmed_offer: false }, status: "draft",
  }).select("id"), "post");
  return NextResponse.json({ post_id: rows[0].id });
});
