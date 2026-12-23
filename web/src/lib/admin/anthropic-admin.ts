import { creditConfig } from "./credit";
import { z } from "zod";

// Near-real-time spend of the Anthropic organization, from the Admin API (needs ANTHROPIC_ADMIN_KEY).
// Primary source: Usage and Cost Analytics (/analytics/cost), split per API key so the app's own key can be shown on its own.
// Fallback: the older daily cost_report (whole organization, no key split) when the new endpoint is not offered.
// Anthropic's numbers lag: data usually lands within 4 hours (up to 24), so `refreshedAt` says where complete data ends.
// Best-effort cache per server instance (60 s fresh, up to 1 h stale when Anthropic is unreachable). Never throws.
export type Day = { date: string; usd: number };
export type KeySpend = { id: string | null; name: string | null; hint: string | null; usd: number; today: number; isApp: boolean };
/** creditDays: every day from the Console reading on (creditConfig().from), which the credit sums need in full; null when this answer cannot reach back that far. */
export type OrgData = { days: Day[]; keys: KeySpend[]; refreshedAt: string | null; truncated: boolean; split: boolean; creditDays: Day[] | null };
export type OrgSpend =
  | { state: "not_connected" }
  | ({ state: "unavailable"; reason: string; staleAt: number | null } & Partial<OrgData>)
  | ({ state: "ok"; fetchedAt: number } & OrgData);

const Row = z.object({
  starting_at: z.string(),
  group: z.object({ api_key_id: z.string().nullable().optional() }).passthrough().optional(),
  cost: z.object({ amount: z.union([z.string(), z.number()]) }).passthrough(),
}).passthrough();
const Analytics = z.object({ data: z.array(Row), has_more: z.boolean().optional(), next_page: z.string().nullable().optional(), data_refreshed_at: z.string().nullable().optional() }).passthrough();
const Legacy = z.object({
  data: z.array(z.object({ starting_at: z.string(), results: z.array(z.object({ amount: z.union([z.string(), z.number()]) }).passthrough()) }).passthrough()),
  has_more: z.boolean().optional(),
}).passthrough();
const KeyList = z.object({ data: z.array(z.object({ id: z.string(), name: z.string().nullish(), partial_key_hint: z.string().nullish() }).passthrough()) }).passthrough();

const FRESH_MS = 60_000;
const STALE_MS = 3600_000;
const MAX_PAGES = 6;
/** the analytics endpoint refuses a longer range (docs, 2026-12-23) */
const MAX_SPAN_DAYS = 31;
let last: { at: number; data: OrgData } | null = null;
export function _resetCache() { last = null; settled.clear(); }
type Part = { rows: z.infer<typeof Row>[]; refreshedAt: string | null; more: boolean; status: number; bad: boolean };
/** ranges that ended long ago hardly change, so they are asked again only every 6 hours */
const settled = new Map<string, { at: number; part: Part }>();
const SETTLED_AGE_MS = 10 * 86400_000, SETTLED_MS = 6 * 3600_000;
/** review r13: the copy orgSpend keeps (up to an hour old), for a caller whose own wait ran out: a slow answer never drops the
 * credit reading the page had a minute ago. */
export function keptOrgSpend(reason: string, now = Date.now()): OrgSpend {
  const ok = last && now - last.at < STALE_MS;
  return { state: "unavailable", reason, staleAt: ok ? last!.at : null, ...(ok ? last!.data : {}) } as OrgSpend;
}

/** Does this key list entry belong to the app's own key? Compares only the visible hint (first and last characters), never the secret. */
export function hintMatches(hint: string | null | undefined, appKey: string | undefined): boolean {
  if (!hint || !appKey || appKey.length < 12) return false;
  const [head, tail] = hint.split(/\.{2,}|…/);
  if (!head || !tail) return false;
  return appKey.startsWith(head) && appKey.endsWith(tail);
}

export async function orgSpend(opts: { key?: string; appKey?: string; fetchImpl?: typeof fetch; now?: number } = {}): Promise<OrgSpend> {
  const key = opts.key ?? process.env.ANTHROPIC_ADMIN_KEY;
  if (!key) return { state: "not_connected" };
  const now = opts.now ?? Date.now();
  if (last && now - last.at < FRESH_MS) return { state: "ok", fetchedAt: last.at, ...last.data };
  const f = opts.fetchImpl ?? fetch;
  const fail = (reason: string): OrgSpend => {
    const ok = last && now - last.at < STALE_MS;
    return { state: "unavailable", reason, staleAt: ok ? last!.at : null, ...(ok ? last!.data : {}) };
  };
  const get = (path: string, beta: boolean) => f(`https://api.anthropic.com${path}`, {
    headers: { "x-api-key": key, "anthropic-version": "2023-06-01", ...(beta ? { "anthropic-beta": "analytics-usage-cost-2026-08-24" } : {}) },
    signal: AbortSignal.timeout(8000), cache: "no-store",
  });
  const start = new Date(now - 30 * 86400000);
  start.setUTCHours(0, 0, 0, 0);
  const startQ = encodeURIComponent(start.toISOString());
  const from30 = start.toISOString().slice(0, 10);
  // the key analytics are asked from the day the credit sums need, when that is earlier (the endpoint reaches back 365 days)
  const wide = Math.max(Math.min(start.getTime(), Date.parse(`${creditConfig().from}T00:00:00Z`)), Date.parse(new Date(now - 360 * 86400000).toISOString().slice(0, 10)));
  const todayKey = new Date(now).toISOString().slice(0, 10);

  try {
    // 1) per-key analytics
    // Ranges are at most 31 days, and both ends are cut down to a whole bucket: whole days come in day buckets, yesterday and today in hour buckets.
    const recent0 = Date.parse(`${todayKey}T00:00:00Z`) - 86400000, hour = Math.floor(now / 3600000) * 3600000;
    const ask = async (from: number, to: number, width: "1d" | "1h"): Promise<Part> => {
      const id = `${from}-${to}`, kept = settled.get(id);
      if (kept && now - kept.at < SETTLED_MS) return kept.part;
      const out: Part = { rows: [], refreshedAt: null, more: false, status: 200, bad: false };
      let page: string | null = null;
      for (let i = 0; i < MAX_PAGES; i++) {
        const res = await get(`/v1/organizations/analytics/cost?starting_at=${encodeURIComponent(new Date(from).toISOString())}&ending_at=${encodeURIComponent(new Date(to).toISOString())}&time_bucket_width=${width}&group_by%5B%5D=api_key_id&limit=1000${page ? `&page=${encodeURIComponent(page)}` : ""}`, true);
        out.status = res.status;
        if (!res.ok) break;
        const p = Analytics.safeParse(await res.json().catch(() => null));
        if (!p.success) { out.bad = true; break; }
        out.rows.push(...p.data.data);
        out.refreshedAt = p.data.data_refreshed_at ?? out.refreshedAt;
        out.more = !!p.data.has_more && !!p.data.next_page;
        page = p.data.next_page ?? null;
        if (!out.more) break;
      }
      if (out.status === 200 && !out.bad && now - to > SETTLED_AGE_MS) settled.set(id, { at: now, part: out });
      return out;
    };
    const asks: Promise<Part>[] = [];
    for (let t = wide; t < recent0; t += MAX_SPAN_DAYS * 86400000) asks.push(ask(t, Math.min(t + MAX_SPAN_DAYS * 86400000, recent0), "1d"));
    const history = asks.length;
    asks.push(ask(recent0, hour, "1h"));
    const parts = await Promise.all(asks);
    const all = parts.flatMap((p) => p.rows), more = parts.some((p) => p.more);
    const status = parts.find((p) => p.status !== 200)?.status ?? 200;
    if (parts.some((p) => p.status === 401 || p.status === 403)) return fail("Admin key rejected");
    if (parts.some((p) => p.status === 429 || p.status >= 500)) return fail("Anthropic unavailable, retry later");
    if (parts.some((p) => p.bad)) return fail("Unexpected response");
    // where the numbers end: Anthropic's own mark, cut down to a whole hour. Rows after it are partial and are left out, because the
    // pages add our own count from this point on (else the same calls would count twice).
    const mark = Math.max(...parts.map((p) => Date.parse(p.refreshedAt ?? "") || 0));
    const until = mark ? Math.min(Math.floor(mark / 3600000) * 3600000, hour) : null;
    const refreshedAt = until ? new Date(until).toISOString() : null;
    const rows = until ? all.filter((r) => Date.parse(r.starting_at) < until) : all;
    // only an endpoint that is not offered (404 / 400 with nothing read) falls back to the old report; any later failure is an error
    if (status !== 200 && all.length > 0) return fail(`Unexpected answer (${status})`);
    if (status === 200) {
      const perDay = new Map<string, number>();
      const perAll = new Map<string, number>();
      const perKey = new Map<string, { usd: number; today: number }>();
      for (const r of rows) {
        const usd = (Number(r.cost.amount) || 0) / 100; // amounts are cents, decimal strings
        const d = r.starting_at.slice(0, 10);
        perAll.set(d, (perAll.get(d) ?? 0) + usd);
        if (d < from30) continue; // older than the page's 30 days: only the credit sums use it
        perDay.set(d, (perDay.get(d) ?? 0) + usd);
        const k = r.group?.api_key_id ?? "";
        const e = perKey.get(k) ?? { usd: 0, today: 0 };
        e.usd += usd; if (d === todayKey) e.today += usd;
        perKey.set(k, e);
      }
      // names for the keys (best effort: a failure only means keys show by id)
      const names = new Map<string, { name: string | null; hint: string | null }>();
      try {
        const kr = await get("/v1/organizations/api_keys?limit=100", false);
        if (kr.ok) {
          const kp = KeyList.safeParse(await kr.json());
          if (kp.success) for (const k of kp.data.data) names.set(k.id, { name: k.name ?? null, hint: k.partial_key_hint ?? null });
        }
      } catch { /* ids only */ }
      const appKey = opts.appKey ?? process.env.ANTHROPIC_API_KEY_APP;
      const keys: KeySpend[] = [...perKey.entries()].map(([id, v]) => {
        const n = id ? names.get(id) : undefined;
        return { id: id || null, name: n?.name ?? null, hint: n?.hint ?? null, usd: v.usd, today: v.today, isApp: !!id && hintMatches(n?.hint, appKey) };
      }).sort((a, b) => b.usd - a.usd);
      const days = [...perDay.entries()].sort(([a], [b]) => (a < b ? -1 : 1)).map(([date, usd]) => ({ date, usd }));
      const creditDays = [...perAll.entries()].sort(([a], [b]) => (a < b ? -1 : 1)).map(([date, usd]) => ({ date, usd }));
      const data: OrgData = { days, keys, refreshedAt, truncated: more, split: true, creditDays };
      last = { at: now, data };
      return { state: "ok", fetchedAt: now, ...data };
    }

    // 2) fallback: daily whole-organization report (no key split)
    const res = await get(`/v1/organizations/cost_report?starting_at=${startQ}&bucket_width=1d&limit=31`, false);
    if (res.status === 401 || res.status === 403) return fail("Admin key rejected");
    if (res.status === 429 || res.status >= 500) return fail("Anthropic unavailable, retry later");
    if (!res.ok) return fail(`Unexpected answer (${res.status})`);
    const p = Legacy.safeParse(await res.json().catch(() => null));
    if (!p.success) return fail("Unexpected response");
    const days = p.data.data.map((b) => ({ date: b.starting_at.slice(0, 10), usd: b.results.reduce((s, r) => s + (Number(r.amount) || 0), 0) / 100 }));
    const data: OrgData = { days, keys: [], refreshedAt: null, truncated: !!p.data.has_more, split: false, creditDays: creditConfig().from >= from30 ? days : null };
    last = { at: now, data };
    return { state: "ok", fetchedAt: now, ...data };
  } catch {
    return fail("Anthropic did not answer in time");
  }
}
