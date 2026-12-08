"use client";
import { useState } from "react";

/** A small (i) in a row: pointing at it (or tapping it on a phone) shows the sentence; the row itself does not open. */
export function InfoTip({ text, tone = "warn" }: { text: string; tone?: "warn" | "act" }) {
  const [open, setOpen] = useState(false);
  const ring = tone === "act" ? "bg-[#fdecea] text-[#c22a21]" : "bg-ambertint text-amber";
  return (
    <span className="group/tip relative inline-flex" onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}>
      <button type="button" aria-label={text} aria-expanded={open}
        onClick={(e) => { e.preventDefault(); e.stopPropagation(); setOpen((v) => !v); }}
        onBlur={() => setOpen(false)}
        className={`flex h-[22px] w-[22px] items-center justify-center rounded-full font-serif text-[13px] font-bold italic leading-none ${ring} focus-visible:outline focus-visible:outline-2 focus-visible:outline-ice`}>i</button>
      {open ? (
        <span role="tooltip" className="menu absolute left-1/2 top-7 z-30 w-[min(300px,78vw)] -translate-x-1/2 rounded-[14px] bg-panel p-3 text-left text-[13px] font-medium leading-snug text-fg shadow-lg ring-1 ring-hair">{text}</span>
      ) : null}
    </span>
  );
}
