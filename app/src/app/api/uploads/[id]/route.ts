import { NextResponse } from "next/server";
import { currentShopId, handle } from "@/lib/db";
import { env, HttpError } from "@/lib/env";
import { KIND_EXT, MAX_UPLOAD_BYTES, uploadKey, writeLocal } from "@/lib/storage";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

/** Local storage mode only: the browser PUTs the file body here. */
export const PUT = handle(async (req: Request, ctx: RouteContext<"/api/uploads/[id]">) => {
  if (env.storageBackend !== "local") throw new HttpError(400, "uploads go to Supabase Storage");
  const shopId = await currentShopId();
  const { id } = await ctx.params;
  const url = new URL(req.url);
  const kind = url.searchParams.get("kind") || "";
  const ext = (url.searchParams.get("ext") || "").toLowerCase();
  if (!UUID.test(id) || !KIND_EXT[kind]?.includes(ext)) throw new HttpError(400, "bad upload");
  const body = await req.arrayBuffer();
  if (body.byteLength > MAX_UPLOAD_BYTES) throw new HttpError(413, "File 50 MB se badi hai");
  await writeLocal(uploadKey(shopId, id, ext), body);
  return NextResponse.json({ ok: true });
});
