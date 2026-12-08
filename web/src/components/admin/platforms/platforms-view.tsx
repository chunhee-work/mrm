import type { ReactNode } from "react";
import { AppleMark } from "@/components/admin/flow/explain";
import { IconChip, IconCode, IconComputer, IconCost, IconDb, IconGauge, IconGlobe, IconInfo, IconMail, IconNext, IconPlatforms } from "@/app/admin/_icons";
import { InfoTip } from "./info-tip";
import { JOBS, MYR_PER_USD, PLAN_FACTS_CHECKED, countdown, fmtAmount, inDays, pctOf, totals, type Job, type Meter, type Platform, type Source, type Status } from "@/lib/admin/platforms";

// The admin Platforms page: every outside service the product runs on. Server-rendered, no client code.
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
  toyyibpay: "toyyibpay", resend: "resend", github: "github", openai: "openai",
};
function Mark({ p, size = 40 }: { p: Platform; size?: number }) {
  const box = { width: size, height: size };
  if (LOGO[p.id]) return <img src={`/admin/platforms/${LOGO[p.id]}.png`} alt="" width={size} height={size} className="shrink-0 rounded-[12px] border border-hairsoft object-cover" style={box} />;
  if (p.id === "mac") return <span aria-hidden="true" className="flex shrink-0 items-center justify-center rounded-[12px] bg-[#1d1d1f] text-white" style={box}><AppleMark size={size * 0.5} /></span>;
  return <span aria-hidden="true" className={`flex shrink-0 items-center justify-center rounded-[12px] font-display font-semibold ${JOB_TINT[p.job]}`} style={{ width: size, height: size, fontSize: size * 0.42 }}>{p.name.slice(0, 1)}</span>;
}
export function SourceTag({ s }: { s: Source }) {
  const v = SOURCE[s];
  return <span title={v.title} className="inline-flex items-center gap-1.5 whitespace-nowrap text-[12px] font-medium text-mute"><span className={`h-1.5 w-1.5 rounded-full ${v.dot}`} />{v.word}</span>;
}
function StatusTag({ s }: { s: Status }) {
  return <span className={`inline-flex whitespace-nowrap rounded-full px-2 py-0.5 text-[12px] font-semibold ${STATUS[s].cls}`}>{STATUS[s].word}</span>;
}

/** One quota: name, "used / limit", a bar, and a thin mark where the month will end at today's pace. A number we could not read is a dash with the reason. */
export function MeterRow({ m, compact, now }: { m: Meter; compact?: boolean; now: Date }) {
  const reset = m.resetsAt ? countdown(m.resetsAt, now) : null;
  const pct = pctOf(m);
  const proj = m.projected != null && m.limit ? (m.projected / m.limit) * 100 : null;
  const worst = Math.max(pct ?? 0, proj ?? 0);
  const tone = pct === null ? "bg-hair2" : worst >= 90 ? "bg-[#e5352b]" : worst >= 70 ? "bg-[#f59e0b]" : "bg-ice";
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

function Cost({ p, big }: { p: Platform; big?: boolean }) {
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
    <div className="mb-4 grid gap-3 lg:grid-cols-[1.3fr_1fr_1fr]">
      <div className="rounded-[20px] bg-panel p-4 sm:p-5">
        <p className="text-[13px] font-medium text-mute">Cost this month</p>
        <p className="num mt-2 font-display text-[30px] font-semibold leading-none tracking-tight text-fg">{money(t.usd)}<span className="ml-2 text-[15px] font-medium text-mute">{rm(t.usd)}</span></p>
        <p className="mt-2.5 text-[13px] text-mute">{t.paid} paid · {t.free} free{t.unknown ? ` · ${t.unknown} without a number` : ""}</p>
        {children}
      </div>
      <div className="rounded-[20px] bg-panel p-4 sm:p-5">
        <p className="text-[13px] font-medium text-mute">Needs a look</p>
        <p className="num mt-2 font-display text-[30px] font-semibold leading-none tracking-tight text-fg">{look.length}</p>
        <p className="mt-2.5 text-[13px] text-mute">{look.length ? look.map((p) => p.name).join(" · ") : "Every platform is inside its plan"}</p>
      </div>
      <div className="rounded-[20px] bg-panel p-4 text-[13px] leading-relaxed text-mute sm:p-5">
        <p className="mb-1.5 font-medium text-fg">How to read this</p>
        Each bar is how much of a plan we have used. A thin black mark shows where the month will end at today&apos;s pace; under it, the day the count starts again from zero.
        <span className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1">{(["live", "ours", "plan", "estimate"] as Source[]).map((s) => <SourceTag key={s} s={s} />)}</span>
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
          <span className="flex min-w-0 items-center gap-3"><Mark p={p} size={34} /><span className="min-w-0"><span className="flex flex-wrap items-center gap-2 text-[15px] font-semibold text-fg">{p.name}<StatusTag s={p.status} />{p.warn ? <InfoTip text={p.warn} tone={p.status === "act" ? "act" : "warn"} /> : null}</span><span className="block truncate text-[12px] text-mute">{p.plan}</span></span></span>
          <span className="order-3 col-span-2 text-[13px] leading-snug text-mute lg:order-none lg:col-span-1">{p.does}</span>
          <span className="order-4 col-span-2 lg:order-none lg:col-span-1">{main ? <MeterRow m={main} compact now={now} /> : <span className="text-[13px] text-mute">No quota to watch</span>}</span>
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

/** The page (owner 2026-12-08: layout B, grouped by job): one list in a fixed-height box, a heading row per job with its total. */
export function PlatformsView({ list, now }: { list: Platform[]; now: Date }) {
  const t = totals(list);
  return (
    <>
      <Summary list={list}><MoneySplit list={list} /></Summary>
      <section className="overflow-hidden rounded-[22px] bg-panel">
        <div className={`hidden gap-5 border-b border-hairsoft px-5 py-2.5 text-[12px] font-semibold text-mute lg:grid ${COLS}`}>
          <span className="flex items-center gap-1.5"><IconPlatforms size={14} />Platform</span><span className="flex items-center gap-1.5"><IconInfo size={14} />What it does</span><span className="flex items-center gap-1.5"><IconGauge size={14} />Most used part of the plan</span><span className="flex items-center justify-end gap-1.5"><IconCost size={14} />A month</span>
        </div>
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
                  <span className="num ml-auto text-[13px] font-semibold text-fg">{money(sum)}<span className="font-medium text-fg/60"> /mo</span></span>
                </h2>
                <ul className="divide-y divide-hairsoft">{items.map((p) => <Row key={p.id} p={p} now={now} />)}</ul>
              </section>
            );
          })}
        </div>
        <div className="flex items-center justify-between border-t border-hair px-5 py-3 text-[15px] font-semibold"><span>Total a month</span><span className="num">{money(t.usd)} <span className="text-[13px] font-medium text-mute">{rm(t.usd)}</span></span></div>
      </section>
    </>
  );
}
