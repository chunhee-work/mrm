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

/** No photo worker heartbeat for this long = the photo model is "not available". */
export const STUCK_MS = 15 * 60_000;

export type ModelJob = { state: string; ageMs: number };
export type ModelState = "idle" | "naming" | "unavailable";

/**
 * Where the on-site model stands for one case.
 * - idle: no photo is waiting for a name.
 * - naming: a photo model job is queued or running (or the document read that queues it is still going), and the worker is not stuck.
 * - unavailable: photos wait and nothing will name them: the newest job failed, was cancelled or ended without naming them, or no
 *   photo worker has sent a heartbeat for 15 minutes.
 */
export function modelState(i: { waiting: number; job: ModelJob | null; heartbeatAgeMs: number | null; reading: boolean }): ModelState {
  if (i.waiting <= 0) return "idle";
  if (i.reading) return "naming"; // the read queues a fresh job at its end, whatever became of the last one
  if (!i.job) return "unavailable";
  // a job that waits while a photo worker beats is only behind other cases (one case at a time, up to ~20 min each): still "naming"
  if (i.job.state === "queued" || i.job.state === "running") {
    // no photo worker has beaten for 15 minutes (or ever): nothing will take the job, however new it is (a Retry or an upload does
    // not start the 15 minutes again). A worker that restarts beats again within minutes, so it never reaches this
    const silent = i.heartbeatAgeMs == null || i.heartbeatAgeMs >= STUCK_MS;
    return silent ? "unavailable" : "naming";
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
