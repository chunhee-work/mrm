"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { useT } from "@/components/lang-provider";
import BackLink from "@/components/app/back-link";
import { BinClock, Tick } from "@/components/app/marks";
import { type Extra, type Photo } from "@/lib/photos/desk-rules";
import type { Tr } from "@/lib/case-text";
import { photoT } from "@/lib/photos/strings";
import { PhotoCard, type CardActions } from "./photo-card";

const none = () => {};
/** a closed case has nothing to press: every card action does nothing */
const NO_ACTIONS: CardActions = {
  select: none, startEdit: none, editText: none, commitEdit: none, cancelEdit: none, copy: none, paste: none,
  pick: none, restore: none, openMove: none, dragStart: none, dragEnd: none, dropOn: none,
};

/**
 * A closed case (owner 2026-11-30): only the photo names, exactly as the user left them in the Name photos window, and nothing
 * to change. No steps, workshop picker, activity, files, progress screenshots or New case; Back goes to the Closed cases list.
 * The workshop the case went to is named once next to the car (only that one, no picker).
 * `checks`: what the worker tried and could not do, or worked out by itself (case-notes.ts): the person who submits looks at it first.
 */
export default function ClosedPhotos({ caseId, plate, carModel, workshop, photos, extras, checks }: {
  caseId: string; plate: string; carModel: string | null; workshop: string | null; photos: Photo[]; extras: Extra[]; checks: Tr[]
}) {
  const { t: tApp, lang } = useT();
  const t = useMemo(() => photoT(lang), [lang]);
  const img = (id: number) => `/api/cases/${caseId}/photos/${id}/img?size=s`;
  const total = photos.length;
  const sub = [carModel, workshop].filter(Boolean).join(" · ");
  // the box reaches down to the bottom of the screen (owner 2026-11-30: "when below got space pls use it"); the photos scroll inside
  const box = useRef<HTMLElement>(null);
  const [h, setH] = useState<number | null>(null);
  useEffect(() => {
    const fit = () => { const el = box.current; if (!el) return; const top = el.getBoundingClientRect().top + window.scrollY; setH(Math.max(420, window.innerHeight - top - 24)); };
    fit();
    window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, []);

  // the bar of the window: the number of photos, then the parts added with no photo (no × on them, no Add part)
  const bar = (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-hair bg-panel px-5 py-2.5" data-testid="closed-bar">
      <span className="flex h-8 shrink-0 items-center gap-1.5 rounded-full bg-panel2 px-3.5 text-[13px] font-semibold text-fg">
        {t("f.all")}<span className="font-mono text-[12px] font-normal text-mute">{total}</span>
      </span>
      {extras.length > 0 && (
        <div className="flex min-w-0 flex-1 flex-wrap items-center gap-1.5" data-testid="closed-extras">
          <span className="shrink-0 pr-1 text-[12.5px] text-mute">{t("closedExtras")}</span>
          {extras.map((e) => <span key={e.id} className="inline-flex h-8 max-w-[240px] shrink-0 items-center truncate rounded-full bg-panel2 px-3.5 text-[13px] font-medium text-fg">{e.name}</span>)}
        </div>
      )}
    </div>
  );

  const grid = (
    // the same cards as the Name photos window, two in a line, with nothing to press
    <div className="grid grid-cols-2 gap-2 sm:gap-4" data-testid="photo-grid">
      {photos.map((p, i) => (
        <PhotoCard key={p.id} p={p} n={i + 1} total={total} src={img(p.id)} eager={i < 4} current={false} editing={null}
          compact readOnly canDrag={false} flash={false} hl={false} a={NO_ACTIONS} t={t} />
      ))}
    </div>
  );

  return (
    <div className="wrap flex flex-1 flex-col pb-10 pt-6 lg:pb-14 lg:pt-9">
      <BackLink href="/dashboard?view=closed" className="mb-4" testid="case-back">{tApp("common.back")}</BackLink>
      <div className="mx-auto w-full max-w-[1060px]">
        <div className="mb-4 flex flex-wrap items-end justify-between gap-x-6 gap-y-2 px-1">
          <div className="min-w-0">
            <h1 className="display-2 num font-mono text-[26px] text-fg sm:text-[32px]">{plate || tApp("dash.noPlate")}</h1>
            {sub && <p className="mt-2 text-[14.5px] text-mute" data-testid="closed-sub">{sub}</p>}
          </div>
          <span className="inline-flex items-center gap-2 text-[14px] font-medium text-fg"><Tick className="h-[18px] w-[18px] text-go" />{tApp("status.done")}</span>
        </div>
        <p className="mb-3 flex items-start gap-2 px-1 text-[13.5px] leading-snug text-mute" data-testid="closed-note"><BinClock className="mt-px shrink-0" />{tApp("closed.note")}</p>
        {checks.length > 0 && (
          <section className="mb-4 rounded-[22px] bg-panel2 px-5 pb-3 pt-4 ring-1 ring-hairsoft" aria-labelledby="closed-check" data-testid="closed-check">
            <h2 id="closed-check" className="flex items-center gap-2 text-[14.5px] font-semibold text-fg"><span aria-hidden="true" className="h-[9px] w-[9px] shrink-0 rounded-full bg-amber" />{tApp("closed.check")}</h2>
            <ul tabIndex={0} aria-labelledby="closed-check" className="app-scroll mt-1.5 max-h-[168px] overflow-y-auto overscroll-contain text-[14px] leading-snug text-fg [overflow-wrap:anywhere]">
              {checks.map((c, i) => <li key={i} className="border-t border-hairsoft py-1.5 first:border-t-0">{tApp(c.key, c.vars)}</li>)}
            </ul>
          </section>
        )}
        {/* the window: a fixed height, the photos scroll inside it (the page itself is never cut) */}
        <section ref={box} style={h ? { height: h } : undefined} aria-label={tApp("desk.window", { plate: plate || tApp("dash.noPlate") })} className="flex h-[min(78dvh,980px)] flex-col overflow-hidden rounded-[28px] bg-panel2 ring-1 ring-hairsoft" data-testid="closed-photos">
          {bar}
          <div className="app-scroll min-h-0 flex-1 overflow-y-auto overscroll-contain p-2 sm:p-4">
            {total === 0 ? <p className="py-14 text-center text-[15px] text-mute">{t("empty.title")}</p> : grid}
          </div>
        </section>
      </div>
    </div>
  );
}
