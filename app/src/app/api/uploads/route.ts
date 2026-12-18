import { randomUUID } from "node:crypto";
import { NextResponse } from "next/server";
import { currentShopId, handle } from "@/lib/db";
import { env, HttpError } from "@/lib/env";
import { KIND_EXT, MAX_UPLOAD_BYTES, mimeFor, signedUpload, uploadKey } from "@/lib/storage";

/**
 * Step 1 of an upload. Returns where the browser should PUT the file:
 * - supabase: a signed upload URL (the file goes straight to the bucket, never through this server);
 * - local: this app's /api/uploads/{id} (the file lands in LOCAL_MEDIA_DIR next to the worker).
 * Step 2: POST /api/assets to record it.
 */
export const POST = handle(async (req: Request) => {
  const shopId = await currentShopId();
  const { kind, ext: rawExt, size } = await req.json();
  const ext = String(rawExt || "").toLowerCase().replace(/^\./, "");
  if (!KIND_EXT[kind]) throw new HttpError(400, "bad kind");
  if (!KIND_EXT[kind].includes(ext)) throw new HttpError(400, `Ye file nahi chalegi (.${ext}). Chalegi: ${KIND_EXT[kind].join(", ")}`);
  if (Number(size) > MAX_UPLOAD_BYTES) throw new HttpError(413, "File 50 MB se badi hai. Chhoti video bhejein.");
  const assetId = randomUUID();
  const key = uploadKey(shopId, assetId, ext);
  const signed = await signedUpload(key);
  return NextResponse.json({
    asset_id: assetId, storage_key: key, mime: mimeFor(key),
    put_url: signed ? signed.url : `/api/uploads/${assetId}?kind=${kind}&ext=${ext}`,
    mode: env.storageBackend,
  });
});
