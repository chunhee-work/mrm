// The language choice is one cookie read by every page, the e-mails and both hosts. The marketing pages live on the bare domain
// and sign-up / log-in on app.<domain>: a cookie written without `domain` belongs to one host only, so a visitor who chose 中文
// on the landing page got English again on the sign-up page (and an English verification e-mail). On the real domain the cookie
// is written for the whole domain, and the old one-host copy is removed so the two can never disagree.
const SITE = "autopilotclaim.com";

export function langCookies(lang: string, host: string): string[] {
  const base = `lang=${lang}; path=/; max-age=31536000; samesite=lax`;
  if (host === SITE || host.endsWith("." + SITE)) return ["lang=; path=/; max-age=0; samesite=lax", `${base}; domain=.${SITE}`];
  return [base];
}

export function setLangCookie(lang: string) {
  for (const c of langCookies(lang, window.location.hostname)) document.cookie = c;
}
