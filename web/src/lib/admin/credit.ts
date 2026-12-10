// The Anthropic API credit is a ONE-OFF grant, not a monthly reset (Console > Billing, checked 2026-12-10):
// "API credit (Ultra)" US$200, granted 20 Nov 2026, expires 23 Dec 2026 08:00 (GMT+8). Next to it sits bought (prepaid) credit,
// which Anthropic's API cannot read, so its last known balance is kept here with the day it was read. Plain env overrides are allowed.
export type Credit = { total: number; used: number; left: number; since: string; expires: string; purchasedLeft: number; purchasedAsOf: string };

const num = (v: string | undefined, d: number) => { const n = Number(v); return v !== undefined && v !== "" && Number.isFinite(n) && n >= 0 ? n : d; };
const day = (v: string | undefined, d: string) => (v && /^\d{4}-\d{2}-\d{2}$/.test(v) ? v : d);
export const creditConfig = () => ({
  total: num(process.env.ANTHROPIC_CREDIT_USD, 200),
  since: day(process.env.ANTHROPIC_CREDIT_GRANTED, "2026-11-20"),
  expires: day(process.env.ANTHROPIC_CREDIT_EXPIRES, "2026-12-23"),
  purchasedLeft: num(process.env.ANTHROPIC_PURCHASED_USD, 17.73),
  purchasedAsOf: day(process.env.ANTHROPIC_PURCHASED_AS_OF, "2026-12-10"),
});

/** Whole-account daily spend (UTC days, USD) -> how much of the one-off grant is left. Counts every day from the grant day on. Never below 0. */
export function creditLeft(days: { date: string; usd: number }[], _now = new Date(), cfg = creditConfig()): Credit {
  const used = days.filter((d) => d.date >= cfg.since && d.date <= cfg.expires).reduce((a, d) => a + d.usd, 0);
  return { total: cfg.total, used, left: Math.max(0, cfg.total - used), since: cfg.since, expires: cfg.expires, purchasedLeft: cfg.purchasedLeft, purchasedAsOf: cfg.purchasedAsOf };
}
