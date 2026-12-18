import { and, eq, inArray, isNotNull, isNull, or, sql } from "drizzle-orm";
import { db, schema } from "@/db";

/**
 * Plan #254 (one Chrome per Merimen account on the worker computer). What a case line says while its account waits for its own
 * Chrome: "full" = every Chrome slot of the worker computer is in use by other accounts; "broken" = the worker computer cannot
 * open this account's Chrome now (it tries again by itself and the people who run it are told). Only the worker's own words in the
 * session row count, and only while the worker is alive (the row is written every pass): an old row of a stopped worker says nothing.
 */
export type ChromeWait = "full" | "broken" | "car";

/** Plan #254 invariant 8: the worker's own rule (worker/autopilot_worker/jobs.py SAME_CAR, a test keeps the two the same), with
 * `c` the case: another org has the same car under way or first in line, so this case's Merimen steps wait. */
export const SAME_CAR_SQL =
  "EXISTS ( SELECT 1 FROM cases cq WHERE cq.org_id <> c.org_id AND cq.deleted_at IS NULL AND cq.status <> 'done' AND (cq.status <> 'failed' OR (CASE WHEN cq.status IN ('pending_doc', 'uploaded', 'reading') AND cq.merimen_caseid IS NULL THEN NULL ELSE coalesce((SELECT min(js_cq.created_at) FROM jobs js_cq WHERE js_cq.case_id = cq.id AND js_cq.step IN ('phase_a', 'phase_b') AND (js_cq.state IN ('running', 'done', 'failed') OR js_cq.attempts > 0) AND (cq.merimen_caseid IS NOT NULL OR js_cq.created_at > greatest((SELECT max(ji_cq.created_at) FROM jobs ji_cq WHERE ji_cq.case_id = cq.id AND ji_cq.step = 'intake'), (SELECT max(er_cq.at) FROM case_events er_cq WHERE er_cq.case_id = cq.id AND er_cq.step = 'read_docs' AND er_cq.message = 'Reading documents'), '-infinity'::timestamptz))), CASE WHEN cq.merimen_caseid IS NOT NULL THEN cq.created_at END) END) IS NOT NULL) AND regexp_replace(upper(cq.plate), '[^A-Z0-9]', '', 'g') <> '' AND regexp_replace(upper(cq.plate), '[^A-Z0-9]', '', 'g') = regexp_replace(upper(c.plate), '[^A-Z0-9]', '', 'g') AND (EXISTS (SELECT 1 FROM jobs jr WHERE jr.case_id = cq.id AND jr.state = 'running' AND jr.step IN ('phase_a', 'phase_b')) OR ((CASE WHEN cq.status IN ('pending_doc', 'uploaded', 'reading') AND cq.merimen_caseid IS NULL THEN NULL ELSE coalesce((SELECT min(js_cq.created_at) FROM jobs js_cq WHERE js_cq.case_id = cq.id AND js_cq.step IN ('phase_a', 'phase_b') AND (js_cq.state IN ('running', 'done', 'failed') OR js_cq.attempts > 0) AND (cq.merimen_caseid IS NOT NULL OR js_cq.created_at > greatest((SELECT max(ji_cq.created_at) FROM jobs ji_cq WHERE ji_cq.case_id = cq.id AND ji_cq.step = 'intake'), (SELECT max(er_cq.at) FROM case_events er_cq WHERE er_cq.case_id = cq.id AND er_cq.step = 'read_docs' AND er_cq.message = 'Reading documents'), '-infinity'::timestamptz))), CASE WHEN cq.merimen_caseid IS NOT NULL THEN cq.created_at END) END) IS NOT NULL AND (CASE WHEN c.status IN ('pending_doc', 'uploaded', 'reading') AND c.merimen_caseid IS NULL THEN NULL ELSE coalesce((SELECT min(js_c.created_at) FROM jobs js_c WHERE js_c.case_id = c.id AND js_c.step IN ('phase_a', 'phase_b') AND (js_c.state IN ('running', 'done', 'failed') OR js_c.attempts > 0) AND (c.merimen_caseid IS NOT NULL OR js_c.created_at > greatest((SELECT max(ji_c.created_at) FROM jobs ji_c WHERE ji_c.case_id = c.id AND ji_c.step = 'intake'), (SELECT max(er_c.at) FROM case_events er_c WHERE er_c.case_id = c.id AND er_c.step = 'read_docs' AND er_c.message = 'Reading documents'), '-infinity'::timestamptz))), CASE WHEN c.merimen_caseid IS NOT NULL THEN c.created_at END) END) IS NULL) OR (((CASE WHEN cq.status IN ('pending_doc', 'uploaded', 'reading') AND cq.merimen_caseid IS NULL THEN NULL ELSE coalesce((SELECT min(js_cq.created_at) FROM jobs js_cq WHERE js_cq.case_id = cq.id AND js_cq.step IN ('phase_a', 'phase_b') AND (js_cq.state IN ('running', 'done', 'failed') OR js_cq.attempts > 0) AND (cq.merimen_caseid IS NOT NULL OR js_cq.created_at > greatest((SELECT max(ji_cq.created_at) FROM jobs ji_cq WHERE ji_cq.case_id = cq.id AND ji_cq.step = 'intake'), (SELECT max(er_cq.at) FROM case_events er_cq WHERE er_cq.case_id = cq.id AND er_cq.step = 'read_docs' AND er_cq.message = 'Reading documents'), '-infinity'::timestamptz))), CASE WHEN cq.merimen_caseid IS NOT NULL THEN cq.created_at END) END), cq.id) < ((CASE WHEN c.status IN ('pending_doc', 'uploaded', 'reading') AND c.merimen_caseid IS NULL THEN NULL ELSE coalesce((SELECT min(js_c.created_at) FROM jobs js_c WHERE js_c.case_id = c.id AND js_c.step IN ('phase_a', 'phase_b') AND (js_c.state IN ('running', 'done', 'failed') OR js_c.attempts > 0) AND (c.merimen_caseid IS NOT NULL OR js_c.created_at > greatest((SELECT max(ji_c.created_at) FROM jobs ji_c WHERE ji_c.case_id = c.id AND ji_c.step = 'intake'), (SELECT max(er_c.at) FROM case_events er_c WHERE er_c.case_id = c.id AND er_c.step = 'read_docs' AND er_c.message = 'Reading documents'), '-infinity'::timestamptz))), CASE WHEN c.merimen_caseid IS NOT NULL THEN c.created_at END) END), c.id)) OR ((CASE WHEN cq.status IN ('pending_doc', 'uploaded', 'reading') AND cq.merimen_caseid IS NULL THEN NULL ELSE coalesce((SELECT min(js_cq.created_at) FROM jobs js_cq WHERE js_cq.case_id = cq.id AND js_cq.step IN ('phase_a', 'phase_b') AND (js_cq.state IN ('running', 'done', 'failed') OR js_cq.attempts > 0) AND (cq.merimen_caseid IS NOT NULL OR js_cq.created_at > greatest((SELECT max(ji_cq.created_at) FROM jobs ji_cq WHERE ji_cq.case_id = cq.id AND ji_cq.step = 'intake'), (SELECT max(er_cq.at) FROM case_events er_cq WHERE er_cq.case_id = cq.id AND er_cq.step = 'read_docs' AND er_cq.message = 'Reading documents'), '-infinity'::timestamptz))), CASE WHEN cq.merimen_caseid IS NOT NULL THEN cq.created_at END) END) IS NULL AND (CASE WHEN c.status IN ('pending_doc', 'uploaded', 'reading') AND c.merimen_caseid IS NULL THEN NULL ELSE coalesce((SELECT min(js_c.created_at) FROM jobs js_c WHERE js_c.case_id = c.id AND js_c.step IN ('phase_a', 'phase_b') AND (js_c.state IN ('running', 'done', 'failed') OR js_c.attempts > 0) AND (c.merimen_caseid IS NOT NULL OR js_c.created_at > greatest((SELECT max(ji_c.created_at) FROM jobs ji_c WHERE ji_c.case_id = c.id AND ji_c.step = 'intake'), (SELECT max(er_c.at) FROM case_events er_c WHERE er_c.case_id = c.id AND er_c.step = 'read_docs' AND er_c.message = 'Reading documents'), '-infinity'::timestamptz))), CASE WHEN c.merimen_caseid IS NOT NULL THEN c.created_at END) END) IS NULL AND (cq.created_at, cq.id) < (c.created_at, c.id) AND EXISTS (SELECT 1 FROM jobs jq WHERE jq.case_id = cq.id AND jq.state = 'queued' AND jq.step IN ('phase_a', 'phase_b')) AND EXISTS (SELECT 1 FROM merimen_credentials mq WHERE mq.org_id = cq.org_id AND mq.verify_state = 'ok' AND NOT mq.blocked) AND EXISTS (SELECT 1 FROM ext_org_settings gq WHERE gq.org_id = cq.org_id AND gq.enabled AND btrim(coalesce(gq.consent_reference, '')) <> '') AND EXISTS (SELECT 1 FROM ext_consents kq WHERE kq.org_id = cq.org_id) AND NOT EXISTS (SELECT 1 FROM worker_sessions sq WHERE sq.org_id = cq.org_id AND sq.status = 'stopped') AND NOT EXISTS (SELECT 1 FROM worker_sessions sx WHERE sx.org_id = cq.org_id AND sx.detail IN ('shared_chrome', 'no_account')) AND ( cq.merimen_caseid IS NOT NULL OR EXISTS ( SELECT 1 FROM merimen_case_workshop cw WHERE cw.case_id = cq.id AND ( (cw.locked_at IS NOT NULL AND (cw.locked_name IS NOT NULL OR EXISTS (SELECT 1 FROM merimen_workshops w WHERE w.org_id = cq.org_id AND w.slot = cw.slot))) OR (cw.confirmed_at IS NOT NULL AND EXISTS (SELECT 1 FROM merimen_workshops w WHERE w.org_id = cq.org_id AND w.slot = cw.slot)) ) ) OR ( (SELECT count(*) FROM merimen_workshops w WHERE w.org_id = cq.org_id) < 2 AND ( NOT EXISTS (SELECT 1 FROM merimen_workshops w WHERE w.org_id = cq.org_id) OR EXISTS ( SELECT 1 FROM merimen_workshops w WHERE w.org_id = cq.org_id AND w.slot = COALESCE((SELECT cw.slot FROM merimen_case_workshop cw WHERE cw.case_id = cq.id), 1) ) ) ) ))))";
export const FRESH_MS = 5 * 60_000;

function rowsOf(res: unknown): Record<string, unknown>[] {
  const r = res as { rows?: Record<string, unknown>[] } | Record<string, unknown>[];
  return Array.isArray(r) ? r : (r.rows ?? []);
}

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
    // only while the worker is alive (its row is written every pass): an old row of a stopped worker says nothing
    if (!s?.lastSeenAt || Date.now() - s.lastSeenAt.getTime() > FRESH_MS) return out;
    // the same car in another org: a queued Phase A, or a Phase B whose photos are done, waits for it (the worker's claim rule, same SQL;
    // a Phase B before 完成 waits for its own user, not for the car)
    const ids = sql.join(caseIds.map((x) => sql`${x}`), sql`, `);
    for (const r of rowsOf(await db.execute(sql`SELECT DISTINCT c.id FROM cases c JOIN jobs j ON j.case_id = c.id
        WHERE c.id IN (${ids}) AND c.org_id = ${orgId} AND c.deleted_at IS NULL AND j.state = 'queued'
          AND (j.step = 'phase_a' OR (j.step = 'phase_b' AND c.photos_done_at IS NOT NULL)) AND ${sql.raw(SAME_CAR_SQL)}`))) out.set(String(r.id), "car");
    const why = chromeWaitOf(s);
    if (!why) return out;
    // the jobs that need the Chrome now: a queued Phase A, or a queued Phase B whose photos are done (the line shows it only on a
    // case that has nothing for the user to do: a workshop Confirm or photos to name come first on the line)
    const rows = await db.selectDistinct({ caseId: schema.jobs.caseId }).from(schema.jobs)
      .innerJoin(schema.cases, eq(schema.cases.id, schema.jobs.caseId))
      .where(and(inArray(schema.jobs.caseId, caseIds), eq(schema.cases.orgId, orgId), eq(schema.jobs.state, "queued"),
        or(eq(schema.jobs.step, "phase_a"), and(eq(schema.jobs.step, "phase_b"), isNotNull(schema.cases.photosDoneAt))),
        isNull(schema.cases.deletedAt)));
    for (const r of rows) if (!out.has(r.caseId)) out.set(r.caseId, why);
    return out;
  } catch (e) {
    console.error("chrome wait read failed", e);
    return out;
  }
}
