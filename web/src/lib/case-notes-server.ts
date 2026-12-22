import "server-only";
import { sql } from "drizzle-orm";
import { db } from "@/db";
import { notesTr } from "./case-notes";
import type { Tr } from "./case-text";

const rowsOf = <T,>(r: unknown) => (Array.isArray(r) ? r : (r as { rows?: unknown[] }).rows ?? []) as T[];
const READY = "Ready to submit in Merimen%"; // the worker's last line of a case (mac_phase.py); with notes it ends "N to check in Merimen before submitting, one line each."
const PHASE_A = "Phase A done by the batch scripts%";

/**
 * What a person should look at in Merimen before submitting this case, each a short line: the rows of the worker's last finished run (all
 * rows of one run are one write, so they share its time), then the values Phase A worked out by itself. Empty = nothing to look at.
 */
export async function checksOf(caseId: string): Promise<Tr[]> {
  const r = await db.execute(sql`SELECT e.message FROM case_events e
    JOIN (SELECT max(at) FILTER (WHERE message LIKE ${READY}) AS ready, max(at) FILTER (WHERE message LIKE ${PHASE_A}) AS phase_a FROM case_events WHERE case_id = ${caseId}) t
      ON e.at = t.ready OR (e.at = t.phase_a AND e.message LIKE 'Guessed: %')
    WHERE e.case_id = ${caseId} ORDER BY e.message LIKE 'Guessed: %', e.id`);
  return notesTr(rowsOf<{ message: string }>(r).map((x) => x.message));
}

/** Which of these finished cases have such a note from their last run. The planner's doubts and Phase A's guesses are on nearly every case, so they do not count. */
export async function toCheck(ids: string[]): Promise<Set<string>> {
  if (!ids.length) return new Set();
  const r = await db.execute(sql`SELECT DISTINCT ON (case_id) case_id, message FROM case_events
    WHERE case_id IN (${sql.join(ids.map((id) => sql`${id}`), sql`, `)}) AND message LIKE ${READY} ORDER BY case_id, id DESC`);
  return new Set(rowsOf<{ case_id: string; message: string }>(r).filter((x) => / \d+ to check in Merimen /.test(x.message)).map((x) => x.case_id));
}
