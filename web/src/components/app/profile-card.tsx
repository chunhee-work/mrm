"use client";
import { useEffect, useRef, useState } from "react";
import { personName } from "@/lib/ext/profile";
import { useT } from "@/components/lang-provider";
import { whenOf, logWhen } from "@/lib/fmt-when";

export type Cred = {
  saved: boolean; usernameHint: string | null; verifyState: string; blocked: boolean; updatedAt?: string | null;
  workshop: string | null; workshops: { slot: number; name: string }[]; manager: string | null; adjuster: string | null; complete: boolean; storageOk: boolean; keyOk: boolean; blocks: boolean;
  auth?: { id: string; firmName: string; signerName: string; signerPosition: string; agreedAt: string; revokedAt: string | null } | null; // the signed authorisation (plan #330)
  held?: number; // only in the answer of a save: stopped cases that have run 4 times this hour already and wait
  reran?: number; // only in the answer of a save: stopped cases that run again with the corrected names
};

import AuthorisationForm from "./authorisation-form";
import { BAD, checking as isChecking, SIDE_REFRESH } from "@/lib/ext/login-state";

function Modal({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: React.ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);
  return (
    <dialog ref={ref} onClose={onClose} onClick={(e) => { if (e.target === ref.current) onClose(); }} aria-label={title}
      className="m-auto w-[min(520px,calc(100vw-32px))] max-w-none rounded-[20px] bg-panel p-0 text-fg shadow-[0_12px_32px_-12px_rgba(0,0,0,0.12)] ring-1 ring-hairsoft backdrop:bg-black/40 max-sm:mb-0 max-sm:w-full max-sm:rounded-b-none">
      <div className="max-h-[calc(100dvh-48px)] overflow-y-auto p-5 sm:p-6">
        <h3 className="mb-4 font-display text-[21px] font-semibold leading-tight tracking-tight text-fg">{title}</h3>
        {open && children}
      </div>
    </dialog>
  );
}

/**
 * The details an account types once (owner 2026-11-27): Merimen login, workshop, manager, adjuster. Our worker remembers them.
 * Not complete: the whole form on the front page. Complete: a small summary with Edit. An edit asks "replace?" in a pop-up
 * before anything is sent. The password is never shown again; leaving it empty on an edit keeps the saved login.
 */
/**
 * `look` (complete profile only): "side" = the summary card, shown on the first page only when the login needs the user (wrong
 * password, a code from the phone, still being checked); "page" = the form itself on its own page, filled in
 * with what is saved (owner 2026-11-27: one link in the side bar leads there, the details are typed and changed right on it). A login that needs the user (wrong password, a code from the phone) always shows the full card.
 */
/**
 * The saved details as the page holds them. A new server object comes with every refresh: it is taken only when its value
 * really changed, so a refresh that started before a poll came back cannot put the older login state back (and blink the card).
 * Used by the first page and /details alike.
 */
export function useServerCred(cred0: Cred): [Cred, (c: Cred) => void] {
  const [cred, setCred] = useState<Cred>(cred0);
  const key = JSON.stringify(cred0);
  const [lastKey, setLastKey] = useState(key);
  if (lastKey !== key) { setLastKey(key); setCred(cred0); }
  return [cred, setCred];
}

export default function ProfileCard({ cred, setCred, onSaved, compact, look = "side", fix, fixSlot = 1 }: { cred: Cred; setCred: (c: Cred) => void; onSaved?: () => void; compact: boolean; look?: "side" | "page"; fix?: "manager" | "adjuster" | "workshop"; fixSlot?: number }) {
  // a stopped case's button led here: the box to correct is marked and has the cursor; gone once a save went through
  const [fixing, setFixing] = useState(fix);
  const [reran, setReran] = useState(0);
  const [held, setHeld] = useState(0);
const focused = useRef(false);
  const fixCls = (f: string) => (fixing === f ? " !border-[#dc2626] ring-2 ring-[#dc2626]/25" : "");
  // the side bar's amber dot follows the details and the login state at once, not only at the next page move
  const sideKey = `${cred.complete}|${cred.verifyState}|${cred.blocked}`;
  const firstKey = useRef(sideKey);
  useEffect(() => { if (sideKey !== firstKey.current) { firstKey.current = sideKey; window.dispatchEvent(new Event(SIDE_REFRESH)); } }, [sideKey]);
  const configured = cred.keyOk;
  const { t, lang } = useT();
  const [names, setNames] = useState<string[]>(["", "", ""]); // workshop 1..3; "" = not used
  // slots removed in this edit: "+ Add" does not reuse them, so remove-then-add saves as a removal plus a new workshop, not as a
  // rename (a rename keeps the cases' Confirms; a removal takes them back, owner 2026-11-29)
  const [removed, setRemoved] = useState<boolean[]>([false, false, false]);
  const [opened, setOpened] = useState<boolean[]>([true, false, false]); // rows the user opened with "add"
  // the cursor goes into the box to correct, once, when that box is on the page (workshops 2 and 3 appear only after the saved
  // details are filled in; a slot that is not there falls back to workshop 1)
  const fixShown = !fix || fix !== "workshop" || fixSlot === 1 || opened[fixSlot - 1] || !!names[fixSlot - 1];
  const filled = names.some(Boolean) || !cred.workshops?.length;
  useEffect(() => {
    if (!fix || focused.current || !(fixShown || filled)) return;
    const el = document.querySelector<HTMLInputElement>(`[data-testid="pf-${fix}${fix === "workshop" && fixSlot > 1 ? `-${fixSlot}` : ""}"]`) ?? document.querySelector<HTMLInputElement>(`[data-testid="pf-${fix}"]`);
    if (!el) return;
    focused.current = true;
    el.focus(); el.select(); el.scrollIntoView({ block: "center" });
  }, [fix, fixSlot, fixShown, filled]);
  const [manager, setManager] = useState("");
  const [adjuster, setAdjuster] = useState("");
  // owner 2026-11-30: brackets and dots cannot be typed into Manager / Adjuster (the plain name is what Merimen's list is searched for)
  const [badChar, setBadChar] = useState(false);
  const person = (v: string, set: (s: string) => void) => { const clean = personName(v); setBadChar(clean !== v); set(clean); };
  const [user, setUser] = useState("");
  const [pass, setPass] = useState("");
  const [signing, setSigning] = useState(false); // look C: the sign-up window is open
  const [look3, setLook3] = useState<"a" | "b" | "c">("b"); // prototype switch (?auth=a|b|c) for the owner's comparison; only the chosen look stays
  useEffect(() => { const m = /[?&]auth=([abc])/.exec(window.location.search); if (m) setLook3(m[1] as "a" | "b" | "c"); }, []);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [sure, setSure] = useState(false);
  const [delAsk, setDelAsk] = useState(false); // third step of "Delete saved login": a pop-up with Confirm / Cancel (owner 2026-11-30)
  const [code, setCode] = useState("");
  const [codeErr, setCodeErr] = useState<string | null>(null); // the code was not taken (shown under its box)
  const [showPass, setShowPass] = useState(false); // the eye on the password box
  // when the last save went through (owner 2026-11-30: the page must say plainly that it was saved); cleared by the next typing
  const [savedAt, setSavedAt] = useState<string | null>(null);

  // poll while the worker checks the login
  useEffect(() => {
    if (!isChecking(cred)) return;
    let ticks = 0;
    const id = setInterval(async () => {
      if (++ticks > 90) { clearInterval(id); return; } // 3 minutes, then stop asking (the worker may be offline)
      try { const r = await fetch("/api/ext/worker/credentials"); if (r.ok) setCred(await r.json()); } catch { /* next tick */ }
    }, 2000);
    return () => clearInterval(id);
  }, [cred.verifyState, setCred]);

  // `c`: what to put in the boxes, the saved answer right after a save (the `cred` prop is still the old one then)
  function fill(c: Cred = cred) { const n = ["", "", ""]; for (const w of c.workshops ?? []) if (w.slot >= 1 && w.slot <= 3) n[w.slot - 1] = w.name; if (!n[0] && c.workshop) n[0] = c.workshop; setNames(n); setRemoved([false, false, false]); setOpened([true, false, false]); setManager(personName(c.manager ?? "")); setBadChar(false); setAdjuster(personName(c.adjuster ?? "")); setUser(""); setPass(""); setErr(null); setSure(false); }
  // the full form opens with what is saved (the workshop list outlives a deleted login), so a save never drops workshops the user cannot see
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { if (!compact) fill(); }, []);
  function openEdit() { fill(); setEditing(true); }
  // its own page: the saved details are in the boxes from the start (once: a refresh must not wipe what is being typed)
  useEffect(() => { if (compact && look === "page") fill(); }, [look]); // eslint-disable-line react-hooks/exhaustive-deps
  function closeAll() { setShowPass(false); setEditing(false); setConfirming(false); setPass(""); setSure(false); }

  const lower = names.map((n) => n.trim().toLowerCase()).filter(Boolean);
  const wsDup = new Set(lower).size !== lower.length; // two workshops with the same name
  const first = !cred.saved;
  const loginTyped = !!(user || pass);
  const needsAuth = (first || loginTyped) && !cred.auth; // a login can only be saved once the firm has signed (plan #330)
  const canSend = configured && cred.storageOk && !busy && !needsAuth && !!names[0].trim() && !wsDup && !!manager.trim() && !!adjuster.trim()
    && (first ? !!user && !!pass : (!loginTyped || (!!user && !!pass)));

  // first time: send at once. An edit: ask in a pop-up first.
  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!canSend) return;
    if (first || !cred.complete) void send(); else setConfirming(true); // only a real edit of complete details asks "replace?"
  }
  async function send() {
    setBusy(true); setErr(null); setSavedAt(null);
    try {
      const r = await fetch("/api/ext/worker/credentials", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ workshops: names.map((name, i) => ({ slot: i + 1, name })).filter((w, i) => i === 0 || w.name.trim()), manager, adjuster, ...(loginTyped ? { username: user, password: pass } : {}) }) });
      if (r.status === 409) { setErr(t("pf.wsInUse")); setConfirming(false); }
      else if (r.status === 503) { setErr(t("ml.notReady")); setConfirming(false); }
      else if (r.status === 429) { setErr(t("pf.tooMany")); setConfirming(false); }
      else if (!r.ok) { setErr(t("w.err")); setConfirming(false); }
      else { const { reran: n = 0, held: h = 0, ...next }: Cred = await r.json(); setReran(n); setHeld(h); setFixing(undefined); setCred(next); closeAll(); fill(next); setSavedAt(new Date().toISOString()); onSaved?.(); }
    } catch { setErr(t("w.err")); setConfirming(false); } finally { setPass(""); setShowPass(false); setBusy(false); }
  }
  async function sendCode(e: React.FormEvent) {
    e.preventDefault();
    if (busy || !code) return;
    setBusy(true); setCodeErr(null);
    try {
      const r = await fetch("/api/ext/worker/otp", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ code }) });
      if (r.ok) { setCode(""); setCred({ ...cred, verifyState: "otp_submitted" }); }
      else setCodeErr(t("w.err")); // the code was not taken: say so, the box keeps what was typed
    } catch { setCodeErr(t("w.err")); } finally { setBusy(false); }
  }
  async function remove() {
    if (busy) return;
    if (!sure) { setSure(true); return; }
    if (!delAsk) { setDelAsk(true); return; }
    setBusy(true); setErr(null);
    try {
      const r = await fetch("/api/ext/worker/credentials", { method: "DELETE" });
      if (r.ok) { const next: Cred = { ...cred, auth: null, saved: false, usernameHint: null, verifyState: "none", blocked: false, updatedAt: null, manager: null, adjuster: null, complete: false, blocks: cred.keyOk && cred.storageOk }; setCred(next); closeAll(); fill(next); onSaved?.(); }
      else setErr(t("w.err")); // nothing was deleted: say so under the form
    } catch { setErr(t("w.err")); } finally { setBusy(false); setSure(false); setDelAsk(false); }
  }

  const signedNow = (a: NonNullable<Cred["auth"]>) => { setCred({ ...cred, auth: a }); setSigning(false); onSaved?.(); };
  const lock = <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><rect x="5" y="11" width="14" height="9" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" /></svg>;
  const AuthBlock = cred.auth ? (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-[16px] bg-gotint px-4 py-3 text-[14px] leading-snug text-go" data-testid="auth-signed">
      <span className="font-semibold">✓ {t("auth.signed", { name: cred.auth.signerName, pos: cred.auth.signerPosition, when: whenOf(cred.auth.agreedAt, lang) })}</span>
      <a href={`/api/authorisation/${cred.auth.id}/pdf`} className="underline underline-offset-2" data-testid="auth-pdf">{t("auth.pdf")}</a>
    </div>
  ) : (
    <div className="grid gap-3" data-testid="auth-block">
      {cred.saved && <p role="status" className="rounded-[16px] bg-[#fef9c3] px-4 py-3 text-[14px] leading-snug text-fg" data-testid="auth-renew">{t("auth.renew")}</p>}
      {look3 === "b" && (
        <>
          <div><h3 className="font-display text-[17px] font-semibold tracking-tight text-fg">{t("auth.step1")}</h3><p className="mt-0.5 text-[14px] text-mute">{t("auth.lead")}</p></div>
          <AuthorisationForm onSigned={signedNow} flat />
        </>
      )}
      {look3 !== "b" && (
        <div className="flex flex-wrap items-center gap-3 rounded-[16px] border border-hair2 bg-panel2 px-4 py-3" data-testid="auth-locked">
          <span className="flex items-center gap-2 text-[14.5px] text-fg">{lock}{t("auth.locked")}</span>
          {look3 === "a" ? <a href="/authorisation" className="btn-primary !h-10 !px-5" data-testid="auth-open">{t("auth.open")}</a>
            : <button type="button" onClick={() => setSigning(true)} className="btn-primary !h-10 !px-5" data-testid="auth-open">{t("auth.open")}</button>}
        </div>
      )}
    </div>
  );

  const Fields = (editMode: boolean) => (
    <div className="grid gap-4" data-testid="pf-fields">
      {look3 === "b" && AuthBlock}
      <div className="grid gap-3" data-testid="pf-workshops">
        <span className="label">{t("pf.workshops")}</span>
        {[0, 1, 2].filter((i) => i === 0 || opened[i] || names[i]).map((i) => (
          <div key={i} className="flex items-center gap-2">
            <label className="field min-w-0 flex-1"><span className="note text-mute">{t("pf.wsN", { n: String(i + 1) })}</span>
              <input value={names[i]} onChange={(e) => { setNames(names.map((x, j) => (j === i ? e.target.value : x))); if (i > 0 && !e.target.value && cred.workshops?.some((w) => w.slot === i + 1)) setRemoved(removed.map((x, j) => (j === i ? true : x))); }} maxLength={120} autoComplete="organization" className={`input${i + 1 === (opened[fixSlot - 1] || names[fixSlot - 1] ? fixSlot : 1) ? fixCls("workshop") : ""}`} data-testid={i === 0 ? "pf-workshop" : `pf-workshop-${i + 1}`} disabled={!configured} />{fixing === "workshop" && i + 1 === (opened[fixSlot - 1] || names[fixSlot - 1] ? fixSlot : 1) && <span className="mt-1.5 flex items-start gap-1.5 text-[13.5px] font-medium leading-snug text-[#b91c1c]" data-testid="pf-fix-here"><span aria-hidden="true">↑</span><span>{t("pf.fix.here")}</span></span>}</label>
            {i > 0 && <button type="button" onClick={() => { setNames(names.map((x, j) => (j === i ? "" : x))); if (cred.workshops?.some((w) => w.slot === i + 1)) setRemoved(removed.map((x, j) => (j === i ? true : x))); setOpened(opened.map((x, j) => (j === i ? false : x))); }} className="btn-quiet !h-11 self-end !text-mute" data-testid={`pf-workshop-rm-${i + 1}`} disabled={!configured}>{t("pf.wsRemove")}</button>}
          </div>
        ))}
        {[1, 2].some((i) => !opened[i] && !names[i] && !removed[i]) && (
          <div><button type="button" onClick={() => { const i = [1, 2].find((k) => !opened[k] && !names[k] && !removed[k])!; setOpened(opened.map((x, j) => (j === i ? true : x))); }} className="btn-line !h-10 !px-4 !text-[14px]" data-testid="pf-workshop-add" disabled={!configured}>+ {t("pf.wsAdd")}</button></div>
        )}
        {wsDup && <p role="alert" className="field-error" data-testid="pf-ws-dup">{t("pf.wsDup")}</p>}
      </div>
      <div className="grid items-start gap-4 sm:grid-cols-2">
        <label className="field"><span className="label">{t("pf.manager")}</span>
          <input value={manager} onChange={(e) => person(e.target.value, setManager)} maxLength={120} autoComplete="off" className={`input${fixCls("manager")}`} data-testid="pf-manager" disabled={!configured} />{fixing === "manager" && <span className="mt-1.5 flex items-start gap-1.5 text-[13.5px] font-medium leading-snug text-[#b91c1c]" data-testid="pf-fix-here"><span aria-hidden="true">↑</span><span>{t("pf.fix.here")}</span></span>}</label>
        <label className="field"><span className="label">{t("pf.adjuster")}</span>
          <input value={adjuster} onChange={(e) => person(e.target.value, setAdjuster)} maxLength={120} autoComplete="off" className={`input${fixCls("adjuster")}`} data-testid="pf-adjuster" disabled={!configured} />{fixing === "adjuster" && <span className="mt-1.5 flex items-start gap-1.5 text-[13.5px] font-medium leading-snug text-[#b91c1c]" data-testid="pf-fix-here"><span aria-hidden="true">↑</span><span>{t("pf.fix.here")}</span></span>}</label>
      </div>
      {badChar && <p role="alert" className="field-error -mt-2" data-testid="pf-person-bad">{t("pf.personBad")}</p>}
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="field"><span className="label">{t("w.user")}</span>
          <input value={user} onChange={(e) => setUser(e.target.value)} autoComplete="off" autoCapitalize="none" spellCheck={false} maxLength={80} className="input" data-testid="pf-user" disabled={!configured} placeholder={(editMode || cred.saved) ? (cred.usernameHint ?? "") : ""} /></label>
        <label className="field"><span className="label">{t("w.pass")}</span>
          <span className="relative block">
            <input value={pass} onChange={(e) => setPass(e.target.value)} type={showPass ? "text" : "password"} autoComplete="new-password" autoCapitalize="none" spellCheck={false} maxLength={200} className="input !pr-12" data-testid="pf-pass" disabled={!configured} placeholder={(editMode || cred.saved) ? "••••••••" : ""} />
            <button type="button" onClick={() => setShowPass(!showPass)} aria-label={t(showPass ? "pf.hidePass" : "pf.showPass")} title={t(showPass ? "pf.hidePass" : "pf.showPass")} disabled={!configured}
              className="absolute right-1 top-1/2 flex h-10 w-10 -translate-y-1/2 items-center justify-center rounded-full text-mute transition-colors duration-150 hover:text-fg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-ice disabled:opacity-50" data-testid="pf-pass-eye">
              {showPass
                ? <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M3 3l18 18" /><path d="M10.6 5.1A9.9 9.9 0 0 1 12 5c5 0 9 4.5 10 7a12.6 12.6 0 0 1-3.2 4.2" /><path d="M6.6 6.6C4.3 8 2.7 10.3 2 12c1 2.5 5 7 10 7a9.7 9.7 0 0 0 4.2-.9" /><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2" /></svg>
                : <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M2 12c1-2.5 5-7 10-7s9 4.5 10 7c-1 2.5-5 7-10 7S3 14.5 2 12z" /><circle cx="12" cy="12" r="3" /></svg>}
            </button>
          </span>
        </label>
      </div>
      {(editMode || cred.saved) && <p className="-mt-2 text-[13.5px] text-mute">{t("pf.keep")}</p>}
      {look3 !== "b" && AuthBlock}
      {err && <div role="alert" className="field-error" data-testid="pf-error">{err}</div>}
    </div>
  );

  const note = !configured || !cred.storageOk ? <p role="status" className="field-error mb-4" data-testid="ml-notready">{t("ml.notReady")}</p> : null;

  const modals = (
    <>
      <Modal open={editing && !confirming} onClose={() => { if (!confirming) closeAll(); }} title={t("pf.editTitle")}>
        {note}
        <form onSubmit={submit} autoComplete="off" className="grid gap-4">
          {Fields(true)}
          <div className="flex flex-wrap gap-3">
            <button type="submit" disabled={!canSend} className="btn-primary !h-11" data-testid="pf-save">{t("pf.save")}</button>
            <button type="button" onClick={closeAll} className="btn-line !h-11">{t("ml.cancel")}</button>
            <button type="button" onClick={remove} disabled={busy} className="btn-quiet !h-11 !text-mute" data-testid="pf-delete">{sure ? t("ml.removeSure") : t("ml.remove")}</button>
          </div>
        </form>
      </Modal>
      <Modal open={signing} onClose={() => setSigning(false)} title={t("auth.title")}>
        <p className="mb-3 text-[14px] text-mute">{t("auth.lead")}</p>
        <AuthorisationForm onSigned={signedNow} flat />
      </Modal>
      <Modal open={delAsk} onClose={() => { if (!busy) { setDelAsk(false); setSure(false); } }} title={t("ml.delTitle")}>
        <p className="mb-5 text-[15px] leading-snug text-fg [text-wrap:pretty]" data-testid="pf-del-text">{t("ml.delBody")}</p>
        <div className="flex flex-wrap gap-3">
          <button type="button" onClick={remove} disabled={busy} className="btn-primary !h-11" data-testid="pf-del-confirm">{t("ml.delGo")}</button>
          <button type="button" onClick={() => { setDelAsk(false); setSure(false); }} disabled={busy} className="btn-line !h-11" data-testid="pf-del-cancel">{t("ml.cancel")}</button>
        </div>
      </Modal>
      <Modal open={confirming} onClose={() => setConfirming(false)} title={t("pf.confirmTitle")}>
        <p className="mb-5 text-[15px] leading-snug text-fg [text-wrap:pretty]" data-testid="pf-confirm-text">{t("pf.confirmBody")}</p>
        <div className="flex flex-wrap gap-3">
          <button type="button" onClick={send} disabled={busy} className="btn-primary !h-11" data-testid="pf-confirm">{busy ? t("set.saving") : t("pf.confirm")}</button>
          <button type="button" onClick={() => setConfirming(false)} className="btn-line !h-11" data-testid="pf-back">{t("pf.back")}</button>
        </div>
      </Modal>
    </>
  );

  // complete: a small summary on the side
  const bad = BAD.includes(cred.verifyState);
  const good = cred.verifyState === "ok" && !cred.blocked;
  const checking = isChecking(cred);
  // what Merimen said about the login (and the code box when it asks for one)
  const stateBlock = (
      <div className="border-t border-hair px-5 py-3 text-[13.5px] text-mute sm:px-7">
        {checking && <p role="status">{t("w.checking")}</p>}
        {good && <p role="status">{t("w.ok")}{cred.updatedAt ? ` · ${t("ml.when", { when: whenOf(cred.updatedAt, lang) })}` : ""}</p>}
        {bad && <p role="alert" className="field-error">{t(cred.verifyState === "locked" ? "w.locked" : cred.verifyState === "unknown" ? "w.unknown" : "w.bad")}</p>}
        {cred.blocked && !bad && !checking && cred.verifyState !== "otp" && <p role="alert" className="field-error">{t("w.blocked")}</p>}
        {cred.verifyState === "otp" && (
          <form onSubmit={sendCode} className="grid gap-2">
            <p className="text-[14px] text-fg">{t("w.otp")}</p>
            <div className="flex gap-2">
              <input value={code} onChange={(e) => { setCode(e.target.value); setCodeErr(null); }} autoComplete="one-time-code" inputMode="numeric" maxLength={12} className="input min-w-0 flex-1" aria-label={t("w.otp")} data-testid="pf-otp" />
              <button type="submit" disabled={busy || !code} className="btn-primary !h-11">{t("w.otpGo")}</button>
            </div>
            {codeErr && <p role="alert" className="field-error" data-testid="pf-otp-error">{codeErr}</p>}
          </form>
        )}
        {!checking && !good && !bad && !cred.blocked && cred.verifyState !== "otp" && cred.updatedAt && <p>{t("ml.when", { when: whenOf(cred.updatedAt, lang) })}</p>}
      </div>
  );
  const tick = <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>;
  const savedWhen = savedAt ? logWhen(savedAt, lang) : "";
  // a green band right under the Save button (owner 2026-11-30: look B, at the bottom); it stays until the next typing
  const savedBanner = (
    <div role="status" className="flex items-start gap-3 rounded-[16px] bg-gotint px-4 py-3 text-go" data-testid="pf-saved">
      <span className="mt-[1px] flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-go text-white">{tick}</span>
      <div className="min-w-0"><p className="text-[15px] font-semibold leading-snug">{t("pf.saved")} · {savedWhen}</p><p className="text-[13.5px] leading-snug text-fg/80" data-testid="pf-saved-sub">{reran > 0 ? t("pf.reran", { n: String(reran) }) + (held > 0 ? " " + t("pf.held", { n: String(held) }) : "") : held > 0 ? t("pf.held", { n: String(held) }) : t("pf.savedSub")}</p></div>
    </div>
  );
  // not complete (or its own page): the whole form
  if (!compact || look === "page") {
    return (
      <section aria-labelledby="pf-title" className="rounded-[28px] bg-panel p-5 sm:p-7" data-testid="pf-form">
        <h2 id="pf-title" className="font-display text-[21px] font-semibold leading-snug tracking-tight text-fg">{t("pf.title")}</h2>
        {/* "no case until it is complete" only while it is not; the page itself is enough when it is */}
        {!cred.complete ? <p className="mb-4 mt-1 text-[14.5px] leading-snug text-mute [text-wrap:pretty]">{t("pf.lead")}</p> : <div className="mb-4" />}
        {note}
        {fixing && <p role="alert" className="mb-4 rounded-[16px] border border-[#dc2626]/30 bg-[#fef2f2] px-4 py-3 text-[14.5px] leading-snug text-[#991b1b] [text-wrap:pretty]" data-testid="pf-fix">{t(`pf.fix.${fixing}`)}</p>}
        <form onSubmit={submit} onInput={() => setSavedAt(null)} autoComplete="off" className="grid gap-4">
          {Fields(false)}
          <div className="flex flex-wrap items-center gap-2"><button type="submit" disabled={!canSend} className="btn-primary !h-12 w-full sm:w-auto sm:px-8" data-testid="pf-save">{busy ? t("set.saving") : t("pf.save")}</button>
            {cred.saved && <button type="button" onClick={remove} disabled={busy} className="btn-quiet !h-12 !text-mute sm:ml-3" data-testid="pf-delete">{sure ? t("ml.removeSure") : t("ml.remove")}</button>}
          </div>
          {savedAt && savedBanner}
        </form>
      {look === "page" && cred.saved && <div className="-mx-5 -mb-5 mt-5 sm:-mx-7 sm:-mb-7">{stateBlock}</div>}
      {modals}
      </section>
    );
  }

  const rowCls = "flex flex-wrap items-baseline justify-between gap-x-3 border-b border-hair px-5 py-2.5 last:border-b-0 sm:px-7";
  return (
    <section aria-labelledby="pf-title" className="overflow-hidden rounded-[28px] bg-panel" data-testid="pf-summary">
      <div className="flex items-center justify-between gap-3 border-b border-hair bg-panel2 px-5 py-3.5 sm:px-7">
        <h2 id="pf-title" className="font-display text-[15px] font-semibold leading-none tracking-tight text-fg">{t("pf.title")}</h2>
        <button type="button" onClick={openEdit} className="btn-line !h-9 !px-4 !text-[14px]" data-testid="pf-edit">{t("pf.edit")}</button>
      </div>
      <dl>
        {([...((cred.workshops?.length ? cred.workshops : [{ slot: 1, name: cred.workshop ?? "" }]).map((w) => [t("pf.wsN", { n: String(w.slot) }), w.name])), [t("pf.manager"), cred.manager], [t("pf.adjuster"), cred.adjuster], [t("pf.login"), cred.usernameHint]] as [string, string | null][]).map(([k, v]) => (
          <div key={k} className={rowCls}><dt className="note text-mute">{k}</dt><dd className="min-w-0 text-[14.5px] text-fg [overflow-wrap:anywhere]">{v}</dd></div>
        ))}
      </dl>
      {stateBlock}
      {modals}
    </section>
  );
}
