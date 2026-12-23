"use client";
import { useEffect, useState, type ReactNode } from "react";

/**
 * The bar every public page has at the top. On the landing page (`overlay`) it lies over the dark 3D stage, and turns light once
 * the light part of the page has slid under it. The other pages are light from the top: there is nothing to watch.
 */
export default function NavBar({ overlay, children }: { overlay: boolean; children: ReactNode }) {
  const [light, setLight] = useState(false);

  useEffect(() => {
    if (!overlay || !("IntersectionObserver" in window)) return;
    const under = new Set<Element>();
    // only the thin strip at the top of the window counts: that is where the bar is
    const io = new IntersectionObserver((es) => {
      for (const e of es) if (e.isIntersecting) under.add(e.target); else under.delete(e.target);
      setLight(under.size > 0);
    }, { rootMargin: "0px 0px -97% 0px" });
    document.querySelectorAll("[data-light-part]").forEach((el) => io.observe(el));
    return () => io.disconnect();
  }, [overlay]);

  // the canvas behind the page and a phone's own bars follow, so no dark edge shows round a light page
  useEffect(() => {
    if (!light) return;
    const root = document.documentElement;
    const tint = document.querySelector('meta[name="theme-color"]');
    const was = tint?.getAttribute("content");
    root.classList.add("on-light");
    tint?.setAttribute("content", "#f5f5f7");
    return () => { root.classList.remove("on-light"); if (was) tint?.setAttribute("content", was); };
  }, [light]);

  return (
    <header
      className={`${overlay ? "fixed inset-x-0" : "sticky"} ${light ? "light-part" : ""} top-0 z-40 bg-[var(--bar)] text-fg backdrop-blur-[20px] backdrop-saturate-[1.8] transition-colors duration-200 after:pointer-events-none after:absolute after:inset-x-0 after:top-full after:h-px after:bg-[var(--bar-edge)] after:content-[''] has-[#mobile-menu]:bg-[var(--bar-open)]`}
    >
      {children}
    </header>
  );
}
