import "server-only";
import { sql } from "drizzle-orm";
import { after } from "next/server";
import { db } from "@/db";
import { sendEmail } from "@/lib/email";
import { photoAgo, r2Beats, r2PhotoAlive, ringDoorbell } from "@/lib/worker-beat";
import { userFixable } from "@/lib/case-text";
import { fallbackOf, modelState, photoWorkerOn, type Fallback, type ModelJob, type ModelState } from "./worker";

// The on-site photo model's side of a case (owner 2026-12-01): queue its job, say where it stands, retry it. Every function takes a case
// the caller already checked against the signed-in member's organisation (caseInOrg), or a case id from the server's own code.

const rowsOf = <T>(r: unknown) => ((r as { rows?: T[] }).rows ?? []) as T[];

/** The case is not done yet (完成 not pressed, not past Phase B): its photo names may still change. */
async function caseOpen(caseId: string): Promise<boolean> {
  const r = await db.execute(sql`SELECT 1 FROM cases WHERE id = ${caseId} AND deleted_at IS NULL AND photos_done_at IS NULL AND status NOT IN ('checking', 'done')`);
  return rowsOf(r).length > 0;
}

/** A photo that waits for a name: never named, or a naming call gave up on it (a photo the adjuster named needs nothing). */
const WAITING = sql`final_name IS NULL AND name_state IN ('pending', 'running', 'failed')`;
export const NOT_AVAILABLE = "Photo model not available";

/**
 * Queues the photo model for a case that has photos without a name: after the document read, after photos were added, on a retry.
 * Not while the user's "Name with Claude instead" stands (Retry ends it first), nor while the documents are still being read: the
 * model needs the car model the read finds (VEHICLE), and the read queues it at its end.
 * At most one queued job per case (a second call while one waits does nothing). One running and one queued is allowed: photos added
 * while the model runs are named by the queued one right after. Returns true when a job was queued.
 */
export async function queuePhotoModel(caseId: string, o: { claudeNames?: boolean; early?: boolean } = {}): Promise<boolean> {
  if (!photoWorkerOn()) return false;
  // claudeNames: a case Claude named before the model was on (or never had a model job) gets one too, so its names become the model's
  const need = o.claudeNames
    ? sql`final_name IS NULL AND (name_state IN ('pending', 'running', 'failed') OR named_by IS DISTINCT FROM 'dinov2')`
    : sql`final_name IS NULL AND name_state IN ('pending', 'running', 'failed')`;
  const r = await db.execute(sql`
    INSERT INTO jobs (case_id, step, state)
    SELECT ${caseId}, 'photo_model', 'queued'
    WHERE EXISTS (SELECT 1 FROM cases WHERE id = ${caseId} AND deleted_at IS NULL
                    -- a Claude choice counts only while the organisation still allows Claude (photo_fallback = ask)
                    AND (photos_claude_at IS NULL OR NOT EXISTS (SELECT 1 FROM organizations o WHERE o.id = cases.org_id AND o.photo_fallback = 'ask'))
                    AND photos_done_at IS NULL AND status NOT IN ('checking', 'done', 'uploaded')
                    -- early (EARLY_VEHICLE, lib/early-vehicle.ts): the read is still running but the card's car model is already on the case
                    AND (status <> 'reading' OR ${!!o.early}::boolean)
                    -- the model needs the car model (VEHICLE): a case whose read found none (a failed read) waits for "Read again"
                    AND (coalesce(car_model, '') NOT IN ('', 'OTHER') OR coalesce(case_data->'client_vehicle'->>'model', '') <> ''))
      AND EXISTS (SELECT 1 FROM case_photos WHERE case_id = ${caseId} AND ${need})
      AND NOT EXISTS (SELECT 1 FROM jobs WHERE case_id = ${caseId} AND step = 'photo_model' AND state = 'queued')
    RETURNING id`);
  const queued = rowsOf(r).length > 0;
  if (queued) await ringDoorbell(); // plan #273: the worker looks at Neon only when this rings
  return queued;
}

/**
 * EARLY_VEHICLE (lib/early-vehicle.ts): the full read found a car model of another class than the early one the photo model ran with.
 * The model's names (never the adjuster's) wait again, and the model is queued again with the read's car model. -> queued.
 */
export async function renameAfterVehicleChange(caseId: string): Promise<boolean> {
  if (!(await caseOpen(caseId))) return false;
  // named_by too: the worker names only what is not the model's own yet (store.py load "needs", apply)
  await db.execute(sql`
    UPDATE case_photos SET name_state = 'pending', name_error = NULL, claimed_at = NULL, named_by = NULL, model_name = NULL
    WHERE case_id = ${caseId} AND final_name IS NULL AND named_by = 'dinov2' AND name_state = 'named'`);
  return queuePhotoModel(caseId);
}

/**
 * The Retry button: the photos a naming call gave up on (and any left "running" by a call that never came back) wait again, and the
 * model is queued again. A queued job that already waits keeps its place, its age (Phase A's 15-minute rule is not restarted) and its
 * note, unless it is stuck: then a fresh job takes its place.
 */
export async function retryPhotoModel(caseId: string): Promise<boolean> {
  if (!(await caseOpen(caseId))) return false; // a stale tab after 完成: the names are frozen, nothing is reset
  await db.execute(sql`
    UPDATE case_photos SET name_state = 'pending', name_error = NULL, claimed_at = NULL
    WHERE case_id = ${caseId} AND final_name IS NULL
      AND (name_state = 'failed' OR (name_state = 'running' AND (claimed_at IS NULL OR claimed_at < now() - interval '10 minutes')))`);
  // the user chose the model again: the Claude choice ends, but only when a photo waits for a name (else nothing changes)
  await db.execute(sql`
    UPDATE cases SET photos_claude_at = NULL
    WHERE id = ${caseId} AND EXISTS (SELECT 1 FROM case_photos WHERE case_id = ${caseId} AND final_name IS NULL AND name_state IN ('pending', 'running', 'failed'))`);
  // a job that waits and is not stuck keeps its place, its age and its note (one email per job). A stuck one (15 min with no photo
  // worker alive) is replaced by a fresh one, so Retry really starts again and says so
  // (a running one left behind by a worker that died is cancelled too, or the reclaim would put it back next to the fresh one)
  const r2Alive = await r2PhotoAlive(); // the worker's heartbeat file in R2 counts like its Neon row (plan #273)
  await db.execute(sql`
    UPDATE jobs SET state = 'cancelled'
    WHERE case_id = ${caseId} AND step = 'photo_model' AND state IN ('queued', 'running')
      AND created_at < now() - interval '15 minutes' AND NOT ${r2Alive}::boolean AND NOT EXISTS (
            SELECT 1 FROM worker_runtimes WHERE coalesce(photo_model, '') <> '' AND seen_at > now() - interval '15 minutes')`);
  const again = await db.execute(sql`SELECT id FROM jobs WHERE case_id = ${caseId} AND step = 'photo_model' AND state = 'queued'`);
  return rowsOf(again).length > 0 || queuePhotoModel(caseId);
}

/**
 * "Name with Claude instead": the model's queued job is cancelled and the choice is kept on the case (cases.photos_claude_at), so a
 * reload, another tab or the next poll still knows it; Retry ends it. The worker never writes a photo of a job queued before that
 * moment (store.py), so a job that was stuck running cannot replace Claude's names later.
 */
export async function chooseClaude(caseId: string): Promise<void> {
  if (!(await caseOpen(caseId))) return;
  // a running job is left to its worker (one job per case at a time); its writes are blocked (store.py), and the case does not go back
  // to "naming" for it (photoModelStatus: a job older than the choice is not the model naming)
  // the choice first: from then on nothing queues the model (queuePhotoModel, the worker's enqueue), so no job slips in between
  await db.execute(sql`UPDATE cases SET photos_claude_at = now() WHERE id = ${caseId}`);
  await db.execute(sql`UPDATE jobs SET state = 'cancelled' WHERE case_id = ${caseId} AND step = 'photo_model' AND state = 'queued'`);
}

/**
 * New photos were added. While a photo worker is alive the earlier Claude choice (made for the photos of that moment) ends and the model
 * is queued; as on every case not yet done (owner 2026-12-01), its run then gives its names to the case's photos, Claude's included.
 * While no photo worker beats the choice stands: Claude names the new photos too, and an old job stuck before the choice stays blocked.
 */
export async function photosAdded(caseId: string, o: { early?: boolean } = {}): Promise<boolean> {
  if (!photoWorkerOn()) return false;
  const r2Alive = await r2PhotoAlive();
  await db.execute(sql`
    UPDATE cases SET photos_claude_at = NULL
    WHERE id = ${caseId} AND photos_claude_at IS NOT NULL
      AND (${r2Alive}::boolean OR EXISTS (SELECT 1 FROM worker_runtimes WHERE coalesce(photo_model, '') <> '' AND seen_at > now() - interval '15 minutes'))`);
  return queuePhotoModel(caseId, { early: o.early });
}

export type ModelStatus = { state: ModelState; fallback: Fallback; waiting: number; claude: boolean; needsRead?: boolean };
type CaseLike = { id: string; orgId: string; status: string; plate: string | null };

/**
 * Where the on-site model stands for this case. A case that has photos waiting and never had a photo model job (one read before this
 * change, or whose queue call failed), or photos added after its job finished, gets one here. The first time a case's model is "not available", the case gets an activity line
 * and the organisation's owner an email (once per photo model job).
 */
/** `quiet`: no line or email on this call (the user is choosing Claude right now). */
export async function photoModelStatus(c: CaseLike, o: { quiet?: boolean } = {}): Promise<ModelStatus | null> {
  if (!photoWorkerOn()) return null;
  const r = await db.execute(sql`
    SELECT
      (SELECT count(*)::int FROM case_photos WHERE case_id = ${c.id} AND ${WAITING}) AS waiting,
      (SELECT count(*)::int FROM case_photos WHERE case_id = ${c.id} AND final_name IS NULL AND name_state = 'pending') AS pending,
      (SELECT count(*)::int FROM case_photos WHERE case_id = ${c.id} AND final_name IS NULL AND name_state = 'named' AND named_by IS DISTINCT FROM 'dinov2') AS claude_named,
      (SELECT photo_fallback FROM organizations WHERE id = ${c.orgId}) AS fallback,
      (SELECT extract(epoch from now() - max(seen_at)) * 1000 FROM worker_runtimes WHERE coalesce(photo_model, '') <> '') AS hb,
      j.state AS job_state, extract(epoch from now() - j.created_at) * 1000 AS job_age,
      (SELECT photos_claude_at IS NOT NULL FROM cases WHERE id = ${c.id}) AS claude,
      (SELECT photos_done_at IS NOT NULL FROM cases WHERE id = ${c.id}) AS done,
      (SELECT coalesce(car_model, '') NOT IN ('', 'OTHER') OR coalesce(case_data->'client_vehicle'->>'model', '') <> '' FROM cases WHERE id = ${c.id}) AS has_car,
      (SELECT error FROM cases WHERE id = ${c.id}) AS error
    FROM (SELECT 1) one
    LEFT JOIN LATERAL (SELECT state, created_at FROM jobs WHERE case_id = ${c.id} AND step = 'photo_model' ORDER BY id DESC LIMIT 1) j ON true`);
  const row = rowsOf<{ waiting: number; pending: number; claude_named: number; fallback: string | null; hb: number | string | null; job_state: string | null; job_age: number | string | null; claude: boolean | null; done: boolean | null; has_car: boolean | null; error: string | null }>(r)[0];
  if (!row) return null;
  // after 完成 (or past Phase B) the names are frozen: nothing is queued or reported for this case any more (as worker followup_steps)
  const closed = row.done === true || c.status === "checking" || c.status === "done";
  const waiting = closed ? 0 : Number(row.waiting ?? 0);
  const reading = c.status === "uploaded" || c.status === "reading";
  let job: ModelJob | null = row.job_state ? { state: row.job_state, ageMs: Number(row.job_age ?? 0) } : null;
  // no job yet, or the model finished and photos came after it (their queue call failed): queue it. Not after a failed job (Retry
  // does that), nor once the user chose Claude.
  // A case Claude named before the model was on (no model job ever) gets one too: the model's names replace Claude's (owner 2026-12-01).
  const fallback = fallbackOf(row.fallback);
  // a Claude choice the organisation no longer allows (photo_fallback set back to off) does not count: the model is queued again
  const claude = row.claude === true && fallback === "ask";
  const withdrawn = row.claude === true && !claude && job?.state === "cancelled";
  const named = !job && Number(row.claude_named ?? 0) > 0;
  const repair = !closed && !claude && ((!job && (waiting > 0 || named)) || (withdrawn && waiting > 0) || (job?.state === "done" && Number(row.pending ?? 0) > 0));
  if (repair && !reading && withdrawn) {
    // the withdrawn choice ends for good, so a later "Name with Claude instead" stamps a fresh time that blocks this new job
    await db.execute(sql`UPDATE cases SET photos_claude_at = NULL WHERE id = ${c.id}`);
  }
  if (repair && !reading && (await queuePhotoModel(c.id, { claudeNames: named }))) job = { state: "queued", ageMs: 0 };
  // after the Claude choice the model's old job says nothing about who names the photos: Claude does (namingOwner)
  if (claude && job && (job.state === "queued" || job.state === "running")) job = { state: "cancelled", ageMs: job.ageMs };
  // the freshest of the Neon row and the worker's heartbeat file in R2 (plan #273)
  const r2Ago = photoAgo(await r2Beats(), null);
  const neonHb = row.hb == null ? null : Number(row.hb);
  const hb = r2Ago === null ? neonHb : neonHb === null ? r2Ago * 1000 : Math.min(neonHb, r2Ago * 1000);
  // a finished run that left photos without a name stays "unavailable" for those photos (Retry, and Claude where allowed), without an
  // email (below); the banner speaks of "these photos"
  // no car model, so queuePhotoModel (and Retry) can queue nothing, on a failed read that the case page offers "Read again" for
  // (view.tsx canRetry): that is the read's problem, not the model's. The desk says "Read again" instead of Retry, and no "not
  // available" line or email. Any other case keeps Retry, the line and the email, as before
  const waitsForRead = row.has_car === false && !claude && c.status === "failed" && !userFixable(row.error)
    && !(job && (job.state === "queued" || job.state === "running"));
  const state = modelState({ waiting, job, heartbeatAgeMs: hb, reading });
  // the line and the owner's email are for a model that did not run (failed, stuck, never queued), not for one photo a finished job
  // could not name, a paused or cancelled job (the banner still offers Retry for those), nor after the user chose Claude
  if (state === "unavailable" && !claude && !reading && !waitsForRead && !o.quiet && (!job || ["failed", "queued", "running"].includes(job.state))) {
    // after the response where there is one (the page's poll does not wait for the email); in a script, right away
    const p = noteUnavailable(c).catch((e) => console.error("photo model: note failed", c.id, (e as Error)?.name));
    try { after(p); } catch { await p; }
  }
  // the desk says "Read again" instead of a Retry that cannot queue anything
  return { state, fallback, waiting, claude, ...(state === "unavailable" && waitsForRead ? { needsRead: true } : {}) };
}

/**
 * One activity line per photo model job, and then one email to the organisation's owner. The job's noted_at is taken with one UPDATE,
 * so two pages asking at the same moment cannot both write the line or send the email (the row lock lets one through). A fresh job (Retry on a stuck one) is noted again.
 */
async function noteUnavailable(c: CaseLike): Promise<void> {
  const r = await db.execute(sql`
    WITH mine AS (
      UPDATE jobs SET noted_at = now()
      WHERE id = (SELECT id FROM jobs WHERE case_id = ${c.id} AND step = 'photo_model' ORDER BY id DESC LIMIT 1) AND noted_at IS NULL
      RETURNING id, state),
    line AS (
      -- a job the worker failed already has its "Photo model failed" line (the same words on the page): no second one
      INSERT INTO case_events (case_id, step, message)
      SELECT ${c.id}, 'photo_model', ${NOT_AVAILABLE} FROM mine
      WHERE NOT EXISTS (SELECT 1 FROM case_events e JOIN jobs jj ON jj.id = mine.id
                        WHERE e.case_id = ${c.id} AND e.message = 'Photo model failed' AND e.at >= jj.created_at)
        AND NOT EXISTS (SELECT 1 FROM case_events e JOIN jobs jj ON jj.id = mine.id
                        WHERE e.case_id = ${c.id} AND e.message = ${NOT_AVAILABLE} AND e.at >= jj.created_at)
      RETURNING id)
    SELECT id FROM mine`);
  const jobId = rowsOf<{ id: number }>(r)[0]?.id;
  if (jobId == null) {
    // no job at all (its queue call failed): one line for the case, without an email
    await db.execute(sql`
      INSERT INTO case_events (case_id, step, message)
      SELECT ${c.id}, 'photo_model', ${NOT_AVAILABLE}
      WHERE NOT EXISTS (SELECT 1 FROM jobs WHERE case_id = ${c.id} AND step = 'photo_model')
        AND NOT EXISTS (SELECT 1 FROM case_events WHERE case_id = ${c.id} AND message = ${NOT_AVAILABLE})`);
    return;
  }
  const owner = rowsOf<{ email: string }>(await db.execute(sql`
    SELECT u.email FROM memberships m JOIN "user" u ON u.id = m.user_id
    WHERE m.org_id = ${c.orgId} AND m.role = 'owner' ORDER BY m.id LIMIT 1`))[0];
  if (!owner?.email) return;
  const base = (process.env.BETTER_AUTH_URL ?? "").replace(/\/+$/, "");
  const link = base ? `${base}/cases/${encodeURIComponent(c.id)}/photos` : ""; // the desk, where the Retry banner is
  const plate = (c.plate || "").replace(/[<>&"]/g, "");
  // one try per job (a failed send is logged by the caller; the timeline line and the banner still tell the user)
  await sendEmail(owner.email, `Photo model not available${plate ? `: ${plate}` : ""}`,
    `<p>The on-site photo model could not name the photos of case ${plate || c.id}.</p>` +
    `<p>Open the photos of the case and press Retry.${link ? ` <a href="${link}">${link}</a>` : ""}</p>`, "other");
}
