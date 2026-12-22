"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useT } from "@/components/lang-provider";
import { Bin, BinClock, Chevron, Cross, NoMatchArt, Search, Tick, Working } from "./marks";
import ConfirmDelete from "./confirm-delete";
import BackLink from "./back-link";
import { bucketOf, inView, type View } from "./status";
import { whenOf } from "@/lib/fmt-when";
import { systemBusy } from "@/lib/case-steps";
import { stopSay, type Stop } from "@/lib/case-stop";

/** One case as the first page and the table need it. */
export type CaseRow = {
  id: string;
  plate: string; // empty until the documents have been read
  carModel: string | null;
  insurer: string | null;
  status: string;
  pendingDoc: string | null;
  totalRm?: string | null; // total of the finished case, null until known
  error?: string | null; // why a failed case failed (cases.error)
  createdAt?: string; // ISO
  deskConfirm?: number; // photos still to name (R2-B05); 0 once 完成 was pressed (R3-B01)
  deskTotal?: number; // photos of the case
  photosDone?: boolean; // 完成 was pressed on the desk
  firstFile?: string | null; // name of the first uploaded file, so a case without a plate can be told apart
  canDelete?: boolean; // plan #159: an open case that hit a problem on our side, nothing running: it can be deleted from the list
  inMerimen?: boolean; // made in Merimen: the delete pop-up says the Merimen case is not changed
  stop?: Stop; // the worker stopped on this case and nothing is running: the line says why, with one button when the user can mend it (case-stop.ts)
  wsAsk?: boolean; // the workshop waits for the user's Confirm: the case is not started in Merimen before it
  tpPlate?: string | null; // the other car (at fault), shown as [TDG1378] under the plate, as in Merimen's case list
  tpInsurer?: string | null; // the at-fault party's insurer: the one the claim goes to in Merimen
  wsSlot?: number; // the workshop (1..3) the case goes to
  wsName?: string | null; // the workshop name the worker fixed once the case was made in Merimen
  workshop?: string | null; // the workshop to show in the table: the fixed name, else the account's workshop in that slot (owner 2026-11-30)
  again?: boolean; // a step of ours failed and its next try comes by itself (a document read, or a Merimen step from the third try on): "Trying again by itself"
  check?: boolean; // a finished case with notes of the worker: the closed list says to look at them before submitting (case-notes-server.ts)
  chromeWait?: "full" | "broken" | "car"; // plan #254: its Merimen step waits (worker busy with other accounts / cannot open the Chrome now / an earlier case of the same car in another account)
};

const REFRESH_MS = 20_000;
const squash = (s: string) => s.replace(/\s+/g, "").toLowerCase();
// vehicle no. · vehicle · insurer · workshop · received · status · [the bin] · the arrow.
// The status column is as wide as its words (a closed list only says "Done") and the bin column is there only when a line has the bin,
// so the table never ends in an empty strip on the right (owner 2026-12-01): the room goes to vehicle, insurer and workshop.
// Whole class strings, so Tailwind sees each one.
const GRID = "lg:grid lg:items-center lg:gap-x-6";
const COLS_SET = {
  wideBin: `${GRID} lg:grid-cols-[150px_minmax(0,1.5fr)_minmax(0,1.6fr)_minmax(0,1.6fr)_132px_minmax(150px,1fr)_36px_12px]`,
  wide: `${GRID} lg:grid-cols-[150px_minmax(0,1.5fr)_minmax(0,1.6fr)_minmax(0,1.6fr)_132px_minmax(150px,1fr)_12px]`,
  doneBin: `${GRID} lg:grid-cols-[150px_minmax(0,1.5fr)_minmax(0,1.6fr)_minmax(0,1.6fr)_132px_96px_36px_12px]`,
  done: `${GRID} lg:grid-cols-[150px_minmax(0,1.5fr)_minmax(0,1.6fr)_minmax(0,1.6fr)_132px_96px_12px]`,
} as const;

/**
 * The cases behind one row of the home page's count (or behind a search), as a plain table: one case per line, the whole line
 * opens the case. `view` null = a search over every case.
 */
export default function CaseTable({ rows, view, q0 }: { rows: CaseRow[]; view: View | null; q0: string }) {
  const { t, lang } = useT();
  const router = useRouter();
  const [q, setQ] = useState(q0);
  const searchRef = useRef<HTMLInputElement>(null);

  const [gone, setGone] = useState<Set<string>>(new Set()); // rows deleted in this visit: gone at once, the refresh confirms it
  const [ask, setAsk] = useState<CaseRow | null>(null); // the row the pop-up asks about

  const mine = (view ? rows.filter((r) => inView(r, view)) : rows).filter((r) => !gone.has(r.id));
  const live = mine.some((r) => !r.stop && !r.canDelete && ["uploaded", "reading", "phase_a", "phase_b", "checking"].includes(r.status));
  useEffect(() => {
    if (!live) return;
    // not in a hidden tab, and not while offline: a refresh that cannot reach the server makes Next load the whole page again,
    // and the browser then shows its own "no internet" page instead of the list. Back online, it is read again at once.
    const tick = () => { if (!document.hidden && navigator.onLine) router.refresh(); };
    const id = window.setInterval(tick, REFRESH_MS);
    window.addEventListener("online", tick);
    return () => { window.clearInterval(id); window.removeEventListener("online", tick); };
  }, [live, router]);

  const needle = squash(q);
  const shown = mine.filter((r) => !needle || squash(r.plate || r.firstFile || "").includes(needle)); // the plate, or the file name a line shows while it has none
  const bin = shown.some((r) => r.canDelete);
  const COLS = COLS_SET[`${shown.every((r) => bucketOf(r) === "closed") ? "done" : "wide"}${bin ? "Bin" : ""}`];
  const title = !view ? (q.trim() ? t("list.found", { q: q.trim() }) : t("list.all"))
    : view === "all" ? t("list.all") : view === "open" ? t("tray.open") : view === "closed" ? t("tray.closed") : t(`tray.b.${view}`);

  /**
   * What the line says: where the case is in the steps, as the step bar says it. Inside one step's own list the title already names the step,
   * so the line only gives the detail (never the same words twice).
   */
  const alone = !!view && view !== "open" && view !== "all";
  const label = (r: CaseRow) => r.plate || r.firstFile || "";
  const status = (r: CaseRow) => {
    const b = bucketOf(r);
    const wait = (say: string) => <><span aria-hidden="true" className="h-[9px] w-[9px] shrink-0 rounded-full bg-amber" /><span className="min-w-0 truncate font-semibold">{say}</span></>;
    const calm = (say: string) => <><span aria-hidden="true" className="h-[9px] w-[9px] shrink-0 rounded-full bg-mute" /><span className="min-w-0 truncate">{say}</span></>;
    if (b === "closed") return r.check ? wait(t("list.s.check")) : <><Tick className="h-4 w-4 shrink-0 text-go" /><span className="min-w-0 truncate">{t("dash.done")}</span></>;
    // review r9-r11: the SAME order as the first page's line (home.tsx useAct; keep the two in step): a failed read, the missing
    // documents, a stop the user can mend, the workshop Confirm, the photos, then any other stop or our-side failure, then the worker's state
    if (b === "hold") return wait(t("dash.d.failed"));
    if (b === "docs") {
      if (r.status !== "pending_doc") return r.again ? calm(t("list.s.again")) : <><Working className="shrink-0 text-scan" /><span className="min-w-0 truncate">{t("list.s.reading")}</span></>;
      const docs = (r.pendingDoc ?? "").split("; ").filter((d) => d.trim()).length;
      return wait(docs ? t("dash.d.missingN", { n: String(docs) }) : t("dash.d.missingAny"));
    }
    if (r.stop?.field) return wait(t(stopSay(r.stop)));
    if (r.wsAsk && (b === "photos" || b === "active")) return wait(t("tray.act.ws"));
    if (b === "photos") {
      if (!r.deskTotal) return wait(t(alone ? "list.s.photosAddAlone" : "list.s.photosAdd"));
      return wait(r.deskConfirm ? t(alone ? "list.s.photosN" : "dash.d.photosN", { n: String(r.deskConfirm), total: String(r.deskTotal) }) : t(alone ? "list.s.photosPress" : "dash.d.photosPress", { total: String(r.deskTotal) }));
    }
    if (r.stop) return wait(t(stopSay(r.stop)));
    if (r.canDelete) return wait(t("ev.w.error"));
    // review r12: a Chrome wait comes before "checking", as on the first page (home.tsx useAct)
    if (r.again && !r.chromeWait) return calm(t("list.s.again"));
    if (r.status === "checking" && !r.chromeWait) return calm(t(alone ? "list.s.checkingAlone" : "list.s.checking"));
    if (!r.chromeWait && !systemBusy(r)) return wait(t("list.s.waitingAlone"));
    return calm(t(r.chromeWait === "full" ? "list.s.chromeFull" : r.chromeWait === "broken" ? "list.s.chromeBroken" : r.chromeWait === "car" ? "list.s.chromeCar" : alone ? "list.s.merimenAlone" : "list.s.merimen"));
  };

  return (
    <div className="wrap pb-14 pt-5 lg:pb-20 lg:pt-8">
      {/* Closed cases has no Home button (owner 2026-11-30): the side bar already leads home */}
      {view !== "closed" && <BackLink href="/dashboard" testid="list-back">{t("nav.home")}</BackLink>}
      <div className={`${view === "closed" ? "" : "mt-4 "}flex flex-wrap items-center gap-x-6 gap-y-3`}>
        <h1 className="display-3 min-w-0 text-[28px] text-fg [overflow-wrap:anywhere] lg:text-[34px]" data-testid="list-title">{title}</h1>
        <p className="num text-[15px] text-mute" data-testid="list-count">{t("list.n", { n: String(shown.length) })}</p>
        <div className="relative ml-auto w-full min-w-0 sm:w-[280px]">
          <Search className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-mute" />
          <input
            ref={searchRef} type="text" inputMode="search" enterKeyHint="search" value={q} onChange={(e) => setQ(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Escape" && q) { e.stopPropagation(); setQ(""); } }}
            aria-label={t("dash.search")} placeholder={t("dash.search")} autoComplete="off" autoCapitalize="characters" autoCorrect="off" spellCheck={false}
            className="input !h-11 !rounded-full !pl-[42px] !pr-11 placeholder:!text-mute"
          />
          {q && (
            <button type="button" aria-label={t("dash.clear")} onClick={() => { setQ(""); searchRef.current?.focus(); }} className="absolute right-0 top-0 flex h-11 w-11 items-center justify-center rounded-full text-mute transition-colors hover:text-ice">
              <Cross />
            </button>
          )}
        </div>
      </div>

      {view === "closed" && mine.length > 0 && <p className="mt-3 flex items-start gap-2 text-[13.5px] leading-snug text-mute" data-testid="closed-note"><BinClock className="mt-px shrink-0" />{t("closed.note")}</p>}
      {shown.length === 0 ? (
        <div className="mt-5 flex min-h-[280px] flex-col items-center justify-center px-6 py-10 text-center">
          <NoMatchArt />
          <p className="mt-5 text-[16px] font-medium text-fg">{t(needle ? "dash.noMatch" : "list.empty")}</p>
          {needle
            ? <button type="button" className="btn-quiet mt-1" onClick={() => { setQ(""); searchRef.current?.focus(); }}>{t("dash.showAll")}</button>
            : <Link href="/dashboard" className="btn-quiet mt-1">{t("nav.home")}</Link>}
        </div>
      ) : (
        <div className="sheet mt-5 overflow-hidden rounded-[28px] bg-panel" data-testid="case-table">
          <div aria-hidden="true" className={`hidden border-b border-hair bg-band px-7 pb-3 pt-5 text-[13px] font-semibold leading-none text-mute ${COLS}`}>
            <span>{t("list.col.plate")}</span><span>{t("list.col.car")}</span><span>{t("list.col.insurer")}</span><span>{t("pf.caseWs")}</span><span>{t("list.col.when")}</span><span>{t("list.col.status")}</span>{bin && <span />}<span />
          </div>
          <ul>
            {shown.map((r) => {
              const when = r.createdAt ? whenOf(r.createdAt, lang) : "";
              const plateCls = `num min-w-0 text-left [overflow-wrap:anywhere] font-mono text-[16px] font-semibold tracking-[0.01em] text-fg underline-offset-4 before:absolute before:inset-0 before:content-[''] hover:underline`;
              const plate = r.plate || <span className="font-sans text-[15px] font-normal text-mute">{r.firstFile || t("dash.noPlate")}</span>;
              return (
                <li key={r.id} className={`relative border-b border-hairsoft px-5 py-3.5 transition-colors duration-150 last:border-b-0 hover:bg-rowhover lg:min-h-[56px] lg:px-7 lg:py-2 ${COLS}`} data-bucket={bucketOf(r)}>
                  <div className="flex items-center justify-between gap-4 lg:contents">
                    {/* an open case opens in its line on the Cases page (everything stays on the first page); a closed one has its record page */}
                    <Link href={r.status === "done" ? `/cases/${r.id}?view=closed` : `/dashboard?open=${encodeURIComponent(r.id)}`} className={plateCls}>{plate}</Link>
                    {/* a phone: the status ends the first line; a wide screen: it is the fifth column */}
                    <span className="flex min-w-0 shrink-0 items-center gap-2 text-[14px] leading-none text-fg max-lg:max-w-[62%] lg:order-5 lg:shrink lg:leading-snug lg:[&>span]:whitespace-normal">{status(r)}</span>
                    <span className="hidden min-w-0 py-1 text-[15px] leading-snug text-fg [overflow-wrap:anywhere] lg:block">{r.carModel || "–"}</span>
                    <span className="hidden min-w-0 py-1 text-[15px] leading-snug text-fg [overflow-wrap:anywhere] lg:block">{r.insurer || "–"}</span>
                    <span className="hidden min-w-0 py-1 text-[15px] leading-snug text-fg [overflow-wrap:anywhere] lg:block" title={r.workshop ?? undefined} data-testid="row-ws">{r.workshop || "–"}</span>
                    <span className="hidden text-[14px] text-mute lg:block" suppressHydrationWarning>{when}</span>
                    <Chevron className={`hidden -rotate-90 text-mute lg:order-7 lg:block ${bin ? "lg:col-start-8" : "lg:col-start-7"}`} />
                    {r.canDelete && (
                      <button type="button" aria-label={t("del.aria", { plate: label(r) || t("dash.noPlate") })} title={t("del.btn")} data-testid="del-open" onClick={() => setAsk(r)}
                        className="relative z-10 -mr-2 flex h-11 w-11 shrink-0 items-center justify-center rounded-full text-mute transition-colors hover:bg-panel hover:text-fg lg:order-6 lg:col-start-7 lg:mr-0 lg:h-9 lg:w-9">
                        <Bin />
                      </button>
                    )}
                    {/* a case without the button keeps the same room, so the statuses of a phone's rows start at the same place */}
                    {!r.canDelete && <span aria-hidden="true" className="-mr-2 h-11 w-11 shrink-0 lg:hidden" />}
                  </div>
                  <p className="mt-1.5 text-[13.5px] leading-snug text-mute [overflow-wrap:anywhere] lg:hidden" suppressHydrationWarning>{[r.carModel, r.insurer, r.workshop, when].filter(Boolean).join(" · ")}</p>
                </li>
              );
            })}
          </ul>
        </div>
      )}
      <ConfirmDelete row={ask && { id: ask.id, plate: label(ask), inMerimen: !!ask.inMerimen }} onClose={() => setAsk(null)}
        onGone={(id) => { setGone((g) => new Set([...g, id])); router.refresh(); }} onStale={() => router.refresh()} />
    </div>
  );
}
