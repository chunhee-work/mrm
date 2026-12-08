import { and, desc, eq, gt, sql } from "drizzle-orm";
import { db, schema } from "@/db";
import { requireUser } from "@/lib/session";
import { availableProviders } from "@/lib/payments/registry";
import { creditBalance } from "@/lib/payments/credit";
import { displayStatus, listOrders } from "@/lib/payments/orders";
import { PACKS, paymentsMode } from "@/lib/payments/packs";
import { recheckToyyibPayOrder } from "@/lib/payments/providers/toyyibpay";
import Billing, { type LedgerView, type OrderView } from "@/components/app/billing";

export const dynamic = "force-dynamic";
const lastAsked = new Map<string, number>();

export default async function BillingPage({ searchParams }: { searchParams: Promise<{ order?: string | string[]; status_id?: string | string[]; h?: string | string[] }> }) {
  const { orgId } = await requireUser();
  const sp = await searchParams;
  const order = typeof sp.order === "string" ? sp.order : undefined; // ?order=a&order=b is not ours: ignored
  // toyyibPay's one callback may have been missed (deploy, lookup timeout) and it does not call again, so ask toyyibPay here
  // too. Only the caller's own pending orders; crediting is still exactly-once.
  // Also every pending toyyibPay order of this organisation from the last 48 hours: a user who paid and closed the bank page
  // comes back to plain /billing with no ?order=, and without this that payment would never be credited.
  const since = new Date(Date.now() - 48 * 3600_000);
  const pending = await db.select({ id: schema.paymentOrders.id }).from(schema.paymentOrders)
    .where(and(eq(schema.paymentOrders.orgId, orgId), eq(schema.paymentOrders.provider, "toyyibpay"), eq(schema.paymentOrders.status, "pending"),
      gt(schema.paymentOrders.createdAt, since)))
    .orderBy(desc(schema.paymentOrders.createdAt)).limit(5);
  // the page refreshes itself every few seconds while it waits: ask toyyibPay at most every 20 s for the order the user came
  // back with, every 2 minutes for the others
  const due = pending.filter((o) => Date.now() - (lastAsked.get(o.id) ?? 0) > (o.id === order ? 20_000 : 120_000));
  if (lastAsked.size > 500) lastAsked.clear();
  for (const o of due) lastAsked.set(o.id, Date.now());
  await Promise.all(due.map((o) => recheckToyyibPayOrder(o.id).catch(() => null)));
  const [org] = await db.select().from(schema.organizations).where(eq(schema.organizations.id, orgId)).limit(1);
  const [balance, providers, orders, moves] = await Promise.all([creditBalance(orgId), availableProviders(), listOrders(orgId, 30),
    // every move of credits for the transactions table, newest first, with the case's plate when it was a case
    db.select({ id: schema.creditsLedger.id, delta: schema.creditsLedger.delta, reason: schema.creditsLedger.reason, at: schema.creditsLedger.at, plate: schema.cases.plate })
      .from(schema.creditsLedger).leftJoin(schema.cases, eq(schema.cases.id, schema.creditsLedger.caseId))
      .where(eq(schema.creditsLedger.orgId, orgId)).orderBy(desc(schema.creditsLedger.at), desc(schema.creditsLedger.id)).limit(200)]);
  // cases used this month (Malaysian calendar), net of cases given back, over every row: the table shows only the latest 200
  const [{ used }] = await db.select({ used: sql<number>`COALESCE(-SUM(${schema.creditsLedger.delta}), 0)::int` }).from(schema.creditsLedger)
    .where(and(eq(schema.creditsLedger.orgId, orgId), sql`${schema.creditsLedger.reason} LIKE 'case%'`,
      sql`${schema.creditsLedger.at} >= (date_trunc('month', now() AT TIME ZONE 'Asia/Kuala_Lumpur') AT TIME ZONE 'Asia/Kuala_Lumpur')`));
  const ledger: LedgerView[] = moves.map((m) => ({ id: m.id, delta: m.delta, kind: m.reason.split(":")[0], plate: m.plate ?? null, at: m.at.toISOString() }));
  const now = Date.now();
  const rows: OrderView[] = orders.map((o) => ({
    id: o.id,
    createdAt: o.createdAt.toISOString(),
    packCredits: o.credits,
    amountMinor: o.amountMinor,
    currency: o.currency,
    status: displayStatus(o, now),
    testMode: o.testMode,
  }));
  const packs = PACKS.map((p) => ({ id: p.id, credits: p.credits, price: p.price }));
  const watching = order ? orders.find((o) => o.id === order) : undefined;
  return (
    <Billing
      balance={balance}
      orgName={org?.name ?? ""}
      testMode={paymentsMode() !== "live"}
      providers={providers}
      packs={packs}
      orders={rows}
      ledger={ledger}
      usedThisMonth={Math.max(0, Number(used))}
      look={sp.h === "b" || sp.h === "c" ? sp.h : "a"}
      // toyyibPay adds status_id=3 when the user cancelled or the bank refused. Only for the wording: it never credits or fails an order.
      watching={watching ? { id: watching.id, status: displayStatus(watching, now), gaveUp: sp.status_id === "3" } : null}
    />
  );
}
