import { NextResponse } from "next/server";
import { currentShopId, db, handle, must } from "@/lib/db";
import { HttpError } from "@/lib/env";
import { exists, KIND_EXT, mimeFor, uploadKey } from "@/lib/storage";

const LIMITS: Record<string, number> = { photo: 15, video: 4 };

/** GET ?kind=photo,video : the shop's uploads (newest first). */
export const GET = handle(async (req: Request) => {
  const shopId = await currentShopId();
  const kinds = (new URL(req.url).searchParams.get("kind") || "photo,video").split(",");
  const assets = must(await db().from("assets").select("id,kind,mime,width,height,duration_s,created_at")
    .eq("shop_id", shopId).in("kind", kinds).order("created_at", { ascending: false }), "assets");
  return NextResponse.json({ assets });
});

/** Step 2 of an upload: record the file the browser just uploaded. */
export const POST = handle(async (req: Request) => {
  const shopId = await currentShopId();
  const b = await req.json();
  const ext = String(b.ext || "").toLowerCase();
  if (!KIND_EXT[b.kind]?.includes(ext)) throw new HttpError(400, "bad kind or file type");
  if (LIMITS[b.kind]) {
    const { count } = await db().from("assets").select("id", { count: "exact", head: true }).eq("shop_id", shopId).eq("kind", b.kind);
    if ((count ?? 0) >= LIMITS[b.kind]) throw new HttpError(400, `Zyada se zyada ${LIMITS[b.kind]} ${b.kind === "photo" ? "photos" : "videos"}`);
  }
  const key = uploadKey(shopId, String(b.asset_id), ext);
  if (!(await exists(key))) throw new HttpError(400, "File upload nahi hui. Phir se try karein.");
  const num = (v: unknown) => (typeof v === "number" && isFinite(v) ? v : null);
  const rows = must(await db().from("assets").insert({
    id: b.asset_id, shop_id: shopId, kind: b.kind, storage_key: key, mime: mimeFor(key),
    width: num(b.width) && Math.round(num(b.width)!), height: num(b.height) && Math.round(num(b.height)!),
    duration_s: num(b.duration_s),
  }).select("id,kind,mime,width,height,duration_s,created_at"), "asset");
  return NextResponse.json({ asset: rows[0] });
});

/** DELETE ?id= : remove an upload from the shop's list (the file stays in storage). */
export const DELETE = handle(async (req: Request) => {
  const shopId = await currentShopId();
  const id = new URL(req.url).searchParams.get("id") || "";
  const res = await db().from("assets").delete().eq("id", id).eq("shop_id", shopId).in("kind", ["photo", "video"]);
  if (res.error) throw new HttpError(409, "Ye photo kisi post ya reel mein lagi hai, hata nahi sakte");
  return NextResponse.json({ ok: true });
});
