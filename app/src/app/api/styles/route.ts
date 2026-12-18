import { NextResponse } from "next/server";
import { handle } from "@/lib/db";
import { loadStyles } from "@/lib/styles";

/** The text styles the owner can pick from (preview images in /styles/<id>.jpg). */
export const GET = handle(async () => NextResponse.json(loadStyles()));
