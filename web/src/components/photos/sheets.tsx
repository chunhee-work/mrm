"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { Cross, Plus, Tick } from "@/components/app/marks";
import { canonName, inList, PART_NAMES } from "@/lib/photos/rules";
import type { Extra } from "@/lib/photos/desk-rules";
import type { PT } from "@/lib/photos/strings";

const Kbd = ({ children }: { children: React.ReactNode }) => (
  <kbd className="inline-flex h-[22px] min-w-[22px] items-center justify-center rounded-full border border-hair bg-panel2 px-1.5 font-mono text-[11.5px] text-fg">{children}</kbd>
);

/** A dialog over the desk. `place` = where it sits: top (palette), bottom (phone sheet) or centre. Escape and a press on the dark area close it. */
function Sheet({ label, place, onClose, children }: { label: string; place: "top" | "bottom" | "center"; onClose: () => void; children: React.ReactNode }) {
  const box = useRef<HTMLDivElement>(null);
  // R3-B05: onClose is a new function on every render of the desk. In the effect's dependencies it re-ran the cleanup (which gives the focus back
  // to the page) each time a part was added, so the palette lost its cursor. Held in a ref, the effect runs once.
  const closeRef = useRef(onClose); closeRef.current = onClose;
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.stopPropagation(); closeRef.current(); return; }
      if (e.key !== "Tab" || !box.current) return;
      const f = box.current.querySelectorAll<HTMLElement>("button:not([disabled]), input, [tabindex='0']");
      if (!f.length) return;
      const first = f[0], last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    };
    window.addEventListener("keydown", onKey, true);
    return () => { window.removeEventListener("keydown", onKey, true); before?.focus?.({ preventScroll: true }); };
  }, []);
  const pos = place === "top" ? "items-start justify-center px-3 pt-[10vh]" : place === "bottom" ? "items-end justify-center sm:items-center sm:px-4" : "items-center justify-center px-3";
  return (
    <div className={`fixed inset-0 z-50 flex bg-black/40 ${pos}`} onPointerDown={(e) => { if (e.target === e.currentTarget) closeRef.current(); }}>
      <div
        ref={box} role="dialog" aria-modal="true" aria-label={label}
        className={`relative flex max-h-[80dvh] w-full flex-col overflow-hidden bg-panel ring-1 ring-hairsoft shadow-[0_12px_32px_-12px_rgba(0,0,0,0.12)] motion-safe:animate-[deskrise_0.18s_ease-out] ${place === "bottom" ? "max-w-[520px] rounded-t-[20px] pb-[env(safe-area-inset-bottom)] sm:rounded-[20px]" : "max-w-[560px] rounded-[20px]"}`}
      >
        <span className="scan-edge" aria-hidden="true" />
        {children}
      </div>
    </div>
  );
}

// ───────────── parts with no photo: the Space palette ─────────────
export function Palette({ extras, photoNames, onAdd, onRemove, onClose, t }: {
  extras: Extra[]; photoNames: Set<string>; onAdd: (name: string) => void | Promise<void>; onRemove: (e: Extra) => void; onClose: () => void; t: PT;
}) {
  const [q, setQ] = useState("");
  const [at, setAt] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const have = useMemo(() => new Set(extras.map((e) => e.name.toLowerCase())), [extras]);

  const rows = useMemo(() => {
    const words = q.toLowerCase().split(/\s+/).filter(Boolean);
    if (!words.length) return [] as { name: string; custom: boolean }[];
    const hit = PART_NAMES.filter((n) => { const l = n.toLowerCase(); return words.every((w) => l.includes(w)); });
    const first = words[0];
    hit.sort((a, b) => Number(!a.toLowerCase().startsWith(first)) - Number(!b.toLowerCase().startsWith(first)) || a.length - b.length);
    const out = hit.slice(0, 40).map((name) => ({ name, custom: false }));
    const typed = canonName(q);
    if (typed && !inList(typed)) out.push({ name: typed, custom: true });
    return out;
  }, [q]);

  useEffect(() => { setAt(0); }, [q]);
  useEffect(() => { input.current?.focus(); }, []);
  useEffect(() => { list.current?.querySelector<HTMLElement>(`[data-i="${at}"]`)?.scrollIntoView({ block: "nearest" }); }, [at]);

  // the cursor goes back to the box at once and again when the save returns (R3-B05)
  const add = (name: string) => {
    // the box is cleared on screen BEFORE the add starts: onAdd does work on the busy desk, and with the clear only queued the old
    // text stayed in the box until that work was done (owner 2026-12-11: "when I chose an item the search text did not reset")
    flushSync(() => setQ(""));
    if (input.current) input.current.value = "";
    input.current?.focus();
    if (have.has(name.toLowerCase())) return;
    // one task later, so the cleared box has been painted before the add runs
    setTimeout(() => { void Promise.resolve(onAdd(name)).finally(() => input.current?.focus()); }, 0);
  };

  return (
    <Sheet label={t("pal.title")} place="top" onClose={onClose}>
      <div className="flex items-center gap-3 border-b border-hair px-5">
        <Plus className="shrink-0 text-ice" />
        <input
          ref={input} value={q} onChange={(e) => setQ(e.target.value)}
          role="combobox" aria-expanded={rows.length > 0} aria-controls="desk-pal-list" aria-autocomplete="list"
          aria-activedescendant={rows.length ? `desk-pal-${at}` : undefined}
          aria-label={t("pal.title")} placeholder={t("pal.placeholder")} maxLength={120}
          autoComplete="off" autoCapitalize="off" spellCheck={false} enterKeyHint="done"
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") { e.preventDefault(); setAt((v) => Math.min(rows.length - 1, v + 1)); }
            else if (e.key === "ArrowUp") { e.preventDefault(); setAt((v) => Math.max(0, v - 1)); }
            else if (e.key === "Enter") { e.preventDefault(); if (rows[at]) add(rows[at].name); }
          }}
          className="h-[52px] min-w-0 flex-1 bg-transparent text-[16px] text-fg outline-none placeholder:text-mute/60"
        />
        <button type="button" onClick={onClose} aria-label={t("close")} className="-mr-2 flex h-11 w-11 shrink-0 items-center justify-center rounded-full text-mute transition-colors hover:bg-panel2 hover:text-fg"><Cross /></button>
      </div>

      <div ref={list} id="desk-pal-list" role="listbox" aria-label={t("pal.title")} className="app-scroll h-[min(42dvh,340px)] overflow-y-auto overscroll-contain p-2">
        {rows.length === 0 && (
          <p className="px-2.5 py-3 text-[14px] text-mute">{q.trim() ? t("pal.none") : t("pal.stays")}</p>
        )}
        {rows.map((r, i) => {
          const added = have.has(r.name.toLowerCase());
          const onPhoto = photoNames.has(r.name);
          return (
            <button
              key={r.custom ? `c:${r.name}` : r.name} id={`desk-pal-${i}`} data-i={i} type="button" role="option" aria-selected={i === at}
              onPointerMove={() => { if (at !== i) setAt(i); }}
              onClick={() => add(r.name)}
              className={`flex min-h-[44px] w-full items-center justify-between gap-3 rounded-[12px] px-3 py-2 text-left text-[15px] leading-snug ${i === at ? "bg-icetint text-ice" : "text-fg"}`}
            >
              <span className="min-w-0 [overflow-wrap:anywhere]">{r.custom ? t("pal.custom", { name: r.name }) : r.name}</span>
              {added ? <span className="flex shrink-0 items-center gap-1.5 font-mono text-[11.5px] text-go"><Tick className="h-3.5 w-3.5" />{t("pal.added")}</span>
                : onPhoto ? <span className="shrink-0 font-mono text-[11.5px] text-amber">{t("pal.onPhoto")}</span> : null}
            </button>
          );
        })}
      </div>

      {extras.length > 0 && (
        <div className="app-scroll flex max-h-[84px] flex-wrap gap-1.5 overflow-y-auto border-t border-hair px-5 py-3">
          {extras.map((e) => <ExtraChip key={e.id} e={e} onRemove={onRemove} t={t} />)}
        </div>
      )}
      <div className="hidden items-center gap-4 border-t border-hair px-5 py-3 text-[12.5px] text-mute sm:flex">
        <span className="flex items-center gap-1.5"><Kbd>↑</Kbd><Kbd>↓</Kbd>{t("pal.hint.move")}</span>
        <span className="flex items-center gap-1.5"><Kbd>Enter</Kbd>{t("pal.hint.add")}</span>
        <span className="flex items-center gap-1.5"><Kbd>Esc</Kbd>{t("pal.hint.close")}</span>
      </div>
    </Sheet>
  );
}

export function ExtraChip({ e, onRemove, t }: { e: Extra; onRemove: (e: Extra) => void; t: PT }) {
  return (
    <span className="inline-flex h-8 shrink-0 items-center rounded-full bg-panel2 pl-3.5 text-[13px] font-medium text-fg">
      <span className="max-w-[220px] truncate">{e.name}</span>
      <button type="button" aria-label={t("removePart", { name: e.name })} onClick={() => onRemove(e)} className="flex h-8 w-8 items-center justify-center rounded-full text-mute transition-colors hover:text-amber">
        <Cross className="h-3 w-3" />
      </button>
    </span>
  );
}

// ───────────── move a photo (touch, and the keyboard way to reorder) ─────────────
export function MoveSheet({ n, total, name, src, onMove, onClose, t }: {
  n: number; total: number; name: string | null; src: string; onMove: (to: number) => void; onClose: () => void; t: PT;
}) {
  const [to, setTo] = useState(String(n));
  const target = Math.min(total, Math.max(1, Math.round(Number(to)) || n));
  const step = "flex h-12 items-center justify-center rounded-full border border-hair2 text-[15px] font-medium text-fg transition-colors hover:border-fg active:translate-y-px disabled:cursor-not-allowed disabled:opacity-40";
  return (
    <Sheet label={t("mv.title")} place="bottom" onClose={onClose}>
      <div className="flex items-center gap-3 border-b border-hair px-5 py-3">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={src} alt="" className="h-[54px] w-[72px] shrink-0 rounded-[10px] object-cover" />
        <div className="min-w-0 flex-1">
          <p className="font-mono text-[12px] text-mute">{n}/{total}</p>
          <p className="font-display text-[15px] font-semibold leading-snug tracking-tight [overflow-wrap:anywhere]">{name ?? t("nameNeeded")}</p>
        </div>
        <button type="button" onClick={onClose} aria-label={t("close")} className="-mr-1 flex h-11 w-11 shrink-0 items-center justify-center rounded-full text-mute hover:bg-panel2 hover:text-fg"><Cross /></button>
      </div>
      <div className="app-scroll grid gap-3 overflow-y-auto p-5">
        <form className="grid grid-cols-[minmax(0,1fr)_auto] items-end gap-2" onSubmit={(e) => { e.preventDefault(); onMove(target - 1); }}>
          <label className="grid gap-1.5 text-[13px] font-semibold text-fg">
            {t("mv.to")}
            <input
              value={to} onChange={(e) => setTo(e.target.value.replace(/[^0-9]/g, "").slice(0, 3))}
              inputMode="numeric" pattern="[0-9]*" autoComplete="off" onFocus={(e) => e.target.select()}
              className="h-12 w-full rounded-[12px] border border-hair2 bg-panel px-3.5 font-mono text-[18px] text-fg outline-none focus:border-ice focus:ring-2 focus:ring-ice/20"
            />
          </label>
          <button type="submit" disabled={target === n} className="btn-primary !px-5 disabled:cursor-not-allowed disabled:opacity-50">{t("mv.go")}</button>
        </form>
        <div className="grid grid-cols-2 gap-2">
          <button type="button" className={step} disabled={n <= 1} onClick={() => onMove(n - 2)}>{t("mv.up")}</button>
          <button type="button" className={step} disabled={n >= total} onClick={() => onMove(n)}>{t("mv.down")}</button>
          <button type="button" className={step} disabled={n <= 1} onClick={() => onMove(0)}>{t("mv.first")}</button>
          <button type="button" className={step} disabled={n >= total} onClick={() => onMove(total - 1)}>{t("mv.last")}</button>
        </div>
      </div>
    </Sheet>
  );
}

// ───────────── shortcuts and legend ─────────────
export function HelpSheet({ onClose, t }: { onClose: () => void; t: PT }) {
  const keys: [React.ReactNode, string][] = [
    [<><Kbd>K</Kbd><Kbd>↓</Kbd></>, t("h.next")],
    [<><Kbd>J</Kbd><Kbd>↑</Kbd></>, t("h.prev")],
    [<><Kbd>1</Kbd><Kbd>2</Kbd><Kbd>3</Kbd></>, t("h.alt")],
    [<Kbd>E</Kbd>, t("h.edit")],
    [<Kbd>C</Kbd>, t("h.copy")],
    [<Kbd>V</Kbd>, t("h.paste")],
    [<><Kbd>Enter</Kbd><Kbd>Enter</Kbd></>, t("h.done")],
    [<><Kbd>⌘Z</Kbd><Kbd>Ctrl Z</Kbd></>, t("h.undo")],
    [<><Kbd>←</Kbd><Kbd>→</Kbd></>, t("h.case")],
    [<Kbd>A</Kbd>, t("h.part")],
    [<Kbd>?</Kbd>, t("h.help")],
  ];
  const mark = "inline-flex h-6 items-center rounded-full px-2.5 font-mono text-[11.5px] font-semibold";
  return (
    <Sheet label={t("help")} place="center" onClose={onClose}>
      <div className="flex items-center justify-between border-b border-hair py-1.5 pl-5 pr-2">
        <h2 className="display-3 text-[17px] tracking-tight">{t("help")}</h2>
        <button type="button" onClick={onClose} aria-label={t("close")} className="flex h-11 w-11 items-center justify-center rounded-full text-mute hover:bg-panel2 hover:text-fg"><Cross /></button>
      </div>
      <div className="app-scroll overflow-y-auto">
        <dl className="hidden px-5 py-2 lg:block">
          {keys.map(([k, label], i) => (
            <div key={i} className="flex items-center justify-between gap-4 border-b border-hairsoft py-2 last:border-0">
              <dt className="text-[14.5px] text-fg">{label}</dt>
              <dd className="flex shrink-0 gap-1">{k}</dd>
            </div>
          ))}
        </dl>
        <div className="border-t border-hair px-5 py-4">
          <h3 className="mb-2.5 font-mono text-[11.5px] uppercase tracking-wider text-mute">{t("legend")}</h3>
          <ul className="grid gap-2 text-[14px] text-fg">
            <li className="flex items-center gap-3"><span className={`${mark} bg-bay text-go`}>96%</span>{t("lg.sure")}</li>
            <li className="flex items-center gap-3"><span className={`${mark} bg-amber text-onice`}>72%</span>{t("lg.low")}</li>
            <li className="flex items-center gap-3"><span className={`${mark} border border-ice/70 uppercase text-ice`}>{t("fixed")}</span>{t("lg.fixed")}</li>
            <li className="flex items-center gap-3"><span className={`${mark} bg-ice text-onice`}>{t("edited")}</span>{t("lg.edited")}</li>
          </ul>
        </div>
      </div>
    </Sheet>
  );
}

// ───────────── a photo full size, over the window (owner 2026-12-11) ─────────────
export type ViewItem = { id: number; n: number; name: string | null; src: string };

/** Full-size photo over the Name photos window: × / Esc / a press on the dark area close it, ← → (or the side buttons) go to the photo before / after. */
export function PhotoViewer({ items, id, total, onGo, onClose, t }: {
  items: ViewItem[]; id: number; total: number; onGo: (id: number) => void; onClose: () => void; t: PT;
}) {
  const at = items.findIndex((x) => x.id === id);
  const cur = items[at < 0 ? 0 : at];
  const ref = useRef({ at, items, onGo, onClose }); ref.current = { at, items, onGo, onClose };
  const [loaded, setLoaded] = useState(false);
  useEffect(() => { setLoaded(false); }, [cur?.id]);
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    const onKey = (e: KeyboardEvent) => {
      const r = ref.current;
      const go = (d: number) => { const nx = r.items[r.at + d]; if (nx) r.onGo(nx.id); };
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); r.onClose(); }
      else if (e.key === "ArrowLeft" || e.key === "ArrowUp") { e.preventDefault(); e.stopPropagation(); go(-1); }
      else if (e.key === "ArrowRight" || e.key === "ArrowDown") { e.preventDefault(); e.stopPropagation(); go(1); }
      else if (e.key === "Tab") e.preventDefault();
      else if (!e.metaKey && !e.ctrlKey && !e.altKey) e.stopPropagation();
    };
    window.addEventListener("keydown", onKey, true);
    return () => { window.removeEventListener("keydown", onKey, true); before?.focus?.({ preventScroll: true }); };
  }, []);
  if (!cur) return null;
  const nav = "absolute top-1/2 z-[1] grid h-12 w-12 -translate-y-1/2 place-items-center rounded-full bg-black/55 text-white backdrop-blur-sm transition-colors hover:bg-black/75 disabled:hidden";
  return (
    <div
      className="fixed inset-0 z-[70] flex flex-col bg-black/85" role="dialog" aria-modal="true" aria-label={t("viewFull", { n: cur.n })} data-testid="photo-viewer"
      onPointerDown={(e) => { if (e.target === e.currentTarget) onClose(); }}
    >
      <div className="flex shrink-0 items-center gap-3 px-4 py-3 text-white" onPointerDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
        <span className="font-mono text-[13px] font-semibold">{cur.n}<span className="text-white/60">/{total}</span></span>
        <span className="min-w-0 flex-1 truncate text-[15px] font-semibold" data-testid="viewer-name">{cur.name ?? t("noName")}</span>
        <button type="button" autoFocus onClick={onClose} aria-label={t("close")} className="grid h-11 w-11 shrink-0 place-items-center rounded-full text-white hover:bg-white/15"><Cross /></button>
      </div>
      <div className="relative flex min-h-0 flex-1 items-center justify-center px-2 pb-[max(12px,env(safe-area-inset-bottom))] sm:px-14" onPointerDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img key={cur.id} src={cur.src} alt={t("photoAlt", { n: cur.n, name: cur.name ?? t("noName") })} onLoad={() => setLoaded(true)} draggable={false}
          className={`max-h-full max-w-full select-none rounded-[8px] object-contain transition-opacity duration-150 ${loaded ? "opacity-100" : "opacity-0"}`} data-testid="viewer-img" />
        {!loaded && <span className="absolute text-[13px] text-white/70" aria-hidden="true">…</span>}
        <button type="button" disabled={at <= 0} onClick={() => onGo(items[at - 1].id)} aria-label={t("viewPrev")} className={`${nav} left-2 sm:left-3`}><svg aria-hidden="true" viewBox="0 0 16 16" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M10 3L5 8l5 5" /></svg></button>
        <button type="button" disabled={at >= items.length - 1} onClick={() => onGo(items[at + 1].id)} aria-label={t("viewNext")} className={`${nav} right-2 sm:right-3`}><svg aria-hidden="true" viewBox="0 0 16 16" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M6 3l5 5-5 5" /></svg></button>
      </div>
    </div>
  );
}
