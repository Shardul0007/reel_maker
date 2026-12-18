// Loading and saving reel specs (server only). Every save keeps the previous spec in reel_versions (undo).
import { db, must, ownRow } from "./db";
import { HttpError } from "./env";
import { activeJobs } from "./jobs";
import { type ReelSpec, validateSpec } from "./reel";

export async function loadReel(id: string) {
  const reel = await ownRow("reels", id);
  const spec: ReelSpec = { scenes: [], ...(reel.spec || {}), id: reel.id, shop_id: reel.shop_id };
  spec.scenes = spec.scenes || [];
  return { reel, spec };
}

export async function assertIdle(reelId: string) {
  const busy = await activeJobs("reel_id", reelId);
  if (busy.length) throw new HttpError(409, "Reel par kaam chal raha hai. Khatam hone dein, phir badlein.");
}

/** Save a new spec. baseVersion guards against overwriting a newer save (another phone or the worker). */
export async function saveSpec(reel: { id: string; spec: ReelSpec; version?: number }, next: ReelSpec, baseVersion?: number) {
  const current = Number(reel.spec?.version || reel.version || 1);
  if (baseVersion !== undefined && baseVersion !== current) {
    throw new HttpError(409, "Reel kahin aur badli gayi hai. Page refresh karein.");
  }
  const err = validateSpec(next);
  if (err) throw new HttpError(400, err);
  next.version = current + 1;
  const sb = db();
  if (reel.spec && (reel.spec.scenes || []).length) {
    must(await sb.from("reel_versions").insert({ reel_id: reel.id, version: current, spec: reel.spec }).select("id"), "version");
  }
  const rows = must(await sb.from("reels").update({
    spec: next, version: next.version, title: next.title || undefined, updated_at: new Date().toISOString(),
  }).eq("id", reel.id).select("*"), "reel");
  return rows[0];
}
