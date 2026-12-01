// Cloudflare Turnstile on / off, read from the environment. Plain JavaScript so next.config.mjs (the build) and the server
// (src/lib/turnstile.ts) decide from the same code. Plan #222, points 3 and 7.

/** Cloudflare's published test keys start like this (always pass, always block, forced interactive / spent token). */
export const TEST_KEY = /^[123]x0000/;

const val = (v) => (typeof v === "string" ? v.trim() : "");

/**
 * The check is on exactly when both keys are set and TURNSTILE_ENFORCE is not "off". In every other case it is off on both
 * sides: the server skips it and the pages show no widget, so no setting can show no widget while the server refuses.
 * @param {Record<string, string | undefined>} env
 * @returns {{ on: boolean, siteKey: string | null, secret: string | null, test: boolean }}
 */
export function turnstileState(env) {
  const secret = val(env.TURNSTILE_SECRET_KEY);
  const siteKey = val(env.NEXT_PUBLIC_TURNSTILE_SITE_KEY);
  const off = val(env.TURNSTILE_ENFORCE).toLowerCase() === "off";
  const on = !!secret && !!siteKey && !off;
  return { on, siteKey: on ? siteKey : null, secret: on ? secret : null, test: on && TEST_KEY.test(secret) };
}

/**
 * Why a production build must stop, or null. Production is VERCEL_ENV=production: the site is built and served only by Vercel.
 * A half-set, test-key or missing setup never goes live (the old deployment stays); turning the check off is always the
 * deliberate TURNSTILE_ENFORCE=off.
 * @param {Record<string, string | undefined>} env
 * @returns {string | null}
 */
export function turnstileBuildProblem(env) {
  if (val(env.VERCEL_ENV) !== "production") return null;
  const secret = val(env.TURNSTILE_SECRET_KEY);
  const siteKey = val(env.NEXT_PUBLIC_TURNSTILE_SITE_KEY);
  const off = val(env.TURNSTILE_ENFORCE).toLowerCase() === "off";
  if (val(env.TURNSTILE_VERIFY_URL)) return "TURNSTILE_VERIFY_URL is for local runs only and must not be set in production.";
  if (!!secret !== !!siteKey) return "Set both TURNSTILE_SECRET_KEY and NEXT_PUBLIC_TURNSTILE_SITE_KEY, or neither.";
  if (TEST_KEY.test(secret) || TEST_KEY.test(siteKey)) return "A Cloudflare Turnstile test key is set in production.";
  if (!secret && !off) return "Turnstile keys are missing in production. Set them, or set TURNSTILE_ENFORCE=off to run without the check on purpose.";
  if (secret && !off) {
    const hosts = val(env.TURNSTILE_HOSTNAMES).split(",").map((h) => h.trim().toLowerCase()).filter(Boolean);
    if (!hosts.length) return "TURNSTILE_HOSTNAMES is missing in production.";
    const bad = hosts.find((h) => !/^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$/.test(h));
    if (bad) return `TURNSTILE_HOSTNAMES must list plain host names (no https://, path or port): "${bad}".`;
    let app = "";
    try { app = new URL(val(env.BETTER_AUTH_URL)).hostname.toLowerCase(); } catch { /* not set at build: nothing to compare */ }
    if (app && !hosts.includes(app)) return `TURNSTILE_HOSTNAMES must include the app host ${app} (BETTER_AUTH_URL).`;
  }
  return null;
}
