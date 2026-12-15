"use client";
import { useEffect, useState } from "react";
import { useT } from "@/components/lang-provider";
import { wordingBlocks, wordingTick, type Loc } from "@/lib/authorisation/wording";
import type { Cred } from "./profile-card";

export type SignedAuth = NonNullable<Cred["auth"]>;

/**
 * The customer authorisation (plan #330): the wording in a fixed-height box that scrolls, four short fields, one tick, one button.
 * Not a <form> element: it sits inside the Details form on one of the looks, and the Enter key must not save that form.
 * The signed text is the English wording; a reader in another language gets a translation to read, and a switch to the English text.
 */
export default function AuthorisationForm({ onSigned, flat = false }: { onSigned: (a: SignedAuth) => void; flat?: boolean }) {
  const { t, lang } = useT();
  const [firm, setFirm] = useState("");
  const [ssm, setSsm] = useState("");
  const [name, setName] = useState("");
  const [pos, setPos] = useState("");
  const [agree, setAgree] = useState(false);
  const [english, setEnglish] = useState(false);
  const [email, setEmail] = useState("");
  useEffect(() => { fetch("/api/authorisation").then((r) => (r.ok ? r.json() : null)).then((j) => { if (j?.email) setEmail(j.email); }).catch(() => {}); }, []);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const shown: Loc = english ? "en" : (lang as Loc);
  const b = wordingBlocks(shown, firm);
  const ready = firm.trim().length >= 2 && name.trim().length >= 2 && pos.trim().length >= 2 && agree;

  async function sign() {
    if (busy) return;
    if (!ready) { setErr(t("auth.fieldErr")); return; }
    setBusy(true); setErr(null);
    try {
      const r = await fetch("/api/authorisation", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ firmName: firm, ssmNo: ssm, signerName: name, signerPosition: pos, agree: true }) });
      if (!r.ok) { setErr(r.status === 400 ? t("auth.fieldErr") : t("auth.err")); return; }
      onSigned((await r.json()).authorisation);
    } catch { setErr(t("auth.err")); } finally { setBusy(false); }
  }
  // Enter in a text box must not save the Details form this sits inside; Enter on the button or tick still works
  const noEnter = (e: React.KeyboardEvent) => { const el = e.target as HTMLElement; if (e.key === "Enter" && el.tagName === "INPUT" && (el as HTMLInputElement).type !== "checkbox") e.preventDefault(); };

  return (
    <div className={flat ? "grid gap-4" : "grid gap-4 rounded-[20px] border border-hair2 bg-panel p-4 sm:p-5"} data-testid="auth-form" onKeyDown={noEnter}>
      <div>
        <div className="max-h-[220px] overflow-y-auto rounded-[14px] bg-panel2 px-4 py-3 text-[14px] leading-relaxed text-fg" tabIndex={0} role="region" aria-label={b.title} data-testid="auth-text">
          <p className="font-semibold">{b.title}</p>
          <p className="mt-2">{b.lead}</p>
          <ol className="mt-1 list-decimal space-y-1 pl-5">{b.items.map((x) => <li key={x}>{x}</li>)}</ol>
          {b.paras.map((x) => <p key={x} className="mt-2">{x}</p>)}
        </div>
        <div className="mt-1.5 flex flex-wrap items-center justify-between gap-x-3 text-[12.5px] text-mute">
          <span>{t("auth.readHint")}</span>
          {lang !== "en" && <button type="button" onClick={() => setEnglish(!english)} className="underline underline-offset-2 hover:text-fg">{english ? t("auth.showMine") : t("auth.showEn")}</button>}
        </div>
        {lang !== "en" && <p className="mt-0.5 text-[12.5px] text-mute">{t("auth.engNote")}</p>}
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="field sm:col-span-2"><span className="label">{t("auth.firm")}</span>
          <input value={firm} onChange={(e) => setFirm(e.target.value)} maxLength={120} autoComplete="organization" className="input" data-testid="auth-firm" /></label>
        <label className="field"><span className="label">{t("auth.name")}</span>
          <input value={name} onChange={(e) => setName(e.target.value)} maxLength={80} autoComplete="name" className="input" data-testid="auth-name" /></label>
        <label className="field"><span className="label">{t("auth.pos")}</span>
          <input value={pos} onChange={(e) => setPos(e.target.value)} maxLength={60} autoComplete="organization-title" className="input" data-testid="auth-pos" /></label>
        <label className="field sm:col-span-2"><span className="label">{t("auth.ssm")}</span>
          <input value={ssm} onChange={(e) => setSsm(e.target.value)} maxLength={40} autoComplete="off" className="input" data-testid="auth-ssm" /></label>
      </div>
      {email && <p className="-mt-1 text-[12.5px] text-mute">{t("auth.email", { email })}</p>}
      <label className="flex cursor-pointer items-start gap-3 text-[14.5px] leading-snug text-fg">
        <input type="checkbox" className="mt-[3px] h-[18px] w-[18px] shrink-0 accent-ice" checked={agree} onChange={(e) => setAgree(e.target.checked)} data-testid="auth-agree" />
        <span>{wordingTick(shown)}</span>
      </label>
      {err && <div role="alert" className="field-error" data-testid="auth-error">{err}</div>}
      <button type="button" onClick={sign} disabled={busy} className="btn-primary !h-12 w-full sm:w-auto sm:justify-self-start sm:px-8" data-testid="auth-go">{busy ? t("set.saving") : t("auth.go")}</button>
    </div>
  );
}
