// File storage for the app, same layout as worker/storage.py (docs/contracts.md section 7).
// supabase: private bucket; the browser uploads with a signed upload URL and views with signed URLs.
// local: files in LOCAL_MEDIA_DIR on this laptop (shared with the worker); the app streams them.
import { promises as fs } from "node:fs";
import path from "node:path";
import { db } from "./db";
import { env, HttpError } from "./env";

export const MIME: Record<string, string> = {
  jpg: "image/jpeg", jpeg: "image/jpeg", png: "image/png", webp: "image/webp", heic: "image/heic",
  mp4: "video/mp4", mov: "video/quicktime", m4v: "video/mp4", webm: "video/webm",
  wav: "audio/wav", mp3: "audio/mpeg", m4a: "audio/mp4", ogg: "audio/ogg",
};

export const KIND_EXT: Record<string, string[]> = {
  photo: ["jpg", "jpeg", "png", "webp"],
  video: ["mp4", "mov", "m4v", "webm"],
  voice_note: ["webm", "ogg", "m4a", "mp4", "wav", "mp3"],
  logo: ["png", "jpg", "jpeg", "webp"],
  music: ["mp3", "m4a", "wav"],
};

export const MAX_UPLOAD_BYTES = 50 * 1024 * 1024; // Supabase free plan limit per file

export function uploadKey(shopId: string, assetId: string, ext: string) {
  return `shops/${shopId}/uploads/${assetId}.${ext}`;
}

export function mimeFor(key: string) {
  return MIME[key.split(".").pop()!.toLowerCase()] ?? "application/octet-stream";
}

function localPath(key: string) {
  const p = path.resolve(env.localMediaDir, key);
  if (!p.startsWith(env.localMediaDir + path.sep)) throw new HttpError(400, "bad path");
  return p;
}

/** Supabase mode: a one-time URL the browser PUTs the file to. Local mode: null (upload goes through the app). */
export async function signedUpload(key: string): Promise<{ url: string; token: string } | null> {
  if (env.storageBackend !== "supabase") return null;
  const { data, error } = await db().storage.from(env.bucket).createSignedUploadUrl(key);
  if (error || !data) throw new HttpError(500, `storage: ${error?.message}`);
  return { url: data.signedUrl, token: data.token };
}

export async function writeLocal(key: string, body: ArrayBuffer) {
  const p = localPath(key);
  await fs.mkdir(path.dirname(p), { recursive: true });
  await fs.writeFile(p, Buffer.from(body));
}

export async function exists(key: string): Promise<boolean> {
  if (env.storageBackend === "supabase") {
    const dir = key.slice(0, key.lastIndexOf("/"));
    const name = key.slice(key.lastIndexOf("/") + 1);
    const { data } = await db().storage.from(env.bucket).list(dir, { search: name, limit: 1 });
    return !!data?.some((f) => f.name === name);
  }
  try {
    await fs.access(localPath(key));
    return true;
  } catch {
    return false;
  }
}

/** A short-lived URL for <img>/<video> (supabase), or null for local mode (stream instead). */
export async function viewUrl(key: string, seconds = 3600, download?: string): Promise<string | null> {
  if (env.storageBackend !== "supabase") return null;
  const { data, error } = await db().storage.from(env.bucket)
    .createSignedUrl(key, seconds, download ? { download } : undefined);
  if (error || !data) throw new HttpError(404, "file not found");
  return data.signedUrl;
}

export async function readLocal(key: string): Promise<{ size: number; path: string }> {
  const p = localPath(key);
  try {
    const st = await fs.stat(p);
    return { size: st.size, path: p };
  } catch {
    throw new HttpError(404, "file not found");
  }
}
