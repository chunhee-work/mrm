// Daily (vercel.json crons): writes the files of open cases again so the bucket's 30-day delete rule does not take them (owner 2026-12-09: open cases are exempt).
import { NextResponse } from "next/server";
import { createHash, timingSafeEqual } from "node:crypto";
import { keepOpenCaseFiles } from "@/lib/keep-open-case-files";
import { listPrefix, rewritePhoto } from "@/lib/photos/store";

export const dynamic = "force-dynamic";
export const maxDuration = 60;
export async function GET(req: Request) {
  const secret = process.env.CRON_SECRET;
  const got = req.headers.get("authorization") ?? "";
  const dig = (v: string) => createHash("sha256").update(v).digest();
  if (!secret || !timingSafeEqual(dig(got), dig(`Bearer ${secret}`))) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  const r = await keepOpenCaseFiles(rewritePhoto, { listPrefix }).catch((e) => { console.error("keep run failed", e); return null; });
  if (!r) return NextResponse.json({ error: "failed" }, { status: 500 });
  return NextResponse.json(r, { status: r.failed ? 500 : 200 }); // a failure shows in the cron log
}
