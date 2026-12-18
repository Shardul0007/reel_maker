import { readFileSync } from "node:fs";
import path from "node:path";
import { NextResponse } from "next/server";
import { currentShopId, db, handle, must, weekStart } from "@/lib/db";
import { REPO_ROOT } from "@/lib/env";
import { activeJobs } from "@/lib/jobs";

function festivalNames(): Record<string, string> {
  try {
    const data = JSON.parse(readFileSync(path.join(REPO_ROOT, "data", "festivals.json"), "utf8"));
    return Object.fromEntries(data.events.map((e: { id: string; name: string }) => [e.id, e.name]));
  } catch {
    return {};
  }
}

/** This week's ideas (suggested and approved), plus any ideas job still running. */
export const GET = handle(async () => {
  const shopId = await currentShopId();
  const week = weekStart();
  const ideas = must(await db().from("ideas").select("*").eq("shop_id", shopId).eq("week_start", week)
    .neq("status", "rejected").order("created_at"), "ideas");
  const jobs = (await activeJobs("shop_id", shopId)).filter((j: { type: string }) => j.type === "ideas_generate");
  return NextResponse.json({ week_start: week, ideas, job: jobs[0] ?? null, festivals: festivalNames() });
});
