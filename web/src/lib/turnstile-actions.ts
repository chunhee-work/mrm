// What the browser and the server share about the Turnstile check (plan #222). No server code here: the pages import it too.

/** The auth paths that are checked, and the action the widget on each page is rendered with. One list for both sides. */
export const TURNSTILE_ACTIONS = {
  "/sign-up/email": "signup",
  "/sign-in/email": "login",
  "/request-password-reset": "reset",
} as const;
export type TurnstilePath = keyof typeof TURNSTILE_ACTIONS;
export type TurnstileAction = (typeof TURNSTILE_ACTIONS)[TurnstilePath];

/** The request header the token travels in (the same name Better Auth's own captcha plugin uses; that plugin is not enabled). */
export const CAPTCHA_HEADER = "x-captcha-response";
/**
 * Sent instead of a token when the widget gave none: by the log-in page when it could not load or its challenge did not
 * finish, and by sign-up and forgot-password when it could not load. The server still asks Cloudflare (plan point 10), so it
 * only matters while Cloudflare itself cannot be reached.
 */
export const UNAVAILABLE_TOKEN = "unavailable";
/** The answer codes of a refused check. */
export const CAPTCHA_CODES = ["CAPTCHA_FAILED", "CAPTCHA_UNAVAILABLE", "CAPTCHA_CONFIG"] as const;

export const isTurnstilePath = (p: string | undefined): p is TurnstilePath => !!p && Object.hasOwn(TURNSTILE_ACTIONS, p);

/** Why a press has no token: "load" the widget could not run here, "timeout" its challenge did not finish (retry), "setup"
 * our own widget setup is wrong (site key, domain list, action), "clock" the device's date and time are off, "browser" this
 * browser cannot run the check. */
export type WidgetFailure = "load" | "timeout" | "setup" | "clock" | "browser";

/**
 * What a widget error means for the press (Turnstile's published codes). A challenge that failed, timed out, sent a bad
 * parameter, failed to start or found a stale cache (300xxx, 600xxx, 100xxx, 102xxx-104xxx, 106xxx, 11060x, 11062x,
 * 200010) can pass on a retry: "timeout" (the page says try again). A key, domain, action or API-use problem (105xxx,
 * 110000-110499, 400xxx): "setup" (the page says the check could not load, without blaming the network). A browser that
 * cannot run it (110500, 110510): "browser" (the page says to update or change the browser). A device clock that is off (200100): "clock" (the page says so). Everything else
 * (its frame not loading 200500, no code): "load" (the server is asked with "unavailable"; the page names the host).
 */
export function widgetFailure(code: unknown): WidgetFailure {
  const c = String(code ?? "");
  if (/^(10[02346]\d{3}|[36]\d{5}|1106[02]\d)$/.test(c) || c === "200010") return "timeout";
  if (c === "200100") return "clock";
  if (c === "110500" || c === "110510") return "browser";
  if (/^(105\d{3}|110[0-4]\d\d|400\d{3})$/.test(c)) return "setup";
  return "load";
}

/** SHA-256 of the smoke account's address: the log-in page knows it skips the check without shipping the address itself. */
export const SMOKE_EMAIL_SHA256 = "f7500ed2e513ffe01e17936554b6b52c783a5fd823d2c112e55b18ffcbf2e8bd";
/** Whether `email` is the smoke account (browser side; false where the browser has no crypto.subtle). */
export async function isSmokeAddress(email: string): Promise<boolean> {
  try {
    const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(email.trim().toLowerCase()));
    return Array.from(new Uint8Array(d), (b) => b.toString(16).padStart(2, "0")).join("") === SMOKE_EMAIL_SHA256;
  } catch { return false; }
}
