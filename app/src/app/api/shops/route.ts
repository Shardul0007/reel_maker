import { NextResponse } from "next/server";
import { db, handle, must, SHOP_COOKIE } from "@/lib/db";
import { HttpError } from "@/lib/env";

// Demo: no login. Shops are listed so a phone can pick one (or add a new one).
export const GET = handle(async () => {
  const shops = must(await db().from("shops").select("id,name,area,category").order("created_at"), "shops");
  return NextResponse.json({ shops });
});

const CATEGORIES = ["boutique", "jeweller", "sweets", "cafe", "salon", "other"];

export const POST = handle(async (req: Request) => {
  const b = await req.json();
  const name = String(b.name || "").trim();
  if (!name) throw new HttpError(400, "Dukaan ka naam likhein");
  const category = CATEGORIES.includes(b.category) ? b.category : "other";
  const rows = must(await db().from("shops").insert({
    name: name.slice(0, 80), owner_name: String(b.owner_name || "").slice(0, 80) || null,
    category, area: String(b.area || "Paschim Vihar").slice(0, 80), region: "west-delhi",
    language: b.language === "hindi" ? "hindi" : "hinglish",
  }).select("id,name"), "shop");
  const res = NextResponse.json({ shop: rows[0] });
  res.cookies.set(SHOP_COOKIE, rows[0].id, { httpOnly: true, sameSite: "lax", path: "/", maxAge: 60 * 60 * 24 * 365 });
  return res;
});
