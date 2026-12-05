import { and, eq, inArray, isNotNull, isNull, or } from "drizzle-orm";
import { db, schema } from "@/db";

/**
 * Plan #254 (one Chrome per Merimen account on the worker computer). What a case line says while its account waits for its own
 * Chrome: "full" = every Chrome slot of the worker computer is in use by other accounts; "broken" = the worker computer cannot
 * open this account's Chrome now (it tries again by itself and the people who run it are told). Only the worker's own words in the
 * session row count, and only while the worker is alive (the row is written every pass): an old row of a stopped worker says nothing.
 */
export type ChromeWait = "full" | "broken";
export const FRESH_MS = 5 * 60_000;

export function chromeWaitOf(s: { status: string | null; detail: string | null; lastSeenAt: Date | null } | null | undefined, now = Date.now()): ChromeWait | null {
  if (!s || s.status !== "waiting_chrome" || !s.lastSeenAt || now - s.lastSeenAt.getTime() > FRESH_MS) return null;
  if (s.detail === "chrome_full") return "full";
  if (s.detail === "chrome_start_failed" || s.detail === "chrome_scripts_old") return "broken";
  return null;
}

/** The cases (of these, of one org) that wait for the account's Chrome, and why. A failed read shows nothing extra (never a wrong line). */
export async function chromeWaitIds(orgId: string, caseIds: string[]): Promise<Map<string, ChromeWait>> {
  const out = new Map<string, ChromeWait>();
  if (!caseIds.length) return out;
  try {
    const [s] = await db.select({ status: schema.workerSessions.status, detail: schema.workerSessions.detail, lastSeenAt: schema.workerSessions.lastSeenAt })
      .from(schema.workerSessions).where(eq(schema.workerSessions.orgId, orgId)).limit(1);
    const why = chromeWaitOf(s);
    if (!why) return out;
    // the jobs that need the Chrome now: a queued Phase A, or a queued Phase B whose photos are done (the line shows it only on a
    // case that has nothing for the user to do: a workshop Confirm or photos to name come first on the line)
    const rows = await db.selectDistinct({ caseId: schema.jobs.caseId }).from(schema.jobs)
      .innerJoin(schema.cases, eq(schema.cases.id, schema.jobs.caseId))
      .where(and(inArray(schema.jobs.caseId, caseIds), eq(schema.cases.orgId, orgId), eq(schema.jobs.state, "queued"),
        or(eq(schema.jobs.step, "phase_a"), and(eq(schema.jobs.step, "phase_b"), isNotNull(schema.cases.photosDoneAt))),
        isNull(schema.cases.deletedAt)));
    for (const r of rows) out.set(r.caseId, why);
    return out;
  } catch (e) {
    console.error("chrome wait read failed", e);
    return out;
  }
}
