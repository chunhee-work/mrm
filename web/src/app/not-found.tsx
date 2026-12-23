import Link from "next/link";
import { getT } from "@/lib/i18n-server";
import { getUserOrNull } from "@/lib/session";
import SiteNav from "@/components/site-nav";
import SiteFooter from "@/components/site-footer";
import WhatsAppFab from "@/components/whatsapp-fab";
import { GoLink } from "@/components/landing/sections";

export { lightViewport as viewport } from "@/lib/theme";

export async function generateMetadata() {
  const { t } = await getT();
  return { title: t("nf.meta"), robots: { index: false, follow: false } };
}

export default async function NotFound() {
  const [{ t }, me] = await Promise.all([getT(), getUserOrNull()]);
  return (
    <div className="theme-light flex min-h-screen flex-col bg-bay text-fg">
      <SiteNav authed={!!me} />
      <main id="main" className="phrases wrap flex flex-1 flex-col items-center justify-center py-[90px] text-center">
        <p aria-hidden="true" className="kicker text-mute">404</p>
        <h1 className="page-title mt-2 text-balance md:mt-3">{t("nf.title")}</h1>
        <p className="mt-4 max-w-[46ch] text-balance text-[19px] leading-[1.38] text-mute md:mt-5 md:text-[21px]">{t("nf.sub")}</p>
        <div className="mt-7 flex flex-wrap items-center justify-center gap-x-7 gap-y-1 lg:mt-9">
          <Link href="/" className="btn-pill">{t("nf.home")}</Link>
          {me ? <GoLink href="/dashboard">{t("nf.cases")}</GoLink> : <GoLink href="/contact">{t("nav.contact")}</GoLink>}
        </div>
      </main>
      <div className="wrap"><div className="reg-rule" /></div>
      <SiteFooter />
      <WhatsAppFab />
    </div>
  );
}
