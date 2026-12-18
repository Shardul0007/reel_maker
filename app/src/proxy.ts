import { NextResponse, type NextRequest } from "next/server";

// Optional demo gate. If APP_PASSCODE is set (repo-root .env), every page and API needs the passcode cookie.
// The API routes use the Supabase secret key, so don't put the app on a public URL without this.
export const PASS_COOKIE = "rm_pass";

async function digest(text: string): Promise<string> {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, "0")).join("");
}

export async function proxy(request: NextRequest) {
  const passcode = process.env.APP_PASSCODE;
  if (!passcode) return NextResponse.next();
  const { pathname } = request.nextUrl;
  if (pathname === "/unlock" || pathname === "/api/unlock") return NextResponse.next();
  if (request.cookies.get(PASS_COOKIE)?.value === (await digest(passcode))) return NextResponse.next();
  if (pathname.startsWith("/api/")) return NextResponse.json({ error: "Passcode chahiye" }, { status: 401 });
  return NextResponse.redirect(new URL("/unlock", request.url));
}

export const config = {
  matcher: ["/((?!_next/|favicon.ico|icon-|manifest.webmanifest).*)"],
};
