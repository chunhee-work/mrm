"use client";
import { setLangCookie } from "@/lib/lang-cookie";
import { useEffect, useId, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { LANGS, LANG_LABEL, type Lang } from "@/lib/i18n";
import { useT } from "./lang-provider";

const SHORT: Record<Lang, string> = { en: "EN", zh: "中文", ms: "BM" };

/** A small globe and the language's short name, no box; its menu holds the three languages. Keeps the existing `lang` cookie mechanism. */
export default function LangSwitch() {
  const { lang, t } = useT();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const btn = useRef<HTMLButtonElement>(null);
  const menuId = useId();

  useEffect(() => {
    if (!open) return;
    const away = (e: PointerEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); btn.current?.focus(); } };
    document.addEventListener("pointerdown", away);
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("pointerdown", away); document.removeEventListener("keydown", key); };
  }, [open]);

  function pick(l: Lang) {
    setLangCookie(l);
    setOpen(false);
    btn.current?.focus(); // the row that had the keyboard is gone
    router.refresh();
  }

  return (
    <div
      ref={box}
      // at the end of a bar the word itself lines up with the margin, not the empty edge of the target
      className="relative flex h-11 items-center last:-mr-3"
      onBlur={(e) => { if (e.relatedTarget && !box.current?.contains(e.relatedTarget)) setOpen(false); }}
    >
      <button
        ref={btn}
        type="button"
        // the short name is in it too: someone who steers by voice says what they see
        aria-label={`${t("lang.label")}: ${SHORT[lang] === LANG_LABEL[lang] ? "" : `${SHORT[lang]}, `}${LANG_LABEL[lang]}`}
        aria-haspopup="true"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        onClick={() => setOpen((v) => !v)}
        className="flex h-11 min-w-11 items-center justify-center gap-1.5 px-3 text-[12px] tracking-[-0.01em] text-fg/80 transition-colors duration-200 hover:text-fg focus-visible:rounded-2xl focus-visible:-outline-offset-8"
      >
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
          <circle cx="12" cy="12" r="10" />
          <ellipse cx="12" cy="12" rx="4.4" ry="10" />
          <path d="M2 12h20" />
        </svg>
        <span lang={lang === "zh" ? "zh-CN" : lang}>{SHORT[lang]}</span>
      </button>
      {open && (
        <ul id={menuId} role="group" aria-label={t("lang.label")} className="absolute right-0 top-full z-50 mt-2 min-w-[176px] overflow-hidden rounded-[18px] bg-[var(--bar-open)] py-1.5 text-fg ring-1 ring-hairsoft">
          {LANGS.map((l) => (
            <li key={l}>
              <button
                type="button"
                lang={l === "zh" ? "zh-CN" : l}
                aria-pressed={l === lang}
                onClick={() => pick(l)}
                className="flex min-h-11 w-full items-center justify-between gap-6 px-4 text-left text-[14px] tracking-[-0.016em] transition-colors duration-150 hover:bg-fg/5 focus-visible:rounded-xl focus-visible:-outline-offset-2"
              >
                {LANG_LABEL[l]}
                {l === lang && <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M1.5 6.6l3 3 6-7" /></svg>}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
