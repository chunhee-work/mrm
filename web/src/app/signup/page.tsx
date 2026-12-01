"use client";
import { useEffect, useRef, useState } from "react";
import { authProblem, badAddress } from "@/lib/auth-problem";
import Link from "next/link";
import { authClient } from "@/lib/auth-client";
import { useTurnstile } from "@/components/auth/turnstile";
import { CAPTCHA_HEADER, UNAVAILABLE_TOKEN } from "@/lib/turnstile-actions";
import { useT } from "@/components/lang-provider";
import { MAX_PASSWORD, MIN_PASSWORD } from "@/lib/i18n";
import { nameFromEmail } from "@/lib/account-name";
import PasswordField from "@/components/auth/password-field";
import { Field, FieldError, IconEnvelope, SheetBody, SheetFoot, SubmitButton, TextLink, Title } from "@/components/auth/parts";

type Errors = { email?: boolean; password?: boolean | "long"; confirm?: boolean; agree?: boolean; form?: "fail" | "offline" | "tooMany" | "checkFailed" | "checkDown" | "checkBlocked" | "checkClock" | "checkBrowser" };

export default function Signup() {
  const { t } = useT();
  const check = useTurnstile("signup");
  const [errors, setErrors] = useState<Errors>({});
  const [busy, setBusy] = useState(false);
  const [doneFor, setDoneFor] = useState(""); // the email the verification link went to
  const doneTitle = useRef<HTMLHeadingElement>(null);
  useEffect(() => { if (doneFor) doneTitle.current?.focus(); }, [doneFor]);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    const form = e.currentTarget;
    const f = new FormData(form);
    const el = (n: string) => form.elements.namedItem(n) as HTMLInputElement;
    const email = String(f.get("email") ?? "").trim();
    const password = String(f.get("password") ?? "");
    const confirm = String(f.get("confirm") ?? "");
    const name = nameFromEmail(email); // Better Auth stores a name; the company is no longer asked for
    const bad: Errors = {};
    if (!email || !el("email").validity.valid) bad.email = true;
    if (password.length < MIN_PASSWORD) bad.password = true;
    else if (password.length > MAX_PASSWORD) bad.password = "long";
    if (confirm !== password) bad.confirm = true; // U14: every problem is shown at once (too short AND not matching)
    if (!f.get("agree")) bad.agree = true;
    setErrors(bad);
    const first = (["email", "password", "confirm", "agree"] as const).find((k) => bad[k]);
    if (first) { el(first).focus(); return; }
    setBusy(true);
    const got = await check.getToken(); // the bot check (Cloudflare Turnstile)
    if ("fail" in got && got.fail !== "load") { setErrors({ form: got.fail === "setup" ? "checkDown" : got.fail === "clock" ? "checkClock" : got.fail === "browser" ? "checkBrowser" : "checkFailed" }); setBusy(false); return; }
    // the widget could not load: ask the server anyway with "unavailable" (never let through): it says whether Cloudflare
    // itself is down (and tells the owner) or only this browser cannot reach it
    const blocked = "fail" in got;
    const headers = "fail" in got ? { [CAPTCHA_HEADER]: UNAVAILABLE_TOKEN } : got.headers;
    try {
      const { error } = await authClient.signUp.email({ name, email, password, callbackURL: "/login?verified=1", fetchOptions: { headers } });
      const why = error ? authProblem(error) : null;
      // an address the browser lets through and the server calls malformed ("ahmad@gmail"): said on the email box, like an empty one
      if (error && badAddress(error)) { setErrors({ email: true }); el("email").focus(); }
      else if (why === "checkFailed" || why === "checkDown") setErrors({ form: why === "checkFailed" && blocked ? "checkBlocked" : why });
      else if (error) setErrors({ form: error.status === 429 ? "tooMany" : error.status ? "fail" : "offline" });
      else { setDoneFor(email); setBusy(false); return; }
    } catch {
      setErrors({ form: "offline" });
    }
    check.reset(); // a token works once
    setBusy(false);
  }

  // an error goes away as soon as its own field is corrected
  function onInput(e: React.FormEvent<HTMLFormElement>) {
    const n = (e.target as HTMLInputElement).name as keyof Errors;
    // editing either password box also clears a stale "do not match" note
    const fix = n === "password" ? { password: undefined, confirm: undefined } : { [n]: undefined };
    if (errors[n] || errors.form || (n === "password" && errors.confirm)) setErrors((o) => ({ ...o, ...fix, form: undefined }));
  }

  if (doneFor)
    return (
      <SheetBody>
        <IconEnvelope />
        <div className="mt-5">
          <Title ref={doneTitle} tabIndex={-1}>{t("signup.doneTitle")}</Title>
        </div>
        <p className="mt-5 text-[16px] leading-relaxed text-fg">
          {t("signup.doneText")}
          <strong className="block break-all font-semibold">{doneFor}</strong>
        </p>
        <p className="mt-3 text-[16px] leading-relaxed text-fg">{t("signup.doneNext")}</p>
        <Link href="/login" className="btn-line mt-7 w-full">{t("login.submit")}</Link>
      </SheetBody>
    );

  return (
    <SheetBody>
      <Title>{t("signup.title")}</Title>
      <form onSubmit={onSubmit} onInput={onInput} noValidate className="mt-7">
        <div className="grid gap-5">
          <Field
            id="email" name="email" type="email" label={t("signup.email")} required
            autoComplete="email" inputMode="email" autoCapitalize="none" autoCorrect="off" spellCheck={false}
            error={errors.email ? t("login.needEmail") : undefined}
          />
          <PasswordField
            id="password" label={t("signup.password")} autoComplete="new-password" minLength={MIN_PASSWORD}
            hint={t("signup.passwordHint")}
            error={errors.password === "long" ? t("signup.passwordLong") : errors.password ? t("signup.passwordHint") : undefined}
          />
          <PasswordField
            id="confirm" name="confirm" label={t("signup.confirm")} autoComplete="new-password" minLength={MIN_PASSWORD}
            error={errors.confirm ? t("signup.mismatch") : undefined}
          />

          <div className="grid gap-2.5">
            <div className="flex items-start gap-3">
              <span className="relative -m-3 flex h-11 w-11 shrink-0 items-center justify-center">
                <input
                  id="agree" name="agree" type="checkbox"
                  className="peer absolute inset-0 h-full w-full cursor-pointer opacity-0"
                  aria-invalid={errors.agree ? true : undefined}
                  aria-describedby={errors.agree ? "agree-note" : undefined}
                />
                <span
                  className={`pointer-events-none flex h-5 w-5 items-center justify-center rounded-[6px] border-[1.5px] bg-panel text-onice transition-colors duration-150 peer-checked:border-ice peer-checked:bg-ice peer-hover:border-ice peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-[3px] peer-focus-visible:outline-ice [&>svg]:opacity-0 peer-checked:[&>svg]:opacity-100 ${
                    errors.agree ? "border-amber ring-2 ring-amber/25" : "border-mute"
                  }`}
                >
                  <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2.25" aria-hidden="true" className="transition-opacity duration-150">
                    <path d="M3 8.6l3.2 3.2L13 4.4" />
                  </svg>
                </span>
              </span>
              <label htmlFor="agree" className="cursor-pointer text-[14.5px] leading-5 text-fg">
                {t("signup.agree1")}
                <TextLink href="/privacy" newTab>{t("footer.privacy")}</TextLink>
                {t("signup.and")}
                <TextLink href="/terms" newTab>{t("footer.terms")}</TextLink>
              </label>
            </div>
            {errors.agree && <FieldError id="agree-note">{t("signup.needAgree")}</FieldError>}
          </div>
        </div>

        <div className="mt-6">
          {errors.form && <div className="mb-4"><FieldError>{t(errors.form === "fail" ? "signup.fail" : errors.form === "tooMany" ? "auth.tooMany" : errors.form === "checkFailed" ? "auth.checkFailed" : errors.form === "checkDown" ? "auth.checkDown" : errors.form === "checkBlocked" ? "auth.checkBlocked" : errors.form === "checkClock" ? "auth.checkClock" : errors.form === "checkBrowser" ? "auth.checkBrowser" : "login.offline")}</FieldError></div>}
          {check.slot}
          <SubmitButton busy={busy}>{t("signup.submit")}</SubmitButton>
        </div>
      </form>
      <SheetFoot>
        {t("signup.have")}
        <TextLink href="/login">{t("login.submit")}</TextLink>
      </SheetFoot>
    </SheetBody>
  );
}
