import "server-only";
import { and, desc, eq, isNull } from "drizzle-orm";
import { db, schema } from "@/db";
import { snapshotText, WORDING_VERSION } from "./wording";

export type AuthRow = typeof schema.loginAuthorisations.$inferSelect;
/** What the pages need: no wording text, no user agent. */
export type AuthView = { id: string; firmName: string; signerName: string; signerPosition: string; agreedAt: string; revokedAt: string | null };

const view = (r: AuthRow): AuthView => ({ id: r.id, firmName: r.firmName, signerName: r.signerName, signerPosition: r.signerPosition, agreedAt: r.agreedAt.toISOString(), revokedAt: r.revokedAt?.toISOString() ?? null });

export async function activeAuthorisation(orgId: string): Promise<AuthView | null> {
  const [r] = await db.select().from(schema.loginAuthorisations).where(and(eq(schema.loginAuthorisations.orgId, orgId), isNull(schema.loginAuthorisations.revokedAt))).limit(1);
  return r ? view(r) : null;
}
export async function orgAuthorisations(orgId: string): Promise<AuthView[]> {
  const rows = await db.select().from(schema.loginAuthorisations).where(eq(schema.loginAuthorisations.orgId, orgId)).orderBy(desc(schema.loginAuthorisations.agreedAt)).limit(20);
  return rows.map(view);
}

/** Signs once. A second signing while one is active answers with the existing one (the unique index decides a race). */
export async function signAuthorisation(a: { orgId: string; userId: string; accountEmail: string; firmName: string; ssmNo: string | null; signerName: string; signerPosition: string; userAgent: string | null }): Promise<AuthView> {
  const existing = await activeAuthorisation(a.orgId);
  if (existing) return existing;
  const agreedAt = new Date();
  // the signed text is always the English wording (the PDF font cannot print Chinese); the page offers a translation to read beside it
  const text = snapshotText("en", a, agreedAt);
  const [r] = await db.insert(schema.loginAuthorisations).values({
    orgId: a.orgId, userId: a.userId, firmName: a.firmName, ssmNo: a.ssmNo, signerName: a.signerName, signerPosition: a.signerPosition,
    accountEmail: a.accountEmail, locale: "en", wordingVersion: WORDING_VERSION, wordingText: text, agreedAt, userAgent: a.userAgent?.slice(0, 300) ?? null,
  }).onConflictDoNothing().returning();
  if (r) {
    await db.insert(schema.auditLog).values({ orgId: a.orgId, userId: a.userId, action: "authorisation.sign", detail: WORDING_VERSION });
    return view(r);
  }
  const won = await activeAuthorisation(a.orgId); // lost the race to a parallel signing
  if (!won) throw new Error("authorisation not stored");
  return won;
}

/** The saved login was deleted: the authorisation ends. Signing again is needed before a new login is saved. */
export async function revokeAuthorisation(orgId: string, byUserId: string, reason = "login deleted"): Promise<void> {
  const r = await db.update(schema.loginAuthorisations).set({ revokedAt: new Date(), revokedBy: byUserId, revokeReason: reason })
    .where(and(eq(schema.loginAuthorisations.orgId, orgId), isNull(schema.loginAuthorisations.revokedAt))).returning({ id: schema.loginAuthorisations.id });
  if (r.length) await db.insert(schema.auditLog).values({ orgId, userId: byUserId, action: "authorisation.revoke", detail: reason });
}

export async function authorisationRow(id: string): Promise<AuthRow | null> {
  if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(id)) return null;
  const [r] = await db.select().from(schema.loginAuthorisations).where(eq(schema.loginAuthorisations.id, id)).limit(1);
  return r ?? null;
}
