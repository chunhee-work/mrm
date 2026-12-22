import "server-only";
import { sql } from "drizzle-orm";
import { db, schema } from "@/db";
import { classifyStop, STOP_LINE, type Stop } from "./case-stop";

const rowsOf = <T,>(r: unknown) => (Array.isArray(r) ? r : (r as { rows?: unknown[] }).rows ?? []) as T[];
const PHASES = sql`('phase_a', 'phase_b', 'checks')`;

/**
 * SQL: the case (`c`) is stopped. Its newest Merimen job failed and nothing is queued or running for it, so nothing will move
 * until somebody acts. Left out, because the case then goes on by itself or waits for something the page already asks for:
 * a missing document (status pending_doc), a Phase A that stopped only on its photos (Phase B mends them after 完成: the worker's
 * followup_steps), a Phase A that stopped for a document which was read again since (the worker queues a new Phase A on its next pass), and a Phase B whose 完成 was pressed again since (a new one is queued on the worker's next pass).
 */
const stoppedSql = sql`c.deleted_at IS NULL AND c.status IN ('phase_a', 'phase_b', 'waiting_user', 'checking') AND j.state = 'failed'
  AND NOT EXISTS (SELECT 1 FROM jobs o WHERE o.case_id = c.id AND o.state IN ('queued', 'running', 'paused') AND o.step IN ('intake', 'phase_a', 'phase_b', 'checks'))
  AND (j.step <> 'phase_b' OR (c.photos_done_at IS NOT NULL AND c.photos_done_at <= j.created_at))
  AND NOT (j.step = 'phase_a' AND COALESCE(c.error, '') LIKE 'photos%')
  AND NOT (j.step = 'phase_a' AND c.status = 'phase_a' AND EXISTS (SELECT 1 FROM jobs i WHERE i.case_id = c.id AND i.step = 'intake' AND i.created_at > j.created_at))`;
const newestJob = sql`JOIN LATERAL (SELECT k.id, k.step, k.state, k.created_at FROM jobs k WHERE k.case_id = c.id AND k.step IN ${PHASES} ORDER BY k.id DESC LIMIT 1) j ON true`;

// review r19: a photo-model crash after a Phase A stop never takes that stop's place (its line is not the Merimen step's stop)
type Row = { id: string; step: Stop["step"]; message: string | null; slot: number | null };

/** The stop of each of these cases that has one (the first page shows it on the case's line). */
export async function stopsOf(ids: string[]): Promise<Map<string, Stop>> {
  if (!ids.length) return new Map();
  const r = await db.execute(sql`SELECT c.id, j.step,
      (SELECT e.message || CASE WHEN e.message ~ '^Phase [AB] stopped\\.$' THEN ' ' || COALESCE((SELECT n.message FROM case_events n WHERE n.case_id = c.id AND n.id > e.id ORDER BY n.id LIMIT 1), '') ELSE '' END FROM case_events e WHERE e.case_id = c.id AND e.at >= j.created_at AND e.message ~ ${STOP_LINE} AND e.step IS DISTINCT FROM 'photo_model'\n        AND e.id > COALESCE((SELECT max(a.id) FROM case_events a WHERE a.case_id = c.id AND a.message LIKE ${AGAIN_LINE + "%"}), 0) ORDER BY e.id DESC LIMIT 1) AS message,
      (SELECT cw.slot FROM merimen_case_workshop cw WHERE cw.case_id = c.id LIMIT 1) AS slot
    FROM cases c ${newestJob}
    WHERE c.id IN (${sql.join(ids.map((id) => sql`${id}`), sql`, `)}) AND ${stoppedSql}`);
  return new Map(rowsOf<Row>(r).map((x) => { const st = classifyStop(x.message, x.step); return [x.id, st.kind === "workshop" && x.slot ? { ...st, slot: Number(x.slot) } : st]; }));
}

const AGAIN_FROM = 3; // failed tries before the line says so: the first two waits are 30 s and 2 min (worker jobs.py BACKOFF)
/**
 * The cases whose Merimen step failed on our side a few times and starts again later by itself (the worker waits longer after each try):
 * the line then says "Trying again by itself", not "Working..." for hours. jobs.attempts counts the tries that began. A Phase B before 完成
 * waits for its user, not for its next try.
 */
export async function tryingAgain(ids: string[]): Promise<Set<string>> {
  if (!ids.length) return new Set();
  const r = await db.execute(sql`SELECT DISTINCT c.id FROM cases c JOIN jobs j ON j.case_id = c.id
    WHERE c.id IN (${sql.join(ids.map((id) => sql`${id}`), sql`, `)}) AND c.deleted_at IS NULL AND j.state = 'queued' AND j.attempts >= ${AGAIN_FROM} AND j.not_before > now()
      AND (j.step = 'phase_a' OR (j.step = 'phase_b' AND c.photos_done_at IS NOT NULL))`);
  return new Set(rowsOf<{ id: string }>(r).map((x) => x.id));
}

export const AGAIN_LINE = "Trying again"; // the timeline line of a retry (case-text.ts shows it); also what the hourly limit counts
const AGAIN_PER_HOUR = 4;

/**
 * Runs a stopped case's step again: the job that stopped goes back to the queue, only while the case is still stopped
 * (one statement on one row, so two presses or a press and a Details save queue it once). The worker takes it like any other job; every
 * script skips what Merimen already has, and a made case is never made again.
 * `kinds`: only stops of these kinds (the Details save retries what the details mend). -> "queued" | "not_stopped" | "too_many".
 */
export async function retryStopped(caseId: string, orgId: string, userId: string, kinds?: Stop["kind"][]): Promise<"queued" | "not_stopped" | "too_many" | "no_retry"> {
  const stop = (await stopsOf([caseId])).get(caseId);
  if (!stop) return "not_stopped";
  if (kinds ? !kinds.includes(stop.kind) : !stop.retry) return "no_retry";
  const n = rowsOf<{ n: number }>(await db.execute(sql`SELECT count(*)::int AS n FROM case_events WHERE case_id = ${caseId} AND message LIKE ${AGAIN_LINE + "%"} AND at > now() - interval '1 hour'`))[0]?.n ?? 99;
  if (Number(n) >= AGAIN_PER_HOUR) return "too_many";
  // One statement: the SAME job goes back to the queue (worker playbook 06: "queue the SAME job again (not a new one)"; attempts = 1
  // so the next run is not a first run and keeps its strict checks), only while the case is still stopped. Of two presses at the
  // same moment the second waits, sees the job is no longer failed, and changes nothing: so the two changes below, which hang on
  // that row, happen once too, and never after the worker has taken the job.
  //  - Phase A, case not made in Merimen yet: the workshop name the worker fixed for the case is read again, so a name corrected
  //    on the Details page is the one the new run looks up. The slot stays, and counts as confirmed (the worker already started
  //    the case on it), so the new run is not held back for a Confirm.
  //  - the case's status goes where the worker takes that step from, and where the first page shows it as working (a Phase A
  //    always back to phase_a, as on its first run: a Done pressed while it waits must not move the case past it).
  //  - the "Trying again" line of the timeline, in the same statement: a stop written right after it is always newer.
  const again = kinds ? `${AGAIN_LINE}: the details were corrected` : AGAIN_LINE;
  const made = rowsOf<{ id: number }>(await db.execute(sql`WITH q AS (
      UPDATE jobs j SET state = 'queued', attempts = 1, locked_by = NULL, locked_at = NULL, not_before = now()
      FROM cases c WHERE c.id = j.case_id AND c.id = ${caseId} AND c.org_id = ${orgId}
        AND j.id = (SELECT k.id FROM jobs k WHERE k.case_id = c.id AND k.step IN ${PHASES} ORDER BY k.id DESC LIMIT 1) AND ${stoppedSql} RETURNING j.id, j.step),
    w AS (
      UPDATE merimen_case_workshop cw SET locked_at = NULL, locked_name = NULL, confirmed_at = COALESCE(cw.confirmed_at, now()), updated_at = now() FROM cases c2, q
      WHERE cw.case_id = c2.id AND c2.id = ${caseId} AND c2.org_id = ${orgId} AND c2.merimen_caseid IS NULL AND q.step = 'phase_a' RETURNING 1),
    s AS (
      UPDATE cases c3 SET status = CASE WHEN q.step = 'phase_a' THEN 'phase_a' ELSE 'phase_b' END FROM q
      WHERE c3.id = ${caseId} AND c3.org_id = ${orgId} AND c3.deleted_at IS NULL
        AND ((q.step = 'phase_a' AND c3.status IN ('phase_b', 'waiting_user')) OR (q.step = 'phase_b' AND c3.status = 'waiting_user')) RETURNING 1),
    ev AS (INSERT INTO case_events (case_id, step, message) SELECT ${caseId}, q.step, ${again} FROM q RETURNING 1)
    SELECT id FROM q`));
  if (!made.length) return "not_stopped";
  await db.insert(schema.auditLog).values({ orgId, userId, action: "case.try_again", detail: `${caseId}|${stop.step}|${stop.kind}` })
    .catch((e) => console.error("retry: audit row failed", caseId, e instanceof Error ? e.message : e));
  return "queued";
}

/** The Details page was saved: every case of the organisation that stopped on a name or workshop Merimen did not have runs again.
 *  -> how many run again, and how many are held back by the 4-an-hour limit (the page says so: a save must not look like nothing). */
export async function retryAfterDetails(orgId: string, userId: string): Promise<{ ran: number; held: number }> {
  const ids = rowsOf<{ id: string }>(await db.execute(sql`SELECT c.id FROM cases c ${newestJob} WHERE c.org_id = ${orgId} AND ${stoppedSql} ORDER BY c.created_at LIMIT 500`)).map((x) => x.id);
  const mine = [...(await stopsOf(ids))].filter(([, s]) => s.kind === "names" || s.kind === "workshop").map(([id]) => id);
  let ran = 0, held = 0;
  for (let i = 0; i < mine.length; i += 10) // ten at a time: a wrong Manager name stops every case of the organisation at once
    for (const r of await Promise.all(mine.slice(i, i + 10).map((id) => retryStopped(id, orgId, userId, ["names", "workshop"])))) { if (r === "queued") ran++; else if (r === "too_many") held++; }
  return { ran, held };
}
