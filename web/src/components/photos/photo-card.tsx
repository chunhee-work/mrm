"use client";
import { memo, useEffect, useRef, useState } from "react";
import { altsOf, isEdited, isNaming, needsName, shownName, type Photo } from "@/lib/photos/desk-rules";
import type { PT } from "@/lib/photos/strings";
import { Working } from "@/components/app/marks";

export type Editing = { id: number; text: string; hint: string | null; session: string };
export type CardActions = {
  select: (id: number) => void;
  startEdit: (id: number) => void;
  editText: (text: string, picked: boolean) => void;
  commitEdit: (close: boolean, confirmed?: boolean) => void;
  cancelEdit: () => void;
  copy: (id: number) => void;
  paste: (id: number) => void;
  pick: (id: number, name: string) => void;
  restore: (id: number) => void;
  openMove: (id: number) => void;
  dragStart: (id: number) => void;
  dragEnd: () => void;
  dropOn: (id: number) => void;
  /** open the photo full size over the window (owner 2026-12-11); a closed case has none */
  view?: (id: number) => void;
};

type Props = {
  p: Photo; n: number; total: number; src: string; eager?: boolean;
  current: boolean; editing: Editing | null; canDrag: boolean; flash: boolean; hl: boolean;
  a: CardActions; t: PT;
  /** flat card for the first page's window (owner 2026-11-29: two in a line, three lines on a computer screen): photo on the left, name, Copy / Paste on the right */
  compact?: boolean;
  /** a closed case (owner 2026-11-30): the names exactly as the user left them, nothing to press (no edit, Copy / Paste, Restore, options, moving) */
  readOnly?: boolean;
};

function PhotoCardInner({ p, n, total, src, eager, current, editing: editing0, canDrag: canDrag0, flash, hl, a, t, compact, readOnly = false }: Props) {
  const editing = readOnly ? null : editing0;
  const canDrag = canDrag0 && !readOnly;
  const [over, setOver] = useState(false);
  // a closed case's photo is deleted after 30 days. A failed picture is only called "deleted" once the server answers 404 for it;
  // any other failure (network, signed out, server error) shows a neutral tile with a "Try again" button.
  const [bad, setBad] = useState<null | "check" | "gone" | "failed">(null);
  const [tries, setTries] = useState(0);
  const shownSrc = tries ? `${src}${src.includes("?") ? "&" : "?"}r=${tries}` : src;
  const failed = () => {
    if (!readOnly || bad) return;
    setBad("check");
    fetch(shownSrc, { method: "HEAD", cache: "no-store", credentials: "same-origin" }) // HEAD: the status only, no picture sent again
      .then((r) => { setBad(r.status === 404 ? "gone" : "failed"); })
      .catch(() => setBad("failed"));
  };
  const [dragging, setDragging] = useState(false);
  // owner 2026-11-30: a pressed Copy / Paste turns into a green tick for a moment, so the user sees it worked
  const [done, setDone] = useState<"copy" | "paste" | null>(null);
  useEffect(() => { if (!done) return; const id = setTimeout(() => setDone(null), 1200); return () => clearTimeout(id); }, [done]);
  const input = useRef<HTMLInputElement>(null);
  const name = shownName(p);
  const naming = isNaming(p);
  const alts = altsOf(p);
  const edited = isEdited(p);

  useEffect(() => {
    if (!editing) return;
    const el = input.current;
    if (el && document.activeElement !== el) { el.focus({ preventScroll: true }); el.select(); }
  }, [editing?.session]); // eslint-disable-line react-hooks/exhaustive-deps

  // owner 2026-11-29: no amber highlight on any card; a photo you renamed keeps its dark edge and "Edited" tag
  const tone = current ? "border-ice shadow-[0_0_0_1px_theme(colors.ice)]" : edited ? "border-ice/40" : "border-transparent";

  return (
    <article
      data-pid={p.id}
      data-unnamed={needsName(p) ? "1" : undefined}
      aria-current={current ? "true" : undefined}
      onClick={readOnly ? undefined : () => a.select(p.id)}
      onDragOver={canDrag ? (e) => { e.preventDefault(); e.dataTransfer.dropEffect = "move"; if (!over) setOver(true); } : undefined}
      onDragLeave={canDrag ? () => setOver(false) : undefined}
      onDrop={canDrag ? (e) => { e.preventDefault(); setOver(false); a.dropOn(p.id); } : undefined}
      className={`relative flex min-w-0 flex-col overflow-hidden rounded-[18px] border bg-panel transition-[border-color,box-shadow,opacity] duration-150 ${compact ? "[contain-intrinsic-size:auto_200px]" : "[contain-intrinsic-size:auto_420px]"} [content-visibility:auto] ${tone} ${dragging ? "opacity-40" : ""} ${over ? "outline-dashed outline-2 -outline-offset-2 outline-ice" : ""} ${flash ? "motion-safe:animate-[deskflash_0.9s_ease-out]" : ""} ${hl ? "outline outline-[3px] outline-offset-2 outline-amber motion-safe:animate-[deskpulse_1s_ease-in-out_3]" : ""}`}
    >

      {edited && <span aria-hidden="true" className="absolute inset-y-0 left-0 z-[1] w-[3px] bg-ice" />}

      <div
        className={`relative aspect-[4/3] bg-panel2 ${a.view && !bad ? "cursor-zoom-in" : ""} ${compact ? "sm:col-start-1 sm:row-start-1 sm:h-[var(--desk-ph)] sm:w-auto" : ""} ${canDrag ? "cursor-grab active:cursor-grabbing" : ""}`}
        draggable={canDrag}
        title={canDrag ? t("dragHint") : undefined}
        onClick={a.view && !bad ? (e) => { e.stopPropagation(); a.select(p.id); a.view?.(p.id); } : undefined}
        onDragStart={canDrag ? (e) => { e.dataTransfer.setData("text/plain", String(p.id)); e.dataTransfer.effectAllowed = "move"; setDragging(true); a.dragStart(p.id); } : undefined}
        onDragEnd={canDrag ? () => { setDragging(false); a.dragEnd(); } : undefined}
      >
        {bad === "gone" ? (
          <div className="flex h-full w-full items-center justify-center px-3 text-center text-[12.5px] text-mute" data-testid="photo-gone">{t("photoGone")}</div>
        ) : bad === "failed" ? (
          <div className="flex h-full w-full flex-col items-center justify-center gap-2 px-3 text-center text-[12.5px] text-mute" data-testid="photo-failed" role="status">
            <span>{t("photoFailed")}</span>
            <button type="button" onClick={() => { setBad(null); setTries((n) => n + 1); }} className="rounded-full px-3 py-1 text-[12.5px] font-medium text-fg ring-1 ring-hairsoft hover:bg-panel">{t("photoRetry")}</button>
          </div>
        ) : (
        /* eslint-disable-next-line @next/next/no-img-element */
        <img
          ref={readOnly ? (el) => { if (el && el.complete && el.naturalWidth === 0) failed(); } : undefined} // the picture may fail before this page is live, so a failure already past is checked here too
          onError={readOnly ? failed : undefined}
          src={shownSrc} alt={t("photoAlt", { n, name: name ?? t("noName") })}
          loading={eager ? "eager" : "lazy"} fetchPriority={eager ? "high" : "auto"} decoding="async" draggable={false} // the first screen of photos loads at once
          className="h-full w-full select-none object-cover"
        />
        )}
        {!compact && !readOnly && (
        <button
          type="button"
          aria-label={t("move", { n })}
          onClick={(e) => { e.stopPropagation(); a.openMove(p.id); }}
          className="group absolute left-0 top-0 flex h-11 min-w-11 items-start justify-start p-2"
        >
          <span className="inline-flex h-6 items-center rounded-full bg-bay/85 px-2.5 font-mono text-[11.5px] font-semibold leading-none text-fg transition-colors group-hover:bg-ice group-hover:text-onice">
            {n}<span className="text-mute group-hover:text-onice">/{total}</span>
          </span>
        </button>
        )}
        {a.view && !bad && (
          <button
            type="button" data-testid="photo-zoom" aria-label={t("viewFull", { n })} title={t("viewFull", { n })}
            onClick={(e) => { e.stopPropagation(); a.select(p.id); a.view?.(p.id); }}
            className="absolute bottom-1.5 right-1.5 grid h-8 w-8 place-items-center rounded-full bg-black/55 text-white backdrop-blur-sm transition-colors hover:bg-black/75"
          ><svg aria-hidden="true" viewBox="0 0 16 16" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"><circle cx="7" cy="7" r="4.5" /><path d="M10.5 10.5L14 14M7 5v4M5 7h4" /></svg></button>
        )}
        {/* owner 2026-11-29: the only tag on the top right is "Edited", on a photo you renamed */}
        {edited && <span className="absolute right-2 top-2 inline-flex h-6 items-center rounded-full bg-ice px-2.5 font-mono text-[11.5px] font-semibold leading-none tracking-wide text-onice">{t("edited")}</span>}
      </div>

      <div className={`flex min-w-0 flex-1 flex-col gap-2 p-2 ${compact ? "sm:gap-1 sm:p-2" : "sm:gap-2.5 sm:p-3"}`}>
        <div className={`grid gap-2 ${compact ? "grid-cols-[auto_minmax(0,1fr)] items-center sm:grid-cols-[auto_minmax(0,1fr)_auto_auto]" : "grid-cols-2 sm:grid-cols-[minmax(0,1fr)_auto_auto]"}`}>
          {/* in the window the number sits before the name, as in the Merimen photo list (owner 2026-11-29), not on the photo */}
          {compact && readOnly && <span className="px-1 font-mono text-[12px] font-semibold text-fg">{n}<span className="text-mute">/{total}:</span></span>}
          {compact && !readOnly && (
            <button type="button" aria-label={t("move", { n })} title={t("move", { n })} onClick={(e) => { e.stopPropagation(); a.openMove(p.id); }}
              className="rounded-full px-1 font-mono text-[12px] font-semibold text-fg hover:text-link">
              {n}<span className="text-mute">/{total}:</span>
            </button>
          )}
          {readOnly ? (
            <p data-pname className="min-w-0 rounded-[10px] bg-panel2 px-2.5 py-1 text-[13px] font-semibold leading-snug text-fg [overflow-wrap:anywhere] min-h-[32px] flex items-center">{name ?? t("noName")}</p>
          ) : editing ? (
            <div className={`min-w-0 ${compact ? "" : "col-span-2 sm:col-span-1"}`}>
              <input
                ref={input} data-pname
                value={editing.text}
                list="desk-part-names"
                aria-label={t("editName", { n })}
                placeholder={t("namePlaceholder")}
                autoComplete="off" autoCapitalize="off" spellCheck={false} enterKeyHint="done" maxLength={120}
                onChange={(e) => {
                  const kind = (e.nativeEvent as InputEvent).inputType;
                  a.editText(e.target.value, kind === undefined || kind === "insertReplacementText");
                }}
                onKeyDown={(e) => {
                  e.stopPropagation();
                  if (e.key === "Enter") { e.preventDefault(); a.commitEdit(true, true); }
                  else if (e.key === "Escape") { e.preventDefault(); a.cancelEdit(); }
                }}
                onBlur={() => a.commitEdit(true)} // user 2026-12-20: leaving the box (a click elsewhere) saves; no timed save while typing
                onClick={(e) => e.stopPropagation()}
                className={`${compact ? "min-h-[42px]" : "min-h-[48px]"} w-full rounded-[12px] border border-ice bg-panel px-3.5 text-[16px] font-semibold text-fg outline-none ring-2 ring-ice/20 placeholder:font-normal placeholder:text-mute/60`}
              />
              {editing.hint && <p className="mt-1.5 text-[12.5px] leading-snug text-amber">{editing.hint}</p>}
            </div>
          ) : (
            <button
              type="button" data-pname
              aria-label={t("editName", { n })}
              onClick={(e) => { e.stopPropagation(); a.startEdit(p.id); }}
              className={`${compact ? "" : "col-span-2"} min-h-[48px] min-w-0 cursor-text rounded-[12px] border border-transparent bg-panel2 px-3 py-2 text-left text-[15px] font-semibold leading-snug transition-colors duration-150 [overflow-wrap:anywhere] hover:border-ice ${compact ? "!min-h-[32px] !rounded-[10px] !px-2.5 py-1 !text-[13px]" : "sm:col-span-1 sm:px-3.5 sm:text-[16px]"} ${name ? "text-fg" : naming ? "text-mute" : "text-amber"}`}
            >
              {name ?? (naming ? <span className="ai-sheen -mx-1 flex min-w-0 items-center gap-1.5 whitespace-nowrap rounded-[8px] px-1 font-medium text-mute"><Working className="h-3.5 w-3.5 shrink-0 text-ice" /><span className="truncate max-sm:sr-only">{t("ai.cardNaming")}</span></span> : t("nameNeeded"))}
            </button>
          )}
          {!readOnly && <>
          <button
            type="button" disabled={!name}
            onClick={(e) => { e.stopPropagation(); a.copy(p.id); setDone("copy"); }}
            aria-label={compact ? t("copy") : undefined} title={compact ? t("copy") : undefined}
            className={`rounded-full border border-hair2 text-[14px] font-medium text-fg transition-colors duration-150 hover:border-fg active:translate-y-px disabled:cursor-not-allowed disabled:opacity-40 ${compact ? `grid h-8 w-8 place-items-center ${done === "copy" ? "!border-go bg-go text-white" : ""}` : "h-11 px-3.5 sm:h-auto sm:min-h-[48px] sm:px-4"}`}
          >{compact ? done === "copy" ? <svg aria-hidden="true" viewBox="0 0 16 16" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M3.5 8.5l3 3 6-7" /></svg> : <svg aria-hidden="true" viewBox="0 0 16 16" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round"><rect x="5.5" y="5.5" width="8" height="8" rx="1.5" /><path d="M10.5 5.5v-2a1.5 1.5 0 0 0-1.5-1.5H4A1.5 1.5 0 0 0 2.5 3.5V9A1.5 1.5 0 0 0 4 10.5h1.5" /></svg> : t("copy")}</button>
          <button
            type="button"
            onClick={(e) => { e.stopPropagation(); a.paste(p.id); setDone("paste"); }}
            aria-label={compact ? t("paste") : undefined} title={compact ? t("paste") : undefined}
            className={`rounded-full border border-hair2 text-[14px] font-medium text-fg transition-colors duration-150 hover:border-fg active:translate-y-px ${compact ? `grid h-8 w-8 place-items-center ${done === "paste" ? "!border-go bg-go text-white" : ""}` : "h-11 px-3.5 sm:h-auto sm:min-h-[48px] sm:px-4"}`}
          >{compact ? done === "paste" ? <svg aria-hidden="true" viewBox="0 0 16 16" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M3.5 8.5l3 3 6-7" /></svg> : <svg aria-hidden="true" viewBox="0 0 16 16" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" strokeLinecap="round"><rect x="3" y="3" width="10" height="11.5" rx="1.5" /><path d="M6 3V2h4v1.5H6z" /><path d="M5.5 8h5M5.5 10.5h3.5" /></svg> : t("paste")}</button>
          </>}
        </div>

        {/* owner 2026-11-29: Restore and the other options under the name line, so the photo takes the card's full width */}
        <div className={compact ? "flex min-w-0 flex-col gap-1.5" : "contents"}>
        {/* owner 2026-11-29: no Merimen type line and no original file name on the card */}
        {edited && !readOnly && (
          <div className="flex min-h-6 items-center gap-2">
            {edited && (
              <button
                type="button"
                onClick={(e) => { e.stopPropagation(); a.restore(p.id); }}
                className={`inline-flex min-h-[44px] items-center gap-2 font-medium text-link underline decoration-transparent decoration-1 underline-offset-4 transition-colors hover:decoration-link ${compact ? "text-[12px] sm:min-h-[22px]" : "text-[13px] sm:min-h-[28px]"}`}
              ><svg aria-hidden="true" viewBox="0 0 16 16" className="h-3.5 w-3.5 shrink-0" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"><path d="M2.5 8a5.5 5.5 0 1 0 1.6-3.9" /><path d="M2.5 2.5v3h3" /></svg>{t("restore")}</button>
            )}
            {/* R3-U03: what the model suggested, next to the way back to it */}
            {edited && p.modelName && <span className="min-w-0 truncate text-[12.5px] text-mute" data-testid="was-name">{t("was", { name: p.modelName })}</span>}
          </div>
        )}

        {alts.length > 0 && !readOnly && (
          // owner 2026-11-29: a second line of options starts under the first option, not under the label
          <div className="flex flex-col gap-1.5 sm:flex-row sm:items-start sm:gap-2">
            <span className={`shrink-0 text-mute ${compact ? "text-[12px] sm:leading-[24px]" : "font-mono text-[11.5px] tracking-wide sm:leading-[30px]"}`}>{t("alts")}{compact ? " :" : ""}</span>
            <div className="flex min-w-0 flex-col gap-1.5 sm:flex-row sm:flex-wrap sm:items-center">
            {alts.map((alt, i) => (
              <button
                key={alt} type="button" data-alt={i}
                onClick={(e) => { e.stopPropagation(); a.pick(p.id, alt); }}
                className={`flex ${compact ? "min-h-[24px] whitespace-nowrap !px-2.5 py-0 text-[12px]" : "min-h-[40px] py-1.5 text-[13.5px]"} items-center gap-2 rounded-full border border-hair2 px-3 text-left leading-snug text-fg transition-colors duration-150 [overflow-wrap:anywhere] hover:border-fg active:translate-y-px ${compact ? "" : "sm:min-h-[34px]"} sm:px-3`}
              >
                {current && !compact && <kbd className="hidden rounded-full border border-hair px-1.5 font-mono text-[11px] text-mute lg:inline">{i + 1}</kbd>}
                {alt}
              </button>
            ))}
            </div>
          </div>
        )}
        </div>
      </div>
    </article>
  );
}

export const PhotoCard = memo(PhotoCardInner);
