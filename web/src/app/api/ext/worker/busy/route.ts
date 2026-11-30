import { NextResponse } from "next/server";
import { sql } from "drizzle-orm";
import { db, schema } from "@/db";
import { getUserOrNull } from "@/lib/session";
import { readBusyUntil } from "@/lib/ext/worker-store";

/** How long "I am using Merimen" lasts after it is turned on (owner 2026-11-30: until turned off, or 2 hours). */
const BUSY_HOURS = 2;

// "I am using Merimen" (owner 2026-11-30): while it is on, the worker does not log in to Merimen at all, so it never pushes the
// user out of the account's one session. Only this one column changes: updated_at and the login state stay as they are (the
// worker's pause guard and the login check read them).
export async function POST(req: Request) {
  const me = await getUserOrNull();
  if (!me) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  const body = await req.json().catch(() => null);
  if (typeof body?.on !== "boolean") return NextResponse.json({ error: "invalid" }, { status: 400 });
  try {
    const r = await db.execute(body.on
      ? sql`UPDATE merimen_credentials SET owner_busy_until = now() + make_interval(hours => ${BUSY_HOURS}) WHERE org_id = ${me.orgId} RETURNING org_id`
      : sql`UPDATE merimen_credentials SET owner_busy_until = NULL WHERE org_id = ${me.orgId} RETURNING org_id`);
    if (!((r as unknown as { rows?: unknown[] }).rows ?? []).length) return NextResponse.json({ error: "no_login" }, { status: 409 });
  } catch {
    return NextResponse.json({ error: "not_configured" }, { status: 503 }); // migration 0021 not applied yet
  }
  try {
    await db.insert(schema.merimenCredAudit).values({ orgId: me.orgId, userId: me.user.id, action: body.on ? "owner_busy_on" : "owner_busy_off" });
  } catch { /* the switch itself is saved; the audit row is extra */ }
  return NextResponse.json({ busyUntil: await readBusyUntil(me.orgId) });
}
