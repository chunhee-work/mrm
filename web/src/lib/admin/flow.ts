import "server-only";
import { sql } from "drizzle-orm";
import { db as defaultDb } from "@/db";
import { stopsOf } from "@/lib/case-stop-server";
import { idOk, type Scope } from "./queries";
import { merimenDone } from "@/lib/step-tasks";
import { hostOf, placeCase, type FlowCase, type FlowData } from "./flow-place";

type Db = typeof defaultDb;
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const rowsOf = (r: any): any[] => (r.rows ?? r) as any[];
const OPEN_LIMIT = 300;
const safeJson = (s: string): unknown => { try { return JSON.parse(s); } catch { return null; } };

/** Every open case and where it stands on the line, plus the cases that finished in the last 24 hours. Read-only. */
export async function flowNow(scope: Scope, db: Db = defaultDb): Promise<FlowData> {
  const ok = idOk(scope, "c.created_by");
  const [list, worker, done, running] = await Promise.all([
    db.execute(sql`SELECT c.id, c.plate, c.status, c.car_model, c.pending_doc, c.error, c.photos_done_at IS NOT NULL AS photos_done,
        (SELECT j.step FROM jobs j WHERE j.case_id = c.id AND j.state IN ('queued', 'running') ORDER BY j.id DESC LIMIT 1) AS active_job,
        extract(epoch FROM now() - greatest(c.created_at, coalesce(c.done_at, c.created_at),
          coalesce((SELECT max(e.at) FROM case_events e WHERE e.case_id = c.id), c.created_at),
          coalesce((SELECT max(coalesce(j.locked_at, j.created_at)) FROM jobs j WHERE j.case_id = c.id), c.created_at))) / 60 AS idle_min
      FROM cases c
      WHERE c.deleted_at IS NULL AND ${ok} AND (c.status <> 'done' OR c.done_at > now() - interval '24 hours')
      ORDER BY (c.status = 'done'), c.created_at DESC LIMIT ${OPEN_LIMIT}`),
    // to_jsonb(w) -> 'host_stats': reads the column when it is there, null on a database that does not have it yet
    db.execute(sql`SELECT extract(epoch FROM now() - w.seen_at) AS ago, to_jsonb(w) -> 'host_stats' AS host FROM worker_runtimes w ORDER BY w.seen_at DESC LIMIT 1`),
    db.execute(sql`SELECT count(*) AS n FROM cases c WHERE c.deleted_at IS NULL AND ${ok} AND c.status = 'done' AND c.done_at > now() - interval '24 hours'`),
    // every job the worker has in hand now, whoever's case it is: this is the machine's load, not a list of cases
    db.execute(sql`SELECT count(*) AS n FROM jobs WHERE state = 'running'`),
  ]);
  const rows = rowsOf(list);
  const ago = rowsOf(worker)[0]?.ago;
  const rawHost = rowsOf(worker)[0]?.host, host = typeof rawHost === "string" ? safeJson(rawHost) : rawHost;
  const seenAgoSec = ago === null || ago === undefined ? null : Math.max(0, Math.round(Number(ago)));
  const online = seenAgoSec !== null && seenAgoSec < 180;
  const stops = await stopsOf(rows.filter((r) => r.status !== "done").map((r) => String(r.id)));
  // which Merimen jobs the worker has reported done, for the cases that are with it now (the sentences it wrote in the activity)
  const atWorker = rows.filter((r) => r.status !== "done" && (r.active_job || ["phase_a", "phase_b", "checking"].includes(String(r.status)))).map((r) => String(r.id));
  const jobs = new Map<string, Set<string>>();
  if (atWorker.length) {
    const ev = rowsOf(await db.execute(sql`SELECT e.case_id, e.message FROM case_events e WHERE e.case_id IN (${sql.join(atWorker.map((i) => sql`${i}`), sql`, `)}) ORDER BY e.id DESC LIMIT 5000`));
    for (const e of ev) for (const j of merimenDone(String(e.message))) { const k = String(e.case_id); if (!jobs.has(k)) jobs.set(k, new Set()); jobs.get(k)!.add(j); }
  }
  const cases: FlowCase[] = rows.map((r) => {
    const id = String(r.id);
    const idleMin = Math.max(0, Number(r.idle_min ?? 0));
    const stop = stops.get(id) ?? null;
    const p = placeCase({ status: String(r.status), photosDone: !!r.photos_done, pendingDoc: r.pending_doc ? String(r.pending_doc) : null, error: r.error ? String(r.error) : null,
      activeJob: r.active_job ? String(r.active_job) : null, stop, idleMin, workerOnline: online });
    return { id, plate: String(r.plate || "").trim() || "No plate", carModel: r.car_model ? String(r.car_model) : null, idleMin: Math.round(idleMin), jobsDone: [...(jobs.get(id) ?? [])], ...p };
  });
  return { at: new Date().toISOString(), worker: { online, seenAgoSec, busy: online ? Number(rowsOf(running)[0]?.n ?? 0) : 0, ...hostOf(host, Date.now() / 1000) }, cases, doneToday: Number(rowsOf(done)[0]?.n ?? 0) };
}
