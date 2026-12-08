import type { ReactNode } from "react";
import { AppleMark } from "@/components/admin/flow/explain";
import { IconChip, IconClock, IconCode, IconComputer, IconCost, IconDb, IconErrors, IconGauge, IconGlobe, IconInfo, IconMail, IconNext, IconOk, IconPlatforms } from "@/app/admin/_icons";
import { InfoTip } from "./info-tip";
import { JOBS, MYR_PER_USD, PLAN_FACTS_CHECKED, countdown, fmtAmount, inDays, pctOf, totals, type Job, type Meter, type Platform, type Source, type Status } from "@/lib/admin/platforms";

// The admin Platforms page: every outside service the product runs on. Server-rendered; the (i) tips are the only client part.
// Layout: one list grouped by job (owner picked "B with 按用途分组", 2026-12-08).

const JOB_TINT: Record<Job, string> = {
  site: "bg-[#e8f0fe] text-[#1a56db]", data: "bg-[#e6f6ee] text-[#0e7a43]", ai: "bg-[#f3ecfd] text-[#7a3fd1]", worker: "bg-[#eef0f3] text-[#1f2937]",
  money: "bg-[#fff4e0] text-[#a85d00]", mail: "bg-[#fde8f0] text-[#c0266d]", code: "bg-[#eceff4] text-[#3b4252]",
};
const JOB_ICON: Record<Job, (p: { size?: number; className?: string }) => ReactNode> = {
  site: IconGlobe, data: IconDb, ai: IconChip, worker: IconComputer, money: IconCost, mail: IconMail, code: IconCode,
};
const JOB_BAR: Record<Job, string> = { site: "#3b74f0", data: "#17a35a", ai: "#8b5cf6", worker: "#1f2937", money: "#f59e0b", mail: "#e0457b", code: "#64748b" };
const SOURCE: Record<Source, { word: string; dot: string; title: string }> = {
  live: { word: "Live", dot: "bg-[#12a150]", title: "Asked from the platform just now" },
  ours: { word: "Our count", dot: "bg-ice", title: "Counted in our own database" },
  plan: { word: "Plan fact", dot: "bg-hair2", title: `From the platform's price page, checked ${PLAN_FACTS_CHECKED}` },
  estimate: { word: "Estimate", dot: "bg-amber", title: "Our own guess, not a bill" },
};
const STATUS: Record<Status, { word: string; cls: string }> = {
  ok: { word: "OK", cls: "bg-gotint text-go" },
  watch: { word: "Watch", cls: "bg-ambertint text-amber" },
  act: { word: "Act now", cls: "bg-[#fdecea] text-[#c22a21]" },
};

export const money = (n: number | null) => (n === null ? "–" : n < 0.005 ? "US$0" : `US$${n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`);
const rm = (n: number) => `≈ RM${Math.round(n * MYR_PER_USD).toLocaleString("en-US")}`;

// The owner's logo set (2026-12-08), 128 px tiles in public/admin/platforms. Platforms with no logo keep a letter tile; the Mac mini uses the Apple mark, as on the Workflow page.
const LOGO: Record<string, string> = {
  vercel: "vercel", turnstile: "cloudflare", r2: "cloudflare", neon: "neon", anthropic: "anthropic", jev: "jev", hf: "hf",
  lemonsqueezy: "lemonsqueezy", toyyibpay: "toyyibpay", resend: "resend", github: "github",
};
function Mark({ p, size = 40 }: { p: Platform; size?: number }) {
  const box = { width: size, height: size };
  if (LOGO[p.id]) return <img src={`/admin/platforms/${LOGO[p.id]}.png`} alt="" width={size} height={size} className="shrink-0 rounded-[12px] border border-hairsoft object-cover" style={box} />;
  if (p.id === "mac") return <span aria-hidden="true" className="flex shrink-0 items-center justify-center rounded-[12px] bg-[#1d1d1f] text-white" style={box}>{/* the apple's body sits low in its box (the leaf is light), so it is lifted a little to look centred */}<AppleMark size={size * 0.5} className="-translate-x-[3%] -translate-y-[9%]" /></span>;
  return <span aria-hidden="true" className={`flex shrink-0 items-center justify-center rounded-[12px] font-display font-semibold ${JOB_TINT[p.job]}`} style={{ width: size, height: size, fontSize: size * 0.42 }}>{p.name.slice(0, 1)}</span>;
}
export function SourceTag({ s }: { s: Source }) {
  const v = SOURCE[s];
  return <span title={v.title} className="inline-flex items-center gap-1.5 whitespace-nowrap text-[12px] font-medium text-mute"><span className={`h-1.5 w-1.5 rounded-full ${v.dot}`} />{v.word}</span>;
}
function StatusTag({ s }: { s: Status }) {
  return <span className={`inline-flex whitespace-nowrap rounded-full px-2 py-0.5 text-[12px] font-semibold ${STATUS[s].cls}`}>{STATUS[s].word}</span>;
}

/** Status without words (owner 2026-12-08 "let the visual do the explaining"). The word stays for screen readers and on hover.
 *  1 = a glowing ring round the logo (the Workflow page's outline), 2 = a coloured edge down the row, 3 = an icon. */
export type StatusLook = "1" | "2" | "3";
const GLOW: Record<Status, string> = {
  ok: "shadow-[0_0_0_2px_#12a150,0_0_14px_-1px_rgb(18_161_80/0.55)]",
  watch: "shadow-[0_0_0_2px_#f59e0b,0_0_16px_-1px_rgb(245_158_11/0.65)]",
  act: "shadow-[0_0_0_2px_#e5352b,0_0_18px_0px_rgb(229_53_43/0.65)]",
};
const EDGE: Record<Status, string> = { ok: "bg-[#12a150]", watch: "bg-[#f59e0b]", act: "bg-[#e5352b]" };
function GlowMark({ p, size }: { p: Platform; size: number }) {
  return <span role="img" aria-label={STATUS[p.status].word} title={STATUS[p.status].word} className={`inline-flex shrink-0 rounded-[12px] ${GLOW[p.status]}`}><Mark p={p} size={size} /></span>;
}
function StatusIcon({ s }: { s: Status }) {
  const v = s === "ok" ? { I: IconOk, c: "text-[#12a150]" } : s === "watch" ? { I: IconClock, c: "text-[#d97706]" } : { I: IconErrors, c: "text-[#e5352b]" };
  return <span role="img" aria-label={STATUS[s].word} title={STATUS[s].word} className={`inline-flex ${v.c}`}><v.I size={17} /></span>;
}

/** One quota: name, "used / limit", a bar, and a thin mark where the month will end at today's pace. A number we could not read is a dash with the reason. */
export function MeterRow({ m, compact, now }: { m: Meter; compact?: boolean; now: Date }) {
  const reset = m.resetsAt ? countdown(m.resetsAt, now) : null;
  const pct = pctOf(m);
  const proj = m.projected != null && m.limit ? (m.projected / m.limit) * 100 : null;
  const worst = pct ?? 0; // colour = how much is used now (owner 2026-12-08); the pace shows as the black mark and red text
  const tone = pct === null ? "bg-hair2" : worst >= 90 ? "bg-[#e5352b]" : worst >= 70 ? "bg-[#f59e0b]" : "bg-[#12a150]";
  const value = m.used === null ? "–" : m.limit === null ? fmtAmount(m.used, m.unit) : `${fmtAmount(m.used, m.unit)} / ${fmtAmount(m.limit, m.unit)}`;
  return (
    <div className="min-w-0">
      <div className="flex items-baseline justify-between gap-2">
        <span className="truncate text-[13px] font-medium text-mute">{m.label}</span>
        <span className="num whitespace-nowrap text-[14px] font-semibold text-fg">{value}{pct !== null ? <span className="ml-1.5 text-[12px] font-medium text-mute">{Math.round(pct)}%</span> : null}</span>
      </div>
      <div className="relative mt-1.5 h-2 rounded-full bg-hair" role="img" aria-label={`${m.label}: ${value}${pct !== null ? `, ${Math.round(pct)}% used` : ""}`}>
        <div className={`h-full rounded-full ${tone}`} style={{ width: `${Math.max(m.used ? 2 : 0, Math.min(100, pct ?? 0))}%` }} />
        {proj !== null && proj > (pct ?? 0) + 1 ? <span title="Where this month ends at today's pace" className="absolute -top-1 h-4 w-0.5 rounded bg-fg/70" style={{ left: `calc(${Math.min(100, proj)}% - 1px)` }} /> : null}
      </div>
      {!compact || m.used === null || proj !== null || reset ? (
        <p className="mt-1 flex flex-wrap items-center gap-x-3 text-[12px] text-mute">
          {m.used === null ? <span>{m.missing ?? "Not measured"}</span> : <SourceTag s={m.source} />}
          {m.limit === null && m.used !== null ? <span>no limit</span> : null}
          {proj !== null && m.projected != null ? <span className={proj >= 100 ? "font-semibold text-[#c22a21]" : ""}>month ends ≈ {fmtAmount(m.projected, m.unit)}{proj >= 100 ? " (over)" : ""}</span> : null}
          {reset ? <span className="whitespace-nowrap">resets {reset.day} · <b className="font-semibold text-fg">{inDays(reset.days)}</b></span> : null}
        </p>
      ) : null}
    </div>
  );
}

/** One quota on one line (label, thin bar, value), and a small second line only for the reset day, month-end pace or why it is missing. */
export function MiniMeter({ m, now }: { m: Meter; now: Date }) {
  const reset = m.resetsAt ? countdown(m.resetsAt, now) : null;
  const pct = pctOf(m);
  const proj = m.projected != null && m.limit ? (m.projected / m.limit) * 100 : null;
  const worst = pct ?? 0; // colour = how much is used now (owner 2026-12-08); the pace shows as the black mark and red text
  const tone = pct === null ? "bg-hair2" : worst >= 90 ? "bg-[#e5352b]" : worst >= 70 ? "bg-[#f59e0b]" : "bg-[#12a150]";
  const value = m.used === null ? "–" : m.limit === null ? fmtAmount(m.used, m.unit) : `${fmtAmount(m.used, m.unit)} / ${fmtAmount(m.limit, m.unit)}`;
  const over = proj !== null && proj >= 100;
  return (
    <div className="min-w-0">
      <div className="grid grid-cols-[6.5rem_minmax(2.5rem,1fr)_auto] items-center gap-2.5">
        <span className="truncate text-[12px] font-medium text-mute" title={m.label}>{m.label.replace(/ this month$/, "")}</span>
        <span className="relative h-1.5 rounded-full bg-hair" role="img" aria-label={`${m.label}: ${value}${pct !== null ? `, ${Math.round(pct)}% used` : ""}`}>
          <span className={`block h-full rounded-full ${tone}`} style={{ width: `${Math.max(m.used ? 3 : 0, Math.min(100, pct ?? 0))}%` }} />
          {proj !== null && proj > (pct ?? 0) + 1 ? <span title="Where this month ends at today's pace" className="absolute -top-[3px] h-3 w-0.5 rounded bg-fg/70" style={{ left: `calc(${Math.min(100, proj)}% - 1px)` }} /> : null}
        </span>
        <span className="num whitespace-nowrap text-right text-[13px] font-semibold text-fg">{value}</span>
      </div>
      {m.used === null || reset || over ? (
        <p className="mt-0.5 pl-[7.125rem] text-[11px] leading-tight text-mute">
          {m.used === null ? (m.missing ?? "Not measured") : null}
          {over && m.projected != null ? <span className="font-semibold text-[#c22a21]">ends ≈ {fmtAmount(m.projected, m.unit)} (over){reset ? " · " : ""}</span> : null}
          {reset && m.used !== null ? <span className="whitespace-nowrap">resets {reset.day} · <b className="font-semibold text-fg">{inDays(reset.days)}</b></span> : null}
        </p>
      ) : null}
    </div>
  );
}

/** Nothing to pay this month: the word "Free" stands where the price would be, never "US$0" (owner 2026-12-08). */
const isFree = (n: number | null) => n !== null && n < 0.005;
function Free({ size = 17 }: { size?: number }) {
  return <span className="font-display font-semibold leading-none text-go" style={{ fontSize: size }}>Free</span>;
}
function Cost({ p, big }: { p: Platform; big?: boolean }) {
  if (isFree(p.monthlyUsd)) return <div className="text-right"><Free size={big ? 22 : 17} /></div>;
  return (
    <div className="text-right">
      <p className={`num font-display font-semibold leading-none text-fg ${big ? "text-[22px]" : "text-[17px]"}`}>{money(p.monthlyUsd)}<span className="ml-0.5 text-[12px] font-medium text-mute">/mo</span></p>
      <div className="mt-1 flex justify-end"><SourceTag s={p.costSource} /></div>
    </div>
  );
}


function Summary({ list, children }: { list: Platform[]; children?: ReactNode }) {
  const t = totals(list);
  const look = list.filter((p) => p.status !== "ok");
  return (
    <div className="mb-4 grid gap-3 lg:grid-cols-[minmax(0,2.2fr)_minmax(0,1fr)]">
      <div className="rounded-[20px] bg-panel p-5 sm:p-6">
        <p className="text-[13px] font-medium text-mute">Cost this month</p>
        <p className="num mt-2 font-display text-[40px] font-semibold leading-none tracking-tight text-fg sm:text-[48px]">{money(t.usd)}<span className="ml-2.5 text-[17px] font-medium text-mute">{rm(t.usd)}</span></p>
        <p className="mt-2.5 text-[13px] text-mute">{t.paid} paid · {t.free} free{t.unknown ? ` · ${t.unknown} without a number` : ""}</p>
        {children}
      </div>
      <div className="grid content-start gap-3">
        <div className="flex items-center gap-3 rounded-[16px] bg-panel px-4 py-3">
          <span className="num font-display text-[22px] font-semibold leading-none text-fg">{look.length}</span>
          <span className="min-w-0 text-[12px] leading-snug text-mute"><b className="font-medium text-fg">Needs a look</b><br />{look.length ? look.map((p) => p.name).join(" · ") : "Every platform is inside its plan"}</span>
        </div>
        <div className="rounded-[16px] bg-panel px-4 py-3 text-[12px] leading-snug text-mute">
          <b className="font-medium text-fg">How to read this</b> · bar = how much of the plan is used; black mark = where the month ends at today&apos;s pace.
          <span className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1">{(["live", "ours", "plan", "estimate"] as Source[]).map((s) => <SourceTag key={s} s={s} />)}</span>
        </div>
      </div>
    </div>
  );
}

/** Where the money goes: one bar split by platform, biggest first. */
function MoneySplit({ list }: { list: Platform[] }) {
  const t = totals(list);
  const paid = list.filter((p) => (p.monthlyUsd ?? 0) >= 0.005).sort((a, b) => (b.monthlyUsd ?? 0) - (a.monthlyUsd ?? 0));
  if (!paid.length) return null;
  return (
    <div className="mt-4">
      <div className="flex h-2.5 overflow-hidden rounded-full bg-hair" role="img" aria-label="Where the money goes">
        {paid.map((p) => <span key={p.id} title={`${p.name}: ${money(p.monthlyUsd)}`} style={{ width: `${((p.monthlyUsd ?? 0) / Math.max(t.usd, 0.01)) * 100}%`, background: JOB_BAR[p.job] }} className="h-full border-r border-panel last:border-0" />)}
      </div>
      <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-mute">
        {paid.map((p) => <li key={p.id} className="flex items-center gap-1.5"><span className="h-2 w-2 rounded-full" style={{ background: JOB_BAR[p.job] }} />{p.name} <span className="num font-semibold text-fg">{money(p.monthlyUsd)}</span></li>)}
      </ul>
    </div>
  );
}

const COLS = "lg:grid-cols-[minmax(0,15rem)_minmax(0,1fr)_minmax(0,17rem)_8.5rem]";

/** One platform as one row: name, what it does, its most used quota (with reset day), cost a month. A click opens its other quotas and notes. */
function Row({ p, now }: { p: Platform; now: Date }) {
  const main = [...p.meters].sort((a, b) => (pctOf(b) ?? -1) - (pctOf(a) ?? -1))[0];
  return (
    <li>
      <details className="group">
        <summary className={`grid cursor-pointer list-none grid-cols-[minmax(0,1fr)_auto] gap-x-4 gap-y-2 px-4 py-3.5 hover:bg-bay sm:px-5 lg:items-center lg:gap-5 ${COLS}`}>
          <span className="flex min-w-0 items-center gap-3"><Mark p={p} size={34} /><span className="min-w-0"><span className="flex flex-wrap items-center gap-2 text-[15px] font-semibold text-fg">{p.name}<StatusTag s={p.status} />{p.warn ? <InfoTip text={p.warn} tone={p.status === "act" ? "act" : "warn"} /> : null}</span>{p.plan ? <span className="block truncate text-[12px] text-mute">{p.plan}</span> : null}</span></span>
          <span className="order-3 col-span-2 text-[13px] leading-snug text-mute lg:order-none lg:col-span-1">{p.does}</span>
          <span className="order-4 col-span-2 lg:order-none lg:col-span-1">{main ? <MeterRow m={main} compact now={now} /> : <span className="text-[13px] text-mute" aria-label="No quota to watch">–</span>}</span>
          <span className="order-2 flex items-start gap-1.5 lg:order-none"><Cost p={p} /><IconNext size={14} className="mt-1 text-mute transition-transform group-open:rotate-90" /></span>
        </summary>
        <div className="border-t border-hairsoft bg-bay px-4 py-3 sm:px-5 lg:pl-[18.5rem]">
          {p.meters.length > 1 ? <div className="mb-3 grid gap-3 sm:grid-cols-2">{p.meters.map((x) => <MeterRow key={x.label} m={x} now={now} />)}</div> : null}
          <p className="text-[12px] text-mute">{p.costNote}</p>
        </div>
      </details>
    </li>
  );
}

export type Density = "a" | "b" | "c";
const COLS_A = "lg:grid-cols-[minmax(0,14rem)_minmax(0,1fr)_minmax(0,21rem)_7.5rem]";

/** A: no opening; every quota sits in the row on one line each, the cost note is an (i) by the price. */
function RowA({ p, now, sv = "1" }: { p: Platform; now: Date; sv?: StatusLook }) {
  return (
    <li className={`relative grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 gap-y-2 px-4 py-3 sm:px-5 lg:items-center lg:gap-5 ${COLS_A}`}>
      {sv === "2" ? <span role="img" aria-label={STATUS[p.status].word} title={STATUS[p.status].word} className={`absolute inset-y-2 left-0 w-1 rounded-r-full ${EDGE[p.status]}`} /> : null}
      <span className="flex min-w-0 items-center gap-3">{sv === "1" ? <GlowMark p={p} size={30} /> : <Mark p={p} size={30} />}<span className="min-w-0"><span className="flex flex-wrap items-center gap-1.5 text-[14px] font-semibold text-fg">{p.name}{sv === "3" ? <StatusIcon s={p.status} /> : null}{p.warn ? <InfoTip text={p.warn} tone={p.status === "act" ? "act" : "warn"} /> : null}</span>{p.plan ? <span className="block truncate text-[12px] text-mute">{p.plan}</span> : null}</span></span>
      <span className="order-3 col-span-2 line-clamp-2 text-[13px] leading-snug text-mute lg:order-none lg:col-span-1">{p.does}</span>
      <span className="order-4 col-span-2 space-y-1.5 lg:order-none lg:col-span-1">{p.meters.length ? p.meters.map((m) => <MiniMeter key={m.label} m={m} now={now} />) : <span className="text-[13px] text-mute" aria-label="No quota to watch">–</span>}</span>
      <span className="order-2 flex items-start justify-end gap-1.5 lg:order-none"><Cost p={p} /><span className="mt-[-2px]"><InfoTip text={p.costNote} tone="info" /></span></span>
    </li>
  );
}

/** B: a slim row with the busiest quota; opening it shows only the other quotas (never the same bar twice) and the cost note. */
const COLS_B = "lg:grid-cols-[minmax(0,14rem)_minmax(0,1fr)_minmax(0,19rem)_9.5rem]";
function RowB({ p, now }: { p: Platform; now: Date }) {
  const sorted = [...p.meters].sort((a, b) => (pctOf(b) ?? -1) - (pctOf(a) ?? -1));
  const [main, ...rest] = sorted;
  return (
    <li>
      <details className="group">
        <summary className={`grid cursor-pointer list-none grid-cols-[minmax(0,1fr)_auto] gap-x-4 gap-y-1.5 px-4 py-2.5 hover:bg-bay sm:px-5 lg:items-center lg:gap-5 ${COLS_B}`}>
          <span className="flex min-w-0 items-center gap-3"><Mark p={p} size={28} /><span className="flex min-w-0 flex-wrap items-center gap-1.5 text-[14px] font-semibold text-fg">{p.name}<StatusTag s={p.status} />{p.warn ? <InfoTip text={p.warn} tone={p.status === "act" ? "act" : "warn"} /> : null}</span></span>
          <span className="order-3 col-span-2 truncate text-[13px] text-mute lg:order-none lg:col-span-1" title={p.does}>{p.does}</span>
          <span className="order-4 col-span-2 lg:order-none lg:col-span-1">{main ? <MiniMeter m={main} now={now} /> : <span className="text-[13px] text-mute" aria-label="No quota to watch">–</span>}</span>
          <span className="order-2 flex items-center justify-end gap-1.5 lg:order-none">{isFree(p.monthlyUsd) ? <Free size={16} /> : <span className="num font-display text-[16px] font-semibold text-fg">{money(p.monthlyUsd)}<span className="ml-0.5 text-[11px] font-medium text-mute">/mo</span></span>}{rest.length ? <span className="rounded-full bg-hair px-1.5 text-[11px] font-semibold text-mute">+{rest.length}</span> : null}<IconNext size={13} className="text-mute transition-transform group-open:rotate-90" /></span>
        </summary>
        <div className="grid gap-x-8 gap-y-1.5 border-t border-hairsoft bg-bay px-4 py-2.5 sm:px-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,21rem)] lg:pl-[18.25rem]">
          <p className="text-[12px] leading-snug text-mute">{p.plan ? `${p.plan} · ` : ""}{p.costNote} <SourceTag s={p.costSource} /></p>
          {rest.length ? <div className="space-y-1.5">{rest.map((m) => <MiniMeter key={m.label} m={m} now={now} />)}</div> : null}
        </div>
      </details>
    </li>
  );
}

/** C: small tiles, two or three across per job; everything is visible, no opening. */
function Tile({ p, now }: { p: Platform; now: Date }) {
  return (
    <li className="flex min-w-0 flex-col gap-2.5 rounded-[16px] border border-hairsoft bg-panel p-3.5">
      <div className="flex items-start gap-2.5">
        <Mark p={p} size={30} />
        <div className="min-w-0 flex-1"><p className="flex flex-wrap items-center gap-1.5 text-[14px] font-semibold text-fg">{p.name}<StatusTag s={p.status} />{p.warn ? <InfoTip text={p.warn} tone={p.status === "act" ? "act" : "warn"} /> : null}</p>{p.plan ? <p className="truncate text-[12px] text-mute">{p.plan}</p> : null}</div>
        <div className="flex items-start gap-1">{isFree(p.monthlyUsd) ? <Free size={16} /> : <p className="num whitespace-nowrap font-display text-[16px] font-semibold text-fg">{money(p.monthlyUsd)}<span className="ml-0.5 text-[11px] font-medium text-mute">/mo</span></p>}<InfoTip text={`${p.costNote} (${SOURCE[p.costSource].word})`} tone="info" /></div>
      </div>
      <p className="line-clamp-2 text-[12px] leading-snug text-mute">{p.does}</p>
      {p.meters.length ? <div className="space-y-1.5 border-t border-hairsoft pt-2.5">{p.meters.map((m) => <MiniMeter key={m.label} m={m} now={now} />)}</div> : null}
    </li>
  );
}

/** The page (owner 2026-12-08: layout B, grouped by job): one list in a fixed-height box, a heading row per job with its total. */
export function PlatformsView({ list, now, d = "a", sv = "1" }: { list: Platform[]; now: Date; d?: Density; sv?: StatusLook }) {
  const t = totals(list);
  return (
    <>
      <Summary list={list}><MoneySplit list={list} /></Summary>
      <section className="overflow-hidden rounded-[22px] bg-panel">
        {d === "c" ? null : <div className={`hidden gap-5 border-b border-hairsoft px-5 py-2.5 text-[12px] font-semibold text-mute lg:grid ${d === "b" ? COLS_B : COLS_A}`}>
          <span className="flex items-center gap-1.5"><IconPlatforms size={14} />Platform</span><span className="flex items-center gap-1.5"><IconInfo size={14} />What it does</span><span className="flex items-center gap-1.5"><IconGauge size={14} />Most used part of the plan</span><span className="flex items-center justify-end gap-1.5"><IconCost size={14} />A month</span>
        </div>}
        <div className="app-scroll max-h-[72vh] overflow-auto">
          {JOBS.map((j) => {
            const items = list.filter((p) => p.job === j.id);
            if (!items.length) return null;
            const sum = items.reduce((a, p) => a + (p.monthlyUsd ?? 0), 0);
            const Icon = JOB_ICON[j.id];
            return (
              <section key={j.id} aria-label={j.title}>
                <h2 className={`sticky top-0 z-10 flex flex-wrap items-center gap-x-3 gap-y-0.5 border-b border-hairsoft px-4 py-2 sm:px-5 ${JOB_TINT[j.id]}`}>
                  <span className="flex items-center gap-2 font-display text-[15px] font-semibold tracking-tight"><Icon size={16} />{j.title}</span>
                  <span className="text-[12px] font-normal text-fg/70">{j.line}</span>
                  {isFree(sum) ? <span className="ml-auto text-[13px] font-semibold text-go">Free</span> : <span className="num ml-auto text-[13px] font-semibold text-fg">{money(sum)}<span className="font-medium text-fg/60"> /mo</span></span>}
                </h2>
                {d === "c" ? <ul className="grid gap-2.5 bg-bay p-2.5 sm:grid-cols-2 xl:grid-cols-3">{items.map((p) => <Tile key={p.id} p={p} now={now} />)}</ul> : <ul className="divide-y divide-hairsoft">{items.map((p) => (d === "a" ? <RowA key={p.id} p={p} now={now} sv={sv} /> : <RowB key={p.id} p={p} now={now} />))}</ul>}
              </section>
            );
          })}
        </div>
        <div className="flex items-center justify-between border-t border-hair px-5 py-3 text-[15px] font-semibold"><span>Total a month</span><span className="num">{money(t.usd)} <span className="text-[13px] font-medium text-mute">{rm(t.usd)}</span></span></div>
      </section>
    </>
  );
}
