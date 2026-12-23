import Link from "next/link";
import { headers } from "next/headers";
import { appOriginFor } from "@/lib/hosts";
import type { CSSProperties, ReactNode } from "react";
import type { HomeCopy } from "@/lib/home-copy";
import InView from "@/components/in-view";
import { IconApprove, IconCells, IconKey, IconShield, Tick } from "@/components/icons";

type C = HomeCopy;
const css = (v: Record<string, string>) => v as CSSProperties;

// Brand guide: white cards with 28px corners on the grey band, no border, no shadow, 20px between them.
const CARD = "rounded-[28px] bg-panel p-7 lg:p-10";
// the landing page's two rows of cards: narrower on a small laptop, and the same in both rows, so their words start on one line
const HOME = "rounded-[28px] bg-panel p-7 lg:p-8 min-[1400px]:p-10";
// a section of an information page: its heading on the left, the matter on the right; `page`: the first thing on a page of its own
const SECTION = "wrap grid gap-y-8 pt-14 lg:grid-cols-12 lg:gap-x-5 lg:pt-[90px]";
const PAGE = "wrap grid gap-y-8 pt-12 lg:grid-cols-12 lg:gap-x-5 lg:pt-20";
const HEAD = "text-balance font-display font-semibold text-[clamp(32px,3.4vw,48px)] leading-[1.08] tracking-[-0.01em]";

/** The small blue mark after a line that leads somewhere. Kept on the line of the last word. A Chinese mark at the end brings its own gap. */
function Chevron({ after }: { after: string }) {
  return (
    <svg className={`relative -top-[0.04em] inline-block h-[0.66em] w-[0.38em] text-link ${/[。？！]$/.test(after) ? "" : "ml-[0.32em]"}`} viewBox="0 0 7 12" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M1 1l5 5-5 5" />
    </svg>
  );
}

/** The quiet way on beside a button: a blue link with the small mark after it. */
export function GoLink({ href, children }: { href: string; children: string }) {
  return (
    <Link href={href} className="inline-flex h-11 items-center whitespace-nowrap text-[17px] tracking-[-0.022em] text-link underline decoration-transparent underline-offset-4 transition-colors hover:decoration-link">
      {children}<Chevron after={children} />
    </Link>
  );
}

/** One way to do a case: its name, its time in big figures, and that time as a bar on a track that is 20 minutes long. */
function Time({ label, value, unit, tone, bar, note }: { label: string; value: string; unit: string; tone: { label: string; value: string }; bar: ReactNode; note?: ReactNode }) {
  return (
    <div>
      <dt className={`text-[17px] font-semibold tracking-[-0.022em] first-letter:uppercase ${tone.label}`}>{label}</dt>
      <dd className={`mt-0.5 ${tone.value}`}>
        {/* pulled left a little: big figures carry more air at their side than the small label above them */}
        <span className="-ml-[0.045em] font-display text-[clamp(64px,7.4vw,104px)] font-semibold leading-none tracking-[-0.015em]">{value}</span>
        <span className="font-display text-[28px] font-semibold"> {unit}</span>
      </dd>
      <dd className="relative isolate mt-4 flex h-3 overflow-hidden rounded-full bg-hairsoft lg:mt-5" aria-hidden="true">
        {bar}
        <span className="track-lid absolute inset-0 bg-hairsoft" />
      </dd>
      {note}
    </div>
  );
}

/** Time per case, drawn to scale, and the batch it was measured on. Both bars fill together at one speed: a second is ten minutes. */
export function Proof({ c }: { c: C["time"] }) {
  return (
    <section id="after-journey" aria-labelledby="proof-h" className="phrases stage-wrap -scroll-mt-[84px] pt-14 lg:pt-[90px]">
      <h2 id="proof-h" className={HEAD}>{c.title}</h2>
      <div className="mt-6 grid gap-5 lg:mt-9 lg:grid-cols-3">
        <InView className={`${HOME} lg:col-span-2`}>
          <dl className="grid gap-10 lg:gap-12">
            <Time
              label={c.handLabel} value={c.handValue} unit={c.unit} tone={{ label: "text-mute", value: "text-[#86868b]" }}
              // 0 to 15 solid, 15 to 20 lighter: "15 to 20"
              bar={<><span className="w-3/4 bg-[#86868b]" /><span className="w-1/4 bg-[#c7c7cc]" /></>}
            />
            <Time
              label={c.autoLabel} value={c.autoValue} unit={c.unit} tone={{ label: "text-fg", value: "text-fg" }}
              // 5 of the 20 minutes; the first of them is the user's
              bar={<span className="flex w-1/4 overflow-hidden rounded-full"><span className="w-1/5 bg-amber" /><span className="flex-1 bg-fg" /></span>}
              note={
                <dd className="mt-4 flex items-center gap-2.5 text-[17px] tracking-[-0.022em]">
                  <span className="h-2.5 w-2.5 shrink-0 rounded-full bg-amber" aria-hidden="true" />
                  {c.yours}
                </dd>
              }
            />
          </dl>
        </InView>
        <InView className={`${HOME} flex flex-col justify-between gap-10 sm:max-lg:flex-row sm:max-lg:items-center`}>
          {/* twelve cases, done one after another */}
          <div className="grid w-max shrink-0 grid-cols-4 gap-3" aria-hidden="true">
            {Array.from({ length: 12 }, (_, i) => (
              <span key={i} className="relative h-7 w-7 rounded-full bg-hairsoft">
                <span className="lit absolute inset-0 grid place-items-center rounded-full bg-go text-white" style={css({ "--w": `${300 + i * 110}ms` })}><Tick className="h-5 w-5 [stroke-linecap:round] [stroke-linejoin:round]" /></span>
              </span>
            ))}
          </div>
          {/* a number stays on the line of the word it counts */}
          <p className="max-w-[24ch] text-balance font-display text-[24px] font-semibold leading-[1.2]">{c.proof.replace(/(\d) /g, "$1\u00a0")}</p>
        </InView>
      </div>
    </section>
  );
}

/** The way from the home page to the three pages that hold the detail. Each card says what is behind it in that page's own words. */
export function More({ c, label }: { c: C; label: string }) {
  const cards = [
    { href: "/how-it-works", pic: "how", name: c.how.title, line: c.how.steps.map((s) => s.name).join(" · ") },
    { href: "/security", pic: "security", name: c.security.title, line: c.security.items[0].name },
    { href: "/faq", pic: "faq", name: c.faq.title, line: c.faq.items[0].q },
  ];
  return (
    <section aria-labelledby="more-h" className="phrases stage-wrap py-14 lg:py-[90px]">
      <h2 id="more-h" className="sr-only">{label}</h2>
      <ul className="grid gap-5 lg:grid-cols-3">
        {cards.map((k) => (
          <li key={k.href} className="flex">
            <Link href={k.href} className="group flex w-full flex-col overflow-hidden rounded-[28px] bg-panel sm:max-lg:flex-row">
              <div className="px-7 pb-3 pt-7 sm:max-lg:w-1/2 sm:max-lg:pb-7 lg:px-8 lg:pt-8 min-[1400px]:px-10 min-[1400px]:pt-10">
                <h3 className="font-display text-[28px] font-semibold leading-[1.14]">{k.name}</h3>
                <p className="mt-1.5 text-balance text-[17px] leading-[1.38] tracking-[-0.022em] text-mute">{k.line}<Chevron after={k.line} /></p>
              </div>
              {/* the picture's own ground is white, so it melts into the card and runs out over its lower edge */}
              <img src={`/landing/card-${k.pic}.webp`} alt="" width={1200} height={900} loading="lazy" decoding="async" className="mt-auto h-auto w-full transition-transform duration-300 ease-out group-hover:scale-[1.02] motion-reduce:transition-none sm:max-lg:w-1/2" />
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** The three steps, in order, as the top of the "How it works" page. */
export function Steps({ c }: { c: C["how"] }) {
  return (
    <section aria-labelledby="how-h" className="phrases wrap pt-12 lg:pt-20">
      <h1 id="how-h" className="page-title">{c.title}</h1>
      {/* number, name and line sit on rows that the three cards share: the names stand on one line even where the words of one card wrap */}
      <ol className="mt-8 grid gap-5 md:min-h-[240px] md:grid-cols-3 md:grid-rows-[1fr_auto_auto] lg:mt-12 lg:min-h-[320px]">
        {c.steps.map((s, i) => (
          <li key={s.name} className={`${CARD} md:row-span-3 md:grid md:grid-rows-subgrid md:gap-0`}>
            <span className="block font-display text-[40px] font-semibold leading-none text-[#86868b] lg:text-[56px]" aria-hidden="true">{i + 1}</span>
            <h2 className="mt-8 font-display text-[28px] font-semibold leading-[1.14] lg:text-[40px] lg:leading-[1.1]">{s.name}</h2>
            <p className="mt-2 text-balance text-[17px] leading-[1.38] tracking-[-0.022em] text-mute">{s.line}</p>
          </li>
        ))}
      </ol>
    </section>
  );
}

/** Everything that is keyed: a checklist that ticks itself. */
export function Keyed({ c }: { c: C["keyed"] }) {
  const row = "flex min-h-16 items-center justify-between gap-4 border-b border-hair text-[17px] tracking-[-0.022em] last:border-0 sm:[&:nth-last-child(2)]:border-0";
  // every tick in a box of one size, so they stand under each other and the last, round one ends where the line under the row ends
  const mark = "grid h-6 w-6 shrink-0 place-items-center";
  return (
    <section aria-labelledby="keyed-h" className={`phrases ${SECTION}`}>
      <h2 id="keyed-h" className={`${HEAD} lg:col-span-4`}>{c.title}</h2>
      <InView className="rounded-[28px] bg-panel px-7 py-3 lg:col-span-8 lg:px-10 lg:py-5">
        <ul className="grid sm:grid-cols-2 sm:gap-x-10">
          {c.items.map((it, i) => (
            <li key={it} className={row}>
              <span className="text-balance">{it}</span>
              <span className={`${mark} text-go`} style={css({ "--w": `${i * 90}ms` })}><Tick className="h-[18px] w-[18px]" draw /></span>
            </li>
          ))}
          <li className={`${row} font-semibold`}>
            {c.signoff}
            <span className={`${mark} rounded-full bg-go text-white`} style={css({ "--w": "900ms" })}><Tick className="h-3 w-3" draw /></span>
          </li>
        </ul>
      </InView>
    </section>
  );
}

export function Security({ c, page = false }: { c: C["security"]; page?: boolean }) {
  // each drawing has its own air at the side: above the words it is pulled left by just that, so both start on one line
  const icons = [[<IconKey key="k" />, "sm:-ml-0.5"], [<IconCells key="c" />, "sm:-ml-[3px]"], [<IconShield key="s" />, "sm:-ml-1.5"], [<IconApprove key="a" />, "sm:-ml-1.5"]] as const;
  const H = page ? "h1" : "h2";
  const N = page ? "h2" : "h3";
  return (
    <section id="security" aria-labelledby="security-h" className={`phrases ${page ? PAGE : SECTION}`}>
      <H id="security-h" className={`${page ? "page-title lg:col-span-12" : `${HEAD} lg:col-span-4`}`}>{c.title}</H>
      <ul className={`grid gap-5 sm:auto-rows-fr sm:grid-cols-2 ${page ? "lg:col-span-12 lg:mt-4" : "lg:col-span-8"}`}>
        {c.items.map((it, i) => (
          <li key={it.name} className={`${CARD} flex gap-5 sm:flex-col sm:gap-14`}>
            <span className={`shrink-0 ${icons[i][1]}`}>{icons[i][0]}</span>
            <div>
              <N className="text-balance font-display text-[21px] font-semibold leading-[1.19] lg:text-[28px] lg:leading-[1.14]">{it.name}</N>
              <p className="mt-2 max-w-[42ch] text-balance text-[17px] leading-[1.38] tracking-[-0.022em] text-mute">{it.line}</p>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function Faq({ c, page = false }: { c: C["faq"]; page?: boolean }) {
  const H = page ? "h1" : "h2";
  return (
    <section id="faq" aria-labelledby="faq-h" className={page ? PAGE : SECTION}>
      <H id="faq-h" className={`${page ? "page-title" : HEAD} lg:col-span-4`}>{c.title}</H>
      <div className="faq rounded-[28px] bg-panel px-7 py-2 lg:col-span-8 lg:px-10 lg:py-4">
        {c.items.map((it) => (
          <details key={it.q} className="border-b border-hair last:border-0">
            <summary className="-mx-3 flex min-h-[68px] items-center justify-between gap-6 px-3 py-4 focus-visible:rounded-xl focus-visible:-outline-offset-2 lg:min-h-[76px]">
              <span className="phrases text-balance font-display text-[19px] font-semibold leading-[1.21] tracking-[0.004em] lg:text-[21px]">{it.q}</span>
              <svg className="shrink-0 text-link" width="16" height="16" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
                <path d="M1 9h16" />
                <path className="pm-v" d="M9 1v16" />
              </svg>
            </summary>
            <p className="max-w-[60ch] text-balance pb-7 text-[17px] leading-[1.47] tracking-[-0.022em] text-mute">{it.a}</p>
          </details>
        ))}
      </div>
    </section>
  );
}

/** The last thing on an information page: one line, one button. A step smaller than the page's own title. */
export async function Closing({ c, authed, labels }: { c: C["closing"]; authed: boolean; labels: { start: string; cases: string } }) {
  // on the marketing domain the account pages are on the app host: link straight there (a relative link is prefetched across hosts and fails)
  const app = appOriginFor((await headers()).get("host"));
  return (
    <section aria-labelledby="closing-h" className="phrases wrap py-[90px] text-center lg:py-36">
      <h2 id="closing-h" className="mx-auto max-w-[32ch] text-balance font-display text-[clamp(34px,3.9vw,56px)] font-semibold leading-[1.08] tracking-[-0.01em]">{c.title}</h2>
      <div className="mt-7 flex flex-wrap items-center justify-center gap-x-7 gap-y-1 lg:mt-9">
        <Link href={app + (authed ? "/dashboard" : "/signup")} className="btn-pill">{authed ? labels.cases : labels.start}</Link>
        <GoLink href="/contact">{c.talk}</GoLink>
      </div>
    </section>
  );
}
