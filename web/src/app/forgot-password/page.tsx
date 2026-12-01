"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { authClient } from "@/lib/auth-client";
import { authProblem, badAddress } from "@/lib/auth-problem";
import { useTurnstile } from "@/components/auth/turnstile";
import { CAPTCHA_HEADER, UNAVAILABLE_TOKEN } from "@/lib/turnstile-actions";
import { useT } from "@/components/lang-provider";
import { Field, FieldError, IconEnvelope, SheetBody, SheetFoot, SubmitButton, TextLink, Title } from "@/components/auth/parts";

export default function Forgot() {
  const { t } = useT();
  const check = useTurnstile("reset");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [bad, setBad] = useState(false);
  const [fail, setFail] = useState<null | "tooMany" | "offline" | "failed" | "checkFailed" | "checkDown" | "checkBlocked" | "checkClock" | "checkBrowser">(null); // the request itself did not get through
  const sentTitle = useRef<HTMLHeadingElement>(null);
  useEffect(() => { if (sent) sentTitle.current?.focus(); }, [sent]);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    const emailEl = e.currentTarget.elements.namedItem("email") as HTMLInputElement;
    const email = emailEl.value.trim();
    if (!email || !emailEl.validity.valid) { setBad(true); emailEl.focus(); return; }
    setBusy(true); setFail(null);
    const got = await check.getToken(); // the bot check (Cloudflare Turnstile)
    if ("fail" in got && got.fail !== "load") { setFail(got.fail === "setup" ? "checkDown" : got.fail === "clock" ? "checkClock" : got.fail === "browser" ? "checkBrowser" : "checkFailed"); setBusy(false); return; }
    // the widget could not load: ask the server anyway with "unavailable" (never let through): it says whether Cloudflare
    // itself is down (and tells the owner) or only this browser cannot reach it
    const blocked = "fail" in got;
    const headers = "fail" in got ? { [CAPTCHA_HEADER]: UNAVAILABLE_TOKEN } : got.headers;
    // "Sent" only when the server took the request: refused for too many tries, offline or a server fault, nothing was sent.
    let why: typeof fail | "email" = null;
    try {
      const { error } = await authClient.requestPasswordReset({ email, redirectTo: "/reset-password", fetchOptions: { headers } });
      const p = error ? authProblem(error) : null;
      // the browser lets some addresses through that the server calls malformed (no dot after the @): trying again never helps
      if (error) why = error.status === 429 ? "tooMany" : badAddress(error) ? "email" : p === "checkFailed" ? (blocked ? "checkBlocked" : p) : p === "checkDown" ? p : "failed";
    } catch {
      why = "offline";
    }
    if (why) check.reset(); // a token works once (after "sent" the form is gone)
    setBusy(false);
    if (why === "email") { setBad(true); emailEl.focus(); }
    else if (why) setFail(why);
    else setSent(true); // same answer whether or not the email exists (the server answers OK for both)
  }

  if (sent)
    return (
      <SheetBody>
        <IconEnvelope />
        <div className="mt-5">
          <Title ref={sentTitle} tabIndex={-1}>{t("forgot.sentTitle")}</Title>
        </div>
        <p className="mt-5 text-[16px] leading-relaxed text-fg">{t("forgot.sent")}</p>
        <Link href="/login" className="btn-line mt-7 w-full">{t("forgot.back")}</Link>
      </SheetBody>
    );

  return (
    <SheetBody>
      <Title>{t("forgot.title")}</Title>
      <form onSubmit={onSubmit} onInput={() => { if (bad) setBad(false); if (fail) setFail(null); }} noValidate className="mt-7">
        <Field
          id="email" name="email" type="email" label={t("forgot.email")} required
          autoComplete="email" inputMode="email" autoCapitalize="none" autoCorrect="off" spellCheck={false}
          error={bad ? t("login.needEmail") : undefined}
        />
        <div className="mt-6">
          {fail && <div className="mb-4"><FieldError>{t(fail === "tooMany" ? "auth.tooMany" : fail === "offline" ? "login.offline" : fail === "checkFailed" ? "auth.checkFailed" : fail === "checkDown" ? "auth.checkDown" : fail === "checkBlocked" ? "auth.checkBlocked" : fail === "checkClock" ? "auth.checkClock" : fail === "checkBrowser" ? "auth.checkBrowser" : "auth.notSent")}</FieldError></div>}
          {check.slot}
          <SubmitButton busy={busy}>{t("forgot.submit")}</SubmitButton>
        </div>
      </form>
      <SheetFoot>
        <TextLink href="/login">{t("forgot.back")}</TextLink>
      </SheetFoot>
    </SheetBody>
  );
}
