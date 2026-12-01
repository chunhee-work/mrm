/**
 * Two hosts, one deployment. The system lives on its own host (env BETTER_AUTH_URL, "app.<domain>"); the bare domain
 * (and www) is the marketing site. The auth server only accepts sign-in from its own host, and a session made on one
 * host does not exist on the other, so everything to do with an account belongs on the app host.
 */

import { turnstileState } from "../../turnstile-guard.mjs";

/** Paths that belong to the system: asked for on the marketing host, they are sent to the app host. */
const ACCOUNT = /^\/(login|signup|forgot-password|reset-password|dashboard|cases|billing|admin|details|settings|connection)(\/|$)/;

/** The app's origin when `host` is the marketing host of the same domain; "" on the app host itself, on previews and on localhost. */
export function appOriginFor(host: string | null | undefined, authUrl: string | undefined = process.env.BETTER_AUTH_URL): string {
  let app: URL;
  try { app = new URL(authUrl ?? ""); } catch { return ""; }
  if (app.protocol !== "https:" || !app.hostname.startsWith("app.")) return "";
  const bare = app.hostname.slice(4);
  const h = (host ?? "").toLowerCase().replace(/:\d+$/, "");
  return h === bare || h === `www.${bare}` ? app.origin : "";
}

/** Where a request for `path` on `host` should go instead, or null to serve it as it is. */
export function accountRedirect(host: string | null | undefined, path: string, search = "", authUrl?: string): string | null {
  if (!ACCOUNT.test(path)) return null;
  const origin = authUrl === undefined ? appOriginFor(host) : appOriginFor(host, authUrl);
  return origin ? origin + path + search : null;
}

/** The pages that carry the Turnstile widget (plan #222). */
const CHECKED_PAGE = /^\/(login|signup|forgot-password)$/;

/**
 * Where a checked page asked for on a host the Turnstile widget is not registered for should go instead (the app host), or null.
 * Only when the check is on and TURNSTILE_HOSTNAMES is set (production): there, a per-deployment address such as autoclaim-web-<hash>.vercel.app
 * would show a widget that cannot load.
 */
export function turnstileHostRedirect(
  host: string | null | undefined, path: string, search = "",
  hostnames: string | undefined = process.env.TURNSTILE_HOSTNAMES, authUrl: string | undefined = process.env.BETTER_AUTH_URL,
  on: boolean = turnstileState(process.env).on && !turnstileState(process.env).test, // test keys load on any host
): string | null {
  if (!CHECKED_PAGE.test(path)) return null;
  if (!on) return null; // the check is off: no widget, nothing to send elsewhere for
  const listed = (hostnames ?? "").split(",").map((h) => h.trim().toLowerCase()).filter(Boolean);
  if (!listed.length) return null;
  const h = (host ?? "").toLowerCase().replace(/:\d+$/, "");
  if (!h || listed.includes(h)) return null;
  let app: URL;
  try { app = new URL(authUrl ?? ""); } catch { return null; }
  if (app.protocol !== "https:" || app.hostname === h) return null;
  return app.origin + path + search;
}
