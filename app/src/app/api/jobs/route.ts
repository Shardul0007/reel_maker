import { NextResponse } from "next/server";
import { currentShopId, db, handle, must, weekStart } from "@/lib/db";
import { HttpError } from "@/lib/env";
import { queueJob } from "@/lib/jobs";

/** Shop-level jobs started straight from the app: shop_memory and ideas_generate. */
export const POST = handle(async (req: Request) => {
  const shopId = await currentShopId();
  const { type } = await req.json();
  if (type === "shop_memory") {
    const { count } = await db().from("assets").select("id", { count: "exact", head: true })
      .eq("shop_id", shopId).in("kind", ["photo", "video"]);
    if (!count) throw new HttpError(400, "Pehle kuch photos ya videos daalein");
    return NextResponse.json({ job: await queueJob(shopId, "shop_memory", { shop_id: shopId }) });
  }
  if (type === "ideas_generate") {
    return NextResponse.json({ job: await queueJob(shopId, "ideas_generate", { shop_id: shopId, week_start: weekStart() }) });
  }
  throw new HttpError(400, "bad job type");
});

/** Recent jobs of this shop (for the "kaam chal raha hai" strip). */
export const GET = handle(async () => {
  const shopId = await currentShopId();
  const jobs = must(await db().from("jobs").select("id,type,status,payload,error,created_at,finished_at")
    .eq("shop_id", shopId).order("created_at", { ascending: false }).limit(20), "jobs");
  return NextResponse.json({ jobs });
});
