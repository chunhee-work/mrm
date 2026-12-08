import { r2Config, signed } from "@/lib/store/r2";

// The doorbell (plan #273). No "server-only" import: the database layer calls it, and scripts load that layer too.
export const BELL_KEY = "doorbell/ring";
const RING_MS = 2000;
const EVERY_MS = 3000; // one ring per server instance per 3 s is enough: the worker answers within its 2 s look

let lastRing = -1e12;

export async function ringDoorbell(env: NodeJS.ProcessEnv = process.env, nowMs: () => number = Date.now): Promise<void> {
  try {
    if (nowMs() - lastRing < EVERY_MS) return;
    lastRing = nowMs();
    const r = r2Config(env);
    if (!r) return;
    const body = `${Date.now()}-${Math.random().toString(36).slice(2)}`; // a new ETag every time
    const res = await fetch(signed(r, "PUT", BELL_KEY, { headers: { "content-type": "text/plain" } }), {
      method: "PUT", body, headers: { "content-type": "text/plain" }, cache: "no-store", signal: AbortSignal.timeout(RING_MS),
    });
    await res.body?.cancel().catch(() => {});
  } catch (e) {
    console.error("doorbell not rung", e instanceof Error ? e.name : "error"); // the worker's idle sweep still finds the work
  }
}


/** Tests only. */
export const forgetRing = () => { lastRing = -1e12; };

const WRITE = /^\s*(insert|update|delete|with|merge)\b/i;
export const isWrite = (query: unknown): boolean => typeof query === "string" && WRITE.test(query);
