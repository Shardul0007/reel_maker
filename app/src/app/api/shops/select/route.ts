import { NextResponse } from "next/server";
import { db, handle, must, SHOP_COOKIE } from "@/lib/db";
import { HttpError } from "@/lib/env";

export const POST = handle(async (req: Request) => {
  const { shop_id } = await req.json();
  const rows = must(await db().from("shops").select("id").eq("id", String(shop_id || "")).limit(1), "shop");
  if (!rows.length) throw new HttpError(404, "Dukaan nahi mili");
  const res = NextResponse.json({ ok: true });
  res.cookies.set(SHOP_COOKIE, rows[0].id, { httpOnly: true, sameSite: "lax", path: "/", maxAge: 60 * 60 * 24 * 365 });
  return res;
});

export const DELETE = handle(async () => {
  const res = NextResponse.json({ ok: true });
  res.cookies.delete(SHOP_COOKIE);
  return res;
});
