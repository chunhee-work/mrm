import { NextResponse } from "next/server";
import { and, eq } from "drizzle-orm";
import { db, schema } from "@/db";
import { getUserOrNull } from "@/lib/session";
import { notDeleted } from "@/lib/case-delete";
import { retryStopped } from "@/lib/case-stop-server";

// POST /api/cases/:id/again — "Try again" on a case the worker stopped on (owner 2026-11-30). The job that
// stopped goes back to the queue, only while the case is still stopped; no credit is used (the case was paid for when it was read).
export async function POST(_req: Request, ctx: { params: Promise<{ id: string }> }) {
  const me = await getUserOrNull();
  if (!me) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  const { id } = await ctx.params;
  const [c] = await db.select({ id: schema.cases.id }).from(schema.cases).where(and(eq(schema.cases.id, id), eq(schema.cases.orgId, me.orgId), notDeleted)).limit(1);
  if (!c) return NextResponse.json({ error: "not found" }, { status: 404 });
  const out = await retryStopped(id, me.orgId, me.user.id);
  if (out === "too_many") return NextResponse.json({ error: out }, { status: 429 });
  if (out === "no_retry") return NextResponse.json({ error: out }, { status: 409 });
  return NextResponse.json({ ok: true, queued: out === "queued" }); // not stopped any more: it is already on its way, the page reads the list again
}
