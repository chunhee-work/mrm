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

/**
 * Which widget errors mean "Cloudflare could not be reached" (Turnstile's published codes): 200500 is its frame failing to
 * load; no code at all is treated the same. Every other code (a challenge that failed or timed out, a bot verdict, a key or
 * domain problem) is a check that did not pass, and a retry is the right next step.
 */
export function widgetFailure(code: unknown): "load" | "timeout" {
  const c = String(code ?? "");
  return c === "" || c === "200500" ? "load" : "timeout";
}
