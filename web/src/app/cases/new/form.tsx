"use client";
import WorkshopPicker, { type WorkshopOpt } from "@/components/app/workshop-picker";
import { useEffect, useId, useRef, useState } from "react";
import { uploadGuarded, UploadStalled } from "@/lib/upload-guard";
import { fetchTickets } from "@/lib/store/client";
import { useT } from "@/components/lang-provider";
import DropZone, { accepted, pathOfFile } from "@/components/app/drop-zone";
import { groupsOf, mixedRefused, sendPlan } from "@/lib/case-groups";
import { Cross, Tick } from "@/components/app/marks";
import ScanEdge from "@/components/scan-edge";
import { kindOf, type FileKind as Kind } from "@/lib/file-kind";
import { MAX_FILE_BYTES, MAX_FILES, MAX_PDF_BYTES, MAX_TOTAL_BYTES } from "@/lib/upload-rules";
import { runPool } from "@/lib/pool";
import { headOf, looksLikePhoto, hasPdfName, MAX_VEHICLES, platesAnywhere, vehicleLayout, zipNames } from "@/lib/peek-files";
import Link from "next/link";
import { zipWhyKey } from "@/lib/case-text";
import { DROPPED_PARAM, takeDropped } from "@/lib/dropped-files";
import { useRouter } from "next/navigation";

const keyOf = (f: File) => `${(pathOfFile.get(f) ?? []).join("/")}/${f.name}:${f.size}`; // the folder is part of the key: two folders may hold the same file name and size
// Our own "the file store did not answer" (api/cases, sent before anything is written): status 502 AND the body { error: "store" }.
// A 502 the platform sends when the function died or timed out has no such body, and then the case may already exist.
async function storeDown(r: Response): Promise<boolean> {
  if (r.status !== 502) return false;
  return ((await r.clone().json().catch(() => null)) as { error?: string } | null)?.error === "store";
}
function sizeOf(n: number) {
  if (n < 1e6) return `${Math.max(1, Math.round(n / 1e3))} KB`;
  if (n < 1e9) return `${(n / 1e6).toFixed(1)} MB`;
  return `${(n / 1e9).toFixed(2)} GB`;
}

const TAG: Record<Kind, string> = {
  bundle_zip: "border-ice bg-ice text-onice",
  pdf: "border-ice text-ice",
  photo: "border-hair text-mute",
};
const TAIL = 9; // characters of a long file name that always stay visible (the end + extension)

/**
 * Embedded on the first page (owner 2026-11-27: "all done in the first page, never jump to others pages"): the same form, with
 * the files the user picked or dropped there (`initial`, or "lost" when a hand-off from another page found nothing). When the
 * case is made it says so through `onMade` and the first page lists it; nothing navigates away.
 */
export type Embed = { initial: File[] | "lost"; more?: { n: number; files: File[] }; dragOff?: boolean; onEnded?: () => void; onMade: (id: string | null) => void; onClose: () => void; onBusy?: (busy: boolean) => void };

const WIDE = "(min-width: 1280px)";
/** A numbered column head of the wide upload box: 1 files, 2 workshop, 3 confirm. */
function StepHead({ n, label, help, helpLabel, testid }: { n?: number; label: string; help?: string; helpLabel?: string; testid?: string }) {
  // open while the mouse is over the "?" or the note; a press keeps it open, a second press closes it (so do Escape,
  // a press on the note or outside, and focus moving out)
  const [hover, setHover] = useState(false);
  const [pinned, setPinned] = useState(false);
  const open = hover || pinned;
  const id = useId();
  const wrap = useRef<HTMLSpanElement>(null);
  // while open: Escape anywhere closes it, and a press outside closes a pinned one (Safari never blurs a clicked button)
  useEffect(() => {
    if (!open) return;
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") { setPinned(false); setHover(false); } };
    const down = (e: PointerEvent) => { if (!wrap.current?.contains(e.target as Node)) { setPinned(false); setHover(false); } };
    // focus moving out (Tab) closes it too: Safari never focuses a clicked button, so its blur never comes
    const focus = (e: FocusEvent) => { if (!wrap.current?.contains(e.target as Node)) setPinned(false); };
    document.addEventListener("keydown", key, true); document.addEventListener("pointerdown", down, true); document.addEventListener("focusin", focus);
    return () => { document.removeEventListener("keydown", key, true); document.removeEventListener("pointerdown", down, true); document.removeEventListener("focusin", focus); };
  }, [open]);
  return (
    <span className="label relative flex items-center gap-2">
      {n !== undefined && <span className="num flex h-[22px] w-[22px] items-center justify-center rounded-full bg-fg text-[12px] font-semibold text-panel">{n}</span>}{label}
      {/* owner 2026-12-01: the workshop's note sits behind a "?" beside its head, not as a line under the options */}
      {help && (
        <span ref={wrap} className="relative ml-auto" onPointerEnter={(e) => { if (e.pointerType === "mouse") setHover(true); }} onPointerLeave={() => setHover(false)}>
          <button type="button" aria-label={helpLabel ?? label} aria-describedby={id} aria-expanded={open} aria-controls={id} data-testid={testid && `${testid}-help`}
            onClick={() => { if (pinned) { setPinned(false); setHover(false); } else setPinned(true); }} onBlur={() => setPinned(false)}
            className="-my-3 -mr-2 flex h-11 w-11 items-center justify-center rounded-full text-mute transition-colors duration-150 hover:text-fg">
            <span aria-hidden="true" className="flex h-[20px] w-[20px] items-center justify-center rounded-full border-[1.5px] border-current text-[12px] font-semibold leading-none">?</span>
          </button>
          {/* always in the page (hidden, still read with the button); shown on hover, or opened and closed by a press. A press on the open note
              closes it and never reaches the workshop under it */}
          <span id={id} data-testid={testid && `${testid}-tip`} onClick={() => { setPinned(false); setHover(false); }}
            className={open ? "absolute right-0 top-full z-20 mt-3 block w-[260px] rounded-[12px] border border-hair bg-panel px-3.5 py-2.5 text-[13px] font-normal leading-snug text-mute shadow-[0_8px_24px_rgba(0,0,0,0.08)]" : "hidden"}>{help}</span>
        </span>
      )}
    </span>
  );
}

export default function NewCaseForm({ orgId, workshops = [], embed }: { orgId: string; workshops?: WorkshopOpt[]; embed?: Embed }) {
  const router = useRouter();
  // Owner 2026-12-01: with two or more workshops the workshop is picked and confirmed here, on the first upload: nothing is
  // picked for the user and nothing goes up by itself; "Confirm workshop & upload" sends the files and makes the case with
  // that workshop confirmed (it cannot change after, and the case line never asks again). One workshop: nothing to ask.
  const askWs = workshops.length >= 2;
  // owner 2026-12-01 ("this UI is massive", then "image 1 & 2, 3 of them 1 line together, and image 3 is their own"): on the
  // first page the box is as wide as the case list and, on a wide screen, the place to add files has its own row and the
  // files, the workshop and the button share one line under it. A phone (and /cases/new) keeps one column.
  // from 1280 px: below that (sidebar open) the three columns leave the file list too narrow
  const [lgUp, setLgUp] = useState(() => typeof window !== "undefined" && window.matchMedia(WIDE).matches);
  useEffect(() => {
    const q = window.matchMedia(WIDE); const on = () => setLgUp(q.matches);
    on(); q.addEventListener("change", on); return () => q.removeEventListener("change", on);
  }, []);
  const wide = !!embed && lgUp;
  const [ws, setWs] = useState<number | null>(askWs ? null : 1);
  const wsNow = useRef(ws); wsNow.current = ws;
  const wsLock = useRef(false);
  const wsPicked = useRef(false); // the user pressed a workshop option in this box
  /** The server did not know the picked workshop (removed meanwhile): pick again from the fresh list. */
  const wsGone = () => { wsPicked.current = false; setWs(null); setMsg(t("new.pickWs")); router.refresh(); setStep(-1); setBusy(false); };
  const wsBody = () => { wsLock.current = true; return askWs && wsNow.current ? { workshop: wsNow.current, workshopConfirmed: true } : {}; };
  const { t } = useT();
  const pickWsText = useRef(""); pickWsText.current = t("new.pickWs");
  const [files, setFiles] = useState<File[]>([]);
  const [busy, setBusy] = useState(false);
  // the first page refreshes its data while the box is open: when the account gains a second workshop (or loses the one
  // picked), nothing stays picked for the user, so the confirm is always their own choice. Not while a send runs: the pick
  // it carries reaches the server as it is (a removed one comes back as workshop_unknown); checked again when it ends.
  useEffect(() => {
    if (busy) return;
    if (askWs) setWs((v) => (wsPicked.current && v != null && workshops.some((w) => w.slot === v) ? v : null));
    else { wsPicked.current = false; setWs(1); setMsg((m) => (m === pickWsText.current ? "" : m)); }
  }, [askWs, workshops, busy]);
  const [step, setStep] = useState(-1); // index of the file being uploaded; files.length = all up, creating the case
  const [msg, setMsg] = useState("");
  const [failed, setFailed] = useState<string | null>(null);
  const [skipped, setSkipped] = useState<string[]>([]); // names of chosen files left out (wrong type)
  const [showPhotos, setShowPhotos] = useState(false); // many photos fold into one row (R2-U07)
  const [addedNone, setAddedNone] = useState(false); // the last add attempt put nothing in the list
  const [notes, setNotes] = useState<string[]>([]); // why some chosen files were left out (empty, too large)
  const [noCredit, setNoCredit] = useState(false);
  const [ups, setUps] = useState<Record<number, number>>({}); // per-file progress while several upload at once
  const ledger = useRef<HTMLUListElement>(null);
  const zipPdf = useRef<Map<string, boolean | null>>(new Map()); // R2-B10: does each chosen zip hold a PDF (null: cannot tell)
  const zipMixed = useRef<Map<string, boolean>>(new Map()); // several cars and other files beside them: refused before upload
  const zipLayout = useRef<Map<string, boolean>>(new Map()); // car folders at different levels: refused before upload
  const zipCars = useRef<Map<string, string[] | null>>(new Map()); // vehicle folders of each chosen zip (null: its file list could not be read)
  const leaving = useRef(false); // R2-B01: set once the case exists, so our own redirect never trips the leave guard
  const isDocFile = (f: File) => kindOf(f) === "pdf" || (kindOf(f) === "bundle_zip" && zipPdf.current.get(keyOf(f)) !== false); // a document: a PDF, or a zip that holds one
  const carsOf = (f: File) => (kindOf(f) === "bundle_zip" ? zipCars.current.get(keyOf(f))?.length ?? 0 : 0); // vehicles in a zip, 0 if none or unknown
  // false once the page is gone (Back during a send): the files already up stay, but no case is made and no credit spent
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);

  // keep the file being uploaded in view inside the ledger


  // files dropped on the first page arrive here, are checked like any chosen file, and go up at once (owner 2026-11-27:
  // the drop was the decision, no second press of Upload). Only the visit the first page sent here (?dropped=1) takes them.
  const started = useRef(false); // the files the first page handed over are taken once (React may run this effect twice)
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    let f: File[];
    if (embed) {
      if (embed.initial === "lost") { setMsg(t("new.dropLost")); return; }
      f = embed.initial;
    } else {
      const url = new URL(window.location.href);
      if (!url.searchParams.has(DROPPED_PARAM)) return;
      url.searchParams.delete(DROPPED_PARAM);
      window.history.replaceState(window.history.state, "", url.pathname + url.search);
      f = takeDropped();
    }
    if (!f.length) { setMsg(t("new.dropLost")); return; }
    // the send waits for a press of Upload when the user has something to read first: a file was left out (wrong type,
    // empty, too big), or a zip holds several cars and will make several cases. Until then the drop zone is closed (busy),
    // so nothing dropped meanwhile is listed but left out of the send.
    setBusy(true);
    void addFiles(f).then(({ ok, leftOut }) => {
      setBusy(false);
      // a zip whose list could not be read may still hold several cars, so it waits too
      const unsure = ok.some((x) => carsOf(x) > 1 || (kindOf(x) === "bundle_zip" && zipCars.current.get(keyOf(x)) === null));
      // several folders will make several cases and charge each: the user sees the list of cases and presses Upload
      const gs = groupsOf(ok, (x) => pathOfFile.get(x) ?? [], isDocFile); const several = sendPlan(gs, isDocFile, (x) => pathOfFile.get(x) ?? []) !== "one"; // r17: several cases, or a refused mix: the user looks first
      if (ok.length && !leftOut && !unsure && !several && !askWs) void send(ok); // two or more workshops: waits for the pick and its Confirm
    }, () => { setBusy(false); setMsg(t("new.dropLost")); }); // the files could not be looked at: the box is free again, never left busy
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // files picked with New case while this box is open join its list, like files dropped on it: nothing in the box is thrown away
  // files that come while the box is busy wait for it to be free, then join once
  const more = embed?.more;
  const moreDone = useRef(0);
  useEffect(() => {
    if (!more?.files.length || busy || moreDone.current === more.n) return;
    moreDone.current = more.n;
    void addFiles(more.files);
  }, [more?.n, busy]); // eslint-disable-line react-hooks/exhaustive-deps

  // the first page turns its own drop and New case off while this form uploads
  const onBusy = embed?.onBusy, onEnded = embed?.onEnded;
  const reached = useRef(false); // a create or split request went out in this send
  useEffect(() => {
    onBusy?.(busy);
    if (!busy && reached.current) { reached.current = false; onEnded?.(); } // a send that reached the server ended: the list may have changed
  }, [busy, onBusy, onEnded]);
  useEffect(() => () => onBusy?.(false), [onBusy]);
  useEffect(() => { if (!busy) wsLock.current = false; }, [busy]); // the send ended without a case: the workshop can be chosen again

  // B11: leaving or reloading while files go up throws the upload away, so ask first (links inside the app too)
  useEffect(() => {
    if (!busy) return;
    const stop = (e: BeforeUnloadEvent) => { if (leaving.current) return; e.preventDefault(); e.returnValue = ""; };
    const click = (e: MouseEvent) => {
      if (leaving.current) return;
      const a = (e.target as HTMLElement | null)?.closest?.("a[href]") as HTMLAnchorElement | null;
      if (a && a.target !== "_blank" && a.getAttribute("aria-disabled") !== "true" && !a.href.startsWith("javascript:") && a.origin === location.origin && a.pathname + a.search !== location.pathname + location.search && !window.confirm(t("new.leave"))) {
        e.preventDefault(); e.stopPropagation();
      }
    };
    window.addEventListener("beforeunload", stop);
    document.addEventListener("click", click, true);
    return () => { window.removeEventListener("beforeunload", stop); document.removeEventListener("click", click, true); };
  }, [busy, t]);

  // returns the files that passed (so a drop can send exactly those) and whether a "left out" note is now shown
  async function addFiles(list: File[], lost = 0): Promise<{ ok: File[]; leftOut: boolean }> {
    const typed = list.filter(accepted);
    const why: string[] = [];
    if (!list.length && !lost) why.push(t("new.folderEmpty")); // a folder with nothing in it to add
    if (lost) why.push(t("new.folderLost", { n: String(lost) })); // files that could not be read out of a dropped folder
    // R2-B10: what is inside counts, not the name: a text file called .jpg is left out, and a zip is looked into
    const fake = new Set<File>();
    await Promise.all(typed.map(async (f) => {
      const k = kindOf(f);
      if (k === "photo" && f.size > 0 && !looksLikePhoto(await headOf(f))) fake.add(f);
      if (k === "bundle_zip" && f.size > 0) {
        const names = await zipNames(f);
        zipPdf.current.set(keyOf(f), names ? hasPdfName(names) : null);
        if (names) { const l = vehicleLayout(names); zipCars.current.set(keyOf(f), l.cars.map((p) => p.slice(0, -1).split("/").pop() as string)); zipMixed.current.set(keyOf(f), l.cars.length > 1 && l.extras.length > 0); zipLayout.current.set(keyOf(f), l.cars.length < 2 && platesAnywhere(names) > 1); }
        else zipCars.current.set(keyOf(f), null);
      }
    }));
    const okRaw = typed.filter((f) => {
      if (fake.has(f)) { why.push(t("new.notPhoto", { name: f.name })); return false; }
      if (f.size === 0) { why.push(t("new.empty", { name: f.name })); return false; }
      if (f.size > MAX_FILE_BYTES || (kindOf(f) === "pdf" && f.size > MAX_PDF_BYTES)) { why.push(t("new.tooBig", { name: f.name, mb: String(MAX_FILE_BYTES / 1048576), pdf: String(MAX_PDF_BYTES / 1048576) })); return false; }
      return true;
    });
    // two different files of one name (IMG_0001.jpg in two sub-folders) would overwrite each other on upload: later ones get "(2)"
    const taken = new Set(files.map((f) => f.name));
    const seen = new Set(files.map(keyOf));
    const ok = okRaw.map((f0) => {
      let f = f0;
      if (kindOf(f) !== "bundle_zip" && !seen.has(keyOf(f)) && taken.has(f.name)) {
        const dot = f.name.lastIndexOf(".");
        const base = dot > 0 ? f.name.slice(0, dot) : f.name, ext = dot > 0 ? f.name.slice(dot) : "";
        let i = 2;
        while (taken.has(`${base} (${i})${ext}`)) i++;
        const nf = new File([f], `${base} (${i})${ext}`, { type: f.type, lastModified: f.lastModified });
        const dir = pathOfFile.get(f); if (dir) pathOfFile.set(nf, dir); // the renamed copy stays in its folder
        f = nf;
      }
      taken.add(f.name); seen.add(keyOf(f));
      return f;
    });
    setNotes(why.slice(0, 5));
    const skip = list.filter((f) => !accepted(f)).map((f) => f.name);
    setSkipped(skip);
    const leftOut = why.length > 0 || skip.length > 0;
    setAddedNone(ok.length === 0);
    if (!ok.length) return { ok: [], leftOut };
    setMsg(""); setFailed(null); setNoCredit(false);
    setFiles((cur) => {
      const seen = new Set(cur.map(keyOf));
      const next = [...cur];
      for (const f of ok) if (!seen.has(keyOf(f))) { seen.add(keyOf(f)); next.push(f); }
      return next;
    });
    return { ok: ok.filter((f, i) => ok.findIndex((g) => keyOf(g) === keyOf(f)) === i), leftOut };
  }
  function remove(f: File) {
    if (files.length <= 1) { setNotes([]); setSkipped([]); setAddedNone(false); } // an empty list carries no old failure
    setFiles((cur) => cur.filter((x) => keyOf(x) !== keyOf(f)));
    if (failed === keyOf(f)) { setFailed(null); setMsg(""); }
  }

  function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    void send(files);
  }

  /**
   * Several folders dropped together: one case per folder, made one after the other (credit and the Merimen queue stay calm).
   * A folder that cannot become a case (no PDF, too big, ...) is left in the box with its reason; the others still go.
   * Cases already made stay made; the folders left are sent again by the next press of Upload.
   */
  async function sendGroups(all: File[], groups: { name: string; files: File[] }[]) {
    setBusy(true); setMsg(""); setFailed(null); setSkipped([]); setNotes([]); setNoCredit(false); setUps({});
    const made: File[] = []; // files of folders that became cases
    let madeN = 0; // how many cases
    const maybe: string[] = []; // folders whose case may exist (the answer was lost): taken out of the box, checked in the list
    const left: string[] = []; // folders left in the box, each with its reason
    let finished = 0;
    let stop = false; // no credit / details missing / lost workshop: the rest would fail the same way
    setStep(0);
    try {
      for (const g of groups) {
        if (stop || !alive.current) break;
        const fs = g.files;
        const hasDoc = fs.some((f) => kindOf(f) === "pdf" || (kindOf(f) === "bundle_zip" && zipPdf.current.get(keyOf(f)) !== false));
        const bytes = fs.reduce((a, f) => a + f.size, 0);
        if (!hasDoc) { left.push(t("new.groupNoDocs", { name: g.name })); continue; }
        // a zip that may hold several cars (or whose list cannot be read) must go up alone, through the single-file path
        { const z = fs.find((f) => kindOf(f) === "bundle_zip" && (carsOf(f) > 1 || zipCars.current.get(keyOf(f)) === null || zipLayout.current.get(keyOf(f)))); if (z) { left.push(`${g.name}: ${t("new.zipMultiAlone", { name: z.name })}`); continue; } }
        if (fs.length > MAX_FILES) { left.push(`${g.name}: ${t("new.tooMany", { max: String(MAX_FILES), n: String(fs.length) })}`); continue; }
        if (bytes > MAX_TOTAL_BYTES) { left.push(`${g.name}: ${t("new.tooMuch", { gb: String(MAX_TOTAL_BYTES / 1024 ** 3), size: sizeOf(bytes) })}`); continue; }
        let pre: Response | null = null;
        try { pre = await fetch("/api/cases/credit"); } catch { pre = null; }
        if (!pre) { left.push(`${g.name}: ${t("new.fail")}`); stop = true; continue; } // no answer: nothing was made for this folder, and the next ones would fail the same way
        if (pre.status === 403) { if (embed) { setBusy(false); setStep(-1); router.refresh(); embed.onClose(); return; } leaving.current = true; window.location.assign("/dashboard"); return; }
        if (pre.status === 402) { setNoCredit(true); stop = true; continue; }
        const batchId = crypto.randomUUID();
        const used = new Set<string>(); // two sub-folders of one case may hold the same file name: the upload path must differ
        const done: { kind: Kind; url: string; name: string; size: number }[] = new Array(fs.length);
        try {
          await runPool(fs.length, 6, async (i) => {
            const f = fs[i];
            if (!alive.current) throw new Error("left");
            let name = f.name, n2 = 2;
            const dot = f.name.lastIndexOf(".");
            while (used.has(name)) { name = dot > 0 ? `${f.name.slice(0, dot)} (${n2})${f.name.slice(dot)}` : `${f.name} (${n2})`; n2++; }
            used.add(name);
            const idx = all.indexOf(f);
            const b = await uploadGuarded(`${orgId}/${batchId}/${name}`, f, (p) => setUps((u) => ({ ...u, [idx]: p })));
            done[i] = { kind: kindOf(f), url: b.url, name, size: f.size };
            setUps((u) => ({ ...u, [idx]: 100 })); finished++; setStep(finished);
          });
        } catch (e) { // nothing was made yet: the folder stays for another try
          left.push(`${g.name}: ${e instanceof UploadStalled ? t("new.stalled") : t("new.failUpload")}`);
          continue;
        }
        if (!alive.current) return;
        reached.current = true;
        let r: Response | null = null;
        try { r = await fetch("/api/cases", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ files: done, ...wsBody() }) }); } catch { r = null; }
        if (r && r.status === 402) { setNoCredit(true); stop = true; continue; }
        if (r && r.status === 400 && ((await r.clone().json().catch(() => null)) as { error?: string } | null)?.error === "workshop_unknown") {
          if (made.length) { setFiles((cur) => cur.filter((f) => !made.includes(f))); router.refresh(); } // the cases made stay made and leave the box before a new pick
          setNotes([...maybe.map((n) => t("new.groupMaybe", { name: n })), ...left].slice(0, 8));
          wsGone(); return;
        }
        if (r && r.ok) { made.push(...fs); madeN++; continue; }
        if (r && (r.status < 500 || (await storeDown(r)))) { left.push(`${g.name}: ${t("new.fail")}`); continue; } // refused (or our own 502 { error: "store" }: the file store did not answer, sent before anything is written): no case was made, the folder stays
        // the answer was lost or the server failed: the case may exist. Never offer a blind retry (a second, charged case)
        made.push(...fs); maybe.push(g.name);
      }
    } finally {
      if (alive.current) { setBusy(false); setStep(-1); }
    }
    if (!alive.current) return;
    if (maybe.length) left.unshift(...maybe.map((n) => t("new.groupMaybe", { name: n }))); // first: this warning must never be cut off
    if (madeN === groups.length) { // every folder became a case
      leaving.current = true;
      if (embed) { embed.onMade(null); return; }
      window.location.href = "/dashboard";
      return;
    }
    if (made.length) { // some are made: take them out of the box, keep the rest with the reasons, show the new cases on the page
      setFiles((cur) => cur.filter((f) => !made.includes(f)));
      router.refresh();
    }
    setNotes(left.slice(0, 8));
    setMsg(!madeN && groups.length - maybe.length === 0 ? t("new.groupAllMaybe") : t(madeN ? "new.groupSome" : "new.groupNone", { made: String(madeN), left: String(groups.length - madeN - maybe.length) }));
    setUps({});
  }

  // the list is passed in (not read from state) so a drop can send right after addFiles, before React re-renders
  async function send(files: File[]) {
    if (busy) return; // a second click while uploading does nothing
    if (askWs && !wsNow.current) { setMsg(t("new.pickWs")); return; }
    { const gs = groupsOf(files, (f) => pathOfFile.get(f) ?? [], isDocFile); const how = sendPlan(gs, isDocFile, (x) => pathOfFile.get(x) ?? []); if (how === "refuse") { setMsg(t("new.groupMixed")); return; } if (how === "groups") return sendGroups(files, gs); /* r16/r17: a Photos folder + a loose PDF stays one case */ } // several folders: one case each (review r20: the refusal is asked first)
    if (!files.some((f) => kindOf(f) === "pdf" || (kindOf(f) === "bundle_zip" && zipPdf.current.get(keyOf(f)) !== false))) {
      const photoZip = files.find((f) => kindOf(f) === "bundle_zip");
      setMsg(photoZip ? t("new.zipNoPdf", { name: photoZip.name }) : t("new.noDocs")); return;
    }
    const multi = files.find((f) => carsOf(f) > 1);
    if (multi && files.length > 1) { setMsg(t("new.zipMultiAlone", { name: multi.name })); return; }
    if (multi && zipCars.current.get(keyOf(multi))!.length > MAX_VEHICLES) { setMsg(t("case.err.zip_too_many_cars")); return; }
    if (multi && zipMixed.current.get(keyOf(multi))) { setMsg(t("case.err.zip_mixed")); return; } // a split would leave those files out
    { const lay = files.find((f) => zipLayout.current.get(keyOf(f))); if (lay) { setMsg(t("case.err.zip_layout")); return; } } // never one case of several cars
    // a zip alone whose file list the browser could not read (zip64, a damaged list) may still hold several cars: the server
    // looks first, and when it is not a multi-car zip it becomes one ordinary case below
    const unknown = !multi && files.length === 1 && kindOf(files[0]) === "bundle_zip" && zipCars.current.get(keyOf(files[0])) === null;
    // the server refuses more files or more bytes than this; say so now instead of after everything went up
    if (files.length > MAX_FILES) { setMsg(t("new.tooMany", { max: String(MAX_FILES), n: String(files.length) })); return; }
    const bytes = files.reduce((s, f) => s + f.size, 0);
    if (bytes > MAX_TOTAL_BYTES) { setMsg(t("new.tooMuch", { gb: String(MAX_TOTAL_BYTES / 1024 ** 3), size: sizeOf(bytes) })); return; }
    setBusy(true); setMsg(""); setFailed(null); setSkipped([]); setNotes([]); setNoCredit(false); setUps({});
    let uploading = true;
    let bad = -1; // the file whose upload failed (three go up at once, so it is caught per file, not "the last one started")
    try {
      // check the balance before a single byte goes up
      const pre = await fetch(`/api/cases/credit${multi ? `?n=${zipCars.current.get(keyOf(multi))!.length}&zip=${encodeURIComponent(multi.name)}&size=${multi.size}` : ""}`);
      if (pre.status === 403) { if (embed) { setBusy(false); setStep(-1); router.refresh(); embed.onClose(); return; } leaving.current = true; window.location.assign("/dashboard"); return; } // details not filled in: the front page asks for them
      if (pre.status === 402) { setNoCredit(true); setStep(-1); setBusy(false); return; }
      // a split needs the count of cars still to make: when the check itself failed, do not send a large zip up for nothing
      if (multi && !pre.ok) { setMsg(t("new.fail")); setStep(-1); setBusy(false); return; }
      if (!alive.current) return;
      const batchId = crypto.randomUUID();
      const done: { kind: Kind; url: string; name: string; size: number }[] = new Array(files.length);
      let finished = 0;
      setStep(0);
      // one request for every small file's ticket (the old way: one request per file, three at a time), and 6 files going up at once
      const small = files.map((f, i) => i).filter((i) => files[i].size <= 20e6);
      const got = await fetchTickets("/api/upload", small.map((i) => ({ pathname: `${orgId}/${batchId}/${files[i].name}`, body: files[i] })));
      const tickets = new Map<number, NonNullable<typeof got>[number]>();
      if (got) small.forEach((i, k) => tickets.set(i, got[k]));
      await runPool(files.length, 6, async (i) => {
        const f = files[i];
        if (!alive.current) throw new Error("left"); // the page is gone: start no more uploads
        try {
          const b = await uploadGuarded(`${orgId}/${batchId}/${f.name}`, f, (p) => setUps((u) => ({ ...u, [i]: p })), tickets.get(i));
          done[i] = { kind: kindOf(f), url: b.url, name: f.name, size: f.size };
        } catch (e) { if (bad < 0) bad = i; throw e; }
        setUps((u) => ({ ...u, [i]: 100 })); finished++; setStep(finished);
      });
      uploading = false; setStep(files.length);
      if (!alive.current) return; // the user left while the files went up
      if (multi || unknown) { // one zip, several vehicles: the server makes one case per vehicle
        // a lost connection does not stop the server: cars may be made, so the message is the split one, not "nothing happened"
        reached.current = true; // from here a case may exist even if the answer is lost
        const sp = await fetch("/api/cases/split", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ ...done[0], fallback: unknown, ...wsBody() }) })
          .catch(() => null);
        if (!sp) { setMsg(t("new.splitFail")); setStep(-1); setBusy(false); return; }
        const j = sp.ok ? null : ((await sp.json().catch(() => ({}))) as { error?: string; why?: string });
        // several cars in a zip the browser could not read: nothing made or charged; the cars are now known, so the page shows
        // them with their price and the next press of Upload sends it as a multi-car zip
        const found = (j as { cars?: unknown } | null)?.cars;
        if (unknown && sp.status === 409 && j?.error === "cars" && Array.isArray(found) && found.length > 1) {
          zipCars.current.set(keyOf(files[0]), found.map(String)); zipPdf.current.set(keyOf(files[0]), true);
          setMsg(t("new.zipCarsFound")); setStep(-1); setBusy(false); return;
        }
        if (!(unknown && sp.status === 422 && j?.error === "empty")) { // "empty": not a multi-car zip, so it is one ordinary case
          // cases the rollback could not undo are in the case list: say so, whatever else went wrong
          if (!sp.ok && (j as { kept?: number } | null)?.kept) {
            const why = j?.why ? t(zipWhyKey(j.why)) : sp.status === 402 ? t("new.noCredits") : ""; // the reason first, then what was kept
            setMsg(why ? `${why} ${t("new.splitFail")}` : t("new.splitFail")); setStep(-1); setBusy(false); return;
          }
          if (sp.status === 402) { setNoCredit(true); setStep(-1); setBusy(false); return; }
          if (sp.status === 403) { if (embed) { reached.current = false; setBusy(false); setStep(-1); router.refresh(); embed.onClose(); return; } leaving.current = true; window.location.assign("/dashboard"); return; } // details not filled in: nothing was made
          if (sp.status === 409) { setMsg(t("new.splitBusy")); setStep(-1); setBusy(false); return; }
          if (sp.status === 400 && j?.error === "workshop_unknown") { wsGone(); return; }
          // 400/401/502: no case was made; 500 with nothing kept: all were rolled back; else (time-out, kept cases) some cars may be made
          const undone = sp.status === 400 || sp.status === 401 || (sp.status === 502 && j?.error === "download") || (sp.status === 500 && j?.error === "failed" && !(j as { kept?: number }).kept);
          if (!sp.ok) { setMsg(j?.why ? t(zipWhyKey(j.why)) : undone ? t(sp.status === 500 ? "new.splitUndone" : "new.fail") : t("new.splitFail")); setStep(-1); setBusy(false); return; }
          if (!alive.current) return; // left meanwhile: the cases exist, but the user is not pulled back
          leaving.current = true;
          if (embed) { setBusy(false); embed.onMade(null); return; } // already on the first page: it lists the new cases
          window.location.href = "/dashboard"; // the new cases are listed there and start reading by themselves
          return;
        }
      }
      if (!alive.current) return; // left while the split looked at a zip it then handed back (`empty`): no case, no credit
      reached.current = true;
      let r: Response | null;
      try { r = await fetch("/api/cases", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ files: done, ...wsBody() }) }); } catch { r = null; }
      if (!r || (r.status >= 500 && !(await storeDown(r)))) {
        // the answer was lost or the server failed: the case may exist and its credit may be taken. Never offer a blind retry (a
        // second, charged case): the box is emptied and the message stays (review 2026-12-18). No router.refresh() here: with the
        // server unreachable Next reloads the whole page and the message would be gone; the embedded list reads itself again
        // (reached -> onEnded). Our own 502 { error: "store" } is "the file store did not answer", sent before anything is written: the
        // plain retry below. A 502 from the platform (the function died or timed out) has no such body: the case may exist.
        if (!alive.current) return;
        setFiles([]); setMsg(t("new.maybe")); setFailed(null); setStep(-1); setBusy(false);
        return;
      }
      if (r.status === 402) { setNoCredit(true); setStep(-1); setBusy(false); return; }
      if (r.status === 400 && ((await r.clone().json().catch(() => null)) as { error?: string } | null)?.error === "workshop_unknown") { wsGone(); return; }
      if (!r.ok) throw new Error(t("new.fail"));
      const made = (await r.json().catch(() => null)) as { id?: string } | null;
      if (!made?.id) {
        // the server said yes and its answer could not be read (the line dropped after the headers): the case exists. Never
        // "could not create": a second try would make, and charge, a second case
        if (!alive.current) return;
        setFiles([]); setMsg(t("new.maybe")); setFailed(null); setStep(-1); setBusy(false);
        return;
      }
      const id = made.id;
      if (!alive.current) return; // left meanwhile: the case exists, but the user is not pulled back
      leaving.current = true;
      if (embed) { setBusy(false); embed.onMade(id); return; } // the first page lists it; nothing navigates away
      window.location.href = `/cases/${id}`; // Claude starts reading the files by itself
    } catch (e) {
      setMsg(e instanceof UploadStalled ? t("new.stalled") : uploading ? t("new.failUpload") : t("new.fail"));
      setFailed(bad >= 0 ? keyOf(files[bad]) : null);
      setStep(-1); setBusy(false);
    }
  }

  const n = files.length;
  const groups = groupsOf(files, (f) => pathOfFile.get(f) ?? [], isDocFile);
  const manyCases = sendPlan(groups, isDocFile, (x) => pathOfFile.get(x) ?? []) === "groups"; // review r21: as Upload will do it
  const total = files.reduce((s, f) => s + f.size, 0);
  const nZip = files.filter((f) => kindOf(f) === "bundle_zip").length;
  const nPdf = files.filter((f) => kindOf(f) === "pdf").length;
  const nPhoto = files.filter((f) => kindOf(f) === "photo").length;
  const fold = nPhoto > 5 && !showPhotos; // many photos: one row "60 photos" instead of 60 rows
  const sent = files.reduce((sum, f, i) => sum + (f.size * Math.min(100, ups[i] ?? 0)) / 100, 0);

  const wsPick = askWs ? (<>
    <WorkshopPicker workshops={workshops} value={ws ?? 0} onChange={(slot) => { if (!wsLock.current) { wsPicked.current = true; setWs(slot); if (msg === t("new.pickWs")) setMsg(""); } }} disabled={busy} testid="new-ws" stack={wide} look="radio" />
    {/* the note is behind the "?", so the reason the button waits is said here, only while it waits */}
    <p role="status" className="hint !text-fg font-medium empty:hidden" data-testid="new-ws-pick">{n > 0 && !ws && msg !== t("new.pickWs") ? t("new.pickWs") : ""}</p></>) : null;
  const submitBtn = (
    <button className={`btn-primary w-full sm:w-auto sm:min-w-[184px] [@media(min-width:1280px)]:w-full [@media(min-width:1280px)]:!h-auto [@media(min-width:1280px)]:min-h-12 [@media(min-width:1280px)]:whitespace-normal [@media(min-width:1280px)]:!px-4 [@media(min-width:1280px)]:py-2 ${busy ? "cursor-progress !opacity-100 hover:!bg-ice" : ""}`} disabled={busy || (askWs && !ws)} data-testid="new-submit">
      {busy ? <span className="num">{t("new.uploading")} {Math.max(step, 0)}/{n}</span> : askWs ? t("new.submitWs") : t("new.submit")}
    </button>);

  const dropBlock = <>
            {/* the page has one job, so the place to put the files comes first; its name is the page title */}
            <label className="sr-only" htmlFor="case-files">{t("new.files")}</label>

            <DropZone
              inputId="case-files"
              compact={n > 0}
              disabled={busy}
              dragOff={embed?.dragOff}
              onFiles={(l, lost) => void addFiles(l, lost)}
              title={t("new.drop")}
              hint={t("new.dropHint")}
              browse={t("new.browse")}
              addMore={t("new.addMore")}
              folderLabel={t("new.folder")}
            />
            <p className="hint">{t("new.limit", { mb: String(MAX_FILE_BYTES / 1048576), pdf: String(MAX_PDF_BYTES / 1048576) })}</p>
            {(notes.length > 0 || skipped.length > 0) && (
              <div role={n === 0 && addedNone ? "alert" : "status"} data-testid="new-leftout" className={n === 0 && addedNone ? "rounded-[18px] border border-[#e5a3a3] bg-[#fdecec] px-5 py-4 text-[14px] text-fg" : "rounded-[18px] bg-ambertint px-5 py-4 text-[14px] text-fg"}>
                <p className={`font-semibold ${n === 0 && addedNone ? "text-[#b91c1c]" : ""}`}>{n === 0 && addedNone ? <span aria-hidden="true">✕ </span> : null}{t(n === 0 && addedNone ? "new.leftOutNone" : "new.leftOutTitle")}</p>
                <ul className="mt-1 grid gap-1">
                  {notes.map((x) => <li key={x}>{x}</li>)}
                  {skipped.slice(0, 8).map((x) => <li key={x}>{t("new.wrongType", { name: x })}</li>)}
                  {skipped.length > 8 && <li>{t("new.skippedMany", { n: String(skipped.length - 8) })}</li>}
                </ul>
              </div>
            )}

  </>;
  const summary = <>
            {n > 0 && (
              <div className="flex flex-wrap items-center justify-between gap-3 text-[14px] text-mute">
                <p className="num" aria-live="polite">{(manyCases ? [t("new.groupCases", { n: String(groups.length) }), t("new.groupFiles", { n: String(n) }), sizeOf(total)] : [nZip ? `${nZip} zip` : "", nPdf ? `${nPdf} PDF` : "", nPhoto ? t(nPhoto === 1 ? "new.photosOne" : "new.photosN", { n: String(nPhoto) }) : "", sizeOf(total)]).filter(Boolean).join(" · ")}</p>
                {/* owner 2026-12-01 ("remove the x, both are same function"): on the first page Remove all also closes the box, so the
                    box shows one of them: Remove all while it holds files, the cross only while it is empty */}
                {!busy && <button type="button" className="btn-quiet" data-testid="new-remove-all" onClick={() => { if (embed) { embed.onClose(); return; } setFiles([]); setNotes([]); setSkipped([]); setNoCredit(false); setShowPhotos(false); setMsg(""); setFailed(null); }}>{t("new.removeAll")}</button>}
              </div>
            )}

  </>;
  const mixedNote = mixedRefused(groups, isDocFile, (x) => pathOfFile.get(x) ?? []) && <p role="status" data-testid="new-mixed" className="rounded-[18px] bg-ambertint px-5 py-3 text-[14px] text-fg">{t("new.groupMixed")}</p>;
  const progress = <>
            {n === 1 && (zipCars.current.get(keyOf(files[0]))?.length ?? 0) > 1 && (
              <p role="status" className="text-[14px] text-fg">{t("new.zipSplit", { name: files[0].name, n: String(zipCars.current.get(keyOf(files[0]))!.length), list: zipCars.current.get(keyOf(files[0]))!.slice(0, 4).join(", ") + (zipCars.current.get(keyOf(files[0]))!.length > 4 ? "…" : "") })}</p>
            )}

            {mixedNote}

            {n > 0 && busy && (
              <div aria-live="polite">
                <div className="h-[6px] w-full overflow-hidden rounded-full bg-hairsoft" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round((sent / Math.max(total, 1)) * 100)}>
                  <div className="h-full bg-scan transition-[width] duration-200 motion-reduce:transition-none" style={{ width: `${(sent / Math.max(total, 1)) * 100}%` }} />
                </div>
                <p className="num mt-1 text-[13px] text-mute">{sizeOf(sent)} / {sizeOf(total)} · {Math.max(step, 0)}/{n}</p>
              </div>
            )}

  </>;
  const caseList = manyCases && (
    <ul ref={ledger} aria-label={t("new.files")} data-testid="new-groups" className={`overflow-hidden rounded-[18px] border border-hair ${wide ? "max-h-[240px] overflow-y-auto" : "mt-1"}`}>
      {groups.map((g) => (
        <li key={g.name} className="relative flex min-h-12 items-center gap-3 border-b border-hair py-1.5 pl-3 last:border-b-0 sm:pl-4">
          <span className="min-w-0 flex-1 text-[15px] text-fg" title={g.name}>
            <span className="block truncate">{g.name}</span>
            <span className="num note block !text-[12.5px] text-mute">{t("new.groupFiles", { n: String(g.files.length) })} · {sizeOf(g.files.reduce((a, f) => a + f.size, 0))}</span>
          </span>
                    {!busy && (
            <button type="button" aria-label={`${t("new.groupRemove")} ${g.name}`} title={t("new.groupRemove")} onClick={() => setFiles((cur) => cur.filter((x) => !g.files.includes(x)))} className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full text-mute transition-colors duration-150 hover:bg-panel2 hover:text-fg">
              <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true"><path d="M3.5 3.5l9 9M12.5 3.5l-9 9" /></svg>
            </button>
          )}
        </li>
      ))}
    </ul>
  );
  const fileList = caseList || <>
            {n > 0 && (
              <ul ref={ledger} aria-label={t("new.files")} className={`overflow-hidden rounded-[18px] border border-hair ${wide ? "max-h-[240px] overflow-y-auto" : "mt-1"}`}>
                {fold && (
                  <li className="flex h-12 items-center gap-3 border-b border-hair pl-3 sm:pl-4">
                    <button type="button" className="btn-quiet !h-11" aria-expanded={false} onClick={() => setShowPhotos(true)}>▸ {t("new.photosN", { n: String(nPhoto) })}</button>
                  </li>
                )}
                {files.map((f, i) => {
                  if (fold && kindOf(f) === "photo") return null;
                  const k = keyOf(f);
                  const kind = kindOf(f);
                  const cut = f.name.length > TAIL + 8 ? f.name.length - TAIL : f.name.length;
                  const pi = ups[i]; const state = failed === k ? "failed" : !busy ? "idle" : pi === 100 ? "done" : pi != null ? "up" : "wait";
                  return (
                    <li key={k} className={`relative flex h-12 items-center gap-3 border-b border-hair pl-3 last:border-b-0 sm:pl-4 ${state === "failed" ? "bg-ambertint" : ""}`}>
                      <span className={`note flex h-[22px] w-[58px] shrink-0 items-center justify-center rounded-full border !text-[11.5px] font-medium ${TAG[kind]}`}>
                        {t(`new.kind.${kind}`)}
                      </span>
                      <span className={`flex min-w-0 flex-1 text-[15px] ${state === "wait" ? "text-mute" : "text-fg"}`} title={f.name}>
                        <span className="truncate whitespace-pre">{f.name.slice(0, cut)}</span>
                        <span className="shrink-0 whitespace-pre">{f.name.slice(cut)}</span>
                      </span>
                      <span className={`num note flex shrink-0 items-center gap-2.5 !text-[12.5px] text-mute ${askWs ? "[@media(min-width:1280px)]:hidden" : ""}`}>
                        {state === "failed" && <span className="h-[9px] w-[9px] rounded-full bg-amber" aria-hidden="true" />}
                        {state === "up" ? `${Math.round(pi ?? 0)}%` : sizeOf(f.size)}
                      </span>
                      <span className="flex h-11 w-11 shrink-0 items-center justify-center">
                        {state === "idle" || state === "failed" ? (
                          <button
                            type="button"
                            onClick={() => remove(f)}
                            aria-label={`${t("new.remove")} ${f.name}`}
                            title={t("new.remove")}
                            className="flex h-11 w-11 items-center justify-center rounded-full text-mute transition-colors duration-150 hover:bg-panel2 hover:text-fg"
                          >
                            <Cross />
                          </button>
                        ) : state === "done" ? (
                          <>
                            <Tick className="h-[15px] w-[15px] text-ice" />
                            <span className="sr-only">{t("status.done")}</span>
                          </>
                        ) : state === "up" ? (
                          <>
                            <span className="h-[9px] w-[9px] rounded-full bg-amber" aria-hidden="true" />
                            <span className="sr-only">{t("new.uploading")}</span>
                          </>
                        ) : (
                          <span className="h-[9px] w-[9px] rounded-full border border-hair" aria-hidden="true" />
                        )}
                      </span>
                      {state === "up" && (
                        <span className="absolute inset-x-0 bottom-0 h-[2px] bg-hairsoft" aria-hidden="true">
                          <span className="block h-full bg-scan transition-[width] duration-200 motion-reduce:transition-none" style={{ width: `${pi ?? 0}%` }} />
                        </span>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
  </>;

  return (
    <form onSubmit={onSubmit} aria-busy={busy} className={`relative w-full ${embed ? "" : "mx-auto max-w-[720px]"}`} data-testid={embed ? "home-upload" : undefined}>
      {!embed && <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden rounded-[28px]"><ScanEdge /></div>}
      <div className="sheet overflow-hidden rounded-[28px] bg-panel">
        {!wide && (
        <div className={`flex h-[64px] items-center border-b border-hair px-5 sm:h-[76px] sm:px-8`}>
          {embed
            ? <h2 className="display-3 text-[20px] tracking-tight text-fg sm:text-[22px]">{t("new.title")}</h2>
            : <h1 className="display-2 text-[26px] text-fg sm:text-[32px]">{t("new.title")}</h1>}
          {embed && !busy && n === 0 && (
            <button type="button" onClick={embed.onClose} aria-label={t("new.close")} title={t("new.close")} data-testid="home-upload-close"
              className={`-mr-2 ml-auto flex h-11 w-11 items-center justify-center rounded-full text-mute transition-colors duration-150 hover:bg-panel2 hover:text-fg`}><Cross /></button>
          )}
        </div>

        )}
        {wide ? (
        <div className="grid grid-cols-[minmax(0,1fr)] gap-5 px-8 py-6">
          {/* row 1: the title, what is in the box, Remove all (or the close cross while it is empty) */}
          <div className="flex min-w-0 items-center gap-6">
            <h2 className="display-3 shrink-0 text-[20px] tracking-tight text-fg">{t("new.title")}</h2>
            <div className="min-w-0 flex-1">{summary}</div>
            {!busy && n === 0 && <button type="button" onClick={embed!.onClose} aria-label={t("new.close")} title={t("new.close")} data-testid="home-upload-close"
              className="-mr-2 flex h-11 w-11 shrink-0 items-center justify-center rounded-full text-mute transition-colors duration-150 hover:bg-panel2 hover:text-fg"><Cross /></button>}
          </div>
          {/* row 2: the place to add files, on its own */}
          <div className="field min-w-0 grid-cols-[minmax(0,1fr)]">{dropBlock}{progress}</div>
          {/* row 3 (owner 2026-12-01: "3 of them 1 line together"): the files, the workshop and the button on one line, as three
              numbered steps with a line between them, so they never read as three of the same thing ("give layering design") */}
          {n > 0 && (
            // no files yet: only the workshop, unnumbered (there is no step 1 or 3 to count with yet)
            <div className={`grid items-stretch gap-6 ${n === 0 ? "grid-cols-[minmax(0,340px)]" : askWs ? "grid-cols-[minmax(200px,1fr)_minmax(0,240px)_minmax(0,200px)]" : "grid-cols-[minmax(0,1fr)_auto]"}`}>
              {n > 0 && <div className={`field min-w-0 content-start `}><StepHead n={1} label={t("new.files")} />{fileList}</div>}
              {askWs && (
                <div className={`field min-w-0 content-start ${n > 0 ? "border-l border-hair pl-6" : ""}`}><StepHead n={n > 0 ? 2 : undefined} label={t("pf.caseWs")} help={t("new.wsHint")} helpLabel={t("new.wsHelp")} testid="new-ws" />{wsPick}</div>
              )}
              {n > 0 && <div className="field content-start border-l border-hair pl-6"><StepHead n={askWs ? 3 : 2} label={t(askWs ? "new.stepConfirm" : "new.stepUpload")} />{submitBtn}</div>}
            </div>
          )}
        </div>
        ) : (
        // owner 2026-12-01 ("when the window is small then need the 1 2 3 as well"): the same numbered steps as the wide box,
        // one under the other with a hairline between them; the button is step 3 (not a footer), the workshop note behind the "?"
        <div className="grid grid-cols-[minmax(0,1fr)] px-5 py-6 sm:px-8 sm:py-8">
          <div className="field min-w-0 grid-cols-[minmax(0,1fr)]"><StepHead n={1} label={t("new.files")} />{dropBlock}{summary}{progress}{fileList}</div>
          {askWs && n > 0 && <div className="field mt-6 min-w-0 border-t border-hair pt-6"><StepHead n={2} label={t("pf.caseWs")} help={t("new.wsHint")} helpLabel={t("new.wsHelp")} testid="new-ws" />{wsPick}</div>}
          {n > 0 && <div className="field mt-6 min-w-0 border-t border-hair pt-6"><StepHead n={askWs ? 3 : 2} label={t(askWs ? "new.stepConfirm" : "new.stepUpload")} /><div>{submitBtn}</div></div>}
        </div>
        )}
        {/* one button at a time: "Choose files" in the empty drop zone, then "Upload case" once there is something to upload */}
        {noCredit && (
          <div role="alert" className="border-t border-hair bg-ambertint px-5 py-4 text-[15px] text-fg sm:px-8">
            <p>{t("new.noCredits")}</p>
            <Link href="/billing" className="link mt-1 inline-block">{t("new.noCreditsBuy")}</Link>
          </div>
        )}
        {msg && (
          <div className="border-t border-hair px-5 py-5 sm:px-8">
            <p role="alert" className="field-error">{msg}</p>
          </div>
        )}
      </div>
    </form>
  );
}
