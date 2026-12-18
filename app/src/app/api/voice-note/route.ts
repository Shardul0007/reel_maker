import { NextResponse } from "next/server";
import { currentShopId, handle } from "@/lib/db";
import { callWorker } from "@/lib/worker";

/** Owner's recorded voice note (already uploaded as a voice_note asset) -> transcript, summary, summary audio. */
export const POST = handle(async (req: Request) => {
  const shopId = await currentShopId();
  const { audio_asset_id, context } = await req.json();
  const out = await callWorker("/ai/voice-note", { shop_id: shopId, audio_asset_id, context: context || "setup" });
  return NextResponse.json(out);
});
