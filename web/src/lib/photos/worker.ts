/**
 * When PHOTO_WORKER=on the on-site DINOv2 model names every photo (owner 2026-12-01: the same names as the Mac). Claude never names a
 * photo by itself then: only when the case's organisation allows it (photo_fallback = "ask"), the model could not name the photos, and the
 * user pressed "Name with Claude instead". Pure rules here; the database side is photo-model.ts.
 */

export function photoWorkerOn(env: Record<string, string | undefined> = process.env): boolean {
  return env.PHOTO_WORKER === "on";
}

export type Fallback = "off" | "ask";
export const fallbackOf = (v: unknown): Fallback => (v === "ask" ? "ask" : "off");

/** A queued photo model job that has not started after this long, with no worker heartbeat in that time, is "not available". */
export const STUCK_MS = 15 * 60_000;
/** A queued photo model job nobody took after this long is "not available" even while a worker beats (its queue is full or stuck). */
export const QUEUED_MAX_MS = 3 * STUCK_MS;

export type ModelJob = { state: string; ageMs: number };
export type ModelState = "idle" | "naming" | "unavailable";

/**
 * Where the on-site model stands for one case.
 * - idle: no photo is waiting for a name.
 * - naming: a photo model job is queued or running (or the document read that queues it is still going), and the worker is not stuck.
 * - unavailable: photos wait and nothing will name them: the newest job failed, was cancelled or ended without naming them, or a job
 *   has waited 15 minutes while the worker sent no heartbeat for 15 minutes.
 */
export function modelState(i: { waiting: number; job: ModelJob | null; heartbeatAgeMs: number | null; reading: boolean }): ModelState {
  if (i.waiting <= 0) return "idle";
  // the read queues the model at its end (a finished job from before says nothing about these photos); a failed or cancelled newest
  // job still shows Retry
  if (i.reading && (!i.job || i.job.state === "queued" || i.job.state === "running" || i.job.state === "done")) return "naming";
  if (!i.job) return "unavailable";
  if (i.job.state === "queued" && i.job.ageMs >= QUEUED_MAX_MS) return "unavailable"; // nobody took it in 45 minutes, live worker or not
  if (i.job.state === "queued" || i.job.state === "running") {
    const silent = i.heartbeatAgeMs == null || i.heartbeatAgeMs >= STUCK_MS;
    return silent && i.job.ageMs >= STUCK_MS ? "unavailable" : "naming";
  }
  return "unavailable";
}

/** Who names the waiting photos now. A missing heartbeat alone never hands them to Claude. */
export function namingOwner(i: { photoWorker: boolean; fallback: Fallback; state: ModelState; askedClaude: boolean }): "worker" | "claude" {
  if (!i.photoWorker) return "claude";
  // asked, allowed, and the model is not naming: Claude names what waits, and gets its quiet second try on the photos it failed on
  if (i.askedClaude && i.fallback === "ask" && i.state !== "naming") return "claude";
  return "worker";
}
