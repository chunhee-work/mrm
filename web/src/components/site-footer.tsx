import Link from "next/link";
import { getT } from "@/lib/i18n-server";
import { SITE, showCompany, whatsappHref } from "@/lib/site";
import { Wordmark } from "./brand-mark";

/**
 * Malaysian business footer, on the #F5F5F7 band: plain small print, no boxes. The identity block reads from `lib/site.ts`.
 * `wide`: the landing page's own margin, with the hairline that the other pages draw above their footer themselves.
 */
export default async function SiteFooter({ wide = false }: { wide?: boolean }) {
  const { t } = await getT();
  const company = showCompany();
  const links = [
    { href: "/how-it-works", label: t("nav.how") },
    { href: "/security", label: t("nav.security") },
    { href: "/faq", label: t("nav.faq") },
    { href: "/privacy", label: t("footer.privacy") },
    { href: "/terms", label: t("footer.terms") },
    { href: "/contact", label: t("footer.contact") },
  ];
  // small to the eye, 44px to a finger
  const link = "-mx-3 flex h-11 items-center px-3 text-fg transition-colors duration-150 hover:text-link focus-visible:rounded-2xl focus-visible:-outline-offset-8";
  return (
    <footer className="bg-bay text-[12px] leading-[1.5] tracking-[-0.01em] text-mute">
      {/* every page with this footer also has the floating WhatsApp button (72px tall with its margin):
          the bottom 88px stays empty, so at the end of the page the button lies on nothing */}
      <div className={`${wide ? "stage-wrap" : "wrap"} pb-[calc(88px+env(safe-area-inset-bottom,0px))]`}>
        {wide && <div className="reg-rule" />}
        <div className="flex flex-col pt-5 lg:flex-row lg:items-center lg:justify-between lg:pt-6">
          <Link href="/" aria-label={t("nav.home")} className="-mx-3 flex h-11 items-center self-start px-3 text-fg focus-visible:rounded-2xl focus-visible:-outline-offset-4"><Wordmark className="h-4 w-auto" /></Link>
          <nav aria-label="Footer" className="mt-2 grid grid-cols-2 gap-x-7 sm:flex sm:flex-wrap lg:mt-0">
            {links.map((l) => <Link key={l.href} href={l.href} className={link}>{l.label}</Link>)}
          </nav>
        </div>

        {/* company identity (Companies Act 2016 s.30) */}
        {company && (
          <address className="mt-3 not-italic lg:mt-2 lg:flex lg:flex-wrap lg:items-center lg:gap-x-7">
            <p>{SITE.legalName}</p>
            <p className="num">{t("footer.reg")} {SITE.regNo}</p>
            <p>{SITE.address}</p>
            <div className="flex flex-wrap gap-x-7">
              <a className={link} href={`mailto:${SITE.email}`}>{SITE.email}</a>
              <a className={`${link} num whitespace-nowrap`} href={whatsappHref()}>WhatsApp {SITE.whatsapp}</a>
            </div>
          </address>
        )}
        <p className="num mt-2">© {SITE.year} {company ? SITE.legalName : SITE.brand}</p>
      </div>
    </footer>
  );
}
