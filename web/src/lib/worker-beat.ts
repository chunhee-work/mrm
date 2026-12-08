import "server-only";
import { r2Config, signed, type R2 } from "@/lib/store/r2";
import { presignUrl } from "@/lib/store/sigv4";
export { BELL_KEY, ringDoorbell } from "@/lib/doorbell-ring";

/**
 * The doorbell and the worker's heartbeat in Cloudflare R2 (plan #273), so the Mac mini does not have to ask Neon every 2 seconds
 * and Neon can sleep.
 *
 * - `ringDoorbell()`: the website calls it right after anything that gives the worker work. The worker looks at this one object
 *   every 2 s (a HEAD) and only then touches Neon. Best effort: never throws, never waits longer than 2 s.
 * - `r2Beats()`: the worker's heartbeat files (`heartbeat/<id>.json`, written every 20 s). Their age is this server's clock minus
 *   R2's own Last-Modified, so a drifting Mac clock cannot make a live worker look gone.
 * - `mergeBeats()`: per worker the FRESHER of the R2 file and the Neon row, so the rollout order of site and worker does not matter.
 */
export const BEAT_PREFIX = "heartbeat/";
const READ_MS = 4000;
const CACHE_MS = 5000;

export type R2Beat = { id: string; chromeOk: boolean; photoModel: string; host: unknown; ago: number };

/** The host numbers carry the time they were seen, from R2's clock (the page drops numbers older than a minute or so). */
const withAt = (h: unknown, ago: number, now: number) =>
  h && typeof h === "object" && !Array.isArray(h) ? { ...(h as Record<string, unknown>), at: Math.floor(now / 1000 - Math.max(0, ago)) } : null;

const decode = (s: string) => s.replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&apos;/g, "'").replace(/&amp;/g, "&");

async function readBeats(r: R2, now: number): Promise<R2Beat[]> {
  const q = { "list-type": "2", prefix: BEAT_PREFIX, "max-keys": "100" };
  const listUrl = presignUrl(r, { method: "GET", host: r.host, path: "/", query: q, expiresSec: 60 });
  const res = await fetch(listUrl, { cache: "no-store", signal: AbortSignal.timeout(READ_MS) });
  if (!res.ok) throw new Error(`list ${res.status}`);
  const xml = await res.text();
  const items = [...xml.matchAll(/<Contents>([\s\S]*?)<\/Contents>/g)].map((m) => ({
    key: decode(/<Key>([\s\S]*?)<\/Key>/.exec(m[1])?.[1] ?? ""), at: Date.parse(/<LastModified>([\s\S]*?)<\/LastModified>/.exec(m[1])?.[1] ?? ""),
  })).filter((i) => i.key.startsWith(BEAT_PREFIX) && i.key.endsWith(".json") && Number.isFinite(i.at));
  const out = await Promise.all(items.map(async (i): Promise<R2Beat | null> => {
    try {
      const g = await fetch(signed(r, "GET", i.key), { cache: "no-store", signal: AbortSignal.timeout(READ_MS) });
      if (!g.ok) return null;
      const b = (await g.json()) as { id?: unknown; chrome_ok?: unknown; photo_model?: unknown; host_stats?: unknown };
      const id = String(b.id ?? i.key.slice(BEAT_PREFIX.length, -5)).slice(0, 40);
      return { id, chromeOk: !!b.chrome_ok, photoModel: typeof b.photo_model === "string" ? b.photo_model : "", host: withAt(b.host_stats, (now - i.at) / 1000, now), ago: Math.max(0, (now - i.at) / 1000) };
    } catch { return null; }
  }));
  return out.filter((x): x is R2Beat => x !== null);
}

let cache: { at: number; beats: R2Beat[] | null } | null = null;

/** The workers' heartbeat files, [] when none, null when R2 is not set up or does not answer (callers then use Neon alone). */
export async function r2Beats(env: NodeJS.ProcessEnv = process.env, nowMs: () => number = Date.now): Promise<R2Beat[] | null> {
  const r = r2Config(env);
  if (!r) return null;
  const t = nowMs();
  if (cache && t - cache.at < CACHE_MS) return cache.beats;
  let beats: R2Beat[] | null = null;
  try { beats = await readBeats(r, t); } catch { beats = null; }
  cache = { at: t, beats };
  return beats;
}

/** Tests only. */
export const forgetBeatCache = () => { cache = null; };

export type Seen = { id: string; chrome: boolean; ago: number | null; host: unknown };

/** Per worker id the fresher reading (smaller `ago`); a worker only in one source is kept. Neon's `host` is used when it is the fresher. */
export function mergeBeats(neon: Seen[], beats: R2Beat[] | null): Seen[] {
  const by = new Map<string, Seen>(neon.map((n) => [n.id, n]));
  for (const b of beats ?? []) {
    const n = by.get(b.id);
    if (!n || n.ago === null || b.ago < n.ago) by.set(b.id, { id: b.id, chrome: b.chromeOk, ago: b.ago, host: b.host ?? n?.host ?? null });
  }
  return [...by.values()].sort((a, b) => (a.ago ?? 1e12) - (b.ago ?? 1e12));
}

/** Seconds since a photo-model worker last reported (the fresher of R2 and the given Neon age), or null when none ever did. */
export function photoAgo(beats: R2Beat[] | null, neonAgoSec: number | null): number | null {
  const mine = (beats ?? []).filter((b) => b.photoModel !== "").map((b) => b.ago);
  const all = [...mine, ...(neonAgoSec === null ? [] : [neonAgoSec])];
  return all.length ? Math.min(...all) : null;
}

/** True when an R2 heartbeat of a photo-model worker is younger than `withinSec` (the Neon rows are asked by the callers' own SQL as before). */
export async function r2PhotoAlive(withinSec = 15 * 60): Promise<boolean> {
  const a = photoAgo(await r2Beats(), null);
  return a !== null && a < withinSec;
}
