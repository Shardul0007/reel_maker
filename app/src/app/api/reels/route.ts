import { NextResponse } from "next/server";
import { currentShopId, db, handle, must } from "@/lib/db";
import { HttpError } from "@/lib/env";
import { queueJob } from "@/lib/jobs";

export const GET = handle(async () => {
  const shopId = await currentShopId();
  const reels = must(await db().from("reels").select("id,title,idea_id,final_asset_id,status,version,posted_at,created_at,updated_at")
    .eq("shop_id", shopId).order("created_at", { ascending: false }), "reels");
  return NextResponse.json({ reels });
});

/** A reel without an idea: the AI plans scenes from the shop's own photos and videos. */
export const POST = handle(async (req: Request) => {
  const shopId = await currentShopId();
  const { count } = await db().from("assets").select("id", { count: "exact", head: true })
    .eq("shop_id", shopId).in("kind", ["photo", "video"]);
  if (!count) throw new HttpError(400, "Pehle kuch photos ya videos daalein");
  const b = await req.json().catch(() => ({}));
  const rows = must(await db().from("reels").insert({
    shop_id: shopId, title: String(b.title || "Meri dukaan").slice(0, 80), spec: {}, status: "planning",
  }).select("id"), "reel");
  const job = await queueJob(shopId, "reel_plan", { reel_id: rows[0].id });
  return NextResponse.json({ reel_id: rows[0].id, job });
});
