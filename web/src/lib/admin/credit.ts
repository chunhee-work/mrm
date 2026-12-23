// The Anthropic API credit comes with the Ultra plan: US$200 every billing cycle, no rollover, spent before bought credit
// (platform.claude.com/docs/en/about-claude/api-credits-for-subscribers, read 2026-12-23). Anthropic has no API that reads the
// credit or the bought balance, so the grants the owner's Console shows are typed here, later cycles are ASSUMED to repeat
// monthly (shown as such), and how much is used is worked out from Anthropic's own bill (amounts are before credits).
// Two grants can overlap for a few days (20 Dec's arrived before 20 Nov's ended on 23 Dec): the one that ends first is spent first.
export type Grant = { /** UTC day */ granted: string; /** exact end, ISO */ expires: string; usd: number; /** not seen in the Console yet: worked out from the monthly cycle */ assumed: boolean };
export type CreditConfig = { grants: Omit<Grant, "assumed">[]; /** US$ of every later monthly grant; 0 = no more grants (plan stopped) */ renewUsd: number; purchasedLeft: number; purchasedAsOf: string };
export type Credit = {
  /** the newest grant that is running (or, when none is, the last one) */
  total: number; used: number; since: string; expires: string; assumed: boolean;
  /** free credit left now, over every running grant */
  left: number;
  /** an earlier grant that is still running and not used up */
  older: { left: number; expires: string } | null;
  /** no grant is running */
  expired: boolean;
  /** what free credit did not cover this UTC month: the real cost */
  paidMonth: number;
  purchasedLeft: number; purchasedAsOf: string; purchasedNow: number;
};

const num = (v: string | undefined, d: number) => { const n = Number(v); return v !== undefined && v !== "" && Number.isFinite(n) && n >= 0 ? n : d; };
const day = (v: string | undefined, d: string) => (v && /^\d{4}-\d{2}-\d{2}$/.test(v) ? v : d);
export const creditConfig = (env: Record<string, string | undefined> = process.env): CreditConfig => ({
  grants: [ // Console > Billing, read 2026-12-23
    { granted: "2026-11-20", expires: "2026-12-23T00:00:00Z", usd: 200 },
    { granted: "2026-12-20", expires: "2027-01-20T04:30:00Z", usd: 200 },
  ],
  renewUsd: num(env.ANTHROPIC_CREDIT_USD, 200),
  purchasedLeft: num(env.ANTHROPIC_PURCHASED_USD, 89.36),
  purchasedAsOf: day(env.ANTHROPIC_PURCHASED_AS_OF, "2026-12-23"),
});

/** Every grant given up to `now`: the ones read in the Console, then one a month from the day the last one ends. */
export function grantsUntil(now: Date, cfg = creditConfig()): Grant[] {
  const out: Grant[] = cfg.grants.map((g) => ({ ...g, assumed: false }));
  while (cfg.renewUsd > 0 && out.length) {
    const from = new Date(out[out.length - 1].expires);
    if (from.getTime() > now.getTime()) break;
    const to = new Date(from);
    to.setUTCMonth(to.getUTCMonth() + 1);
    out.push({ granted: from.toISOString().slice(0, 10), expires: to.toISOString(), usd: cfg.renewUsd, assumed: true });
  }
  return out.filter((g) => Date.parse(`${g.granted}T00:00:00Z`) <= now.getTime());
}
const monthStart = (now: Date) => Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), 1);

/** First day of spend the sums need: the start of the oldest grant that could still pay for a day of this month. */
export function creditSince(now: Date, cfg = creditConfig()): string {
  const from = monthStart(now);
  const live = grantsUntil(now, cfg).filter((g) => Date.parse(g.expires) > from).map((g) => g.granted).sort();
  const first = new Date(from).toISOString().slice(0, 10);
  return live.length && live[0] < first ? live[0] : first;
}

/** Whole-account daily spend (UTC days, USD) -> what is left of the free credit and what we really paid. Each day is paid by the
 * running grant that ends first, then the next one, then the bought credit. */
export function creditLeft(days: { date: string; usd: number }[], now = new Date(), cfg = creditConfig()): Credit {
  const grants = grantsUntil(now, cfg).map((g) => ({ ...g, end: Date.parse(g.expires), used: 0 }));
  const byEnd = [...grants].sort((a, b) => a.end - b.end);
  const month = new Date(monthStart(now)).toISOString().slice(0, 10);
  let paidMonth = 0, sinceReading = 0;
  for (const d of [...days].sort((a, b) => (a.date < b.date ? -1 : 1))) {
    let rest = d.usd;
    for (const g of byEnd) {
      if (d.date < g.granted || Date.parse(`${d.date}T00:00:00Z`) >= g.end) continue;
      const take = Math.min(rest, g.usd - g.used);
      g.used += take; rest -= take;
    }
    if (d.date >= month) paidMonth += rest;
    if (d.date > cfg.purchasedAsOf) sinceReading += rest; // spend up to the reading day is already in the reading
  }
  const running = grants.filter((g) => g.end > now.getTime());
  const cur = (running.length ? running : grants).at(-1);
  const old = running.find((g) => g !== cur && g.usd - g.used > 0.005);
  return {
    total: cur?.usd ?? 0, used: cur?.used ?? 0, since: cur?.granted ?? month, expires: cur?.expires ?? now.toISOString(), assumed: cur?.assumed ?? false,
    left: running.reduce((a, g) => a + g.usd - g.used, 0),
    older: old ? { left: old.usd - old.used, expires: old.expires } : null,
    expired: running.length === 0,
    paidMonth,
    purchasedLeft: cfg.purchasedLeft, purchasedAsOf: cfg.purchasedAsOf, purchasedNow: Math.max(0, cfg.purchasedLeft - sinceReading),
  };
}
