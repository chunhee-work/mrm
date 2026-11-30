"use client";
import { useEffect, useState } from "react";
import { useT } from "@/components/lang-provider";
import type { Cred } from "./profile-card";

function hhmm(iso: string): string {
  const d = new Date(iso);
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

/**
 * "I am using Merimen" (owner 2026-11-30): one switch on the Cases page. Turned on before the user works in Merimen, the worker
 * does not log in at all (Merimen keeps one session per account: its login would push the user out), until the switch is turned
 * off or 2 hours have passed. Shown only once a Merimen login is saved.
 */
export default function MerimenBusy({ cred, setCred }: { cred: Cred; setCred: (c: Cred) => void }) {
  const { t } = useT();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  // the switch turns itself off on the page when its 2 hours are over (the worker reads the same time in the database)
  useEffect(() => { const id = setInterval(() => setNow(Date.now()), 30_000); return () => clearInterval(id); }, []);
  if (!cred.saved) return null;
  const until = cred.busyUntil && Date.parse(cred.busyUntil) > now ? cred.busyUntil : null;
  const on = !!until;

  async function flip() {
    if (busy) return;
    setBusy(true); setErr(false);
    try {
      const r = await fetch("/api/ext/worker/busy", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ on: !on }) });
      if (!r.ok) setErr(true);
      else { const j = await r.json(); setCred({ ...cred, busyUntil: j.busyUntil ?? null }); setNow(Date.now()); }
    } catch { setErr(true); } finally { setBusy(false); }
  }

  return (
    <div className={`flex items-center gap-4 rounded-[18px] px-5 py-3.5 transition-colors ${on ? "bg-ambertint ring-1 ring-amber/40" : "bg-panel ring-1 ring-hair"}`} data-testid="merimen-busy">
      <div className="min-w-0 flex-1">
        <p className="text-[15px] font-semibold leading-snug text-fg">{t("busy.title")}</p>
        <p className="mt-0.5 text-[13.5px] leading-snug text-mute [text-wrap:pretty]" role="status" data-testid="merimen-busy-line">
          {on ? t("busy.on", { time: hhmm(until!) }) : t("busy.off")}
        </p>
        {err && <p role="alert" className="field-error mt-1" data-testid="merimen-busy-error">{t("w.err")}</p>}
      </div>
      <button type="button" role="switch" aria-checked={on} aria-label={t("busy.title")} onClick={flip} disabled={busy}
        className="relative inline-flex h-11 w-[60px] shrink-0 items-center justify-center rounded-full focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ice disabled:opacity-60" data-testid="merimen-busy-switch">
        <span aria-hidden="true" className={`relative h-7 w-12 rounded-full transition-colors duration-150 ${on ? "bg-amber" : "bg-hair2"}`}>
          <span className={`absolute top-1 h-5 w-5 rounded-full bg-white shadow-sm transition-[left] duration-150 ${on ? "left-6" : "left-1"}`} />
        </span>
      </button>
    </div>
  );
}
