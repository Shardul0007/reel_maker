import { NextResponse } from "next/server";
import { db, handle, must } from "@/lib/db";
import { env } from "@/lib/env";
import { activeJobs } from "@/lib/jobs";
import type { ReelSpec } from "@/lib/reel";
import { assertIdle, loadReel, saveSpec } from "@/lib/reels-server";

export const GET = handle(async (_req: Request, ctx: RouteContext<"/api/reels/[id]">) => {
  const { id } = await ctx.params;
  const { reel, spec } = await loadReel(id);
  const jobs = await activeJobs("reel_id", id);
  const versions = must(await db().from("reel_versions").select("version").eq("reel_id", id), "versions");
  const lastFailed = must(await db().from("jobs").select("id,type,error,finished_at,payload").eq("payload->>reel_id", id)
    .eq("status", "failed").order("finished_at", { ascending: false }).limit(1), "jobs")[0] ?? null;
  const plan = must(await db().from("jobs").select("result").eq("payload->>reel_id", id).eq("type", "reel_plan")
    .eq("status", "done").order("finished_at", { ascending: false }).limit(1), "jobs")[0]?.result ?? null;
  return NextResponse.json({
    reel: { ...reel, spec }, jobs,
    ai_style: plan?.text_style ? { id: plan.text_style, reason: plan.style_reason || "" } : null, can_undo: versions.some((v: { version: number }) => v.version < Number(spec.version || 1)),
    last_failed: lastFailed, free_redos: env.freeRedos,
  });
});

/** PUT {spec, base_version}: save scene edits (reorder, add, delete, field changes). Not while a job runs. */
export const PUT = handle(async (req: Request, ctx: RouteContext<"/api/reels/[id]">) => {
  const { id } = await ctx.params;
  const { reel } = await loadReel(id);
  await assertIdle(id);
  const { spec, base_version } = (await req.json()) as { spec: ReelSpec; base_version?: number };
  const next: ReelSpec = { ...reel.spec, ...spec, id, shop_id: reel.shop_id, version: Number(reel.spec?.version || 1) };
  const saved = await saveSpec(reel, next, base_version);
  return NextResponse.json({ reel: saved });
});

/** PATCH {posted?, title?} */
export const PATCH = handle(async (req: Request, ctx: RouteContext<"/api/reels/[id]">) => {
  const { id } = await ctx.params;
  const { reel } = await loadReel(id);
  const b = await req.json();
  const update: Record<string, unknown> = {};
  if (typeof b.posted === "boolean") {
    update.posted_at = b.posted ? new Date().toISOString() : null;
    update.status = b.posted ? "posted" : reel.final_asset_id ? "ready" : "draft";
  }
  if (typeof b.title === "string" && b.title.trim()) update.title = b.title.trim().slice(0, 80);
  const rows = must(await db().from("reels").update(update).eq("id", id).select("*"), "reel");
  return NextResponse.json({ reel: rows[0] });
});

export const DELETE = handle(async (_req: Request, ctx: RouteContext<"/api/reels/[id]">) => {
  const { id } = await ctx.params;
  await loadReel(id);
  await assertIdle(id);
  must(await db().from("reels").delete().eq("id", id).select("id"), "reel");
  return NextResponse.json({ ok: true });
});
