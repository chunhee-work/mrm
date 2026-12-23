import "server-only";
import { mergeBeats, r2Beats } from "@/lib/worker-beat";
import { sql } from "drizzle-orm";
import { db as defaultDb } from "@/db";
import { orgSpend, keptOrgSpend } from "./anthropic-admin";
import { creditLeft } from "./credit";
import { ownSpendSince } from "./live";
import { hostOf, pickWorker, ONLINE_SEC } from "./flow-place";
import { ANTHROPIC_ONLY } from "./queries";
import { r2Config, r2ListSized } from "@/lib/store/r2";
import { cycleOf, monthOf, RESEND_CYCLE_DAY, RESEND_CYCLE_MINUTE, type Readings } from "./platforms";
import { paymentsMode } from "@/lib/payments/packs"; // review r17: one reading of PAYMENTS_MODE

// The live numbers behind /admin/platforms. Read-only. Every source is independent: one that fails or has no key
// gives null with a short reason, never an error page. Nothing here prints or returns a key.
type Db = typeof defaultDb;
const TIMEOUT_MS = 6000;
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const rowsOf = (r: any): any[] => (r?.rows ?? r) as any[];
const n = (v: unknown) => (v === null || v === undefined ? 0 : Number(v));
const safeJson = (s: string): unknown => { try { return JSON.parse(s); } catch { return null; } };
/** a running job whose lease is older than this belongs to a worker that died (same as flow.ts) */
const LEASE_SEC = 900;

/** Small per-instance cache so an admin refreshing the page does not ask the platforms again each time. A failure is kept too
 * (for `failMs`), so a platform that refuses us (GitHub's rate limit) is not asked again on every 60 s refresh. */
const cache = new Map<string, { at: number; v?: unknown; err?: unknown }>();
const FAIL_MS = 15 * 60_000;
async function cached<T>(key: string, ttlMs: number, load: () => Promise<T>, failMs = FAIL_MS): Promise<T> {
  const hit = cache.get(key);
  if (hit && "err" in hit && Date.now() - hit.at < failMs) throw hit.err;
  if (hit && "v" in hit && Date.now() - hit.at < ttlMs) return hit.v as T;
  try {
    const v = await load();
    cache.set(key, { at: Date.now(), v });
    return v;
  } catch (err) {
    cache.set(key, { at: Date.now(), err });
    throw err;
  }
}
export const _resetPlatformCache = () => cache.clear();

const withTimeout = (f: typeof fetch, ms: number = TIMEOUT_MS): typeof fetch => (input, init) => f(input, { ...init, signal: AbortSignal.timeout(ms) });

/** Neon compute hours this billing period, from Neon's own API (Neon renews the number about every 15 minutes). Without a key there is no number: a guess
 * once showed 134 of 100 hours when the real use was 70 (2026-12-23). Needs NEON_API_KEY and NEON_PROJECT_ID (names only in Vercel). */
export async function neonCompute(env = process.env, f: typeof fetch = fetch): Promise<Pick<Readings["neon"], "cuHours" | "periodStart" | "periodEnd" | "missing" | "readAt">> {
  const key = env.NEON_API_KEY?.trim(), id = env.NEON_PROJECT_ID?.trim();
  if (!key || !id || !/^[a-z0-9-]{1,60}$/.test(id)) return { cuHours: null, periodStart: null, periodEnd: null, missing: "Not connected to Neon yet" };
  try {
    return await cached("neon", 5 * 60_000, async () => {
      const res = await withTimeout(f)(`https://console.neon.tech/api/v2/projects/${id}`, { headers: { authorization: `Bearer ${key}`, accept: "application/json" }, cache: "no-store" });
      if (!res.ok) throw new Error(`Neon answered ${res.status}`);
      const p = ((await res.json()) as { project?: Record<string, unknown> }).project ?? {};
      const secs = typeof p.compute_time_seconds === "number" ? p.compute_time_seconds : NaN;
      if (!Number.isFinite(secs) || secs < 0) throw new Error("no compute number");
      return { cuHours: secs / 3600, periodStart: typeof p.consumption_period_start === "string" ? p.consumption_period_start : null, periodEnd: typeof p.consumption_period_end === "string" ? p.consumption_period_end : null, readAt: new Date().toISOString() };
    });
  } catch (e) {
    return { cuHours: null, periodStart: null, periodEnd: null, missing: e instanceof Error && e.message.startsWith("Neon answered") ? e.message : "Neon did not answer" };
  }
}

/** Total size and number of files in the case-files bucket (paged list, at most 50 pages = 50,000 files). */
export async function r2Usage(env = process.env): Promise<Readings["r2"]> {
  const r = r2Config(env);
  if (!r) return { bytes: null, objects: null, missing: "Files are not on R2" };
  try {
    return await cached("r2", 10 * 60_000, async () => {
      let bytes = 0, objects = 0, cursor: string | undefined;
      for (let page = 0; page < 50; page++) {
        const l = await r2ListSized(r, "", cursor, 1000, AbortSignal.timeout(TIMEOUT_MS));
        for (const o of l.items) { bytes += o.size; objects++; }
        if (!l.hasMore) return { bytes, objects };
        cursor = l.cursor;
      }
      return { bytes, objects, missing: "More than 50,000 files: counted the first 50,000" };
    });
  } catch {
    return { bytes: null, objects: null, missing: "R2 did not answer" };
  }
}

/** Minutes of GitHub check runs this month (wall time of each run, a close stand-in for billed minutes) and whether the code is private. */
export async function githubMinutes(now: Date, env = process.env, f: typeof fetch = fetch): Promise<Readings["github"]> {
  const repo = (env.PLATFORMS_GITHUB_REPO ?? "chunhee-work/mrm").trim();
  if (!/^[\w.-]+\/[\w.-]+$/.test(repo)) return { minutes: null, runs: null, isPrivate: null, missing: "No repository set" };
  const headers: Record<string, string> = { accept: "application/vnd.github+json", "user-agent": "autopilotclaim-admin" };
  if (env.GITHUB_TOKEN?.trim()) headers.authorization = `Bearer ${env.GITHUB_TOKEN.trim()}`;
  // GitHub's run list is slow (seconds a page), so each request gets 20 s and pages after the first are asked for together.
  const get = async (path: string) => { const res = await withTimeout(f, 20_000)(`https://api.github.com/${path}`, { headers, cache: "no-store" }); if (!res.ok) throw new Error(`GitHub answered ${res.status}`); return res.json(); };
  type Runs = { total_count?: number; workflow_runs?: { run_started_at?: string; updated_at?: string; status?: string }[] };
  try {
    return await cached(`github:${monthOf(now).start.toISOString().slice(0, 7)}`, 60 * 60_000, async () => {
      const from = monthOf(now).start.toISOString().slice(0, 10);
      const runsPage = (page: number) => get(`repos/${repo}/actions/runs?created=%3E%3D${from}&per_page=100&page=${page}`) as Promise<Runs>;
      const [meta, first] = await Promise.all([get(`repos/${repo}`) as Promise<{ private?: boolean }>, runsPage(1)]);
      const pages = Math.min(10, Math.ceil((first.total_count ?? 0) / 100));
      const rest = pages > 1 ? await Promise.all(Array.from({ length: pages - 1 }, (_, i) => runsPage(i + 2))) : [];
      let ms = 0, runs = 0;
      for (const r of [first, ...rest]) for (const w of r.workflow_runs ?? []) {
        const a = Date.parse(w.run_started_at ?? ""), b = Date.parse(w.updated_at ?? "");
        if (w.status === "completed" && Number.isFinite(a) && Number.isFinite(b) && b >= a) ms += Math.min(b - a, 6 * 3600_000);
        runs++;
      }
      return { minutes: ms / 60_000, runs, isPrivate: meta.private === true };
    });
  } catch (err) {
    const why = err instanceof Error && /^GitHub answered \d+$/.test(err.message) ? err.message : err instanceof Error && err.name === "TimeoutError" ? "GitHub was too slow" : "GitHub did not answer";
    return { minutes: null, runs: null, isPrivate: null, missing: `${why} (asked again in 15 minutes)` };
  }
}

/** A slow platform must not hold the page: after `ms` the page shows the fallback (a dash) while the read finishes into the cache for the next refresh. */
function within<T>(p: Promise<T>, ms: number, fallback: T): Promise<T> {
  let t: ReturnType<typeof setTimeout> | undefined;
  return Promise.race([p, new Promise<T>((res) => { t = setTimeout(() => res(fallback), ms); })]).finally(() => clearTimeout(t));
}
const SOURCE_MS = 8000;

/** Everything the page needs, read in parallel. */
export async function readPlatforms(db: Db = defaultDb, now = new Date()): Promise<Readings> {
  const { start } = monthOf(now);
  const startIso = start.toISOString();
  const resendFrom = cycleOf(now, RESEND_CYCLE_DAY, RESEND_CYCLE_MINUTE).start.toISOString();
  const [ownRow, workerRows, neonC, r2, gh, org, beats] = await Promise.all([
    db.execute(sql`SELECT pg_database_size(current_database()) db_bytes,
      (SELECT count(*) FROM email_log WHERE status = 'sent' AND at >= ${resendFrom}) em_month,
      (SELECT count(*) FROM email_log WHERE status = 'sent' AND at >= date_trunc('day', now())) em_today,
      (SELECT count(*) FROM payment_orders WHERE status = 'paid' AND NOT test_mode AND provider = 'lemonsqueezy' AND currency = 'USD' AND paid_at >= ${startIso}) ls_n,
      (SELECT coalesce(sum(amount_minor), 0) FROM payment_orders WHERE status = 'paid' AND NOT test_mode AND provider = 'lemonsqueezy' AND currency = 'USD' AND paid_at >= ${startIso}) ls_cents,
      (SELECT count(*) FROM payment_orders WHERE status = 'paid' AND NOT test_mode AND provider = 'toyyibpay' AND paid_at >= ${startIso}) ty_n,
      (SELECT coalesce(sum(cost_usd), 0) FROM llm_calls c WHERE at >= ${startIso} AND ${ANTHROPIC_ONLY}) ai_usd,
      (SELECT count(*) FROM llm_calls c WHERE at >= ${startIso} AND c.model LIKE 'jev%') jev_n,
      (SELECT sum(cost_usd) FROM llm_calls c WHERE at >= ${startIso} AND c.model LIKE 'jev%') jev_usd`).then((r) => rowsOf(r)[0] ?? {}).catch(() => null),
    // the same worker reading as the Workflow page (flow.ts): its row choice, the database's clock, and only jobs inside their lease count as load
    db.execute(sql`SELECT w.id, w.chrome_ok, extract(epoch FROM now() - w.seen_at) AS ago, extract(epoch FROM now()) AS now, to_jsonb(w) -> 'host_stats' AS host,
      (SELECT count(DISTINCT j.case_id) FROM jobs j WHERE j.state = 'running' AND j.locked_by = w.id AND j.locked_at > now() - make_interval(secs => ${LEASE_SEC})) AS busy
      FROM worker_runtimes w ORDER BY w.seen_at DESC LIMIT 20`).then(rowsOf).catch(() => null),
    within(neonCompute(), SOURCE_MS, { cuHours: null, periodStart: null, periodEnd: null, missing: "Neon is slow to answer" }),
    within(r2Usage(), SOURCE_MS, { bytes: null, objects: null, missing: "Still counting the files (try again in a minute)" }),
    within(githubMinutes(now), SOURCE_MS, { minutes: null, runs: null, isPrivate: null, missing: "Still counting (try again in a minute)" }),
    within(orgSpend(), SOURCE_MS, keptOrgSpend("slow")),
    r2Beats(), // plan #273: the worker's heartbeat file in R2 (Neon may be asleep while the worker is up)
  ]);
  // a failed query means "unknown", never "0 emails, 0 sales, Mac mini offline"
  const dbDown = ownRow === null || workerRows === null;
  const own = ownRow ?? {}, workers = workerRows ?? [];
  const w = pickWorker(mergeBeats(workers.map((r) => ({ id: String(r.id), chrome: !!r.chrome_ok, ago: r.ago === null || r.ago === undefined ? null : Number(r.ago), host: (typeof r.host === "string" ? safeJson(r.host) : r.host) as unknown })), beats));
  const dbNow = Number(workers[0]?.now ?? now.getTime() / 1000);
  const host = hostOf(w?.host ?? null, dbNow);
  const online = !!w && w.ago !== null && w.ago < ONLINE_SEC;
  const busy = online ? n(workers.find((r) => String(r.id) === w?.id)?.busy) : 0;

  // Anthropic: its own bill when connected (whole account, a few hours behind), else our own count
  const orgDays = org.state === "ok" ? org.days : org.state === "unavailable" ? org.days ?? [] : [];
  // Anthropic's bill is hours behind: what our own app spent since it ends is added, so the numbers move with every call
  const billTo = org.state === "not_connected" ? null : org.refreshedAt ?? null;
  const ownSince = orgDays.length && billTo ? await ownSpendSince(new Date(billTo), db).catch(() => []) : [];
  const monthKey = startIso.slice(0, 10);
  const inMonth = (days: { date: string; usd: number }[]) => days.filter((d) => d.date >= monthKey).reduce((a, d) => a + d.usd, 0);
  // a bill (fresh, or the copy kept for up to an hour) with days in this month; one still behind on the 1st falls back to our own count
  const fromBill = orgDays.some((d) => d.date >= monthKey) ? inMonth(orgDays) + inMonth(ownSince) : null;
  // no complete run of Anthropic days (not connected, or down with nothing kept): the credit is unknown, not "US$0 used"
  const creditDays = org.state === "not_connected" ? null : org.creditDays;
  const credit = creditDays?.length ? creditLeft([...creditDays, ...ownSince], now) : null;

  const out: Readings = {
    now,
    neon: { dbBytes: own.db_bytes === undefined ? null : n(own.db_bytes), ...neonC },
    r2,
    anthropic: { monthUsd: fromBill ?? (ownRow === null ? null : n(own.ai_usd)), missing: fromBill === null && ownRow === null ? "Could not read our database" : undefined, source: fromBill !== null ? "live" : "ours", credit, billTo, pending: ownSince.reduce((a, d) => a + d.usd, 0) },
    jev: { monthCalls: n(own.jev_n), monthUsd: own.jev_usd === null || own.jev_usd === undefined ? (n(own.jev_n) ? null : 0) : n(own.jev_usd) },
    resend: { month: n(own.em_month), today: n(own.em_today) },
    payments: { lsSales: n(own.ls_n), lsUsd: n(own.ls_cents) / 100, toyyibSales: n(own.ty_n), mode: paymentsMode() },
    github: gh,
    dbDown,
    mac: { online, cpu: host.cpu, memUsedGb: host.memUsedGb, memTotalGb: host.memTotalGb, diskUsedGb: host.diskUsedGb, diskTotalGb: host.diskTotalGb, busy, slots: host.slots },
  };
  return withFixture(out);
}

/** Local screenshots only (never in production): PLATFORMS_FIXTURE names a JSON file whose parts replace the readings, so a page can be shown with numbers the local machine cannot fetch. */
export function withFixture(r: Readings, env: NodeJS.ProcessEnv = process.env): Readings {
  const file = env.PLATFORMS_FIXTURE?.trim();
  if (!file || env.NODE_ENV === "production" || env.VERCEL) return r;
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const fx = JSON.parse(require("node:fs").readFileSync(file, "utf8")) as Partial<Record<keyof Readings, object>>;
  const merged = { ...r } as Record<string, unknown>;
  for (const [k, v] of Object.entries(fx)) if (k !== "now" && v && typeof v === "object") merged[k] = { ...(merged[k] as object), ...v };
  return merged as Readings;
}
