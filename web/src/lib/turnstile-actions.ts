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
/** Sent by the log-in page when the widget could not load at all; the server still asks Cloudflare (plan point 10). */
export const UNAVAILABLE_TOKEN = "unavailable";
/** The answer codes of a refused check. */
export const CAPTCHA_CODES = ["CAPTCHA_FAILED", "CAPTCHA_UNAVAILABLE", "CAPTCHA_CONFIG"] as const;

export const isTurnstilePath = (p: string | undefined): p is TurnstilePath => !!p && Object.hasOwn(TURNSTILE_ACTIONS, p);

/** Why a press has no token: "load" the widget could not run here, "timeout" its challenge did not finish (retry), "setup"
 * our own widget setup is wrong (site key, domain list, action). */
export type WidgetFailure = "load" | "timeout" | "setup";

/**
 * What a widget error means for the press (Turnstile's published codes). A challenge that failed, timed out, sent a bad
 * parameter or found the clock or cache off (300xxx, 600xxx, 102xxx-104xxx and 106xxx, 110600, 110620, 200010, 200100) can
 * pass on a retry: "timeout" (the page says try again). A key, domain or action problem (110000-110499, 400xxx) is ours:
 * "setup" (the page says the check could not load, without blaming the visitor's network). Everything else (its frame not
 * loading 200500, an unsupported browser 110500/110510, no code) will not pass here by retrying: "load" (the page names the
 * host to unblock; log-in lets the server decide).
 */
export function widgetFailure(code: unknown): WidgetFailure {
  const c = String(code ?? "");
  if (/^(10[2346]\d{3}|[36]\d{5})$/.test(c) || ["110600", "110620", "200010", "200100"].includes(c)) return "timeout";
  if (/^(110[0-4]\d\d|400\d{3})$/.test(c)) return "setup";
  return "load";
}
