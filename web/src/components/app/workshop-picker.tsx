"use client";
import { useEffect, useState } from "react";
import { useT } from "@/components/lang-provider";

export type WorkshopOpt = { slot: number; name: string };

/** Which of the account's workshops a case belongs to. Shown only when there are two or more. */
export default function WorkshopPicker({ workshops, value, onChange, disabled = false, testid = "ws-picker", always = false }: {
  workshops: WorkshopOpt[]; value: number; onChange: (slot: number) => void; disabled?: boolean; testid?: string; always?: boolean;
}) {
  const { t } = useT();
  if (workshops.length < 2 && !always) return null;
  return (
    <div role="radiogroup" aria-label={t("pf.caseWs")} className="flex flex-wrap gap-2" data-testid={testid}>
      {workshops.map((w) => {
        const on = w.slot === value;
        return (
          <button key={w.slot} type="button" role="radio" aria-checked={on} disabled={disabled} onClick={() => { if (!on) onChange(w.slot); }}
            data-slot={w.slot}
            className={`min-h-[44px] max-w-full rounded-[18px] border px-4 py-2 text-left text-[15px] leading-snug transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-60 ${on ? "border-ice bg-ice text-onice" : "border-hair2 bg-panel text-fg hover:border-fg"}`}>
            <span className="note block opacity-70">{t("pf.wsN", { n: String(w.slot) })}</span>
            <span className="block [overflow-wrap:anywhere]">{w.name}</span>
          </button>
        );
      })}
    </div>
  );
}

export type WorkshopState = { slot: number; shown: boolean; locked: boolean; confirmed: boolean; needsConfirm: boolean };

/**
 * The workshop block of a case (case page and the open line on the first page). Owner 2026-11-29: the workshop is picked once
 * and confirmed with one press; the case is started in Merimen only after that, and the workshop cannot be changed any more.
 * `onSaved` re-reads the case so the block follows what the server holds.
 */
export function WorkshopChoice({ caseId, workshops, state, onSaved, testid, askNow = false }: {
  caseId: string; workshops: WorkshopOpt[]; state: WorkshopState; onSaved: () => void; testid: string;
  /** owner 2026-12-01: no Confirm before the photo names are done (完成 is the Confirm). Only a case whose 完成 is already in and
   * whose workshop is still open (pressed before this rule, or its workshop was removed since) gets the button here. */
  askNow?: boolean;
}) {
  const { t } = useT();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(false);
  // the workshop the server last said it saved: shown and confirmed at once, so a slow or failed re-read can never make
  // Confirm send the workshop the case had before the last press
  const [slot, setSlot] = useState(state.slot);
  useEffect(() => { setSlot(state.slot); }, [state.slot]);
  async function send(to: number, confirm: boolean) {
    setBusy(true); setErr(false);
    try {
      const r = await fetch(`/api/cases/${caseId}/workshop`, { method: "PATCH", headers: { "content-type": "application/json" }, body: JSON.stringify(confirm ? { workshop: to, confirm } : { workshop: to }) });
      if (r.ok) setSlot(to);
      // 409 = too late: the re-read shows it fixed. 400 workshop_unknown = the list here was older than a removal: the re-read
      // (onSaved, which also refreshes the list) asks for a new pick, so no error line either
      else if (r.status !== 409 && !(r.status === 400 && (await r.json().catch(() => null))?.error === "workshop_unknown")) setErr(true);
    } catch { setErr(true); }
    setBusy(false);
    onSaved();
  }
  const ask = state.needsConfirm && askNow;
  const later = state.needsConfirm && !askNow; // open until 完成: the picker saves at once, nothing to press
  return (
    <div className={`grid gap-2 ${ask ? "rounded-[18px] bg-ambertint p-4 sm:p-5" : ""}`} data-testid={testid} data-confirmed={state.confirmed ? "1" : "0"}>
      <span className="label">{t("pf.caseWs")}</span>
      <WorkshopPicker workshops={workshops} value={slot} onChange={(n) => void send(n, false)} disabled={busy || state.locked} testid={`${testid}-picker`} always />
      {ask ? (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 pt-1">
          <button type="button" className="btn-primary !min-h-[44px] !px-5 text-[15px]" disabled={busy || !workshops.some((w) => w.slot === slot)}
            onClick={() => void send(slot, true)} data-testid={`${testid}-confirm`}>{t("pf.caseWsConfirm")}</button>
          <p className="min-w-0 flex-1 basis-[240px] text-[13.5px] text-fg">{t("pf.caseWsAsk")}</p>
        </div>
      ) : later ? (
        <p className="text-[13.5px] text-mute" data-testid={`${testid}-later`}>{t("pf.caseWsLater")}</p>
      ) : state.locked && (
        <p className="text-[13.5px] text-mute">{t(state.confirmed ? "pf.caseWsConfirmed" : "pf.caseWsLocked")}</p>
      )}
      {err && <p role="alert" className="field-error">{t("pf.caseWsFail")}</p>}
    </div>
  );
}

/**
 * The workshop at 完成 on the photo names (owner 2026-12-01: the Confirm moved from step 1 to just before the last steps).
 * 完成 itself confirms it on the server (confirmOnDone), so this only shows which workshop that is, right beside 完成, and lets it be
 * changed first; the button then says it confirms the workshop too. Nothing when there is nothing to confirm.
 */
export function useDoneWorkshop({ caseId, workshops, state, onSaved }: {
  caseId: string; workshops: WorkshopOpt[]; state: WorkshopState | null; onSaved: () => void;
}): { label?: string; side?: React.ReactNode } {
  const { t } = useT();
  const [slot, setSlot] = useState(state?.slot ?? 1);
  useEffect(() => { if (state) setSlot(state.slot); }, [state?.slot]); // eslint-disable-line react-hooks/exhaustive-deps
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(false);
  if (!state || !state.needsConfirm || workshops.length < 2) return {};
  async function pick(to: number) {
    if (to === slot || busy) return;
    setBusy(true); setErr(false);
    try {
      const r = await fetch(`/api/cases/${caseId}/workshop`, { method: "PATCH", headers: { "content-type": "application/json" }, body: JSON.stringify({ workshop: to }) });
      if (r.ok) setSlot(to);
      else if (r.status !== 409) setErr(true); // 409 = fixed meanwhile: the re-read below shows it
    } catch { setErr(true); }
    setBusy(false);
    onSaved();
  }
  return {
    label: t("pf.doneWs"),
    side: (
      <div className="flex min-w-0 flex-wrap items-center gap-x-2.5 gap-y-1.5 max-sm:w-full" data-testid="done-ws">
        <span className="text-[13px] font-medium text-mute">{t("pf.caseWs")}</span>
        <div role="radiogroup" aria-label={t("pf.caseWs")} className="flex min-w-0 flex-wrap gap-1.5" data-testid="done-ws-chips">
          {workshops.map((w) => {
            const on = w.slot === slot;
            return (
              <button key={w.slot} type="button" role="radio" aria-checked={on} disabled={busy} onClick={() => void pick(w.slot)} data-slot={w.slot}
                className={`min-h-[36px] max-w-full rounded-full border px-3 py-1 text-left text-[13.5px] leading-snug transition-colors duration-150 disabled:opacity-60 ${on ? "border-ice bg-ice text-onice" : "border-hair2 bg-panel text-fg hover:border-fg"}`}>
                <span className="[overflow-wrap:anywhere]">{w.name}</span>
              </button>
            );
          })}
        </div>
        {err && <p role="alert" className="field-error basis-full">{t("pf.caseWsFail")}</p>}
      </div>
    ),
  };
}
