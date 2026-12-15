"use client";
import Link from "next/link";
import { useState } from "react";
import { useT } from "@/components/lang-provider";
import { whenOf } from "@/lib/fmt-when";
import AuthorisationForm, { type SignedAuth } from "@/components/app/authorisation-form";

export default function AuthorisationPage({ auth: auth0 }: { auth: SignedAuth | null }) {
  const { t, lang } = useT();
  const [auth, setAuth] = useState(auth0);
  return (
    <div className="wrap pb-14 pt-7 lg:pb-20 lg:pt-12">
      <div className="mx-auto max-w-[760px]">
        <section className="rounded-[28px] bg-panel p-5 sm:p-7" aria-labelledby="auth-h">
          <h1 id="auth-h" className="font-display text-[24px] font-semibold leading-snug tracking-tight text-fg">{t("auth.title")}</h1>
          {auth ? (
            <div className="mt-4 grid gap-3">
              <div className="rounded-[16px] bg-gotint px-4 py-3 text-[15px] font-semibold leading-snug text-go" data-testid="auth-signed">✓ {t("auth.signed", { name: auth.signerName, pos: auth.signerPosition, when: whenOf(auth.agreedAt, lang) })}</div>
              <p className="text-[14.5px] text-mute">{t("auth.pageDone")}</p>
              <div className="flex flex-wrap gap-3">
                <Link href="/details" className="btn-primary !h-12 sm:px-8" data-testid="auth-back">{t("auth.pageBack")}</Link>
                <a href={`/api/authorisation/${auth.id}/pdf`} className="btn-line !h-12" data-testid="auth-pdf">{t("auth.pdf")}</a>
              </div>
            </div>
          ) : (
            <>
              <p className="mb-4 mt-1 text-[14.5px] leading-snug text-mute">{t("auth.lead")}</p>
              <AuthorisationForm onSigned={setAuth} flat />
            </>
          )}
        </section>
      </div>
    </div>
  );
}
