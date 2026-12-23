// The Anthropic API credit comes with the Ultra plan: US$200 every billing cycle, no rollover, spent before bought credit
// (platform.claude.com/docs/en/about-claude/api-credits-for-subscribers, read 2026-12-23). Anthropic has no API that reads the
// credit or the bought balance, so both start from one reading of the owner's Console, and everything after it is worked out from
// Anthropic's own bill (amounts are before credits). Later grants are ASSUMED to repeat monthly, and shown as such.
// Whole UTC days: the day a grant ends belongs to the next one.
export type Grant = { /** UTC day */ granted: string; /** exact end, ISO */ expires: string; usd: number; /** not seen in the Console yet: worked out from the monthly cycle */ assumed: boolean };
export type CreditConfig = {
  /** the Console was read this UTC day, with nothing of `grant` used yet; spend before it was all paid by earlier grants */
  from: string; grant: Omit<Grant, "assumed">;
  /** US$ of every later monthly grant; 0 = no more grants (plan stopped) */
  renewUsd: number; purchasedLeft: number; purchasedAsOf: string;
};
export type Credit = {
  /** the running grant (or, when none is, the last one) */
  total: number; used: number; since: string; expires: string; assumed: boolean;
  /** free credit left now */
  left: number;
  /** no grant is running */
  expired: boolean;
  /** what free credit did not cover this UTC month: the real cost */
  paidMonth: number;
  purchasedLeft: number; purchasedAsOf: string; purchasedNow: number;
};

const num = (v: string | undefined, d: number) => { const n = Number(v); return v !== undefined && v !== "" && Number.isFinite(n) && n >= 0 ? n : d; };
const day = (v: string | undefined, d: string) => (v && /^\d{4}-\d{2}-\d{2}$/.test(v) ? v : d);
const dayOf = (d: Date | string) => new Date(d).toISOString().slice(0, 10);
export const creditConfig = (env: Record<string, string | undefined> = process.env): CreditConfig => ({
  // Console > Billing, 2026-12-23: the 20 Nov grant ended that day (00:00 UTC) with US$4.47 unused, the 20 Dec one showed 200.00 of 200.00
  from: "2026-12-23", grant: { granted: "2026-12-20", expires: "2027-01-20T04:30:00Z", usd: 200 },
  renewUsd: num(env.ANTHROPIC_CREDIT_USD, 200),
  purchasedLeft: num(env.ANTHROPIC_PURCHASED_USD, 89.36),
  purchasedAsOf: day(env.ANTHROPIC_PURCHASED_AS_OF, "2026-12-23"),
});

/** The grant read in the Console, then one a month from the day the last one ends, up to `now`. */
export function grantsUntil(now: Date, cfg = creditConfig()): Grant[] {
  const out: Grant[] = [{ ...cfg.grant, assumed: false }];
  while (cfg.renewUsd > 0) {
    const from = new Date(out[out.length - 1].expires);
    if (dayOf(from) > dayOf(now)) break;
    const to = new Date(from);
    to.setUTCMonth(to.getUTCMonth() + 1);
    out.push({ granted: dayOf(from), expires: to.toISOString(), usd: cfg.renewUsd, assumed: true });
  }
  return out;
}

/** Whole-account daily spend (UTC days, USD; every day from `cfg.from` on) -> what is left of the free credit and what we really paid. */
export function creditLeft(days: { date: string; usd: number }[], now = new Date(), cfg = creditConfig()): Credit {
  const grants = grantsUntil(now, cfg).map((g) => ({ ...g, endDay: dayOf(g.expires), used: 0 }));
  const today = dayOf(now), month = today.slice(0, 7);
  let paidMonth = 0, sinceReading = 0;
  for (const d of days) {
    if (d.date < cfg.from) continue;
    const g = grants.find((x) => d.date >= x.granted && d.date < x.endDay);
    const free = g ? Math.min(d.usd, g.usd - g.used) : 0;
    if (g) g.used += free;
    const paid = d.usd - free;
    if (d.date.startsWith(month)) paidMonth += paid;
    if (d.date > cfg.purchasedAsOf) sinceReading += paid; // spend up to the reading day is already in the reading
  }
  const cur = grants[grants.length - 1], expired = today >= cur.endDay;
  return {
    total: cur.usd, used: cur.used, since: cur.granted, expires: cur.expires, assumed: cur.assumed,
    left: expired ? 0 : cur.usd - cur.used, expired, paidMonth,
    purchasedLeft: cfg.purchasedLeft, purchasedAsOf: cfg.purchasedAsOf, purchasedNow: Math.max(0, cfg.purchasedLeft - sinceReading),
  };
}
