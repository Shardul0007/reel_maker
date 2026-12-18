// Server-only settings, read from the repo-root .env (the same file the worker uses).
// Never import this from a client component: these values include secret keys.
import path from "node:path";
import { config } from "dotenv";

export const REPO_ROOT = path.resolve(process.cwd(), "..");
config({ path: path.join(REPO_ROOT, ".env"), quiet: true });

function get(name: string, fallback = ""): string {
  const v = process.env[name];
  return v === undefined || v === "" ? fallback : v;
}

export function hasKey(name: string): boolean {
  const v = get(name).trim();
  return v !== "" && v.toUpperCase() !== "PLACEHOLDER";
}

export const env = {
  supabaseUrl: get("SUPABASE_URL"),
  supabaseSecret: get("SUPABASE_SECRET_KEY"),
  bucket: get("SUPABASE_BUCKET", "reel-maker-media"),
  storageBackend: get("STORAGE_BACKEND", "local").toLowerCase() === "supabase" ? "supabase" : "local",
  localMediaDir: path.resolve(REPO_ROOT, get("LOCAL_MEDIA_DIR", "./media")),
  workerUrl: get("WORKER_URL", "http://localhost:8000").replace(/\/$/, ""),
  workerSecret: get("WORKER_SHARED_SECRET", "change-me"),
  freeRedos: Number(get("FREE_REDOS_PER_ITEM", "3")),
  monthlyLimit: Number(get("MONTHLY_COST_LIMIT_INR", "300")),
  appPasscode: get("APP_PASSCODE"),
} as const;

export function assertSupabase() {
  if (!hasKey("SUPABASE_URL") || !hasKey("SUPABASE_SECRET_KEY")) {
    throw new HttpError(500, "Supabase is not set up: fill SUPABASE_URL and SUPABASE_SECRET_KEY in the repo-root .env");
  }
}

export class HttpError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}
