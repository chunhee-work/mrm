import "server-only";
import { mergeBeats, r2Beats } from "@/lib/worker-beat";
import { sql } from "drizzle-orm";
import { db as defaultDb } from "@/db";
import { stopsOf } from "@/lib/case-stop-server";
import { idOk, type Scope } from "./queries";
import { merimenDone } from "@/lib/step-tasks";
import { ONLINE_SEC, hostOf, pickWorker, placeCase, type FlowCase, type FlowData } from "./flow-place";

type Db = typeof defaultDb;
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const rowsOf = (r: any): any[] => (r.rows ?? r) as any[];
/** open cases come first in the list, so only cases beyond this many OPEN ones can be cut; the page then shows "N of M" */
export const OPEN_LIMIT = 500;
/** a running job whose lease is older than this belongs to a worker that died: not load (worker JOB_LEASE_SECONDS, default 900) */
const LEASE_SEC = 900;
/** only the worker's "this job is done" sentences are read (a loose net; step-tasks.ts merimenDone decides), so a chatty case cannot push another case's lines out of the limit */
/** lines that are NOT movement: a retry, a failure, an error. A case that only repeats these still goes red after SLOW_MIN (plan review round 5) */
export const NOT_MOVING = "^Trying again|[Ff]ailed|[Ee]rror|[Rr]etry|^Phase [AB] interrupted|did not finish";
/** a try that was put back: the lines it wrote with this one (one write, one time: "Prepared: …", "Rules: …") are no movement either */
export const PUT_BACK = "^Phase [AB] interrupted";
export const DONE_LINES = "Case created in Merimen|already exists in Merimen|Adjuster Report saved|Documents uploaded|Documents already in Merimen|Photos: upload|[0-9]+ parts|Estimate details|done by the batch scripts";
const safeJson = (s: string): unknown => { try { return JSON.parse(s); } catch { return null; } };

/** Every open case and where it stands on the line, plus the cases that finished in the last 24 hours. Read-only. */
/** The cases (of these ids) whose workshop still waits for the user's Confirm: the block is shown and the workshop is neither fixed nor confirmed. */
export async function workshopAsk(ids: string[], db: Db): Promise<Set<string>> {
  const r = rowsOf(await db.execute(sql`SELECT c.id FROM cases c LEFT JOIN merimen_case_workshop cw ON cw.case_id = c.id,
      LATERAL (SELECT count(*) AS n, coalesce(bool_or(w.slot = coalesce(cw.slot, 1)), false) AS has FROM merimen_workshops w WHERE w.org_id = c.org_id) k
    WHERE c.id IN (${sql.join(ids.map((i) => sql`${i}`), sql`, `)}) AND c.merimen_caseid IS NULL
      AND (k.n >= 2 OR (k.n > 0 AND NOT k.has))
      AND NOT coalesce((cw.locked_at IS NOT NULL AND (cw.locked_name IS NOT NULL OR k.has)) OR (cw.confirmed_at IS NOT NULL AND k.has), false)`));
  return new Set(r.map((x) => String(x.id)));
}

export async function flowNow(scope: Scope, db: Db = defaultDb, stopsFor: typeof stopsOf = stopsOf, askFor: typeof workshopAsk = workshopAsk): Promise<FlowData> {
  const ok = idOk(scope, "c.created_by");
  const [list, workers, done, running, openAll, beats] = await Promise.all([
    db.execute(sql`SELECT c.id, c.plate, c.status, c.car_model, c.pending_doc, c.error, c.photos_done_at IS NOT NULL AS photos_done, c.merimen_caseid IS NOT NULL AS in_merimen,
        (SELECT j.step FROM jobs j WHERE j.case_id = c.id AND j.state IN ('queued', 'running') ORDER BY j.id DESC LIMIT 1) AS active_job,
        (SELECT j.state FROM jobs j WHERE j.case_id = c.id AND j.state IN ('queued', 'running') ORDER BY j.id DESC LIMIT 1) AS active_state,
        (SELECT j.locked_by FROM jobs j WHERE j.case_id = c.id AND j.state = 'running' AND j.locked_at > now() - make_interval(secs => ${LEASE_SEC}) ORDER BY j.id DESC LIMIT 1) AS alive_by,
        -- the worker parks queued Merimen jobs as 'paused' while the org's Merimen login is blocked
        (SELECT j.step FROM jobs j WHERE j.case_id = c.id AND j.state = 'paused' ORDER BY j.id DESC LIMIT 1) AS paused_job,
        -- movement = a new event (not a retry or failure line) or a new job. NOT jobs.locked_at: the lease thread touches it every 30 s even when the job itself hangs
        extract(epoch FROM now() - greatest(c.created_at, coalesce(c.done_at, c.created_at),
          coalesce((SELECT max(w.at) FROM (SELECT e.at, bool_or(e.message !~ ${NOT_MOVING}) AS moved, bool_or(e.message ~ ${PUT_BACK}) AS back FROM case_events e WHERE e.case_id = c.id GROUP BY e.at) w
            WHERE w.moved AND NOT w.back), c.created_at),
          coalesce((SELECT max(j.created_at) FROM jobs j WHERE j.case_id = c.id), c.created_at))) / 60 AS idle_min
      FROM cases c
      WHERE c.deleted_at IS NULL AND ${ok} AND (c.status <> 'done' OR c.done_at > now() - interval '24 hours')
      ORDER BY (c.status = 'done'), CASE WHEN c.status = 'done' THEN c.done_at END DESC NULLS LAST, c.created_at DESC LIMIT ${OPEN_LIMIT}`),
    // to_jsonb(w) -> 'host_stats': reads the column when it is there, null on a database that does not have it yet
    // now: the database's clock, the same one the worker's UPDATE stamps host_stats.at with (no machine's own clock is compared)
    db.execute(sql`SELECT w.id, w.chrome_ok, extract(epoch FROM now() - w.seen_at) AS ago, extract(epoch FROM now()) AS now, to_jsonb(w) -> 'host_stats' AS host FROM worker_runtimes w ORDER BY w.seen_at DESC LIMIT 20`),
    db.execute(sql`SELECT count(*) AS n FROM cases c WHERE c.deleted_at IS NULL AND ${ok} AND c.status = 'done' AND c.done_at > now() - interval '24 hours'`),
    // every job a worker has in hand now, whoever's case it is: the machine's load, not a list of cases. A job whose lease ran out is not load.
    db.execute(sql`SELECT j.locked_by AS worker, count(DISTINCT j.case_id) AS n, count(*) AS jobs FROM jobs j WHERE j.state = 'running' AND j.locked_at > now() - make_interval(secs => ${LEASE_SEC}) GROUP BY j.locked_by`),
    db.execute(sql`SELECT count(*) AS n FROM cases c WHERE c.deleted_at IS NULL AND ${ok} AND c.status <> 'done'`),
    r2Beats(), // the worker's heartbeat file in R2 (plan #273): Neon may be asleep while the worker is up
  ]);
  const rows = rowsOf(list);
  const dbNow = Number(rowsOf(workers)[0]?.now ?? Date.now() / 1000);
  const seenRows = mergeBeats(rowsOf(workers).map((r) => ({ id: String(r.id), chrome: !!r.chrome_ok, ago: r.ago === null || r.ago === undefined ? null : Number(r.ago), host: (typeof r.host === "string" ? safeJson(r.host) : r.host) as unknown })), beats);
  const w = pickWorker(seenRows);
  const host = w?.host;
  const seenAgoSec = w ? Math.max(0, Math.round(w.ago as number)) : null;
  const online = seenAgoSec !== null && seenAgoSec < ONLINE_SEC;
  // the jobs of the machine on the page (every slot of a worker locks its jobs under the worker's own id)
  const mine = w ? rowsOf(running).filter((r) => String(r.worker ?? "") === w.id) : [];
  // busy: cases (what the card says). held: jobs, which is what the slots limit.
  const busy = mine.reduce((n, r) => n + Number(r.n ?? 0), 0), held = mine.reduce((n, r) => n + Number(r.jobs ?? r.n ?? 0), 0);
  // other workers that are online themselves: a case whose job one of THEM holds is moving even when the machine on the page is not
  const others = new Set(seenRows.filter((r) => r.id !== w?.id && r.ago !== null && r.ago < ONLINE_SEC).map((r) => r.id));
  const shown = hostOf(host, dbNow);
  // slots unknown (worker not updated yet): a queued job behind at least one running job is a queue all the same
  const full = online && held >= (shown.slots ?? 1);
  const stops = await stopsFor(rows.filter((r) => r.status !== "done").map((r) => String(r.id)));
  // which Merimen jobs the worker has reported done (the sentences it wrote in the activity)
  // every case that has reached the Merimen steps, also one that stopped or was paused there: its ticks must show what was already done
  const atWorker = rows.filter((r) => r.active_job || r.paused_job || ["phase_a", "naming", "waiting_user", "phase_b", "checking"].includes(String(r.status))).map((r) => String(r.id));
  const jobs = new Map<string, Set<string>>(rows.filter((r) => r.in_merimen).map((r) => [String(r.id), new Set(["created"])])); // the case's own Merimen number says so before any line does
  if (atWorker.length) {
    const ev = rowsOf(await db.execute(sql`SELECT e.case_id, e.message FROM case_events e WHERE e.case_id IN (${sql.join(atWorker.map((i) => sql`${i}`), sql`, `)}) AND e.message ~ ${DONE_LINES} ORDER BY e.id DESC LIMIT 5000`));
    for (const e of ev) for (const j of merimenDone(String(e.message))) { const k = String(e.case_id); if (!jobs.has(k)) jobs.set(k, new Set()); jobs.get(k)!.add(j); }
  }
  // owner 2026-11-29: with two or more workshops the worker does not start Phase A before the user confirms the workshop
  // (worker/autopilot_worker/jobs.py WS_GATE; the rule itself is workshopState in lib/ext/workshop-rules.ts). Such a case waits for the user.
  const maybe = rows.filter((r) => r.status !== "done" && r.active_state !== "running" && (r.active_job === "phase_a" || r.status === "phase_a")).map((r) => String(r.id));
  const ask = maybe.length ? await askFor(maybe, db).catch(() => new Set<string>()) : new Set<string>(); // tables not there, or the read failed: nobody is asked
  const cases: FlowCase[] = rows.map((r) => {
    const id = String(r.id);
    const idleMin = Math.max(0, Number(r.idle_min ?? 0));
    const stop = stops.get(id) ?? null;
    const p = placeCase({ status: String(r.status), photosDone: !!r.photos_done, pendingDoc: r.pending_doc ? String(r.pending_doc) : null, error: r.error ? String(r.error) : null,
      activeJob: r.active_job ? String(r.active_job) : null, pausedJob: r.paused_job ? String(r.paused_job) : null, jobAlive: !!r.alive_by && others.has(String(r.alive_by)), inQueue: full && r.active_state === "queued", wsAsk: ask.has(id), stop, idleMin, workerOnline: online });
    return { id, plate: String(r.plate || "").trim() || "No plate", carModel: r.car_model ? String(r.car_model) : null, idleMin: Math.round(idleMin), jobsDone: [...(jobs.get(id) ?? [])], ...p };
  });
  return { at: new Date().toISOString(), worker: { id: w?.id ?? null, online, seenAgoSec, busy: online ? busy : 0, ...shown }, cases, doneToday: Number(rowsOf(done)[0]?.n ?? 0), openTotal: Number(rowsOf(openAll)[0]?.n ?? 0) };
}
