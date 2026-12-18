"use client";
// Browser helpers: JSON calls to our own /api routes and job polling. No keys here.
import { useEffect, useRef, useState } from "react";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function api<T = any>(url: string, init?: { method?: string; body?: unknown }): Promise<T> { // eslint-disable-line @typescript-eslint/no-explicit-any
  const res = await fetch(url, {
    method: init?.method ?? (init?.body !== undefined ? "POST" : "GET"),
    headers: init?.body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: init?.body !== undefined ? JSON.stringify(init.body) : undefined,
    cache: "no-store",
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(res.status, data?.error || `Error ${res.status}`);
  return data as T;
}

export interface Job {
  id: string;
  type: string;
  status: "queued" | "running" | "done" | "failed";
  result?: Record<string, unknown> | null;
  error?: string | null;
}

/** Poll a job every 2 s until it is done or failed; then call onFinish once. */
export function useJob(jobId: string | null | undefined, onFinish?: (job: Job) => void) {
  const [job, setJob] = useState<Job | null>(null);
  const finish = useRef(onFinish);
  useEffect(() => {
    finish.current = onFinish;
  });
  useEffect(() => {
    if (!jobId) return;
    let stop = false;
    let timer: ReturnType<typeof setTimeout>;
    const tick = async () => {
      try {
        const { job } = await api<{ job: Job }>(`/api/jobs/${jobId}`);
        if (stop) return;
        setJob(job);
        if (job.status === "done" || job.status === "failed") {
          finish.current?.(job);
          return;
        }
      } catch {
        /* network blip: keep polling */
      }
      if (!stop) timer = setTimeout(tick, 2000);
    };
    tick();
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, [jobId]);
  return job && job.id === jobId ? job : null;
}

/** Friendly text for a failed job's error. */
export function jobErrorText(error?: string | null): string {
  if (!error) return "Kuch galat ho gaya. Phir se try karein.";
  if (error.startsWith("budget:")) return "Is mahine ka AI budget khatam ho gaya. Agle mahine phir se, ya limit badhwayein.";
  return error.replace(/^\w+Error: /, "").slice(0, 200);
}

export const media = (assetId?: string | null) => (assetId ? `/api/media/${assetId}` : "");

export function extOf(file: File): string {
  const fromName = file.name.split(".").pop()?.toLowerCase() || "";
  if (fromName && fromName !== file.name.toLowerCase()) return fromName === "jpeg" ? "jpg" : fromName;
  const map: Record<string, string> = { "image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "video/mp4": "mp4", "video/quicktime": "mov", "video/webm": "webm", "audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "m4a" };
  return map[file.type.split(";")[0]] || "";
}

/** Upload one file: ask for a target, PUT the bytes there, then record the asset. */
export async function uploadFile(file: Blob, kind: string, ext: string, extra: Record<string, unknown> = {}) {
  const target = await api<{ asset_id: string; put_url: string; mime: string; mode: string }>("/api/uploads", {
    body: { kind, ext, size: file.size },
  });
  const put = await fetch(target.put_url, {
    method: "PUT",
    headers: { "Content-Type": target.mime, ...(target.mode === "supabase" ? { "x-upsert": "false" } : {}) },
    body: file,
  });
  if (!put.ok) throw new ApiError(put.status, "Upload nahi hua. Internet check karke phir try karein.");
  const { asset } = await api<{ asset: { id: string } }>("/api/assets", {
    body: { asset_id: target.asset_id, kind, ext, ...extra },
  });
  return asset;
}

export async function mediaInfo(file: File): Promise<{ width?: number; height?: number; duration_s?: number }> {
  const url = URL.createObjectURL(file);
  try {
    if (file.type.startsWith("image/")) {
      const img = new Image();
      await new Promise((ok, bad) => { img.onload = ok; img.onerror = bad; img.src = url; });
      return { width: img.naturalWidth, height: img.naturalHeight };
    }
    if (file.type.startsWith("video/")) {
      const v = document.createElement("video");
      v.preload = "metadata";
      await new Promise((ok, bad) => { v.onloadedmetadata = ok; v.onerror = bad; v.src = url; });
      return { width: v.videoWidth, height: v.videoHeight, duration_s: Math.round(v.duration * 10) / 10 };
    }
  } catch {
    /* unknown size is fine */
  } finally {
    URL.revokeObjectURL(url);
  }
  return {};
}

/** Share a file with the phone's share sheet (Instagram, WhatsApp); falls back to download. */
export async function shareMedia(assetId: string, filename: string, text?: string) {
  const res = await fetch(media(assetId));
  const blob = await res.blob();
  const file = new File([blob], filename, { type: blob.type });
  if (navigator.canShare?.({ files: [file] })) {
    try {
      await navigator.share({ files: [file], text });
      return "shared";
    } catch {
      return "cancelled";
    }
  }
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  return "downloaded";
}
