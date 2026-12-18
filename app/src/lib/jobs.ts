// Queue slow work for the worker (docs/contracts.md section 4). Server only.
import { db, must } from "./db";
import { HttpError } from "./env";

export const JOB_TYPES = [
  "shop_memory", "ideas_generate", "post_generate", "reel_plan", "scene_ai_still", "scene_render", "reel_render",
] as const;
export type JobType = (typeof JOB_TYPES)[number];

const TARGET_KEY: Record<JobType, string> = {
  shop_memory: "shop_id", ideas_generate: "shop_id", post_generate: "post_id", reel_plan: "reel_id",
  scene_ai_still: "reel_id", scene_render: "reel_id", reel_render: "reel_id",
};

export async function activeJobs(field: "shop_id" | "post_id" | "reel_id", id: string) {
  return must(
    await db().from("jobs").select("id,type,status,payload,created_at,error")
      .eq(`payload->>${field}`, id).in("status", ["queued", "running"]).order("created_at"),
    "jobs",
  );
}

/** Insert a queued job. Refuses a second active job on the same reel/post (edits would race the worker). */
export async function queueJob(shopId: string, type: JobType, payload: Record<string, unknown>) {
  const key = TARGET_KEY[type];
  const target = payload[key];
  if (typeof target !== "string") throw new HttpError(400, `${type} needs ${key}`);
  const busy = (await activeJobs(key as "shop_id" | "post_id" | "reel_id", target))
    .filter((j) => key !== "shop_id" || j.type === type);
  if (busy.length) {
    if (busy.some((j) => j.type === type && JSON.stringify(j.payload) === JSON.stringify(payload))) return busy.find((j) => j.type === type)!;
    throw new HttpError(409, "Pehle wala kaam chal raha hai. Thoda ruk kar phir try karein.");
  }
  const rows = must(
    await db().from("jobs").insert({ shop_id: shopId, type, payload, status: "queued", attempts: 0 }).select("id,type,status,payload,created_at"),
    "job",
  );
  return rows[0];
}
