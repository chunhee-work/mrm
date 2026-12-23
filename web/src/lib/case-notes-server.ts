import "server-only";
import { sql } from "drizzle-orm";
import { db } from "@/db";
import { notesTr } from "./case-notes";
import type { Tr } from "./case-text";

const rowsOf = <T,>(r: unknown) => (Array.isArray(r) ? r : (r as { rows?: unknown[] }).rows ?? []) as T[];
const READY = "Ready to submit in Merimen%"; // the worker's last line of a case (mac_phase.py); with notes it ends "N to check in Merimen before submitting, one line each."
const PHASE_A = "Phase A done by the batch scripts%";
/**
 * SQL: a row (`e`) that says a second look at the documents reads something another way: the website's own after its last read (second-check.ts
 * asks to check or to look), and the insurers, the pages and the RC (step jev_check, each written once per case, so of any read).
 */
const DOUBTED = sql`(e.step = 'jev_check' OR (e.step = 'second_check' AND (e.message LIKE 'Please check %' OR e.message LIKE '%: please look')
  AND e.at >= COALESCE((SELECT max(b.at) FROM case_events b WHERE b.case_id = e.case_id AND b.step = 'read_docs' AND b.message = 'Reading documents'), '-infinity')))`;

/**
 * What a person should look at in Merimen before submitting this case, each a short line: the rows of the worker's last finished run (all
 * rows of one run are one write, so they share its time), what a second look at the documents reads another way (of the insurers the newest
 * first: notesTr shows one of each), then the values Phase A worked out by itself. Empty = nothing to look at.
 */
export async function checksOf(caseId: string): Promise<Tr[]> {
  const r = await db.execute(sql`SELECT e.message FROM case_events e
    CROSS JOIN (SELECT max(at) FILTER (WHERE message LIKE ${READY}) AS ready, max(at) FILTER (WHERE message LIKE ${PHASE_A}) AS phase_a FROM case_events WHERE case_id = ${caseId}) t
    WHERE e.case_id = ${caseId} AND (e.at = t.ready OR ${DOUBTED} OR (e.at = t.phase_a AND e.message LIKE 'Guessed: %'))
    ORDER BY CASE WHEN e.at = t.ready THEN 0 WHEN e.message LIKE 'Guessed: %' THEN 2 ELSE 1 END, CASE WHEN e.step = 'jev_check' THEN -e.id ELSE e.id END`);
  return notesTr(rowsOf<{ message: string }>(r).map((x) => x.message));
}

/** Which of these finished cases have such a note or such a doubt. The planner's doubts and Phase A's guesses are on nearly every case, so they do not count. */
export async function toCheck(ids: string[]): Promise<Set<string>> {
  if (!ids.length) return new Set();
  const r = await db.execute(sql`SELECT c.id FROM cases c JOIN LATERAL (SELECT message FROM case_events WHERE case_id = c.id AND message LIKE ${READY} ORDER BY id DESC LIMIT 1) w ON true
    WHERE c.id IN (${sql.join(ids.map((id) => sql`${id}`), sql`, `)}) AND (w.message ~ ' [0-9]+ to check in Merimen ' OR EXISTS (SELECT 1 FROM case_events e WHERE e.case_id = c.id AND ${DOUBTED}))`);
  return new Set(rowsOf<{ id: string }>(r).map((x) => x.id));
}
