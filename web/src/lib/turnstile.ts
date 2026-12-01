// The server half of the Cloudflare Turnstile check on sign-up, log-in and forgot-password (plan #222). Called first thing in
// the auth server's `hooks.before` (auth.ts). Better Auth's per-address limiter (rate-limit.ts, in the database) has already
// run by then, so a flood is cut before any call to Cloudflare. Everything here sits behind `turnstileState`: when it is off,
// the gate returns at once and the auth server behaves exactly as without it.
import { AsyncLocalStorage } from "node:async_hooks";
import { turnstileState } from "../../turnstile-guard.mjs";
import { CAPTCHA_HEADER, TURNSTILE_ACTIONS, isTurnstilePath, type TurnstileAction } from "./turnstile-actions";
import { SMOKE_EMAIL, parseEmailList } from "./admin/config";
import { addressOf, counterId, giveBack, hit, hitOrAllow } from "./rate-limit";
import { sendEmail } from "./email";

export const VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify";
export const VERIFY_TIMEOUT_MS = 5_000;
export const MAX_TOKEN = 2048;
/** Log-in without the check while Cloudflare cannot be reached: at most this many per client address, and for everyone together. */
export const DOWN_PER_ADDRESS = { max: 5, windowMs: 10 * 60_000 };
/** 60 ≈ 2.3 × the busiest 10 minutes of new sessions in Nov 2026 (26; Neon `session` table). DECISIONS.md "Turnstile". */
export const DOWN_ALL = { max: 60, windowMs: 10 * 60_000 };
const DOWN_MEMORY_MS = 30_000;

/** The page and the auth server both ask this: the site key when the check is on, else null. */
export const turnstileSiteKey = (env: Record<string, string | undefined> = process.env) => turnstileState(env).siteKey;

// A server-side call the auth server makes to itself (onExistingUserSignUp asks for a reset email with the sign-up's headers,
// whose token the sign-up already used up). Only code can set this marker, and only around that one nested call.
const internal = new AsyncLocalStorage<true>();
export const internalAuthCall = <T>(fn: () => Promise<T>): Promise<T> => internal.run(true, fn);
export const isInternalAuthCall = () => internal.getStore() === true;

type Outcome = "pass" | "fail" | "down" | "config" | "limited";

// "Cloudflare cannot be reached", remembered per server instance after 2 failures in a row, for 30 s; after that the next
// request asks again (the probe). Only a speed-up: whether a request is let in is decided by the shared budgets below.
const outage = { fails: 0, until: 0 };
export function forgetOutage() { outage.fails = 0; outage.until = 0; }

const hostList = (raw: string | undefined) => (raw ?? "").split(",").map((h) => h.trim().toLowerCase()).filter(Boolean);

/** Cloudflare's error codes that are the token's own fault (a visitor's or a bot's), never our setup. */
const TOKEN_FAULTS = ["missing-input-response", "invalid-input-response", "timeout-or-duplicate"];

function noAnswer(now: () => number): Outcome {
  outage.fails++;
  if (outage.fails >= 2) outage.until = now() + DOWN_MEMORY_MS;
  return "down";
}

/** Asks Cloudflare once (never retried: a token can be redeemed only once). */
export async function siteverify(
  token: string, action: TurnstileAction, secret: string, test: boolean,
  env: Record<string, string | undefined>, fetchImpl: typeof fetch = fetch, now: () => number = Date.now,
): Promise<Outcome> {
  if (outage.until > now()) return "down";
  // a stand-in address, for local runs only (never on Vercel: previews and production always ask Cloudflare)
  const url = !env.VERCEL_ENV?.trim() && env.TURNSTILE_VERIFY_URL?.trim() ? env.TURNSTILE_VERIFY_URL.trim() : VERIFY_URL;
  // "Cannot be reached" (log-in may go on within its budgets): no answer, a timeout, a 5xx, a 408, or a 2xx without a
  // readable body. A 429 is "limited": everything is refused, log-in too. Any other 4xx never opens log-in: a token's own fault is a failed check, anything else a configuration
  // error (500, owner alerted). A 200 decides by its codes the same way.
  let data: Record<string, unknown> | null = null;
  try {
    const r = await fetchImpl(url, {
      method: "POST",
      headers: { "content-type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({ secret, response: token }), // no remoteip: we do not send the visitor's address
      signal: AbortSignal.timeout(VERIFY_TIMEOUT_MS),
    });
    // Cloudflare is up but limiting us: refused, never let through (junk tokens must not switch the check off); an answer, so it breaks a run of misses
    if (r.status === 429) { outage.fails = 0; return "limited"; }
    if (r.status >= 500 || r.status === 408) throw new Error(`siteverify ${r.status}`);
    if (r.ok) {
      const j: unknown = await r.json();
      if (!j || typeof j !== "object") throw new Error("siteverify body");
      data = j as Record<string, unknown>;
    } else {
      // any other 4xx (Cloudflare answers a bad secret with 400): only a token's own fault is a failed check; anything
      // else (a bad secret, a malformed call, an edge's error page) is ours to fix
      outage.fails = 0; // an answer: it breaks a run of misses
      const j: unknown = await r.json().catch(() => null);
      const codes = j && typeof j === "object" && Array.isArray((j as Record<string, unknown>)["error-codes"]) ? (j as { "error-codes": unknown[] })["error-codes"] : [];
      return codes.length && codes.every((c) => TOKEN_FAULTS.includes(String(c))) ? "fail" : "config";
    }
  } catch {
    return noAnswer(now);
  }
  const codes = Array.isArray(data["error-codes"]) ? data["error-codes"] : [];
  // Cloudflare answered but could not check the token itself: the same as not reaching it
  if (data.success !== true && codes.includes("internal-error")) return noAnswer(now);
  outage.fails = 0;
  outage.until = 0;
  // the same rule as a 4xx: only a token's own fault is a failed check; any other code (a secret, a malformed call, a code
  // we do not know) is ours to fix and must reach the owner
  if (data.success !== true) return codes.length && codes.every((c) => TOKEN_FAULTS.includes(String(c))) ? "fail" : "config";
  if (test) return "pass"; // test keys answer a made-up hostname and no real action: only success counts
  // a mismatch is logged (no visitor data): a wrong TURNSTILE_HOSTNAMES or action shows in the logs, not only as refusals
  if (data.action !== action) { console.error(`turnstile mismatch: action (expected ${action})`); return "fail"; }
  const hosts = hostList(env.TURNSTILE_HOSTNAMES);
  if (hosts.length && !hosts.includes(String(data.hostname ?? "").toLowerCase())) { console.error("turnstile mismatch: hostname not in TURNSTILE_HOSTNAMES"); return "fail"; }
  return "pass";
}

export type Refusal = { status: "FORBIDDEN" | "INTERNAL_SERVER_ERROR"; code: "CAPTCHA_FAILED" | "CAPTCHA_UNAVAILABLE" | "CAPTCHA_CONFIG"; message: string };
const FAILED: Refusal = { status: "FORBIDDEN", code: "CAPTCHA_FAILED", message: "Security check failed" };
const UNAVAILABLE: Refusal = { status: "FORBIDDEN", code: "CAPTCHA_UNAVAILABLE", message: "Security check unavailable" };
const CONFIG: Refusal = { status: "INTERNAL_SERVER_ERROR", code: "CAPTCHA_CONFIG", message: "Security check misconfigured" };

/**
 * One email to ADMIN_EMAILS per kind per clock hour at most. Runs after the answer; never throws, so it can never change the
 * answer. A send that fails gives its slot back (the next request tries again); a counter store that fails sends nothing
 * (better one missed email than one per request while the database is down too).
 */
export async function alertOwner(kind: "open" | "down" | "limited" | "config", env: Record<string, string | undefined> = process.env) {
  // nobody to send to, or no way to send: one log line per request, and the hour's slot is not touched
  const to = parseEmailList(env.ADMIN_EMAILS);
  if (!to.valid || !to.emails.length || !env.RESEND_API_KEY || !env.EMAIL_FROM) { console.error(`turnstile alert: ${kind} failed (no ADMIN_EMAILS or email not set up)`); return; }
  const slot = counterId("turnstile-alert", `${kind}:${new Date().toISOString().slice(0, 13)}`);
  let taken = false;
  try {
    let h;
    try { h = await hit(slot, 1, 60 * 60_000); } catch { console.error(`turnstile alert: ${kind} failed (counter store)`); return; }
    if (!h.allowed) return;
    taken = true;
    const subject = { open: "Turnstile: log-in running without the bot check", down: "Turnstile: Cloudflare cannot be reached", limited: "Turnstile: Cloudflare is limiting our checks", config: "Turnstile: configuration error" }[kind];
    const html = {
      open: "<p>Cloudflare Turnstile could not be reached, so log-in is letting people in without the bot check (at most 5 per address and 60 overall every 10 minutes). Sign-up and forgot-password are refused until it is back.</p>",
      down: "<p>Cloudflare Turnstile could not be reached, so sign-up and forgot-password are refused until it is back. If log-in starts letting people in without the check, a separate email says so.</p>",
      limited: "<p>Cloudflare Turnstile is up but answers our checks with \"too many requests\" (429), usually during a flood of bot attempts. Sign-up, log-in and forgot-password are refused meanwhile; nobody is let through. Do not switch the check off: it ends when the flood does.</p>",
      config: "<p>Cloudflare Turnstile refused our check request: the secret key is missing or wrong, or Cloudflare's address answered with an error page. Sign-up, log-in and forgot-password are refused until it is fixed (check TURNSTILE_SECRET_KEY in Vercel against the widget first).</p>",
    }[kind] + "<p>What to do: DECISIONS.md, section \"Turnstile\".</p>";
    let sent = 0;
    for (const addr of to.emails) {
      try { await sendEmail(addr, subject, html, "other"); sent++; } catch { console.error(`turnstile alert: ${kind} failed for one address`); }
    }
    if (!sent) throw new Error("no alert sent");
    console.error(`turnstile alert: ${kind} sent`);
  } catch {
    console.error(`turnstile alert: ${kind} failed`);
    if (taken) await giveBack(slot, 1); // nobody got it: the next request tries again (once one address has it, the hour's slot stays used)
  }
}

/**
 * The check for one auth request: null to let it go on, else why it is refused. Order (plan point 5): only the three checked
 * paths; log-in of the smoke account skips it; then the token's form; then Cloudflare; only then the password counters
 * (in auth.ts). Nothing here reads an account, so the answer is the same for a known and an unknown address.
 */
export async function turnstileGate(
  req: { path?: string; body?: unknown; headers?: Headers | null },
  deps: { background: (p: Promise<unknown>) => void; env?: Record<string, string | undefined>; fetchImpl?: typeof fetch },
): Promise<Refusal | null> {
  const env = deps.env ?? process.env;
  if (!isTurnstilePath(req.path)) return null;
  const st = turnstileState(env);
  if (!st.on || !st.secret || isInternalAuthCall()) return null;
  const action = TURNSTILE_ACTIONS[req.path];
  if (action === "login") {
    const email = (req.body as { email?: unknown } | undefined)?.email;
    if (typeof email === "string" && email.trim().toLowerCase() === SMOKE_EMAIL) return null;
  }
  const token = req.headers?.get(CAPTCHA_HEADER);
  if (!token || token.length > MAX_TOKEN) return FAILED;
  const out = await siteverify(token, action, st.secret, st.test, env, deps.fetchImpl);
  if (out === "pass") return null;
  if (out === "fail") return FAILED;
  if (out === "config") {
    console.error("turnstile config error");
    deps.background(alertOwner("config", env));
    return CONFIG;
  }
  // Cloudflare cannot be reached: sign-up and reset wait for it; log-in goes on within two shared budgets. Rate-limited
  // (429): everyone waits, log-in too, so a flood of junk tokens can never open log-in.
  if (out === "limited") {
    console.error(`turnstile limited: ${action} refused (429)`);
    deps.background(alertOwner("limited", env));
    return UNAVAILABLE;
  }
  if (action !== "login") {
    console.error(`turnstile unreachable: ${action} refused`);
    deps.background(alertOwner("down", env));
    return UNAVAILABLE;
  }
  const mineId = counterId("turnstile-down", addressOf(req.headers));
  const mine = await hitOrAllow(mineId, DOWN_PER_ADDRESS.max, DOWN_PER_ADDRESS.windowMs);
  if (!mine.allowed) return UNAVAILABLE;
  const all = await hitOrAllow(counterId("turnstile-down", "all"), DOWN_ALL.max, DOWN_ALL.windowMs);
  if (!all.allowed) { await giveBack(mineId, DOWN_PER_ADDRESS.max); return UNAVAILABLE; } // a refused try does not use up this address's tries
  console.error(`turnstile unreachable: login fail-open ${all.count}/${DOWN_ALL.max} all, ${mine.count}/${DOWN_PER_ADDRESS.max} address`);
  deps.background(alertOwner("open", env));
  return null;
}
