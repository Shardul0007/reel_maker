// Supabase on the server with the secret key. Only route handlers import this.
import { createClient, type SupabaseClient } from "@supabase/supabase-js";
import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import { assertSupabase, env, HttpError } from "./env";

let client: SupabaseClient | null = null;

export function db(): SupabaseClient {
  assertSupabase();
  if (!client) {
    client = createClient(env.supabaseUrl, env.supabaseSecret, {
      auth: { persistSession: false, autoRefreshToken: false },
    });
  }
  return client;
}

/** Throw on a Supabase error, return the data otherwise. */
export function must<T>(res: { data: T | null; error: { message: string } | null }, what = "database"): T {
  if (res.error) throw new HttpError(500, `${what}: ${res.error.message}`);
  return res.data as T;
}

export const SHOP_COOKIE = "rm_shop";

/** The shop chosen on this phone (cookie). No login in the demo. */
export async function currentShopId(): Promise<string> {
  const id = (await cookies()).get(SHOP_COOKIE)?.value;
  if (!id) throw new HttpError(401, "Pehle dukaan chunein");
  return id;
}

export async function currentShop() {
  const id = await currentShopId();
  const rows = must(await db().from("shops").select("*").eq("id", id).limit(1), "shop");
  if (!rows.length) throw new HttpError(401, "Dukaan nahi mili. Phir se chunein");
  return rows[0];
}

/** Load a row and make sure it belongs to the current shop. */
export async function ownRow(table: string, id: string) {
  const shopId = await currentShopId();
  const rows = must(await db().from(table).select("*").eq("id", id).limit(1), table);
  if (!rows.length || rows[0].shop_id !== shopId) throw new HttpError(404, "Nahi mila");
  return rows[0];
}

/** Wrap a route handler: JSON errors with a status. */
export function handle<A extends unknown[]>(fn: (...args: A) => Promise<Response>) {
  return async (...args: A): Promise<Response> => {
    try {
      return await fn(...args);
    } catch (e) {
      if (e instanceof HttpError) return NextResponse.json({ error: e.message }, { status: e.status });
      console.error(e);
      return NextResponse.json({ error: e instanceof Error ? e.message : "Kuch galat ho gaya" }, { status: 500 });
    }
  };
}

export function monthStartIso(): string {
  const d = new Date();
  return new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), 1)).toISOString();
}

export function weekStart(d = new Date()): string {
  const day = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()));
  const offset = (day.getUTCDay() + 6) % 7; // Monday
  day.setUTCDate(day.getUTCDate() - offset);
  return day.toISOString().slice(0, 10);
}
