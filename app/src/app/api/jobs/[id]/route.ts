import { NextResponse } from "next/server";
import { handle, ownRow } from "@/lib/db";

/** Poll one job: status queued | running | done | failed, plus result or error. */
export const GET = handle(async (_req: Request, ctx: RouteContext<"/api/jobs/[id]">) => {
  const { id } = await ctx.params;
  const job = await ownRow("jobs", id);
  return NextResponse.json({
    job: { id: job.id, type: job.type, status: job.status, result: job.result, error: job.error,
           attempts: job.attempts, created_at: job.created_at, started_at: job.started_at, finished_at: job.finished_at },
  });
});
