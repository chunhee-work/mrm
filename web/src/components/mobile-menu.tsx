"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";

type Item = { href: string; label: string };

/** The public pages' menu on a narrow screen: one flat sheet under the bar, as wide as the window. `inner`: the bar's own margin class. */
export default function MobileMenu({ label, items, inner }: { label: string; items: Item[]; inner: string }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const btn = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); btn.current?.focus(); } };
    const onDown = (e: PointerEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    window.addEventListener("keydown", onKey);
    window.addEventListener("pointerdown", onDown);
    return () => { window.removeEventListener("keydown", onKey); window.removeEventListener("pointerdown", onDown); };
  }, [open]);
  return (
    <div
      ref={ref}
      className="lg:hidden"
      // the keyboard has moved on past the last link: the sheet would only be in the way
      onBlur={(e) => { if (e.relatedTarget && !ref.current?.contains(e.relatedTarget)) setOpen(false); }}
    >
      <button
        ref={btn}
        type="button"
        aria-label={label}
        aria-expanded={open}
        aria-controls="mobile-menu"
        onClick={() => setOpen((v) => !v)}
        className="-mr-[13px] flex h-11 w-11 items-center justify-center focus-visible:rounded-xl focus-visible:-outline-offset-4"
      >
        <svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" aria-hidden="true">
          {open ? <path d="M3.5 3.5l11 11M14.5 3.5l-11 11" /> : <path d="M1.5 6h15M1.5 12h15" />}
        </svg>
      </button>
      {open && (
        <div id="mobile-menu" className="absolute inset-x-0 top-full max-h-[calc(100dvh-44px)] overflow-y-auto bg-[var(--bar-open)]">
          <ul className={`${inner} pb-5 pt-1`}>
            {items.map((it) => (
              <li key={it.href} className="border-b border-hair last:border-0">
                <Link href={it.href} onClick={() => setOpen(false)} className="font-display flex h-12 items-center text-[17px] font-semibold focus-visible:-outline-offset-2">
                  {it.label}
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
