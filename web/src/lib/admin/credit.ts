// The Anthropic API credit is a ONE-OFF grant, not a monthly reset (Console > Billing, checked 2026-12-10):
// "API credit (Ultra)" US$200, granted 20 Nov 2026, expires 23 Dec 2026 08:00 (GMT+8). Next to it sits bought (prepaid) credit,
// which Anthropic's API cannot read, so its last known balance is kept here with the day it was read. Plain env overrides are allowed.
export type Credit = { total: number; used: number; left: number; since: string; expires: string; purchasedLeft: number; purchasedAsOf: string; expired: boolean; purchasedNow: number };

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
export function creditLeft(days: { date: string; usd: number }[], now = new Date(), cfg = creditConfig()): Credit {
  // the grant ends at 08:00 (GMT+8) = 00:00 UTC of the `expires` day: that UTC day's spend is no longer grant spend, and from then
  // on nothing is left of it (review 2026-12-18: the page kept showing free credit, and "we pay only above it", after the end)
  const used = days.filter((d) => d.date >= cfg.since && d.date < cfg.expires).reduce((a, d) => a + d.usd, 0);
  const expired = now.getTime() >= Date.parse(`${cfg.expires}T00:00:00Z`);
  // what the bought credit has paid since it was read in the Console: every day from the grant's end on (and after the reading),
  // plus anything above the grant. An estimate, never above the reading and never below 0: before, the page kept showing the
  // reading untouched while every call was drawing on it.
  const paid = days.filter((d) => d.date >= cfg.expires && d.date > cfg.purchasedAsOf).reduce((a, d) => a + d.usd, 0)
    + Math.max(0, used - cfg.total - Math.max(0, days.filter((d) => d.date >= cfg.since && d.date < cfg.expires && d.date <= cfg.purchasedAsOf).reduce((a, d) => a + d.usd, 0) - cfg.total)); // overage before the reading is already in the reading
  const purchasedNow = Math.max(0, cfg.purchasedLeft - paid);
  return { total: cfg.total, used, left: expired ? 0 : Math.max(0, cfg.total - used), since: cfg.since, expires: cfg.expires, purchasedLeft: cfg.purchasedLeft, purchasedAsOf: cfg.purchasedAsOf, expired, purchasedNow };
}
