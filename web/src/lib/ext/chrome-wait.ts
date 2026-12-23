import { and, desc, eq, inArray, ne, sql } from "drizzle-orm";
import { db, schema } from "@/db";
import { workerOnline } from "./worker-store";

/**
 * Plan #254 (one Chrome per Merimen account on the worker computer). What a case line says while its account waits for its own
 * Chrome: "full" = every Chrome slot of the worker computer is in use by other accounts; "broken" = the worker computer cannot
 * open this account's Chrome now, none is set up for it, it holds another account's login, or the worker's own login after a logout has
 * not worked for ten minutes (the worker tries again by itself and the people who run it are told). Only the worker's own words count:
 * those in the session row, and only while the worker is alive (an old row of a stopped worker says nothing), and for a login that was
 * not accepted yet those of its check (checkWaitOf).
 * "car" = another case of the same car goes first, in another account or in this one.
 */
export type ChromeWait = "full" | "broken" | "car";

/** Plan #254 invariant 8: the worker's own rule (worker/autopilot_worker/jobs.py SAME_CAR, a test keeps the two the same), with
 * `c` the case: another org has the same car under way or first in line, so this case's Merimen steps wait. */
export const SAME_CAR_SQL =
  "EXISTS ( SELECT 1 FROM cases cq WHERE cq.org_id <> c.org_id AND cq.deleted_at IS NULL AND cq.status <> 'done' AND (cq.status <> 'failed' OR (CASE WHEN cq.status IN ('pending_doc', 'uploaded', 'reading') AND cq.merimen_caseid IS NULL THEN NULL ELSE coalesce((SELECT min(js_cq.created_at) FROM jobs js_cq WHERE js_cq.case_id = cq.id AND js_cq.step IN ('phase_a', 'phase_b') AND (js_cq.state IN ('running', 'done', 'failed') OR js_cq.attempts > 0) AND (cq.merimen_caseid IS NOT NULL OR js_cq.created_at > greatest((SELECT max(ji_cq.created_at) FROM jobs ji_cq WHERE ji_cq.case_id = cq.id AND ji_cq.step = 'intake'), (SELECT max(er_cq.at) FROM case_events er_cq WHERE er_cq.case_id = cq.id AND er_cq.step = 'read_docs' AND er_cq.message = 'Reading documents'), '-infinity'::timestamptz))), CASE WHEN cq.merimen_caseid IS NOT NULL THEN cq.created_at END) END) IS NOT NULL) AND regexp_replace(upper(cq.plate), '[^A-Z0-9]', '', 'g') <> '' AND regexp_replace(upper(cq.plate), '[^A-Z0-9]', '', 'g') = regexp_replace(upper(c.plate), '[^A-Z0-9]', '', 'g') AND (EXISTS (SELECT 1 FROM jobs jr WHERE jr.case_id = cq.id AND jr.state = 'running' AND jr.step IN ('phase_a', 'phase_b')) OR ((CASE WHEN cq.status IN ('pending_doc', 'uploaded', 'reading') AND cq.merimen_caseid IS NULL THEN NULL ELSE coalesce((SELECT min(js_cq.created_at) FROM jobs js_cq WHERE js_cq.case_id = cq.id AND js_cq.step IN ('phase_a', 'phase_b') AND (js_cq.state IN ('running', 'done', 'failed') OR js_cq.attempts > 0) AND (cq.merimen_caseid IS NOT NULL OR js_cq.created_at > greatest((SELECT max(ji_cq.created_at) FROM jobs ji_cq WHERE ji_cq.case_id = cq.id AND ji_cq.step = 'intake'), (SELECT max(er_cq.at) FROM case_events er_cq WHERE er_cq.case_id = cq.id AND er_cq.step = 'read_docs' AND er_cq.message = 'Reading documents'), '-infinity'::timestamptz))), CASE WHEN cq.merimen_caseid IS NOT NULL THEN cq.created_at END) END) IS NOT NULL AND (CASE WHEN c.status IN ('pending_doc', 'uploaded', 'reading') AND c.merimen_caseid IS NULL THEN NULL ELSE coalesce((SELECT min(js_c.created_at) FROM jobs js_c WHERE js_c.case_id = c.id AND js_c.step IN ('phase_a', 'phase_b') AND (js_c.state IN ('running', 'done', 'failed') OR js_c.attempts > 0) AND (c.merimen_caseid IS NOT NULL OR js_c.created_at > greatest((SELECT max(ji_c.created_at) FROM jobs ji_c WHERE ji_c.case_id = c.id AND ji_c.step = 'intake'), (SELECT max(er_c.at) FROM case_events er_c WHERE er_c.case_id = c.id AND er_c.step = 'read_docs' AND er_c.message = 'Reading documents'), '-infinity'::timestamptz))), CASE WHEN c.merimen_caseid IS NOT NULL THEN c.created_at END) END) IS NULL) OR (((CASE WHEN cq.status IN ('pending_doc', 'uploaded', 'reading') AND cq.merimen_caseid IS NULL THEN NULL ELSE coalesce((SELECT min(js_cq.created_at) FROM jobs js_cq WHERE js_cq.case_id = cq.id AND js_cq.step IN ('phase_a', 'phase_b') AND (js_cq.state IN ('running', 'done', 'failed') OR js_cq.attempts > 0) AND (cq.merimen_caseid IS NOT NULL OR js_cq.created_at > greatest((SELECT max(ji_cq.created_at) FROM jobs ji_cq WHERE ji_cq.case_id = cq.id AND ji_cq.step = 'intake'), (SELECT max(er_cq.at) FROM case_events er_cq WHERE er_cq.case_id = cq.id AND er_cq.step = 'read_docs' AND er_cq.message = 'Reading documents'), '-infinity'::timestamptz))), CASE WHEN cq.merimen_caseid IS NOT NULL THEN cq.created_at END) END), cq.id) < ((CASE WHEN c.status IN ('pending_doc', 'uploaded', 'reading') AND c.merimen_caseid IS NULL THEN NULL ELSE coalesce((SELECT min(js_c.created_at) FROM jobs js_c WHERE js_c.case_id = c.id AND js_c.step IN ('phase_a', 'phase_b') AND (js_c.state IN ('running', 'done', 'failed') OR js_c.attempts > 0) AND (c.merimen_caseid IS NOT NULL OR js_c.created_at > greatest((SELECT max(ji_c.created_at) FROM jobs ji_c WHERE ji_c.case_id = c.id AND ji_c.step = 'intake'), (SELECT max(er_c.at) FROM case_events er_c WHERE er_c.case_id = c.id AND er_c.step = 'read_docs' AND er_c.message = 'Reading documents'), '-infinity'::timestamptz))), CASE WHEN c.merimen_caseid IS NOT NULL THEN c.created_at END) END), c.id)) OR ((CASE WHEN cq.status IN ('pending_doc', 'uploaded', 'reading') AND cq.merimen_caseid IS NULL THEN NULL ELSE coalesce((SELECT min(js_cq.created_at) FROM jobs js_cq WHERE js_cq.case_id = cq.id AND js_cq.step IN ('phase_a', 'phase_b') AND (js_cq.state IN ('running', 'done', 'failed') OR js_cq.attempts > 0) AND (cq.merimen_caseid IS NOT NULL OR js_cq.created_at > greatest((SELECT max(ji_cq.created_at) FROM jobs ji_cq WHERE ji_cq.case_id = cq.id AND ji_cq.step = 'intake'), (SELECT max(er_cq.at) FROM case_events er_cq WHERE er_cq.case_id = cq.id AND er_cq.step = 'read_docs' AND er_cq.message = 'Reading documents'), '-infinity'::timestamptz))), CASE WHEN cq.merimen_caseid IS NOT NULL THEN cq.created_at END) END) IS NULL AND (CASE WHEN c.status IN ('pending_doc', 'uploaded', 'reading') AND c.merimen_caseid IS NULL THEN NULL ELSE coalesce((SELECT min(js_c.created_at) FROM jobs js_c WHERE js_c.case_id = c.id AND js_c.step IN ('phase_a', 'phase_b') AND (js_c.state IN ('running', 'done', 'failed') OR js_c.attempts > 0) AND (c.merimen_caseid IS NOT NULL OR js_c.created_at > greatest((SELECT max(ji_c.created_at) FROM jobs ji_c WHERE ji_c.case_id = c.id AND ji_c.step = 'intake'), (SELECT max(er_c.at) FROM case_events er_c WHERE er_c.case_id = c.id AND er_c.step = 'read_docs' AND er_c.message = 'Reading documents'), '-infinity'::timestamptz))), CASE WHEN c.merimen_caseid IS NOT NULL THEN c.created_at END) END) IS NULL AND (cq.created_at, cq.id) < (c.created_at, c.id) AND EXISTS (SELECT 1 FROM jobs jq WHERE jq.case_id = cq.id AND jq.state = 'queued' AND jq.step IN ('phase_a', 'phase_b')) AND EXISTS (SELECT 1 FROM merimen_credentials mq WHERE mq.org_id = cq.org_id AND mq.verify_state = 'ok' AND NOT mq.blocked) AND EXISTS (SELECT 1 FROM ext_org_settings gq WHERE gq.org_id = cq.org_id AND gq.enabled AND btrim(coalesce(gq.consent_reference, '')) <> '') AND EXISTS (SELECT 1 FROM ext_consents kq WHERE kq.org_id = cq.org_id) AND NOT EXISTS (SELECT 1 FROM worker_sessions sq WHERE sq.org_id = cq.org_id AND sq.status = 'stopped') AND NOT EXISTS (SELECT 1 FROM worker_sessions sx WHERE sx.org_id = cq.org_id AND sx.detail IN ('shared_chrome', 'no_account', 'chrome_start_failed', 'login_fails')) AND ( cq.merimen_caseid IS NOT NULL OR EXISTS ( SELECT 1 FROM merimen_case_workshop cw WHERE cw.case_id = cq.id AND ( (cw.locked_at IS NOT NULL AND (cw.locked_name IS NOT NULL OR EXISTS (SELECT 1 FROM merimen_workshops w WHERE w.org_id = cq.org_id AND w.slot = cw.slot))) OR (cw.confirmed_at IS NOT NULL AND EXISTS (SELECT 1 FROM merimen_workshops w WHERE w.org_id = cq.org_id AND w.slot = cw.slot)) ) ) OR ( (SELECT count(*) FROM merimen_workshops w WHERE w.org_id = cq.org_id) < 2 AND ( NOT EXISTS (SELECT 1 FROM merimen_workshops w WHERE w.org_id = cq.org_id) OR EXISTS ( SELECT 1 FROM merimen_workshops w WHERE w.org_id = cq.org_id AND w.slot = COALESCE((SELECT cw.slot FROM merimen_case_workshop cw WHERE cw.case_id = cq.id), 1) ) ) ) ))))";
/** A row this young needs no other proof that its worker is alive. An older one is still the worker's last word: a worker that nothing rings writes the
 * rows only when it looks at the work that waits, up to two hours apart (doorbell.py WAITING), so there its heartbeat is asked. */
export const FRESH_MS = 5 * 60_000;

function rowsOf(res: unknown): Record<string, unknown>[] {
  const r = res as { rows?: Record<string, unknown>[] } | Record<string, unknown>[];
  return Array.isArray(r) ? r : (r.rows ?? []);
}

export function chromeWaitOf(s: { status: string | null; detail: string | null; lastSeenAt: Date | null } | null | undefined, now = Date.now(), alive = false): ChromeWait | null {
  if (!s || s.status !== "waiting_chrome" || !s.lastSeenAt || (!alive && now - s.lastSeenAt.getTime() > FRESH_MS)) return null;
  if (s.detail === "chrome_full") return "full";
  if (s.detail === "chrome_start_failed" || s.detail === "chrome_scripts_old" || s.detail === "no_account" || s.detail === "shared_chrome" || s.detail === "login_fails") return "broken";
  return null;
}

/** The worker's audit line of a login check that it put back without typing: this and the reason, once per reason (store.py finish_verify). */
const PUT_BACK = "login_released_";
/** The worker files a Chrome that is missing or silent after this long (loop.py SHARED_MAIL_AFTER, a test keeps the two the same). */
export const FILED_AFTER_MS = 10 * 60_000;

/**
 * The same for a firm whose saved login was not accepted yet. It has no session row, or one that says nothing of its Chrome, and its cases wait
 * for the check of that login. `lines` = what the audit table has about the login, newest first. A check that has been put back for ten
 * minutes waits for the people who run the worker computer, whatever the reason; a Chrome that is starting, or a step of the firm that
 * still runs in it, ends by itself.
 */
export function checkWaitOf(lines: { action: string; at: Date }[], now = Date.now()): ChromeWait | null {
  const end = lines.findIndex((l) => !l.action.startsWith(PUT_BACK));
  const waits = end < 0 ? lines : lines.slice(0, end);
  if (!waits.length) return null;
  const why = waits[0].action.slice(PUT_BACK.length);
  if (why === "chrome_full") return "full";
  if (why === "chrome_starting" || why === "steps_running") return null;
  return now - waits[waits.length - 1].at.getTime() >= FILED_AFTER_MS ? "broken" : null;
}

/** What the audit table has about a saved login that waits for its check now, newest first. `login_typing` stands before every check that reaches a page, so it says nothing. */
async function checkLines(orgId: string) {
  const a = schema.merimenCredAudit, m = schema.merimenCredentials;
  return db.select({ action: a.action, at: a.at }).from(a).innerJoin(m, eq(m.orgId, a.orgId))
    .where(and(eq(a.orgId, orgId), inArray(m.verifyState, ["queued", "checking"]), sql`(${a.action} = 'save_consent' OR left(${a.action}, 6) = 'login_')`, ne(a.action, "login_typing")))
    .orderBy(desc(a.id)).limit(20);
}

/** The worker's line for a case that waits for another case of its plate in the same account (loop.py WAIT_PLATE, WAIT_PLATE_BUSY; a test keeps the words the same). It is written again when something newer stands above it. */
export const PLATE_WAITS = "Waiting: another case of plate %";

/** The cases (of these, of one org) that wait for the account's Chrome or for another case of their car, and why. A failed read shows nothing extra (never a wrong line). */
export async function chromeWaitIds(orgId: string, caseIds: string[], online: () => Promise<boolean> = workerOnline): Promise<Map<string, ChromeWait>> {
  const out = new Map<string, ChromeWait>();
  if (!caseIds.length) return out;
  try {
    // what waits: a queued Phase A, or a queued Phase B whose photos are done (a Phase B before 完成 waits for its own user; the line
    // of a case shows it only when the case has nothing for the user to do)
    const ids = sql.join(caseIds.map((x) => sql`${x}`), sql`, `);
    const queued = sql`c.id IN (${ids}) AND c.org_id = ${orgId} AND c.deleted_at IS NULL AND j.state = 'queued' AND (j.step = 'phase_a' OR (j.step = 'phase_b' AND c.photos_done_at IS NOT NULL))`;
    const waiting = rowsOf(await db.execute(sql`SELECT DISTINCT c.id, (SELECT e.message FROM case_events e WHERE e.case_id = c.id ORDER BY e.id DESC LIMIT 1) LIKE ${PLATE_WAITS} AS plate
        FROM cases c JOIN jobs j ON j.case_id = c.id WHERE ${queued}`));
    if (!waiting.length) return out;
    // another case of the same plate goes first: said also while the worker sleeps (nothing wakes it before that case is finished)
    for (const r of waiting) if (r.plate) out.set(String(r.id), "car");
    const [[s], check] = await Promise.all([
      db.select({ status: schema.workerSessions.status, detail: schema.workerSessions.detail, lastSeenAt: schema.workerSessions.lastSeenAt })
        .from(schema.workerSessions).where(eq(schema.workerSessions.orgId, orgId)).limit(1),
      checkLines(orgId),
    ]);
    // the heartbeat behind an old row, asked at most once and only when a line depends on it
    let asked: Promise<boolean> | null = null;
    const alive = async () => !!s?.lastSeenAt && (Date.now() - s.lastSeenAt.getTime() <= FRESH_MS || (await (asked ??= online())));
    // the same car in another org (the worker's claim rule, same SQL)
    const car = s?.lastSeenAt ? rowsOf(await db.execute(sql`SELECT DISTINCT c.id FROM cases c JOIN jobs j ON j.case_id = c.id WHERE ${queued} AND ${sql.raw(SAME_CAR_SQL)}`)) : [];
    if (car.length && (await alive())) for (const r of car) out.set(String(r.id), "car");
    const why = (s?.status === "waiting_chrome" ? chromeWaitOf(s, Date.now(), await alive()) : null) ?? checkWaitOf(check);
    if (why) for (const r of waiting) if (!out.has(String(r.id))) out.set(String(r.id), why);
    return out;
  } catch (e) {
    console.error("chrome wait read failed", e);
    return out;
  }
}
