"use client";
import { useEffect, useRef, useState } from "react";

const W = 300;

/** A small (i) in a row: pointing at it (or tapping it on a phone) shows the sentence; the row itself does not open.
 *  The sentence is placed on the screen itself (fixed), so the scrolling list box never cuts it off. */
export function InfoTip({ text, tone = "warn" }: { text: string; tone?: "warn" | "act" | "info" }) {
  const btn = useRef<HTMLButtonElement>(null);
  const [pos, setPos] = useState<{ left: number; top?: number; bottom?: number; width: number } | null>(null);
  const show = () => {
    const r = btn.current?.getBoundingClientRect();
    if (!r) return;
    const vw = window.innerWidth, vh = window.innerHeight;
    const width = Math.min(W, vw - 24);
    const left = Math.max(12, Math.min(r.left + r.width / 2 - width / 2, vw - width - 12));
    setPos(vh - r.bottom > 160 ? { left, top: r.bottom + 6, width } : { left, bottom: vh - r.top + 6, width });
  };
  const pinned = useRef(false);
  const hide = () => { pinned.current = false; setPos(null); };
  // A fixed sentence would float away from its (i) when the page or the list scrolls: close it instead.
  useEffect(() => {
    if (!pos) return;
    window.addEventListener("scroll", hide, true);
    window.addEventListener("resize", hide);
    return () => { window.removeEventListener("scroll", hide, true); window.removeEventListener("resize", hide); };
  }, [pos]);
  const ring = tone === "act" ? "bg-[#fdecea] text-[#c22a21]" : tone === "info" ? "bg-hair text-mute" : "bg-ambertint text-amber";
  return (
    <span className="relative inline-flex" onMouseEnter={show} onMouseLeave={() => { if (!pinned.current) setPos(null); }}>
      <button ref={btn} type="button" aria-label={text} aria-expanded={pos !== null}
        onClick={(e) => { e.preventDefault(); e.stopPropagation(); if (pinned.current) hide(); else { pinned.current = true; show(); } }}
        onBlur={hide}
        className={`flex h-[22px] w-[22px] items-center justify-center rounded-full font-serif text-[13px] font-bold italic leading-none ${ring} focus-visible:outline focus-visible:outline-2 focus-visible:outline-ice`}>i</button>
      {pos ? (
        <span role="tooltip" style={{ position: "fixed", left: pos.left, top: pos.top, bottom: pos.bottom, width: pos.width }}
          className="menu z-50 rounded-[14px] bg-panel p-3 text-left text-[13px] font-medium leading-snug text-fg shadow-lg ring-1 ring-hair">{text}</span>
      ) : null}
    </span>
  );
}
