import { creditConfig } from "./credit";
// /admin/platforms: every outside service the product runs on, what it does in plain words, how much of its plan is used,
// and what it costs a month. Pure (no fetch, no database): the page and the tests import it. The live numbers are read in
// platforms-live.ts and passed in as `Readings`.
//
// Plan facts (limits and prices) are typed in BY HAND from each platform's own price page and carry the day they were
// checked. Past PLAN_FACTS_STALE_DAYS the page says so, like the AI price table on the Cost page.

export const PLAN_FACTS_CHECKED = "2026-12-08";
export const PLAN_FACTS_STALE_DAYS = 90;
/** Our database is set to one fixed size (0.25 compute units, Neon project settings), so an always-awake month uses 0.25 CU-hours an hour. */
export const NEON_CU = 0.25;
/** Ringgit per US dollar for the "≈ RM" line under the totals. Display only, never used for billing. */
export const MYR_PER_USD = 4.16;

/** Where a number comes from. live = asked from the platform just now; ours = counted in our own database; plan = the plan's published fact; estimate = our guess. */
export type Source = "live" | "ours" | "plan" | "estimate";
export type Job = "site" | "data" | "ai" | "money" | "mail" | "code" | "worker";
export const JOBS: { id: Job; title: string; line: string }[] = [
  { id: "site", title: "The website", line: "Where the pages live and who may sign in" },
  { id: "data", title: "Records and files", line: "Where everything is kept" },
  { id: "ai", title: "AI", line: "What reads and thinks for us" },
  { id: "worker", title: "Mac mini", line: "Our own computer that works in Merimen" },
  { id: "money", title: "Payments", line: "How customers pay us" },
  { id: "mail", title: "Email", line: "How the site writes to users" },
  { id: "code", title: "Code", line: "Where the program is kept and checked" },
];

export type Meter = {
  label: string;
  used: number | null;
  /** null = no limit (shown as "no limit") */
  limit: number | null;
  unit: "bytes" | "gb" | "count" | "hours" | "usd" | "pct" | "minutes";
  source: Source;
  /** where this month will end at today's pace (only for monthly quotas) */
  projected?: number | null;
  /** a short reason when `used` is null */
  missing?: string;
  /** when the counter starts again from zero (ISO); none for things that do not reset, such as storage */
  resetsAt?: string | null;
  /** a one-off grant: the date is when it ends, not a reset */
  expires?: boolean;
};
export type Status = "ok" | "watch" | "act";
export type Platform = {
  id: string;
  name: string;
  job: Job;
  /** one plain sentence: what it does for us */
  does: string;
  plan: string;
  /** US$ a month; null = not known */
  monthlyUsd: number | null;
  costSource: Source;
  costNote: string;
  meters: Meter[];
  /** one plain sentence when something needs a look */
  warn?: string;
  status: Status;
  link: string;
};

/** Every number the live loaders could get. null = not available (no key, platform down, or not measured). */
export type Readings = {
  now: Date;
  neon: { dbBytes: number | null; cuHours: number | null; periodStart: string | null; periodEnd: string | null; missing?: string; /** "estimate" = no API key: 0.25 CU for every hour of the month so far */ estimated?: boolean };
  r2: { bytes: number | null; objects: number | null; missing?: string };
  anthropic: { monthUsd: number | null; source: Source; credit: { used: number; total: number; expires: string; purchasedLeft: number; purchasedAsOf: string; expired?: boolean; purchasedNow?: number } | null; missing?: string };
  jev: { monthCalls: number; monthUsd: number | null };
  resend: { month: number; today: number };
  payments: { lsSales: number; lsUsd: number; toyyibSales: number; mode: "test" | "live" };
  github: { minutes: number | null; runs: number | null; isPrivate: boolean | null; missing?: string };
  /** our own database could not be read: its counts are unknown, not zero */
  dbDown?: boolean;
  mac: { online: boolean; cpu: number | null; memUsedGb: number | null; memTotalGb: number | null; diskUsedGb: number | null; diskTotalGb: number | null; busy: number; slots: number | null };
};

const GB = 1024 ** 3;
const DB_DOWN = "Could not read our database";
/** Anthropic gave us a ONE-OFF US$200 API credit (granted 20 Nov, ends 23 Dec 2026; owner Console check 2026-12-10); we pay only above it. */
export const ANTHROPIC_FREE_USD = 200;
export const ANTHROPIC_EXPIRES = "2026-12-23";

/** Share of the plan used, 0-100+, or null when either side is unknown or there is no limit. */
export function pctOf(m: Pick<Meter, "used" | "limit">): number | null {
  if (m.used === null || m.limit === null || m.limit <= 0) return null;
  return (m.used / m.limit) * 100;
}

/** Where a monthly counter ends at today's pace. null for the first 3 days of the period: a few early events would project far past any limit. */
export const PROJECT_AFTER_MS = 3 * 86400_000;
export function projectMonth(used: number, start: Date, end: Date, now: Date): number | null {
  const gone = now.getTime() - start.getTime();
  const all = end.getTime() - start.getTime();
  if (gone < PROJECT_AFTER_MS || all <= 0) return null;
  return used * (all / gone);
}

/** Resend's monthly email count runs from the account's own day of the month, not the 1st (Resend usage page, checked 2026-12-08: resets on the 14th, 13:58 UTC). */
export const RESEND_CYCLE_DAY = 14;
export const RESEND_CYCLE_MINUTE = 13 * 60 + 58;

/** A monthly cycle that restarts on `day` (1-28) of each month at `minute` past midnight, UTC. */
export function cycleOf(now: Date, day: number, minute = 0) {
  const at = (y: number, m: number) => new Date(Date.UTC(y, m, day, 0, minute));
  const y = now.getUTCFullYear(), m = now.getUTCMonth();
  const start = now >= at(y, m) ? at(y, m) : at(y, m - 1);
  const end = at(start.getUTCFullYear(), start.getUTCMonth() + 1);
  return { start, end };
}

/** "Resets 1 Jan · in 24 days" pieces: the day in Malaysia time and whole days left (0 = today). */
export function countdown(iso: string, now: Date) {
  const at = new Date(iso);
  const myt = (d: Date) => new Date(d.getTime() + 8 * 3600_000).toISOString().slice(0, 10);
  const days = Math.round((Date.parse(myt(at)) - Date.parse(myt(now))) / 86400_000);
  return { day: at.toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "Asia/Kuala_Lumpur" }), days };
}
export const inDays = (n: number) => (n <= 0 ? "today" : n === 1 ? "tomorrow" : `in ${n} days`);

/** UTC calendar month around `now`, for counters that reset on the 1st. */
export function monthOf(now: Date) {
  const start = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), 1));
  const end = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() + 1, 1));
  return { start, end };
}

/** ok under 70 %, watch from 70 %, act from 90 % (of what is used, or of where the month will end). */
export function statusOf(meters: Meter[]): Status {
  let worst = 0;
  for (const m of meters) {
    if (m.limit === null || m.limit <= 0) continue;
    const p = pctOf(m) ?? 0; // glow follows the bar: used now only (owner 2026-12-08); the pace stays in the (i)
    worst = Math.max(worst, p);
  }
  return worst >= 90 ? "act" : worst >= 70 ? "watch" : "ok";
}
const worse = (a: Status, b: Status): Status => (a === "act" || b === "act" ? "act" : a === "watch" || b === "watch" ? "watch" : "ok");

/** Days from the check date; the page warns when the plan facts are this old. */
export function factsAgeDays(now: Date, checked = PLAN_FACTS_CHECKED) {
  return Math.floor((now.getTime() - new Date(checked + "T00:00:00Z").getTime()) / 86400_000);
}

/** The whole list, in the order of JOBS. Plan facts: checked PLAN_FACTS_CHECKED on each platform's own price page (link). */
export function platforms(r: Readings): Platform[] {
  const { start, end } = monthOf(r.now);
  const ac = r.anthropic.credit;
  // review r13: with no credit reading the grant's end still counts (from the config, as credit.ts): after it, nothing is free
  const grantOver = r.now.getTime() >= Date.parse(`${creditConfig().expires}T00:00:00Z`);
  const proj = (used: number | null) => (used === null ? null : projectMonth(used, start, end, r.now));

  // ---- Neon ----
  const nStart = r.neon.periodStart ? new Date(r.neon.periodStart) : start;
  const nEnd = r.neon.periodEnd ? new Date(r.neon.periodEnd) : end;
  const neonMeters: Meter[] = [
    { label: "Storage", used: r.neon.dbBytes, limit: 1 * GB, unit: "bytes", source: "live", missing: r.neon.dbBytes === null ? "Could not read" : undefined },
    { label: "Compute this month", used: r.neon.cuHours, limit: 100, unit: "hours", source: r.neon.estimated ? "estimate" : "live", projected: r.neon.cuHours === null ? null : projectMonth(r.neon.cuHours, nStart, nEnd, r.now), missing: r.neon.missing, resetsAt: nEnd.toISOString() },
  ];
  const neonCompute = neonMeters[1];
  const neonOver = neonCompute.projected != null && neonCompute.projected > 100;
  const neonDay = neonOver && neonCompute.used !== null && neonCompute.used < 100
    ? new Date(nStart.getTime() + (100 / neonCompute.used) * (r.now.getTime() - nStart.getTime())) : null;

  // ---- money ----
  const lsFees = r.payments.lsUsd * 0.05 + r.payments.lsSales * 0.5;
  const toyyibFees = (r.payments.toyyibSales * 1) / MYR_PER_USD;
  const macDisk: Meter = { label: "Storage", used: r.mac.diskUsedGb, limit: r.mac.diskTotalGb, unit: "gb", source: "live", missing: r.mac.diskUsedGb === null ? "Mac mini not reporting" : undefined };

  const list: Platform[] = [
    {
      id: "vercel", name: "Vercel", job: "site", plan: "Hobby plan",
      does: "Runs the website: every page, button and upload people use goes through it. It also holds the domain autopilotclaim.com.",
      monthlyUsd: 11.25 / 12, costSource: "estimate", costNote: "Hosting is free. The amount is the domain: about US$11 a year, shown per month. Pro is US$20 a month.",
      meters: [],
      warn: "The free plan is for non-commercial use. Move to Pro (US$20 a month) before charging customers.",
      status: "watch", link: "https://vercel.com/docs/plans/hobby",
    },
    {
      id: "turnstile", name: "Cloudflare Turnstile", job: "site", plan: "",
      does: "The small \"are you a person?\" check on sign-up, log-in and forgot-password, so robots cannot make accounts.",
      monthlyUsd: 0, costSource: "plan", costNote: "No limit on checks; up to 20 widgets (we use 1).",
      meters: [], status: "ok", link: "https://developers.cloudflare.com/turnstile/",
    },
    {
      id: "neon", name: "Neon", job: "data", plan: "",
      does: "The database: users, cases, case steps, payments and the AI bill are all written here.",
      monthlyUsd: 0, costSource: "plan", costNote: `Free plan. Launch plan is usage-based (about US$19 a month for a site this size).${r.neon.estimated ? " Compute is our estimate: the database never sleeps (the Mac mini checks in every 30 s), so it counts 0.25 compute for every hour." : ""}`,
      meters: neonMeters,
      warn: neonOver ? `${r.neon.estimated ? "By our estimate, at" : "At"} this pace the free compute runs out${neonDay ? ` around ${countdown(neonDay.toISOString(), r.now).day} (${inDays(countdown(neonDay.toISOString(), r.now).days)})` : ""}; then the database stops until it resets on ${countdown(nEnd.toISOString(), r.now).day}. Move to the Launch plan before that.` : undefined,
      status: statusOf(neonMeters), link: "https://neon.com/docs/introduction/plans",
    },
    {
      id: "r2", name: "Cloudflare R2", job: "data", plan: "Auto-delete after 30 days",
      does: "Keeps the case files: the PDF bundles and car photos users upload. Files of closed cases are deleted automatically (bucket rule: 30 days after last written); open cases that are still moving get their files written again so they are kept (a case with no activity for about 30 days is deleted too). The Mac mini downloads them from here.",
      monthlyUsd: r.r2.bytes !== null && r.r2.bytes > 10 * GB ? ((r.r2.bytes - 10 * GB) / GB) * 0.015 : 0, costSource: r.r2.bytes === null ? "plan" : "live",
      costNote: "Files of closed cases are deleted automatically within 30 days of closing (bucket lifecycle rule); open cases that are still moving are exempt (a daily job writes their files again), a case stuck for about 30 days is deleted too. Free up to 10 GB, then US$0.015 per GB a month. Downloads are free.",
      meters: [
        { label: "Storage", used: r.r2.bytes, limit: 10 * GB, unit: "bytes", source: "live", missing: r.r2.missing },
        { label: "Files", used: r.r2.objects, limit: null, unit: "count", source: "live", missing: r.r2.missing },
      ],
      status: "ok", link: "https://developers.cloudflare.com/r2/pricing/",
    },
    {
      id: "anthropic", name: "Anthropic (Claude)", job: "ai", plan: "API",
      does: "The AI (Claude) that reads the claim documents on the website, and plans the parts and labour on the Mac mini. The nightly security scan of the code uses it too.",
      monthlyUsd: ac ? (ac.expired ? r.anthropic.monthUsd ?? Math.max(0, ac.used - ac.total) : Math.max(0, ac.used - ac.total)) : r.anthropic.monthUsd === null ? null : grantOver ? r.anthropic.monthUsd : Math.max(0, r.anthropic.monthUsd - creditConfig().total), costSource: r.anthropic.source,
      costNote: ac
        ? `Same numbers as the Claude Console. Free credit: US$${ac.used.toFixed(2)} of US$${ac.total.toFixed(2)} used since the grant, one-off, ends ${countdown(`${ac.expires}T00:00:00Z`, r.now).day}${r.anthropic.source === "live" ? " (Anthropic's own bill, a few hours behind)" : ""}. ${ac.expired ? "The free credit has ended: every call is now paid from the bought credit (the monthly figure is this whole month's spend)" : "We pay only above it"}. Bought credit left: about US$${(ac.purchasedNow ?? ac.purchasedLeft).toFixed(2)} (US$${ac.purchasedLeft.toFixed(2)} read in the Console on ${ac.purchasedAsOf}, less the paid use since; Anthropic's API cannot read it)${(ac.purchasedNow ?? ac.purchasedLeft) < 5 ? ". ALMOST USED UP: top up in the Claude Console" : ""}.`
        : `${r.anthropic.monthUsd === null ? "Spend this month unknown." : `US$${r.anthropic.monthUsd.toFixed(2)} used this month so far${r.anthropic.source === "live" ? ", from Anthropic's own bill (a few hours behind)" : ", counted by our app"}.`} ${grantOver ? "The one-off free credit has ended: every call is paid from the bought credit, whose balance is unknown right now (Anthropic's bill could not be read)." : `The free credit is a one-off US$${creditConfig().total} that ends ${countdown(`${creditConfig().expires}T00:00:00Z`, r.now).day}; we pay only above it.`}`,
      meters: !ac && grantOver ? [] : [{ label: "Free credit (one-off)", used: ac ? ac.used : r.anthropic.monthUsd, limit: ac ? ac.total : creditConfig().total, unit: "usd", source: r.anthropic.source, missing: r.anthropic.missing, expires: true, resetsAt: `${ac ? ac.expires : creditConfig().expires}T00:00:00Z`, projected: ac ? projectMonth(ac.used, new Date(`${creditConfig().since}T00:00:00Z`), new Date(`${ac.expires}T00:00:00Z`), r.now) : proj(r.anthropic.monthUsd) }],
      // review r12: low bought credit marks the tile itself (it was only a sentence inside the cost note)
      ...(!ac && grantOver ? { warn: "The free credit has ended and the bought credit could not be read: check the balance in the Claude Console.", status: "watch" as Status } : ac && (ac.purchasedNow ?? ac.purchasedLeft) < 5 ? { warn: `Bought credit is almost used up (about US$${(ac.purchasedNow ?? ac.purchasedLeft).toFixed(2)} left): top up in the Claude Console.`, status: "act" as Status } : { status: "ok" as Status }),
      link: "https://www.anthropic.com/pricing",
    },
    {
      id: "jev", name: "TypeSafe (Jev)", job: "ai", plan: "",
      does: "A second AI that double-checks the AI's reading (for example which insurer the case is for) and warns when they disagree. It only reads text, never photos.",
      monthlyUsd: 0, costSource: "plan",
      costNote: r.dbDown ? `Free for us. ${DB_DOWN}.` : `Free for us. ${r.jev.monthCalls} calls this month.`,
      meters: [], status: "ok", link: "https://typesafe.ai",
    },
    {
      id: "hf", name: "Hugging Face", job: "ai", plan: "",
      does: "A private shelf for our photo-naming model. The Mac mini downloads it from here; the naming itself runs on the Mac mini.",
      monthlyUsd: 0, costSource: "plan", costNote: "Free for a private model of this size.",
      meters: [], status: "ok", link: "https://huggingface.co/pricing",
    },
    {
      id: "mac", name: "Mac mini", job: "worker", plan: "Our own machine",
      does: "Our own computer in the office. It logs in to Merimen, creates each case, enters the parts and labour, and checks the result.",
      monthlyUsd: 0, costSource: "plan", costNote: "Our own machine, already paid for (owner 2026-12-08). Only its electricity, a few ringgit a month, is not counted.",
      meters: [
        { label: "Memory", used: r.mac.memUsedGb, limit: r.mac.memTotalGb, unit: "gb", source: "live", missing: r.mac.memUsedGb === null ? "Mac mini not reporting" : undefined },
        macDisk,
      ],
      warn: r.dbDown ? "Could not read the Mac mini's check-in from our database, so its state is unknown." : !r.mac.online ? "The Mac mini is offline: cases wait at the Merimen steps until it is back."
        : (pctOf(macDisk) ?? 0) >= 90 ? `Its disk is ${Math.round(pctOf(macDisk) ?? 0)}% full. When it is full the Mac mini cannot save case files; clear old files or add a drive.` : undefined,
      status: "ok", link: "/admin/flow", // always green (owner 2026-12-08); the (i) still says why
    },
    {
      id: "lemonsqueezy", name: "Lemon Squeezy", job: "money", plan: r.payments.mode === "live" ? "No monthly fee" : "No monthly fee · test mode",
      does: "Takes card and PayPal payments when a customer buys case credits. It sends the money to us after its fee.",
      monthlyUsd: r.dbDown ? null : lsFees, costSource: "ours", costNote: r.dbDown ? `5% + US$0.50 per sale. ${DB_DOWN}.` : `5% + US$0.50 per sale. ${r.payments.lsSales} sale${r.payments.lsSales === 1 ? "" : "s"} this month.`,
      meters: [], status: "ok", link: "https://www.lemonsqueezy.com/pricing",
    },
    {
      id: "toyyibpay", name: "toyyibPay", job: "money", plan: r.payments.mode === "live" ? "No monthly fee" : "No monthly fee · test mode",
      does: "Takes FPX online-banking payments from Malaysian banks.",
      monthlyUsd: r.dbDown ? null : toyyibFees, costSource: "ours", costNote: r.dbDown ? `RM1 per paid bill. ${DB_DOWN}.` : `RM1 per paid bill. ${r.payments.toyyibSales} paid this month.`,
      meters: [], status: "ok", link: "https://toyyibpay.com",
    },
    {
      id: "resend", name: "Resend", job: "mail", plan: "3,000 emails a month",
      does: "Sends the site's emails: sign-up codes, log-in codes and password resets.",
      monthlyUsd: 0, costSource: "plan", costNote: "Free up to 3,000 emails a month and 100 a day. Pro is US$20 a month.",
      meters: [
        { label: "Emails this month", used: r.dbDown ? null : r.resend.month, missing: r.dbDown ? DB_DOWN : undefined, limit: 3000, unit: "count", source: "ours", projected: projectMonth(r.resend.month, cycleOf(r.now, RESEND_CYCLE_DAY, RESEND_CYCLE_MINUTE).start, cycleOf(r.now, RESEND_CYCLE_DAY, RESEND_CYCLE_MINUTE).end, r.now), resetsAt: cycleOf(r.now, RESEND_CYCLE_DAY, RESEND_CYCLE_MINUTE).end.toISOString() },
        { label: "Emails today", used: r.dbDown ? null : r.resend.today, missing: r.dbDown ? DB_DOWN : undefined, limit: 100, unit: "count", source: "ours", resetsAt: new Date(Date.UTC(r.now.getUTCFullYear(), r.now.getUTCMonth(), r.now.getUTCDate() + 1)).toISOString() },
      ],
      status: "ok", link: "https://resend.com/pricing",
    },
    {
      id: "github", name: "GitHub", job: "code", plan: r.github.isPrivate === false ? "Public code" : "",
      does: "Keeps the program's code and runs the automatic checks and security scan before a change goes live.",
      monthlyUsd: 0, costSource: "plan",
      costNote: r.github.isPrivate === false ? "Check minutes are free while the code is public. If it goes private: 2,000 free minutes, then about US$0.008 a minute." : "2,000 free check minutes a month, then about US$0.008 a minute.",
      meters: [{ label: "Check minutes this month", used: r.github.minutes, limit: r.github.isPrivate === false ? null : 2000, unit: "minutes", source: "live", projected: proj(r.github.minutes), missing: r.github.missing, resetsAt: end.toISOString() }],
      status: "ok", link: "https://docs.github.com/en/billing/managing-billing-for-your-products/managing-billing-for-github-actions/about-billing-for-github-actions",
    },
  ];
  // a meter rule can only make a platform's own status worse, never hide its warning
  return list.map((p) => ({ ...p, status: p.id === "mac" || p.id === "vercel" ? p.status : worse(p.status, statusOf(p.meters)) }));
}

/** Known monthly total, and how many platforms have no number yet. */
export function totals(list: Platform[]) {
  const known = list.filter((p) => p.monthlyUsd !== null);
  return { usd: known.reduce((a, p) => a + (p.monthlyUsd ?? 0), 0), unknown: list.length - known.length, paid: known.filter((p) => (p.monthlyUsd ?? 0) >= 0.005).length, free: known.filter((p) => (p.monthlyUsd ?? 0) < 0.005).length };
}

/** "13 MB", "1.0 GB", "3,000", "42.7 h", "US$12.40" */
export function fmtAmount(n: number | null, unit: Meter["unit"]): string {
  if (n === null) return "–";
  if (unit === "bytes") return n >= GB ? `${(n / GB).toFixed(n >= 10 * GB ? 0 : 1)} GB` : n >= 1024 ** 2 ? `${Math.round(n / 1024 ** 2)} MB` : `${Math.round(n / 1024)} KB`;
  if (unit === "gb") return `${n >= 100 ? Math.round(n) : n.toFixed(1)} GB`;
  if (unit === "hours") return `${n >= 10 ? Math.round(n) : n.toFixed(1)} h`;
  if (unit === "minutes") return `${Math.round(n).toLocaleString("en-US")} min`;
  if (unit === "usd") return `US$${n.toFixed(2)}`;
  if (unit === "pct") return `${Math.round(n)}%`;
  return Math.round(n).toLocaleString("en-US");
}
