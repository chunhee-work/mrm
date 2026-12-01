"use client";
// The browser half of the Cloudflare Turnstile check (plan #222, point 9). The server decides whether the check is on and
// hands the site key down (TurnstileProvider in the auth layout); with no key, nothing here does anything.
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { useT } from "@/components/lang-provider";
import { CAPTCHA_HEADER, widgetFailure, type TurnstileAction, type WidgetFailure } from "@/lib/turnstile-actions";
import type { Lang } from "@/lib/i18n";

type RenderOptions = Record<string, unknown>;
type TurnstileApi = { render: (el: HTMLElement, o: RenderOptions) => string; reset: (id: string) => void; remove: (id: string) => void };
declare global { interface Window { turnstile?: TurnstileApi } }

const SCRIPT = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
/** How long a press waits for the token while no checkbox is showing (a showing checkbox waits for the person). */
export const TOKEN_WAIT_MS = 8_000;
/** The longest a press waits while Cloudflare's checkbox shows (Turnstile's own interactive limit is shorter). */
export const ASK_WAIT_MS = 5 * 60_000;
/** Turnstile's own language codes (its published list): BM is Malay (Malaysia). */
export const WIDGET_LANG: Record<Lang, string> = { en: "en", zh: "zh-cn", ms: "ms-my" };

const Ctx = createContext<string | null>(null);
export function TurnstileProvider({ siteKey, children }: { siteKey: string | null; children: React.ReactNode }) {
  return <Ctx.Provider value={siteKey}>{children}</Ctx.Provider>;
}

// One script tag per tab: a second page reuses it. The tag watches itself for good: one that fails, at any time, is taken
// away so the next press adds a fresh one. A press waits at most TOKEN_WAIT_MS (a connection that hangs fires neither load
// nor error); a still-downloading tag stays, so a slow download that lands later is used instead of a second copy.
let tag: HTMLScriptElement | null = null;
let stalls = 0; // presses that timed out on the current tag: after two, it is taken away and the next press downloads again
let loading: Promise<TurnstileApi> | null = null;
function addTag(): HTMLScriptElement {
  const t = document.createElement("script");
  t.src = SCRIPT;
  t.async = true;
  const drop = () => { t.remove(); if (tag === t) { tag = null; stalls = 0; } };
  t.addEventListener("error", drop);
  t.addEventListener("load", () => { if (!window.turnstile) drop(); });
  document.head.appendChild(t);
  return t;
}
function loadScript(): Promise<TurnstileApi> {
  if (window.turnstile) return Promise.resolve(window.turnstile);
  if (loading) return loading;
  loading = new Promise<TurnstileApi>((resolve, reject) => {
    const t = (tag ??= addTag());
    const done = () => {
      clearTimeout(timer);
      t.removeEventListener("load", done);
      t.removeEventListener("error", done);
      loading = null;
      if (window.turnstile) { stalls = 0; resolve(window.turnstile); return; }
      if (timedOut && tag === t && ++stalls >= 2) { t.remove(); tag = null; stalls = 0; } // a download stuck that long is not coming
      reject(new Error("turnstile script"));
    };
    let timedOut = false;
    const timer = setTimeout(() => { timedOut = true; done(); }, TOKEN_WAIT_MS);
    t.addEventListener("load", done);
    t.addEventListener("error", done);
  });
  return loading;
}

/** What a press gets: the header to send (empty when the check is off), or why there is no token. */
export type TokenResult = { headers: Record<string, string> } | { fail: WidgetFailure };


/**
 * The widget for one form. `slot` goes above the submit button; `token()` is called on submit and `reset()` after the answer
 * (a token works once). `interactive`: Cloudflare is showing its checkbox (the slot then takes space).
 */
export function useTurnstile(action: TurnstileAction) {
  const siteKey = useContext(Ctx);
  const { lang } = useT();
  // the slot's element: the widget lives exactly as long as it (a form replaced by a "sent" screen takes its widget with it)
  const box = useRef<HTMLDivElement | null>(null);
  const [el, setEl] = useState<HTMLDivElement | null>(null);
  const setBox = useCallback((n: HTMLDivElement | null) => { box.current = n; setEl(n); }, []);
  const widget = useRef<string | null>(null);
  const token = useRef<string | null>(null);
  const failed = useRef<null | WidgetFailure>(null);
  const handed = useRef(false); // a token went out with a request: only then does reset() ask Cloudflare for a new one
  const asking = useRef(false); // a checkbox is showing: the press waits for the person, not the clock
  const wake = useRef<(() => void) | null>(null);
  const [interactive, setInteractive] = useState(false);
  const alive = useRef(true);
  const run = useRef(0); // which effect run is current: a render that resumes after a newer one started does nothing

  const notify = () => { const w = wake.current; wake.current = null; w?.(); };
  /** The widget stopped without a token: the waiting press ends, and the next press draws a new widget. */
  const giveUp = (why: WidgetFailure) => {
    failed.current = why;
    token.current = null;
    asking.current = false;
    setInteractive(false);
    const id = widget.current;
    widget.current = null;
    if (id) { try { window.turnstile?.remove(id); } catch { /* already gone */ } }
    notify();
  };

  const render = useCallback(async () => {
    if (!siteKey || !el || widget.current) return;
    const mine = run.current;
    failed.current = null;
    let ts: TurnstileApi;
    try { ts = await loadScript(); } catch {
      if (run.current === mine) { failed.current = "load"; notify(); }
      return;
    }
    if (!alive.current || run.current !== mine || box.current !== el || widget.current) { notify(); return; } // a newer run owns the widget: wake a waiting press so it looks again
    try {
      const id = ts.render(el, {
        sitekey: siteKey,
        action,
        theme: "light", // the auth pages are always light (auth-layout)
        size: "flexible",
        language: WIDGET_LANG[lang] ?? "auto",
        appearance: "interaction-only",
        "refresh-expired": "auto",
        callback: (t: string) => { token.current = t; notify(); },
        "expired-callback": () => { token.current = null; },
        "before-interactive-callback": () => { asking.current = true; setInteractive(true); },
        "after-interactive-callback": () => { asking.current = false; setInteractive(false); },
        "timeout-callback": () => giveUp("timeout"), // the checkbox was not answered in time
        "unsupported-callback": () => giveUp("browser"), // this browser cannot run the check: not a network block
        "error-callback": (code?: string) => {
          giveUp(widgetFailure(code));
          return true; // handled here: Cloudflare does not log it again
        },
      });
      // a callback can fail the widget before render() even returns its id: then it goes at once, and the next press redraws it
      if (failed.current) { try { ts.remove(id); } catch { /* already gone */ } } else widget.current = id;
    } catch {
      failed.current = "setup"; // render() itself refused our options (a key or parameter of ours, not the visitor's network)
      notify();
    }
  }, [siteKey, action, lang, el]);

  useEffect(() => {
    alive.current = true;
    run.current++;
    void render();
    return () => {
      alive.current = false;
      // the widget goes; whatever it was doing goes with it (a press still waiting counts the clock again, never forever)
      asking.current = false;
      token.current = null;
      setInteractive(false);
      notify();
      const id = widget.current;
      widget.current = null;
      if (id) { try { window.turnstile?.remove(id); } catch { /* already gone */ } }
    };
  }, [render]);

  /** The token for one request. A failed widget is loaded again on this press (never by itself). */
  const getToken = useCallback(async (): Promise<TokenResult> => {
    if (!siteKey) return { headers: {} };
    if (failed.current || !widget.current) await render(); // the script has its own TOKEN_WAIT_MS; then the token gets its own
    let waited = 0;
    let asked = 0;
    while (!token.current) {
      if (failed.current) return { fail: failed.current };
      if (waited >= TOKEN_WAIT_MS || asked >= ASK_WAIT_MS) return { fail: "timeout" };
      await new Promise<void>((r) => { wake.current = r; setTimeout(() => { if (wake.current === r) wake.current = null; r(); }, 250); });
      if (asking.current) { asked += 250; waited = 0; } else waited += 250; // after the checkbox, the token gets a fresh 8 s
    }
    handed.current = true;
    return { headers: { [CAPTCHA_HEADER]: token.current } };
  }, [siteKey, render]);

  /**
   * After every answer: a token that went out is used up, so Cloudflare makes a new one. A press that got no token leaves a
   * still-working challenge alone (restarting it would make a slow one never finish); a failed widget is redrawn on the next press.
   */
  const reset = useCallback(() => {
    if (!handed.current) return;
    handed.current = false;
    token.current = null;
    if (widget.current) { try { window.turnstile?.reset(widget.current); } catch { /* re-rendered on the next press */ } }
  }, []);

  const slot = siteKey ? <div ref={setBox} className={interactive ? "mb-4 flex justify-center" : undefined} /> : null;
  return { on: !!siteKey, slot, getToken, reset };
}
