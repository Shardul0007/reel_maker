import { NextResponse } from "next/server";
import { currentShop, db, handle, monthStartIso, must } from "@/lib/db";
import { env } from "@/lib/env";
import { activeJobs } from "@/lib/jobs";

/** The current shop, its memory, this month's spend, and counts for the home screen. */
export const GET = handle(async () => {
  const shop = await currentShop();
  const sb = db();
  const costs = must(await sb.from("costs").select("cost_inr").eq("shop_id", shop.id).gte("created_at", monthStartIso()), "costs");
  const spent = costs.reduce((a: number, r: { cost_inr: number }) => a + Number(r.cost_inr), 0);
  const count = async (table: string, extra?: (q: any) => any) => { // eslint-disable-line @typescript-eslint/no-explicit-any
    let q = sb.from(table).select("id", { count: "exact", head: true }).eq("shop_id", shop.id);
    if (extra) q = extra(q);
    const r = await q;
    return r.count ?? 0;
  };
  const [photos, videos, posts, reels, notes] = await Promise.all([
    count("assets", (q) => q.eq("kind", "photo")), count("assets", (q) => q.eq("kind", "video")),
    count("posts"), count("reels"), count("voice_notes", (q) => q.eq("confirmed", true)),
  ]);
  const jobs = await activeJobs("shop_id", shop.id);
  return NextResponse.json({
    shop,
    spend: { spent_inr: Math.round(spent * 100) / 100, limit_inr: shop.monthly_cost_limit_inr ?? env.monthlyLimit },
    counts: { photos, videos, posts, reels, confirmed_notes: notes },
    jobs,
    storage: env.storageBackend,
    free_redos: env.freeRedos,
  });
});

export const PATCH = handle(async (req: Request) => {
  const shop = await currentShop();
  const b = await req.json();
  const update: Record<string, unknown> = {};
  if (typeof b.name === "string" && b.name.trim()) update.name = b.name.trim().slice(0, 80);
  if (b.language === "hindi" || b.language === "hinglish") update.language = b.language;
  if (typeof b.area === "string") update.area = b.area.slice(0, 80);
  if (typeof b.logo_asset_id === "string") update.brand = { ...(shop.brand || {}), logo_asset_id: b.logo_asset_id };
  const rows = must(await db().from("shops").update(update).eq("id", shop.id).select("*"), "shop");
  return NextResponse.json({ shop: rows[0] });
});
