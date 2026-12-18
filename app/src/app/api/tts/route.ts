import { NextResponse } from "next/server";
import { currentShopId, handle } from "@/lib/db";
import { HttpError } from "@/lib/env";
import { callWorker } from "@/lib/worker";

/** Hear a voice line before rendering (about Rs 0.1 per line). */
export const POST = handle(async (req: Request) => {
  const shopId = await currentShopId();
  const { text } = await req.json();
  if (typeof text !== "string" || !text.trim()) throw new HttpError(400, "Kuch likhein");
  const out = await callWorker("/tts/preview", { shop_id: shopId, text: text.slice(0, 300) });
  return NextResponse.json(out);
});
