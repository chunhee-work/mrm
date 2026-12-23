import { r2Config, signed } from "@/lib/store/r2";

// The doorbell (plan #273). No "server-only" import: the database layer calls it, and scripts load that layer too.
export const BELL_KEY = "doorbell/ring";
const RING_MS = 1500;
const EVERY_MS = 3000; // one ring per server instance per 3 s is enough: the worker answers within its 2 s look

let lastRing = -1e12;
let failedAt = -1e12; // R2 down: no ring for FAIL_PAUSE_MS, so a route with many writes is not slowed by every one of them
const FAIL_PAUSE_MS = 10_000;
let owed = false; // a write went through and the bell did not ring for it

/** The next query of this server rings, a read too (db/index.ts): an open page asks every few seconds. Without it the work waited for the next write
 * of anybody, or for the worker's own safety pass (once a day on the Mac mini). */
export const ringOwed = (): boolean => owed;

export async function ringDoorbell(env: NodeJS.ProcessEnv = process.env, nowMs: () => number = Date.now): Promise<void> {
  const r = r2Config(env);
  if (!r) return;
  if (nowMs() - lastRing < EVERY_MS) return; // the worker's full mode lasts far longer than this (doorbell.py GRACE)
  owed = true;
  if (nowMs() - failedAt < FAIL_PAUSE_MS) return;
  // `lastRing` is set only once the bell really rang, so a failed ring never silences the next write. One retry on a fault.
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      const body = `${Date.now()}-${Math.random().toString(36).slice(2)}`; // a new ETag every time
      const res = await fetch(signed(r, "PUT", BELL_KEY, { headers: { "content-type": "text/plain" } }), {
        method: "PUT", body, headers: { "content-type": "text/plain" }, cache: "no-store", signal: AbortSignal.timeout(RING_MS),
      });
      await res.body?.cancel().catch(() => {});
      if (res.ok) { lastRing = nowMs(); owed = false; return; }
    } catch { /* tried once more below */ }
  }
  failedAt = nowMs();
  console.error("doorbell not rung"); // still owed
}

/** Tests only. */
export const forgetRing = () => { lastRing = -1e12; failedAt = -1e12; owed = false; };

// Anything that is not a plain read counts as a write (without a ring the work can wait for hours, an extra one costs nothing much).
// A WITH query is a write only when it contains one.
const READ = /^\s*(select|show|explain|values|set|begin|commit|rollback)\b/i;
const CTE = /^\s*with\b/i;
const CHANGES = /\b(insert|update|delete|merge)\b/i;
export const isWrite = (query: unknown): boolean => typeof query === "string" && query.trim() !== "" && (CTE.test(query) ? CHANGES.test(query) : !READ.test(query));
