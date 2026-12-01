"use client";
import { useEffect, useState } from "react";
import { useT } from "@/components/lang-provider";

export type WorkshopOpt = { slot: number; name: string };

/** Which of the account's workshops a case belongs to. Shown only when there are two or more. */
export default function WorkshopPicker({ workshops, value, onChange, disabled = false, testid = "ws-picker", always = false, stack = false, look = "chip" }: {
  workshops: WorkshopOpt[]; value: number; onChange: (slot: number) => void; disabled?: boolean; testid?: string; always?: boolean;
  /** the options one under the other (the wide upload box's middle column) */ stack?: boolean;
  /** chip: filled black when picked; radio: a card with a round marker, picked = a heavier border (the wide upload box) */ look?: "chip" | "radio";
}) {
  const { t } = useT();
  if (workshops.length < 2 && !always) return null;
  return (
    <div role="radiogroup" aria-label={t("pf.caseWs")} className={`flex gap-2 ${stack ? "flex-col" : "flex-wrap"}`} data-testid={testid}
      onKeyDown={(e) => {
        // one Tab stop; the arrow keys only move between the workshops, Space or Enter picks one (on a case line a pick is
        // saved at once, so moving must never save)
        const step = e.key === "ArrowDown" || e.key === "ArrowRight" ? 1 : e.key === "ArrowUp" || e.key === "ArrowLeft" ? -1 : 0;
        if (!step || disabled) return;
        e.preventDefault();
        const btns = Array.from(e.currentTarget.querySelectorAll<HTMLElement>("[role=radio]"));
        const at = btns.indexOf(document.activeElement as HTMLElement);
        btns[((at < 0 ? 0 : at) + step + btns.length) % btns.length]?.focus();
      }}>
      {workshops.map((w, i) => {
        const on = w.slot === value;
        const tab = on || (i === 0 && !workshops.some((x) => x.slot === value));
        return (
          <button key={w.slot} type="button" role="radio" aria-checked={on} tabIndex={tab ? 0 : -1} disabled={disabled} onClick={() => { if (!on) onChange(w.slot); }}
            data-slot={w.slot}
            className={look === "chip"
              ? `min-h-[44px] max-w-full rounded-[18px] border px-4 py-2 text-left text-[15px] leading-snug transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-60 ${on ? "border-ice bg-ice text-onice" : "border-hair2 bg-panel text-fg hover:border-fg"}`
              : `flex min-h-[44px] max-w-full items-center gap-3 rounded-[12px] border bg-panel px-3.5 py-2 text-left text-[15px] leading-snug text-fg transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-60 ${on ? "border-fg shadow-[inset_0_0_0_1px_rgb(var(--c-fg))]" : "border-hair2 hover:border-mute"}`}>
            {look !== "chip" && (
              <span aria-hidden="true" className={`flex h-[18px] w-[18px] shrink-0 items-center justify-center rounded-full border-[1.5px] ${on ? "border-fg" : "border-hair2"}`}>
                {on && <span className="h-[9px] w-[9px] rounded-full bg-fg" />}
              </span>
            )}
            <span className="min-w-0">
              <span className={`note block ${look === "chip" ? "opacity-70" : "text-mute"}`}>{t("pf.wsN", { n: String(w.slot) })}</span>
              <span className={`block [overflow-wrap:anywhere] ${look !== "chip" && on ? "font-medium" : ""}`}>{w.name}</span>
            </span>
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
export function WorkshopChoice({ caseId, workshops, state, onSaved, testid }: {
  caseId: string; workshops: WorkshopOpt[]; state: WorkshopState; onSaved: () => void; testid: string;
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
  const ask = state.needsConfirm;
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
      ) : state.locked && (
        <p className="text-[13.5px] text-mute">{t(state.confirmed ? "pf.caseWsConfirmed" : "pf.caseWsLocked")}</p>
      )}
      {err && <p role="alert" className="field-error">{t("pf.caseWsFail")}</p>}
    </div>
  );
}
