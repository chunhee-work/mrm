import { and, eq, inArray, isNotNull, isNull, or } from "drizzle-orm";
import { db, schema } from "@/db";

/**
 * Plan #254 (one Chrome per Merimen account on the worker computer): when every Chrome slot of the worker computer is in use, a
 * case of another account waits for one. Its line then says so, instead of a plain "Waiting...". Only the session row's own words
 * count (the worker writes status waiting_chrome, detail chrome_full); nothing is guessed.
 */
export const chromeFull = (s: { status: string | null; detail: string | null } | null | undefined) =>
  !!s && s.status === "waiting_chrome" && s.detail === "chrome_full";

/** The ids (of these cases of one org) that wait for a free Chrome. A failed read shows nothing extra (never a wrong line). */
export async function chromeWaitIds(orgId: string, caseIds: string[]): Promise<Set<string>> {
  if (!caseIds.length) return new Set();
  try {
    const [s] = await db.select({ status: schema.workerSessions.status, detail: schema.workerSessions.detail })
      .from(schema.workerSessions).where(eq(schema.workerSessions.orgId, orgId)).limit(1);
    if (!chromeFull(s)) return new Set();
    const rows = await db.selectDistinct({ caseId: schema.jobs.caseId }).from(schema.jobs)
      .innerJoin(schema.cases, eq(schema.cases.id, schema.jobs.caseId))
      .where(and(inArray(schema.jobs.caseId, caseIds), eq(schema.cases.orgId, orgId), eq(schema.jobs.state, "queued"),
        or(eq(schema.jobs.step, "phase_a"), and(eq(schema.jobs.step, "phase_b"), isNotNull(schema.cases.photosDoneAt))),
        isNull(schema.cases.deletedAt)));
    return new Set(rows.map((r) => r.caseId));
  } catch (e) {
    console.error("chrome wait read failed", e);
    return new Set();
  }
}
