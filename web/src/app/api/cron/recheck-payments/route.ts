// Daily (vercel.json crons): asks toyyibPay about every order still pending from the last 3 days. toyyibPay calls us once per
// payment and not again, and the billing page only asks while its owner looks at it within 48 hours: a paid order whose one
// callback was missed (a deploy, a lookup timeout) would otherwise never be credited (review 2026-12-18).
// Crediting stays exactly-once (recheckToyyibPayOrder -> creditOrder). Vercel calls it with `Authorization: Bearer $CRON_SECRET`.
import { NextResponse } from "next/server";
import { createHash, timingSafeEqual } from "node:crypto";
import { and, asc, eq, gt, isNotNull } from "drizzle-orm";
import { db, schema } from "@/db";
import { recheckToyyibPayOrder } from "@/lib/payments/providers/toyyibpay";

export const dynamic = "force-dynamic";
export const maxDuration = 60;
export async function GET(req: Request) {
  const secret = process.env.CRON_SECRET;
  const got = req.headers.get("authorization") ?? "";
  const dig = (v: string) => createHash("sha256").update(v).digest();
  if (!secret || !timingSafeEqual(dig(got), dig(`Bearer ${secret}`))) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  const since = new Date(Date.now() - 72 * 3600_000);
  const rows = await db.select({ id: schema.paymentOrders.id }).from(schema.paymentOrders)
    .where(and(eq(schema.paymentOrders.provider, "toyyibpay"), eq(schema.paymentOrders.status, "pending"), gt(schema.paymentOrders.createdAt, since), isNotNull(schema.paymentOrders.checkoutRef)))
    .orderBy(asc(schema.paymentOrders.createdAt)).limit(61); // review r8: oldest first: an order about to leave the 72 h window is asked before newer ones (the billing page also rechecks those)
  // review r9: one row past the 60 asked shows that more are waiting (old unpaid bills can fill the 60): the run then answers 500
  const more = rows.length > 60;
  rows.splice(60);
  let asked = 0, failed = 0;
  const end = Date.now() + 45_000;
  for (const o of rows) {
    if (Date.now() > end) break; // the rest is asked tomorrow (3 days of tries)
    asked++;
    // a lookup toyyibPay did not answer comes back as { http: 503 }, not as an error: count it, or the run says "all fine"
    const out = await recheckToyyibPayOrder(o.id).catch(() => null);
    if (!out || out.http >= 500) failed++;
  }
  return NextResponse.json({ pending: rows.length, more, asked, failed }, { status: failed || more || asked < rows.length ? 500 : 200 }); // a failure, or a run cut short, shows in the cron log
}
