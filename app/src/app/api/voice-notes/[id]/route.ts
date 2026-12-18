import { NextResponse } from "next/server";
import { db, handle, must, ownRow } from "@/lib/db";

/** "Sahi hai" (confirmed: true) or "Badlo" (confirmed: false). Confirmed notes feed the shop memory. */
export const PATCH = handle(async (req: Request, ctx: RouteContext<"/api/voice-notes/[id]">) => {
  const { id } = await ctx.params;
  await ownRow("voice_notes", id);
  const { confirmed } = await req.json();
  const rows = must(await db().from("voice_notes").update({ confirmed: !!confirmed }).eq("id", id).select("id,confirmed"), "note");
  return NextResponse.json({ note: rows[0] });
});
