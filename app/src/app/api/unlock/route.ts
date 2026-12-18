import { createHash, timingSafeEqual } from "node:crypto";
import { NextResponse } from "next/server";
import { env } from "@/lib/env";

const sha = (s: string) => createHash("sha256").update(s).digest("hex");

export async function POST(req: Request) {
  const { passcode } = await req.json().catch(() => ({ passcode: "" }));
  if (!env.appPasscode) return NextResponse.json({ ok: true });
  const a = Buffer.from(sha(String(passcode || "")));
  const b = Buffer.from(sha(env.appPasscode));
  if (!timingSafeEqual(a, b)) return NextResponse.json({ error: "Galat passcode" }, { status: 401 });
  const res = NextResponse.json({ ok: true });
  res.cookies.set("rm_pass", sha(env.appPasscode), { httpOnly: true, sameSite: "lax", path: "/", maxAge: 60 * 60 * 24 * 90 });
  return res;
}
