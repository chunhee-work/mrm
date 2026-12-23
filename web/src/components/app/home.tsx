"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import dynamic from "next/dynamic";
import { useRouter } from "next/navigation";
import { useT } from "@/components/lang-provider";
import { Bin, Photo, Plus, Search, Tick, Upload, UploadArt, Working } from "./marks";
import ConfirmDelete from "./confirm-delete";
import NeedCard from "./case-detail";
import { failTr, userFixable } from "@/lib/case-text";
import { DROPPED_PARAM, takeDropped } from "@/lib/dropped-files";
import { keepOrder } from "@/app/dashboard/line-order";
import { LOOK_MS, readAgain } from "@/app/cases/[id]/read-again";
import { useFileDrag } from "./drop-zone";
import { bucketOf, OPEN_BUCKETS, type Bucket } from "./status";
import { stopHref, stopSay, type Stop } from "@/lib/case-stop";
import { StepHeads, StepTrack } from "./case-steps";
import type { CaseRow } from "./case-table";
import { DESK_WAITS, systemBusy, WAIT_SAY } from "@/lib/case-steps";
import ProfileCard, { useServerCred, type Cred } from "./profile-card";
import NewCasePick from "./new-case-pick";
import NewCaseForm from "@/app/cases/new/form";
import { WorkshopChoice, type WorkshopOpt, type WorkshopState } from "./workshop-picker";
import CaseFiles, { type CaseFile } from "./case-files";
import LoginAlert from "./login-alert";

// the photo desk is big: it is loaded only when a line with photos to name is opened
const NamingDesk = dynamic(() => import("@/components/photos/naming-desk"), { ssr: false, loading: () => <p className="px-1 py-6 text-[14px] text-mute">…</p> });

export type HomeCounts = Record<Bucket, number>;

const REFRESH_MS = 20_000;

const squash = (s: string) => s.replace(/\s+/g, "").toLowerCase();
// the user's turn first (on hold, then missing documents, then photos to name), then what is being read, then what the worker has; newest first inside
const RANK: Record<Bucket, number> = { hold: 0, docs: 1, photos: 2, active: 3, closed: 4 };
/** a case the worker holds back until the user confirms its workshop (photos already named, so the line would say "with the worker") */
const wsTurn = (r: CaseRow) => !!r.wsAsk && bucketOf(r) === "active";
const yourTurn = (r: CaseRow) => !!r.stop?.field || r.status === "failed" || r.status === "pending_doc" || bucketOf(r) === "photos" || wsTurn(r); // the same cases whose line shows the Confirm button
function sortCases(rows: CaseRow[]) {
  return [...rows].sort((a, b) => (a.stop?.field ? 0 : 1) - (b.stop?.field ? 0 : 1) || (yourTurn(a) ? 0 : 1) - (yourTurn(b) ? 0 : 1) || RANK[bucketOf(a)] - RANK[bucketOf(b)] || (b.createdAt ?? "").localeCompare(a.createdAt ?? ""));
}

/**
 * What one case waits for. "here": the button opens the line and the job is done right there (upload a document, read again,
 * name the photos on the desk shown inside the line). Owner 2026-11-27: "all done in the first page, never jump to others pages".
 * null: nothing for the user to do, the line says why.
 */
type Act = { kind: "here"; say: string; tone: "red" | "amber"; icon: "retry" | "upload" | "photo" | "tick" } | { kind: "stop"; say: string; stop: Stop } | { kind: null; say: string; busy: boolean };

/**
 * The one button of a stopped case (owner 2026-11-30: "by clicking it will lead them to the page that they need to edit ...
 * immediately", "easy and simple"). A name or workshop Merimen does not have: straight to that box on the Details page (saving
 * it there runs the case again); `wide` = on the line itself. Any other stop is ours and asks for nothing (owner 2026-12-22): its
 * "Try again" is only in the opened line.
 */
function StopGo({ r, stop, wide, relist }: { r: CaseRow; stop: Stop; wide?: boolean; relist: () => void }) {
  const { t } = useT();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const href = stopHref(stop);
  const cls = wide
    ? "pointer-events-auto relative z-10 inline-flex h-12 w-full min-w-0 items-center justify-center gap-2.5 rounded-full bg-[#b91c1c] px-5 text-[16px] font-medium text-white transition-[background-color,transform] duration-150 hover:bg-[#991b1b] active:translate-y-px"
    : "btn-primary !min-h-[40px] !px-4 text-[14px]";
  // owner 2026-11-30: "this need instruction not just say cannot": the reason is a line above, the button says what to do
  if (href) return (
    <span className={wide ? "pointer-events-auto relative z-10 block w-full min-w-0" : "contents"}>
      {wide && <span className="mb-2 block text-center text-[14px] font-medium leading-snug text-[#991b1b] [overflow-wrap:anywhere]" data-testid="home-stop-why">{t(stopSay(stop))}</span>}
      <Link href={href} className={cls} data-testid="home-stop" data-stop={stop.kind}>{wide && <ActIcon icon="retry" white />}<span className="truncate">{t(`stop.go.${stop.field}`)}</span><span aria-hidden="true" className="ml-0.5 shrink-0 text-[18px] leading-none">→</span></Link>
    </span>
  );
  if (!stop.retry) return null;
  async function again() {
    if (busy) return;
    setBusy(true); setErr("");
    try {
      const res = await fetch(`/api/cases/${r.id}/again`, { method: "POST" });
      if (res.status === 429) setErr(t("stop.tooMany"));
      else if (!res.ok && res.status !== 409) setErr(t("stop.fail"));
    } catch { setErr(t("stop.fail")); }
    setBusy(false);
    relist(); // the line shows what the server has now (working again, or still stopped)
  }
  return (
    <>
      <button type="button" onClick={() => void again()} aria-disabled={busy} className={cls} data-testid="home-stop" data-stop={stop.kind}><span className="truncate">{t(busy ? "stop.trying" : "stop.again")}</span></button>
      {err && <span role="alert" className="field-error mt-2 block" data-testid="home-stop-err">{err}</span>}
    </>
  );
}

/**
 * Inside the opened line: the same stop in one full sentence, with the same button. Owner 2026-12-01 ("rearrange this UI waste a
 * lot space"): the line's other actions (See photo names, Delete case) sit on the stop's own button row, not on lines of their own.
 */
function StopCard({ r, stop, relist, onNames, onDelete }: { r: CaseRow; stop: Stop; relist: () => void; onNames?: () => void; onDelete?: () => void }) {
  const { t, lang } = useT();
  const red = !!stop.field; // the user's to mend; a stop on our side asks for nothing
  return (
    <div data-testid="home-stop-card">
      <div className={`rounded-[14px] border px-4 py-3 ${red ? "border-[#dc2626]/30 bg-[#fef2f2]" : "border-hair bg-panel2"}`}>
        <p className="text-[14.5px] text-fg/80 [text-wrap:pretty]"><span className={`font-semibold ${red ? "text-[#991b1b]" : "text-fg"}`}>{t(stopSay(stop))}{lang === "zh" ? "。" : ". "}</span>{t(`${stopSay(stop)}.why`)}</p>
      </div>
      {/* owner picked B (2026-12-01): every button on one row under the sentence, Delete apart on the left (last line on a phone) */}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {onDelete && (
          <button type="button" onClick={onDelete} data-testid="del-open" aria-label={t("del.aria", { plate: r.plate || r.firstFile || t("dash.noPlate") })}
            className="btn-quiet !min-h-[40px] !gap-1.5 !px-3 text-[14px] text-mute hover:text-fg max-sm:order-last"><Bin />{t("del.btn")}</button>
        )}
        <span className="flex-1 max-sm:hidden" />
        {onNames && (
          <button type="button" onClick={onNames} aria-haspopup="dialog" className="btn-quiet !min-h-[40px] !gap-2 !rounded-full !border !border-hair2 !bg-panel !px-4 text-[14px] font-medium text-fg hover:!border-fg" data-testid="home-names-open">
            <Photo className="h-4 w-4 shrink-0" /><span className="truncate">{t("tray.names.open")}</span>
          </button>
        )}
        <StopGo r={r} stop={stop} relist={relist} />
      </div>
    </div>
  );
}

function useAct() {
  const { t } = useT();
  return (r: CaseRow): Act => {
    const b = bucketOf(r);
    if (b === "hold") return userFixable(r.error ?? null)
      ? { kind: "here", say: t("case.replace"), tone: "red", icon: "upload" } // the files were wrong: new files, not a second read
      : { kind: "here", say: t("case.retry"), tone: "red", icon: "retry" };
    if (b === "docs") {
      if (r.status !== "pending_doc") return r.again ? { kind: null, say: t("list.s.again"), busy: false } : { kind: null, say: t("list.s.reading"), busy: true };
      const n = (r.pendingDoc ?? "").split("; ").filter((d) => d.trim()).length;
      return { kind: "here", say: n ? t("tray.act.docsN", { n: String(n) }) : t("tray.act.docsAny"), tone: "amber", icon: "upload" };
    }
    // a name Merimen does not have: nothing moves until the user corrects it, so it comes before the photos
    if (r.stop?.field) return { kind: "stop", say: t(stopSay(r.stop)), stop: r.stop };
    // the workshop first: Phase A (made in Merimen while the photos are named) waits for this Confirm (owner 2026-11-29)
    if (r.wsAsk && (b === "photos" || b === "active")) return { kind: "here", say: t("tray.act.ws"), tone: "amber", icon: "tick" };
    if (b === "photos") {
      if (!r.deskTotal || r.deskConfirm) return { kind: "here", say: r.deskTotal ? t("tray.act.photosN", { n: String(r.deskConfirm) }) : t("tray.act.addPhotos"), tone: "amber", icon: "photo" };
      return { kind: "here", say: t("tray.act.press"), tone: "amber", icon: "tick" };
    }
    // our side failed and nothing is running any more (the worker gave up after its tries): say so, never a "Working..." that
    // goes on for ever, and ask for nothing. The line opens: why, Try again, and Delete case (canDelete is exactly "faulted and not busy").
    if (r.stop) return { kind: null, say: t(stopSay(r.stop)), busy: false };
    if (r.canDelete) return { kind: null, say: t("ev.w.error"), busy: false };
    // with the system but nothing running right now (e.g. held for a Merimen login): not "Working..." (owner 2026-11-29)
    // plan #254: every Chrome of the worker computer is busy with other accounts, or another case of the car goes first; this case waits its turn (nothing for the user)
    if (r.chromeWait) return { kind: null, say: t(WAIT_SAY[r.chromeWait]), busy: false };
    if (r.again) return { kind: null, say: t("list.s.again"), busy: false }; // it failed on our side a few times: the next try comes by itself
    return { kind: null, say: t(r.status === "checking" ? "list.s.checkingAlone" : systemBusy(r) ? "list.s.merimenAlone" : "list.s.waitingAlone"), busy: false };
  };
}
/** the case is being worked on by the system right now (not waiting for the user, for a Chrome or for its next try): its step breathes */
const working = (r: CaseRow) => systemBusy(r) && !wsTurn(r) && !r.canDelete && !r.stop && !r.chromeWait && !r.again;

/** What every line shows of the account, the same for each case: who handles it in Merimen and the workshops. */
export type Team = { adjuster: string | null; manager: string | null; workshops: { slot: number; name: string }[] };

/** The workshop a case goes to: the name the worker fixed once it is in Merimen, else the name its slot has now. */
const repairerOf = (r: CaseRow, team: Team) => r.wsName || team.workshops.find((w) => w.slot === (r.wsSlot ?? 1))?.name || null;

/**
 * The vehicle no. (or the first file's name while the documents are unread) and, as in Merimen's case list (owner 2026-11-29),
 * the other car's plate in [brackets] beside it, then adjuster, manager, insurer and repairer. No file reference and no person's
 * name: only what tells the cases apart at a glance. Anything not known yet is left out, never a dash.
 */
function Who({ r, team, className = "" }: { r: CaseRow; team: Team; className?: string }) {
  const { t } = useT();
  const plate = (
    <p className="num max-w-full font-mono [overflow-wrap:anywhere] text-[16px] font-semibold tracking-[0.01em] text-fg" data-testid="home-case">
      {r.plate || <span className="font-sans text-[15px] font-normal text-mute">{r.firstFile || t("dash.noPlate")}</span>}
    </p>
  );
  const tp = r.tpPlate ? <span className="num font-mono text-[14px] font-medium text-mute" data-testid="home-tp">[{r.tpPlate}]</span> : null;
  const insurer = r.tpInsurer ?? null; // the claimant's own insurer is not the one Merimen lists: left out until the at-fault one is read
  const repairer = repairerOf(r, team);
  // owner 2026-11-29: what the case is about first (insurer, repairer), then who handles it (adjuster, manager) as a quieter
  // second layer under a thin line. One grid, so the labels of both layers line up.
  const known = (cells: [string, string | null][]) => (r.plate ? cells.filter(([, v]) => v) : []) as [string, string][]; // not read yet: nothing
  const main = known([["insurer", insurer], ["repairer", repairer]]);
  const team2 = known([["adjuster", team.adjuster], ["manager", team.manager]]);
  return (
    <div className={`min-w-0 ${className}`}>
      {/* the plate is never cut for the other car's: in a narrow column [TP] goes to the next line */}
      <div className="flex min-w-0 flex-wrap items-baseline gap-x-2">{plate}{tp}</div>
      {main.length + team2.length > 0 && (
        <dl className="mt-1.5 grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-0.5 leading-snug" data-testid="home-who">
          {main.map(([k, v]) => <div key={k} className="contents text-[13.5px]"><dt className="text-mute">{t(`row.${k}`)}</dt><dd className="min-w-0 font-medium text-fg [overflow-wrap:anywhere]">{v}</dd></div>)}
          {main.length > 0 && team2.length > 0 && <div aria-hidden="true" className="col-span-2 my-1 border-t border-hairsoft" />}
          {team2.map(([k, v]) => <div key={k} className="contents text-[12.5px]" data-testid="home-team"><dt className="text-mute/80">{t(`row.${k}`)}</dt><dd className="min-w-0 text-mute [overflow-wrap:anywhere]">{v}</dd></div>)}
        </dl>
      )}
    </div>
  );
}

function ActIcon({ icon, white = false }: { icon: "retry" | "upload" | "photo" | "tick"; white?: boolean }) {
  if (icon === "upload") return <Upload className="h-4 w-4 shrink-0" />;
  if (icon === "photo") return <Photo className="h-4 w-4 shrink-0" />;
  if (icon === "tick") return <Tick className="h-4 w-4 shrink-0" />;
  return <span aria-hidden="true" className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-full text-[11px] font-bold leading-none ${white ? "bg-white text-[#b91c1c]" : "bg-[#dc2626] text-white"}`}>!</span>;
}

/**
 * The action of a line, small and to the right. Its look says what it does: red = something went wrong, amber = your turn.
 * Every button opens the line, where the job is done.
 */
function ActButton({ r, onHere, relist }: { r: CaseRow; onHere: () => void; relist: () => void }) {
  const { t } = useT();
  const a = useAct()(r);
  if (a.kind === "stop") return <StopGo r={r} stop={a.stop} wide relist={relist} />;
  // owner 2026-11-29: while the worker is on the case the dot glows, so the user sees it is working
  const live = working(r);
  if (a.kind === null) return <span className="pointer-events-none flex min-w-0 items-center gap-2 text-[14px] text-mute" data-live={live || undefined}>{a.busy ? <Working className="shrink-0 text-scan" /> : live ? (
    <span aria-hidden="true" className="relative flex h-[9px] w-[9px] shrink-0"><span className="absolute inline-flex h-full w-full rounded-full bg-amber opacity-60 motion-safe:animate-ping" /><span className="relative inline-flex h-[9px] w-[9px] rounded-full bg-amber" /></span>
  ) : <span aria-hidden="true" className="h-[9px] w-[9px] shrink-0 rounded-full bg-mute" />}<span className="truncate">{a.say}</span></span>;
  // owner 2026-11-28: "CTA button more bigger and more like CTA button ... the whole middle": a solid button across the line
  const look = a.tone === "red"
    ? "bg-[#b91c1c] text-white hover:bg-[#991b1b]"
    : "bg-[#b45309] text-white hover:bg-[#92400e]";
  const cls = `pointer-events-auto relative z-10 inline-flex h-12 w-full min-w-0 items-center justify-center gap-2.5 rounded-full px-5 text-[16px] font-medium transition-[background-color,transform] duration-150 active:translate-y-px ${look}`;
  const button = <button type="button" onClick={onHere} className={cls} data-testid="home-act" data-act="here"><ActIcon icon={a.icon} white /><span className="truncate">{a.say}</span><span aria-hidden="true" className="ml-0.5 shrink-0 text-[18px] leading-none">→</span></button>;
  // a step of ours stopped while the user still has a job here (photos to name): the job stays, and the stop is said above it
  if (!r.stop) return button;
  return (
    <span className="relative z-10 block w-full min-w-0">
      <span className="mb-2 block text-center text-[14px] leading-snug text-mute [overflow-wrap:anywhere]" data-testid="home-stop-why">{t(stopSay(r.stop))}</span>
      {button}
    </span>
  );
}

function Empty({ needle, blocked = false }: { needle: string; blocked?: boolean }) {
  const { t } = useT();
  // details missing: no drop and no New case yet, so the line does not point at them
  return <p className="px-5 py-10 text-center text-[15px] text-mute" data-testid="home-empty">{t(needle ? "tray.noMatch" : blocked ? "tray.emptyBlocked" : "tray.empty")}</p>;
}

/**
 * "Try again" right on this page, after one more press that says it can use a credit.
 * The server answers only when the read is over, which can take minutes. So the button does not wait for the answer to show
 * what is going on: while the answer is out the list is read every few seconds (`look`), and as soon as the server has
 * started the read the line shows it as being read (this card is gone then). When the list could not be read meanwhile
 * (a hidden tab, the upload box open), the server itself is asked what the case is doing before anything is called a
 * failure (readAgain): only a press that never got there brings the line back as it was, with the message.
 */
function RetryHere({ r, look, relist }: { r: CaseRow; look: () => void; relist: () => void }) {
  const { t } = useT();
  const [ask, setAsk] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  useEffect(() => {
    if (!busy) return;
    const id = window.setInterval(look, LOOK_MS);
    return () => window.clearInterval(id);
  }, [busy, look]);
  async function again() {
    if (busy) return;
    setBusy(true); setErr("");
    const out = await readAgain(r.id, { onLate: relist });
    if (out === "no_credits") setErr(t("new.noCredits"));
    else if (out === "too_many") setErr(t("case.readTooMany"));
    else if (out === "fail") setErr(t("case.retryFail")); // the server still has the case as failed: the read never started
    setBusy(false); setAsk(false);
    relist(); // whatever became of the request, the line shows what the server has (a read it did start, the new result)
  }
  return (
    <div className="rounded-[18px] border border-[#dc2626]/30 bg-[#fef2f2] px-5 py-4">
      <p className="text-[15px] font-semibold text-[#991b1b]">{t("tray.here.failed")}</p>
      <p className="mt-0.5 text-[14px] text-fg/80">{t(failTr(r.error ?? null).key, failTr(r.error ?? null).vars)}</p>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {!ask
          ? <button type="button" onClick={() => setAsk(true)} className="btn-primary !min-h-[40px] !px-4 text-[14px]" data-testid="home-retry">{t("case.retry")}</button>
          : (
            <>
              <span className="text-[14px] font-medium text-fg" role="status">{t("tray.here.costs")}</span>
              <button type="button" onClick={() => void again()} aria-disabled={busy} className="btn-primary !min-h-[40px] !px-4 text-[14px]" data-testid="home-retry-yes">{busy ? t("tray.here.working") : t("tray.here.yes")}</button>
              <button type="button" onClick={() => setAsk(false)} className="btn-quiet !min-h-[40px] !px-3 text-[14px]">{t("tray.here.no")}</button>
            </>
          )}
      </div>
      {err && <p role="alert" className="field-error mt-2">{err}</p>}
    </div>
  );
}

/** The photo desk as a window over the page (owner 2026-11-29: "a new pop out window", like the Files window). */
function DeskWindow({ title, onClose, children, small = false, testid = "desk-window" }: { title: string; onClose: () => void; children: React.ReactNode; small?: boolean; testid?: string }) {
  const { t } = useT();
  const dlg = useRef<HTMLDialogElement>(null);
  // the keyboard starts in the desk, not on × (keys like A, arrows and Enter Enter work at once)
  const body = useRef<HTMLDivElement>(null);
  // no close() on unmount: it would fire onClose (and in development the effect runs twice); a removed dialog leaves the top layer by itself
  useEffect(() => { const d = dlg.current; if (d && !d.open) { d.showModal(); body.current?.focus({ preventScroll: true }); } }, []);
  return (
    <dialog ref={dlg} aria-label={title} data-testid={testid}
      // a window inside it (Files) closing must not close this one
      onClose={(e) => { if (e.target === e.currentTarget) onClose(); }}
      // Escape belongs to the desk (it clears a selection, closes its own lists): only the × closes the window
      onCancel={(e) => e.preventDefault()}
      // owner 2026-12-01 ("waste a lot space"): on a phone the small window is a sheet from the bottom, only as tall as what it holds
      className={`${small ? "max-h-[min(90dvh,900px)] w-[min(97vw,720px)] max-sm:!mx-0 max-sm:!mb-0 max-sm:!mt-auto max-sm:max-h-[92dvh] max-sm:rounded-b-none max-sm:rounded-t-[24px]" : "h-[min(94dvh,1100px)] w-[min(97vw,1060px)] max-sm:!m-0 max-sm:h-dvh max-sm:max-h-none max-sm:rounded-none"} max-w-none overflow-hidden rounded-[28px] bg-panel2 p-0 text-fg shadow-[0_12px_32px_-12px_rgba(0,0,0,0.12)] ring-1 ring-hairsoft backdrop:bg-black/60 max-sm:w-screen max-sm:max-w-none`}>
      <div className={`flex flex-col ${small ? "max-h-[inherit]" : "h-full"}`}>
        <div className="flex min-h-14 shrink-0 items-center gap-3 border-b border-hair bg-panel px-5">
          <p className="min-w-0 flex-1 truncate font-display text-[17px] font-semibold tracking-tight">{title}</p>
          <button type="button" onClick={() => dlg.current?.close()} aria-label={t("shots.close")} data-testid={`${testid}-close`} className="grid h-11 w-11 shrink-0 place-items-center rounded-full text-[24px] leading-none text-mute hover:bg-panel2 hover:text-fg">×</button>
        </div>
        <div ref={body} tabIndex={-1} className="app-scroll min-h-0 flex-1 overflow-y-auto overscroll-contain px-2 pb-2 outline-none sm:px-4 sm:pb-4" data-desk-scroll={small ? undefined : ""} data-testid={small ? undefined : "home-desk"}>{children}</div>
      </div>
    </dialog>
  );
}

/**
 * The photo window opened from "See photo names" in a line (owner 2026-11-29: no drop-down for a line with nothing to do).
 * Its life does not depend on what the line shows: naming again (a photo added, a name changed) can turn the line into one with
 * a job, and the window must stay open while the user names.
 */
function LineDesk({ r, orgId, onDesk, relist, onClose }: { r: CaseRow; orgId: string; onDesk: (on: boolean) => void; relist: () => void; onClose: () => void }) {
  const { t } = useT();
  const [files, setFiles] = useState<CaseFile[]>([]);
  useEffect(() => {
    let live = true;
    fetch(`/api/cases/${r.id}/brief`, { cache: "no-store" }).then((x) => (x.ok ? x.json() : null)).then((j: { files?: CaseFile[] } | null) => { if (live && j?.files) setFiles(j.files); }, () => {});
    return () => { live = false; };
  }, [r.id]);
  // while the window is open a dropped file goes to the desk and does not start a new case
  useEffect(() => { onDesk(true); return () => onDesk(false); }, [onDesk]);
  const plate = r.plate || t("dash.noPlate");
  return (
    <DeskWindow title={t("desk.window", { plate })} onClose={onClose}>
      <NamingDesk orgId={orgId} initialId={r.id} embedded barExtra={files.length > 0 ? <CaseFiles caseId={r.id} files={files} look="chip" testid="desk-files" /> : undefined} onDone={relist} onFinished={() => onClose()}
        tabs={[{ id: r.id, plate, carModel: r.carModel, done: !!r.photosDone, photos: r.deskTotal ?? 0, at: r.createdAt ?? "", dup: false, edited: 0 }]} />
    </DeskWindow>
  );
}

/** "See photo names" right in the line: opens LineDesk. */
function NamesInLine({ onOpen }: { onOpen: () => void }) {
  const { t } = useT();
  return (
    <button type="button" onClick={onOpen} aria-haspopup="dialog" className="pointer-events-auto inline-flex h-10 items-center gap-2 rounded-full border border-hair2 bg-panel px-4 text-[14.5px] font-medium text-fg transition-colors duration-150 hover:border-fg max-md:w-full max-md:justify-center" data-testid="home-names-open">
      <Photo className="h-4 w-4 shrink-0" /><span className="truncate">{t("tray.names.open")}</span>
    </button>
  );
}

/** What opens under a line when it is pressed: the job itself when it can be done here, then the facts, then the way into the full case page. */
function More({ r, orgId, onDesk, workshops, ctl }: { r: CaseRow; orgId: string; onDesk: (on: boolean) => void; workshops: WorkshopOpt[]; ctl: ListCtl }) {
  const { t } = useT();
  const router = useRouter();
  const [sent, setSent] = useState(false);
  const [moved, setMoved] = useState(false); // a file was sent to a case that had moved on: said here, the card itself goes with the refresh
  const [ask, setAsk] = useState(false);
  // "Received" stays a moment after the upload (the case has moved on by then), then the card is back to what the case needs
  useEffect(() => { if (!sent) return; const id = window.setTimeout(() => setSent(false), 4000); return () => window.clearTimeout(id); }, [sent]);
  // a document is uploaded right here, with the same picker, limits and progress as the case page (one component, NeedCard)
  // the photo desk: the job of step 2. Owner 2026-11-29: it is a window over the page (like the Files window), never a part
  // that drops down under the line. It opens by itself when the line is opened for naming, and closes after 完成 (owner 2026-12-14, replaces
  // the 2026-11-29 rule that kept it open); the line keeps a "Photo names" card to open it again.
  // It waits only while documents are being read or one is missing.
  const hasDesk = (r.deskTotal ?? 0) > 0;
  // not while the workshop still waits for its Confirm: the line was opened for that, and the desk window would cover it
  // starts closed and opens in the effect below: More sits in its own window, which must be shown first, or that window would
  // cover the desk (a child's dialog effect runs before its parent's)
  const [deskOpen, setDeskOpen] = useState(false);
  // 完成 pressed in the desk: its message, read out below and shown on the card
  const [finished, setFinished] = useState("");
  const bucket = bucketOf(r);
  const stopped = !!r.stop; // the stop comes first: the desk does not open over it by itself
  // review r19: it opens by itself once per window; a refresh inside the photos step never reopens a desk the user closed
  const autoOpened = useRef(false);
  useEffect(() => {
    if (bucket === "photos" && !r.wsAsk && !stopped) { if (!autoOpened.current) { autoOpened.current = true; setDeskOpen(true); } }
    else if (DESK_WAITS.includes(r.status)) setDeskOpen(false);
  }, [bucket, r.status, r.wsAsk, stopped]);
  // while a case's window is open, a dropped file never starts a new (charged) case: the page-wide drop is off (review r11; the
  // desk takes drops itself; a window asking for a document is uploaded through its own button)
  useEffect(() => { onDesk(true); return () => onDesk(false); }, [onDesk]);
  // the case's files, read by Brief below: they sit in the desk's bar (the Files button), not in a second list
  const [files, setFiles] = useState<CaseFile[]>([]);
  const plate = r.plate || t("dash.noPlate");
  const desk = (
    <DeskWindow title={t("desk.window", { plate })} onClose={() => setDeskOpen(false)}>
      <NamingDesk orgId={orgId} initialId={r.id} embedded barExtra={files.length > 0 ? <CaseFiles caseId={r.id} files={files} look="chip" testid="desk-files" /> : undefined} onDone={ctl.relist} onFinished={(said) => { setFinished(said); setDeskOpen(false); }} /* owner 2026-12-14: 完成 went through, so the window closes */
        tabs={[{ id: r.id, plate, carModel: r.carModel, done: !!r.photosDone, photos: r.deskTotal ?? 0, at: r.createdAt ?? "", dup: false, edited: 0 }]} />
    </DeskWindow>
  );
  // owner 2026-11-29: just the button, no card around it (no tick, no count, no sentence)
  // (a stopped line does not open the desk by itself, so its button is here even before the first photo)
  const namesCard = (hasDesk || (bucket === "photos" && stopped)) && !sent && !DESK_WAITS.includes(r.status) && r.status !== "pending_doc" && (
    <div data-testid="home-names">
      <button type="button" onClick={() => setDeskOpen(true)} aria-haspopup="dialog" className="inline-flex h-11 shrink-0 items-center gap-2 rounded-full border border-hair2 bg-panel px-5 text-[15px] font-medium text-fg transition-colors duration-150 hover:border-fg max-sm:w-full max-sm:justify-center" data-testid="home-names-open">
        <Photo className="h-4 w-4 shrink-0" />{t("tray.names.open")}
      </button>
    </div>
  );
  const job = sent || r.status === "pending_doc" || (r.status === "failed" && userFixable(r.error ?? null))
    ? (
      <>
        <ul className="overflow-hidden rounded-[18px]"><NeedCard row={r} orgId={orgId} sent={sent ? "files" : undefined} onSent={() => { setMoved(false); setSent(true); }} onMoved={() => setMoved(true)} onBusy={ctl.onUpload} onPhotos={() => { if (!DESK_WAITS.includes(r.status)) setDeskOpen((v) => !v); }} /></ul>
      </>
    )
    : r.status === "failed" ? <RetryHere r={r} look={ctl.look} relist={ctl.relist} />
    : namesCard || null;
  const reading = r.status === "uploaded" || r.status === "reading";
  // a stopped line whose only other job is the photo names: those buttons and Delete go on the stop's own row (owner 2026-12-01)
  const folded = !!r.stop && (job === namesCard || !job);
  return (
    <div id={`more-${r.id}`} className="space-y-4 px-2 pb-2 pt-4 sm:px-1" data-testid="home-more">
      {/* documents being read: say so here, nothing to press (owner 2026-11-27: everything stays on the first page) */}
      {reading && (
        <div role="status" className="flex items-start gap-3 rounded-[18px] bg-panel px-5 py-4" data-testid="home-reading">
          {r.again ? <span aria-hidden="true" className="mx-[3.5px] mt-[7px] h-[9px] w-[9px] shrink-0 rounded-full bg-mute" /> : <Working className="mt-[3px] shrink-0 text-scan" />}
          <div className="min-w-0"><p className="text-[15px] font-medium text-fg">{t(r.again ? "list.s.again" : "case.h.reading")}</p><p className="mt-0.5 text-[14px] text-mute">{t(r.again ? "case.stale" : "case.reading")}</p></div>
        </div>
      )}
      {r.stop && <StopCard r={r} stop={r.stop} relist={ctl.relist} onNames={folded && namesCard ? () => setDeskOpen(true) : undefined} onDelete={folded && r.canDelete ? () => setAsk(true) : undefined} />}
      {moved && !(r.status === "pending_doc" || (r.status === "failed" && userFixable(r.error ?? null))) && <p role="alert" className="field-error mt-3" data-testid="case-moved">{t("dash.d.moved")}</p>}
      {!(folded && job === namesCard) && job}
      {deskOpen && desk}
      <Brief r={r} workshops={workshops} relist={ctl.relist} onFiles={setFiles} filesInDesk={hasDesk} />
      {r.canDelete && !folded && (
        <div className="flex justify-end">
          {/* a case the worker has not taken yet can still be deleted (same pop-up and rules as the case list) */}
          <button type="button" onClick={() => setAsk(true)} data-testid="del-open" aria-label={t("del.aria", { plate: r.plate || r.firstFile || t("dash.noPlate") })}
            className="btn-quiet !min-h-[40px] !gap-1.5 !px-3 text-[14px] text-mute hover:text-fg"><Bin />{t("del.btn")}</button>
        </div>
      )}
      <ConfirmDelete row={ask ? { id: r.id, plate: r.plate || r.firstFile || "", inMerimen: !!r.inMerimen } : null} onClose={() => setAsk(false)} onGone={() => router.refresh()} onStale={() => router.refresh()} />
      {/* always there, so the desk's message is read out when it is said (the desk stays, its 完成 button turns green) */}
      <p role="status" className="sr-only">{finished}</p>
    </div>
  );
}

/**
 * How an open line reads the list again (all three come from the page, which knows what must not be disturbed):
 * `look` a quiet look, skipped when it could disturb something; `relist` after something changed, it waits for a running
 * upload and asks the server first; `onUpload` tells the page that files are going up in the line.
 */
type ListCtl = { look: () => void; relist: () => void; onUpload: (busy: boolean) => void };

type BriefData = { events: { at: string; message: string }[]; files: CaseFile[]; workshop: WorkshopState | null };

/** The rest of what the case page shows, in the open line: the workshop choice and the files (the activity is in the drop-down
 * of each step above, owner 2026-11-29). Read when the
 * line opens and again when its status changes, so it follows the case without the user leaving the first page. */
function Brief({ r, workshops, relist, onFiles, filesInDesk }: { r: CaseRow; workshops: WorkshopOpt[]; relist: () => void; onFiles: (f: CaseFile[]) => void; filesInDesk: boolean }) {
  const { t } = useT();
  const [d, setD] = useState<BriefData | null>(null);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let live = true;
    fetch(`/api/cases/${r.id}/brief`, { cache: "no-store" }).then((x) => (x.ok ? x.json() : null)).then((j: BriefData | null) => { if (live && j) setD(j); }, () => {});
    return () => { live = false; };
  }, [r.id, r.status, r.photosDone, tick]);
  // while the documents are read new activity keeps coming with the same status: read it again every 10 s (visible tab only)
  const reading = r.status === "uploaded" || r.status === "reading";
  useEffect(() => {
    if (!reading) return;
    const id = window.setInterval(() => { if (!document.hidden && navigator.onLine) setTick((n) => n + 1); }, 10_000);
    return () => window.clearInterval(id);
  }, [reading]);
  useEffect(() => { if (d) onFiles(d.files); }, [d, onFiles]);
  if (!d) return null;
  // owner 2026-11-29: once the workshop is confirmed (or fixed) the choice is gone from the line; the Repairer line above names it
  const showWs = !!d.workshop?.shown && !d.workshop.locked;
  // the photo desk open above: the files are in its bar (documents) and in the desk itself (photos), not listed again here
  const filesHere = !filesInDesk && d.files.length > 0;
  if (!showWs && !filesHere) return null; // nothing to show: no empty box
  return (
    <div className="space-y-4" data-testid="home-brief">
      {showWs && (
        <WorkshopChoice caseId={r.id} workshops={workshops} state={d.workshop!} onSaved={() => { setTick((n) => n + 1); relist(); }} testid="home-ws" /* the collapsed line stops asking too */ />
      )}
      {filesHere && <section className="min-w-0"><CaseFiles caseId={r.id} files={d.files} testid="home-files" /></section>}
    </div>
  );
}

/**
 * One line per case, the step names once over the step column. Owner 2026-11-29 / 2026-12-01: "no more drop down window": a line
 * never drops down. A press on it (or its action button) opens the case's details in a window over the page; the photo job opens
 * the photo window straight away.
 */
function StepTable({ rows: found, all, needle, orgId, total, onDesk, blocked, workshops, openId, ctl, team }: { team: Team; rows: CaseRow[]; all: CaseRow[]; needle: string; orgId: string; total: number; onDesk: (on: boolean) => void; blocked: boolean; workshops: WorkshopOpt[]; openId?: string; ctl: ListCtl }) {
  const { t } = useT();
  // ?open=<id> (from the case table): that line starts open, so a case is never shown on another page
  const asked = openId ? all.find((x) => x.id === openId) : undefined;
  // the photo job goes straight to the photo window (no details window under it first)
  const photoJob = (r: CaseRow) => bucketOf(r) === "photos" && !r.wsAsk && !r.stop?.field;
  // a press on the line itself does the same, unless a step of ours stopped: then the details, which say so, open
  const toPhotos = (r: CaseRow) => photoJob(r) && !r.stop;
  const [open, setOpen] = useState<string | null>(asked && !toPhotos(asked) ? asked.id : null);
  // while a line is open the list keeps its order: a case that moves on (完成 pressed in it) stays where the user is looking
  const [order, setOrder] = useState<string[] | null>(null);
  // the line whose photo window is open from its own "See photo names" (kept open whatever the line turns into)
  const [deskFor, setDeskFor] = useState<string | null>(asked && toPhotos(asked) ? asked.id : null);
  // review r10: ?open= is read once; take it out of the address so a reload does not open the case again
  useEffect(() => {
    const url = new URL(window.location.href);
    if (url.searchParams.has("open")) { url.searchParams.delete("open"); window.setTimeout(() => window.history.replaceState(null, "", url.pathname + url.search), 0); } // after Next patches history (as the hand-off below)
  }, []);
  // a search typed while a line is open keeps that line (and the photo desk in it) on screen
  const kept = open && !found.some((x) => x.id === open) ? all.find((x) => x.id === open) : undefined;
  const rows = kept ? [...found, kept] : found;
  // switching straight to another line keeps the order the user is looking at (built from what is on screen, not a fresh sort)
  const toggle = (id: string | null) => {
    setOpen(id);
    if (!id) { setOrder(null); return; }
    const seen = lines.map((x) => x.id);
    setOrder(order ? [...seen, ...order.filter((o) => !seen.includes(o))] : seen);
  };
  // a case made meanwhile (the upload box above) shows where a fresh page would put it, not under everything else
  const lines = order ? keepOrder(found, order, kept ? [kept] : []) : rows;
  // the open case left the list (deleted, or closed elsewhere): back to the normal list
  useEffect(() => { if (open && !all.some((x) => x.id === open)) { setOpen(null); setOrder(null); } }, [open, all]);
  // wider than a phone: vehicle | steps | action. The step and action tracks give way before the vehicle no. does.
  const act = useAct();
  // owner 2026-11-29: the line is one row on every screen wider than a phone (tablet and laptop too); only a phone stacks it.
  // Tablet and small laptop: narrower step and action tracks, so the case info keeps its room.
  // owner 2026-12-01 ("make all the button ... 1 line"): from 1280 px the action button sits in the third track, on the same
  // line as the steps, so that track is wide enough for the longest one ("Confirm the workshop"). Narrower, the case info
  // would be squeezed to a word a line, so the button stays under the steps there.
  const COLS = "md:grid md:grid-cols-[minmax(170px,1fr)_240px_160px] md:items-center md:gap-x-4 xl:grid-cols-[minmax(110px,1fr)_240px_minmax(190px,260px)] xl:gap-x-6";
  return (
    <section aria-labelledby="open-title" className="sheet overflow-clip rounded-[28px] bg-panel" data-testid="home-open">
      <div className={`border-b border-hair bg-band px-5 pb-4 pt-5 md:px-7 ${COLS}`}>
        <h2 id="open-title" className="whitespace-nowrap font-display text-[19px] font-semibold leading-none tracking-tight text-fg">{t("tray.open")} <span className="num ml-1 font-mono text-[13px] font-medium text-mute">{total}</span></h2>
        <StepHeads className="mt-3 text-[12px] font-medium text-mute md:mt-0 md:text-[11.5px] md:[&>span]:[overflow-wrap:normal] xl:text-[12px]" />
      </div>
      {rows.length === 0 ? <Empty needle={needle} blocked={blocked} /> : (
        <ul className="max-h-[min(680px,72vh)] overflow-y-auto overscroll-contain" data-testid="home-list">
          {lines.map((r) => {
            const on = open === r.id;
            // owner 2026-11-29: a line with nothing for the user to do opens nothing; its "See photo names" sits in the line
            const quiet = !r.canDelete && !r.stop && act(r).kind === null && (r.deskTotal ?? 0) > 0 && !DESK_WAITS.includes(r.status) && r.status !== "pending_doc";
            return (
              <li key={r.id} className="scroll-mt-20 border-b border-hairsoft last:border-b-0" data-line={r.id} data-bucket={bucketOf(r)} data-open={on || undefined}>
                <div className={`relative px-5 py-4 transition-colors duration-150 hover:bg-rowhover md:px-7 ${on ? "bg-rowhover" : ""} ${COLS} ${quiet ? "md:grid-rows-[1fr_auto_auto_1fr]" : ""}`}>
                  {/* the whole line is one button that opens the details window; the action button sits on top of it */}
                  {!quiet && <button
                    type="button" aria-haspopup="dialog" onClick={() => (toPhotos(r) ? setDeskFor(r.id) : toggle(r.id))}
                    aria-label={`${r.plate || r.firstFile || t("dash.noPlate")}: ${t("tray.more.show")}`}
                    className="absolute inset-0 z-0 w-full rounded-none outline-offset-[-2px]" data-testid="home-row"
                  />}
                  <div className="pointer-events-none relative md:contents">
                    <Who r={r} team={team} className={quiet ? "md:row-span-4 md:row-start-1" : ""} />
                  </div>
                  <StepTrack c={r} busy={working(r)} className={`pointer-events-none relative my-3 md:my-0 ${quiet ? "md:col-start-2 md:row-start-2" : ""}`} />
                  {/* a job for the user: a button beside the steps from 1280 px, under them (across the step and action tracks) below that */}
                  <div className={`pointer-events-none relative flex ${act(r).kind ? "md:col-span-2 md:col-start-2 md:mt-3 xl:col-span-1 xl:col-start-3 xl:mt-0" : "md:justify-end"} ${quiet ? "md:col-start-3 md:row-start-2" : ""}`}><ActButton r={r} onHere={() => (photoJob(r) ? setDeskFor(r.id) : toggle(r.id))} relist={ctl.relist} /></div>
                  {quiet && <div className="relative mt-3 md:col-span-2 md:col-start-2 md:row-start-3 md:mt-3 md:flex md:justify-end"><NamesInLine onOpen={() => setDeskFor(r.id)} /></div>}
                </div>
                {deskFor === r.id && <LineDesk r={r} orgId={orgId} onDesk={onDesk} relist={ctl.relist} onClose={() => setDeskFor(null)} />}
                {on && (
                  <DeskWindow small testid="case-window" title={r.plate || r.firstFile || t("dash.noPlate")} onClose={() => toggle(null)}>
                    <More r={r} orgId={orgId} onDesk={onDesk} workshops={workshops} ctl={ctl} />
                  </DeskWindow>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {total > rows.length && !needle && (
        <Link href="/dashboard?view=open" className="block border-t border-hair px-5 py-4 text-[14px] font-medium text-link hover:bg-rowhover md:px-7">{t("tray.more.all", { n: String(total) })} →</Link>
      )}
    </section>
  );
}

/**
 * The first page after log in (owner 2026-11-22, reworked 2026-11-27): who is logged in, a search, two buttons, and every open case
 * on one line with its own step bar, so nothing has to be opened to see where a case is. A press on a line opens its details and,
 * where it can be done here, the job itself. Nothing is said twice: "Billing" is in the side bar (the phone menu on a phone) only, and the bar drops its own
 * "New case" on this page.
 */
export default function Home({ name, counts, cases, busy = false, waiting = false, cred: cred0, orgId, workshops = [], openId }: { name: string; counts: HomeCounts; cases: CaseRow[]; busy?: boolean; waiting?: boolean; cred: Cred; orgId: string; workshops?: WorkshopOpt[]; openId?: string }) {
  const { t } = useT();
  const router = useRouter();
  const [q, setQ] = useState("");
  const [cred, setCred] = useServerCred(cred0);
  // a case can be started only with the details filled in; enforced only while saving really works (key set, migration applied)
  const blocked = cred.blocks;

  // while something is being worked on the numbers move by themselves: read them again every 20 s (not in a hidden tab)
  const [panel, setPanel] = useState<{ key: number; initial: File[] | "lost"; more?: { n: number; files: File[] } } | null>(null);
  const [upBusy, setUpBusy] = useState(false); // the box is uploading: New case and the page drop wait
  const [lineUp, setLineUp] = useState(false); // an open line is uploading files (a missing document, replaced files)
  // not while the upload box is open: a refresh that fails reloads the page and would empty the box.
  // And not while files go up in an open line: the list is left alone until that upload has ended.
  const live = busy && !panel && !lineUp;
  // live: something is being read or worked on by the worker: the numbers move by themselves (a case waiting for the user does not)
  useEffect(() => {
    if (!live) return;
    // not in a hidden tab, and not while offline: a refresh that cannot reach the server makes Next reload the whole page,
    // which would lose typed text and running uploads
    const id = window.setInterval(() => { if (!document.hidden && navigator.onLine) router.refresh(); }, REFRESH_MS);
    return () => window.clearInterval(id);
  }, [live, router]);
  // a quiet look at the list for an open line (its "Read again" is waiting for the server): under the same rules as the refresh above
  const quiet = useRef(false);
  quiet.current = !!panel || lineUp;
  const look = useCallback(() => { if (!document.hidden && navigator.onLine && !quiet.current) router.refresh(); }, [router]);

  // Cases waiting to be read (a zip of many cars makes many at once) are started a few at a time, each time the server is
  // asked for this page. That must not wait for the user to look at the tab, or for the upload box to close: whenever the page
  // is not reading itself again, a small request asks the server to carry on with the next ones. It changes nothing on screen.
  // `waiting` comes from the server's own count of cases still to be read, not from the lines on this page (the list is cut at 500).
  // It stops for good when the server says nothing is waiting any more (this page can be old in a hidden tab), and when the
  // server refuses it (signed out in another tab: 401, or any answer that is not ours); a new reading of the page starts it again.
  const stopped = useRef(false);
  useEffect(() => { stopped.current = false; }, [cases]);
  useEffect(() => {
    if (!waiting) return;
    const id = window.setInterval(() => {
      if (!navigator.onLine || stopped.current || (live && !document.hidden)) return; // the refresh above does it while it runs
      void fetch("/api/cases/heal", { method: "POST", redirect: "manual" }).then(async (x) => {
        // a redirect (never followed) or a 4xx is a "no": nothing more to ask for. A 5xx or a lost connection is tried again next time.
        if (x.type === "opaqueredirect" || x.redirected || (x.status >= 300 && x.status < 500)) { stopped.current = true; return; }
        if (!x.ok) return;
        const j = (await x.json()) as { waiting?: number };
        if (j.waiting === 0) stopped.current = true;
      }).catch(() => {});
    }, REFRESH_MS);
    return () => window.clearInterval(id);
  }, [waiting, live]);

  // a new case is uploaded right on this page (owner 2026-11-27: "all done in the first page, never jump to others pages"):
  // files picked with New case or dropped anywhere on the page open the upload box above the list, which checks and sends them.
  // `key` gives every new start its own box, so a fresh pick never inherits the list or the message of the last one.
  const [made, setMade] = useState<"one" | "many" | null>(null); // "Case started" for a few seconds once the box is done
  useEffect(() => { if (!made) return; const id = window.setTimeout(() => setMade(null), 6000); return () => window.clearTimeout(id); }, [made]);
  const start = (initial: File[] | "lost") => { setMade(null); setPanel((p) => ({ key: (p?.key ?? 0) + 1, initial })); };
  // a pick while the box is open adds to it (a fresh box would throw away files still waiting there for a press of Upload)
  const pick = (files: File[]) => { if (!panel) return start(files); setPanel((p) => p && { ...p, more: { n: (p.more?.n ?? 0) + 1, files } }); };
  // New case pressed on another page: its files wait in memory for this page (?dropped=1); a plain visit lets any old hold go
  const handOff = useRef(false); // read once (React may run this effect twice; the second run would find the files gone)
  useEffect(() => {
    if (handOff.current) return;
    handOff.current = true;
    const url = new URL(window.location.href);
    const handed = url.searchParams.has(DROPPED_PARAM);
    // the marker comes off with null state, so Next takes the clean address in (its own state would make it ignore the change
    // and write the marker back later). Not router.replace: a new query is a new page to Next and would rebuild this one.
    // A tick later, because on a fresh load Next hooks the history only after this page's effects have run.
    if (handed) { url.searchParams.delete(DROPPED_PARAM); window.setTimeout(() => window.history.replaceState(null, "", url.pathname + url.search), 0); }
    const f = takeDropped();
    if (handed && !blocked) start(f.length ? f : "lost");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  // the box opens under New case, which can be below the fold (a phone, the details card above): bring it into view
  const boxRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!panel) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    boxRef.current?.scrollIntoView({ block: "start", behavior: reduce ? "auto" : "smooth" });
  }, [panel?.key]); // eslint-disable-line react-hooks/exhaustive-deps
  const [deskShown, setDeskShown] = useState(false); // an open line shows the photo desk (it takes the drops then)
  const gone = useRef(false); // this page is being left: nothing is read again for it
  useEffect(() => { gone.current = false; return () => { gone.current = true; }; }, []);
  const boxShown = !!panel && (!blocked || upBusy); // a box already sending finishes even if the details turn incomplete meanwhile
  useEffect(() => { if (panel && blocked && !upBusy) setPanel(null); }, [panel, blocked, upBusy]);
  // while the box is shown its own drop zone takes the window's drops (added to its list; refused while it uploads)
  const over = useFileDrag(boxShown ? "off" : !blocked && !deskShown, (files) => start(files.length ? files : "lost"));
  // a send that ended may have made cases on any path (a split cut short, a lost answer): read the list again
  // Only when online: a refresh that cannot reach the server makes Next reload the whole page, losing the box and its message.
  // navigator.onLine is not enough (Wi-Fi with no internet, a server error): first ask the server something small, and refresh
  // only once it answers; otherwise try again a little later, a few times. A newer call replaces a waiting one.
  // And never while files go up in an open line (`hold`): the list is read once that upload has ended (`owed`).
  const relistTry = useRef(0);
  useEffect(() => () => { relistTry.current = -1; }, []); // gone: stop trying
  const hold = useRef(false);
  const owed = useRef(false);
  const relist = useCallback(() => {
    if (gone.current) return;
    const me = ++relistTry.current;
    const attempt = async (left: number) => {
      if (relistTry.current !== me) return;
      if (hold.current) { owed.current = true; return; }
      const ok = navigator.onLine && await fetch("/api/cases/credit", { cache: "no-store" }).then((r) => r.status < 500, () => false);
      if (relistTry.current !== me) return;
      if (hold.current) { owed.current = true; return; }
      if (ok) return router.refresh();
      if (left > 0) window.setTimeout(() => void attempt(left - 1), 10_000);
    };
    void attempt(5);
  }, [router]);
  useEffect(() => {
    hold.current = lineUp;
    if (!lineUp && owed.current) { owed.current = false; relist(); }
  }, [lineUp, relist]);
  // the photo desk of a line was closed (the line too, or only the desk): names were given in it, so the line's own count
  // ("Name 5 photos") is read again and does not stay at what it was when the page was loaded
  const onDesk = useCallback((on: boolean) => { setDeskShown(on); if (!on) relist(); }, [relist]);
  const ctl = useMemo(() => ({ look, relist, onUpload: setLineUp }), [look, relist]);

  // every open case on this page, each with its own step bar: nothing to open in between (owner 2026-11-27).
  // Typing in the search narrows this list at once; closed cases have their own list (Closed cases).
  const needle = squash(q);
  const shown = sortCases(cases).filter((r) => !needle || squash(r.plate || r.firstFile || "").includes(needle)); // the plate, or the file name a line shows while it has none
  const table = <StepTable rows={shown} all={cases} needle={needle} orgId={orgId} total={OPEN_BUCKETS.reduce((n, b) => n + counts[b], 0)} onDesk={onDesk} blocked={blocked} workshops={workshops} openId={openId} ctl={ctl} team={{ adjuster: cred.adjuster, manager: cred.manager, workshops: cred.workshops }} />;

  // the order of the page the adjusters know: welcome and search, the buttons side by side, then the open cases
  return (
    <div className="wrap pb-14 pt-7 lg:pb-20 lg:pt-12">
      <div className={`mx-auto grid items-start gap-8 ${cred.complete ? "max-w-[1240px]" : "max-w-[760px]"}`}>
      <div className="min-w-0">
        <div className="flex flex-wrap items-center justify-between gap-x-8 gap-y-4">
          <h1 className="display-3 text-[20px] text-fg [text-wrap:balance] lg:text-[24px]" data-testid="home-welcome">{t("tray.welcome", { name })}</h1>
          <div className="flex w-full min-w-0 flex-wrap items-center gap-3 sm:w-auto sm:flex-nowrap">
          <form
            role="search" className="flex w-full min-w-0 gap-2 sm:w-[320px]" data-testid="home-search"
            onSubmit={(e) => e.preventDefault()} // the list filters as the user types; Enter stays on this page (owner 2026-11-27: no Go button, no other page)
          >
            <div className="relative min-w-0 flex-1">
              <Search className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-mute" />
              <input
                type="text" inputMode="search" enterKeyHint="search" name="q" value={q} onChange={(e) => setQ(e.target.value)}
                aria-label={t("dash.search")} placeholder={t("dash.search")} autoComplete="off" autoCapitalize="characters" autoCorrect="off" spellCheck={false}
                className="input !rounded-full !pl-[42px] !pr-5 placeholder:!text-mute"
              />
            </div>
          </form>
          </div>
        </div>
        {!cred.complete && <div className="mt-8"><ProfileCard cred={cred} setCred={setCred} onSaved={() => router.refresh()} compact={false} /></div>}
        {/* the Merimen login needs the user: one red line here, fixed in place (owner 2026-11-27) */}
        <div className="mt-7 empty:hidden"><LoginAlert cred={cred} setCred={setCred} onSaved={() => router.refresh()} /></div>
        {/* a wide screen has Closed cases in the side bar (side-bar.tsx); New case stays here at every width */}
        <div className="mt-9 grid gap-3 sm:grid-cols-2 lg:mt-7 lg:flex">
          {blocked
            ? <span role="link" aria-disabled="true" title={t("pf.needFirst")} className="btn-primary !gap-2 cursor-not-allowed opacity-55" data-testid="home-new"><Plus />{t("dash.new")}</span>
            : <NewCasePick className="btn-primary !gap-2 lg:!px-8" testId="home-new" held={upBusy} onPicked={pick}><Plus />{t("dash.new")}</NewCasePick>}
          <Link href="/dashboard?view=closed" className="btn-line lg:hidden" data-testid="home-closed">
            {t("tray.closed")}
            <span className="num font-mono text-[13px] font-medium opacity-60">{counts.closed}</span>
          </Link>
        </div>
        {blocked && <p className="mt-3 text-[14.5px] text-mute" data-testid="pf-need">{t("pf.needFirst")}</p>}
        {panel && boxShown && (
          <div ref={boxRef} className="mt-6 scroll-mt-20 lg:scroll-mt-4">
            <NewCaseForm key={panel.key} orgId={orgId} workshops={workshops}
              embed={{ initial: panel.initial, more: panel.more, dragOff: deskShown, onEnded: relist, onBusy: setUpBusy, onClose: () => setPanel(null), onMade: (id) => { setPanel(null); setMade(id ? "one" : "many"); relist(); } }} />
          </div>
        )}
        {made && <p role="status" className="mt-6 flex items-center gap-2 text-[15px] font-medium text-fg" data-testid="home-made"><Tick className="h-4 w-4 shrink-0 text-ice" />{t(made === "one" ? "new.made" : "new.madeN")}</p>}
        {/* a complete profile has its own page (/details), linked from the side bar and the phone menu */}
        <div className="mt-9 lg:mt-6">{table}</div>
      </div>
      </div>
      {over && (
        <div aria-hidden="true" data-testid="home-overlay" className="pointer-events-none fixed inset-0 z-50 bg-panel/90 p-4 backdrop-blur-[2px]">
          <div className="flex h-full rounded-[28px] border-2 border-dashed border-ice flex-col items-center justify-center gap-4 bg-icetint text-center" data-over="true">
            <span className="text-ice"><UploadArt size={72} lift /></span>
            <p className="display-3 px-6 text-[22px] text-fg">{t("tray.drop")}</p>
          </div>
        </div>
      )}
    </div>
  );
}
