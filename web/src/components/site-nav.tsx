import Link from "next/link";
import { headers } from "next/headers";
import { getT } from "@/lib/i18n-server";
import { appOriginFor } from "@/lib/hosts";
import { Wordmark } from "./brand-mark";
import LangSwitch from "./lang-switch";
import MobileMenu from "./mobile-menu";
import NavBar from "./nav-bar";

// a word in the bar: 12px, and the whole height of the bar is its target. The focus ring stays inside the bar.
const LINK = "h-11 items-center px-3 text-[12px] tracking-[-0.01em] text-fg/80 transition-colors duration-200 hover:text-fg focus-visible:rounded-2xl focus-visible:-outline-offset-8";

/** Top bar of every public page. `overlay`: laid over the page (the landing page's 3D stage starts at the very top). */
export default async function SiteNav({ authed, overlay = false }: { authed: boolean; overlay?: boolean }) {
  const { t } = await getT();
  // on the bare (marketing) domain the account pages are on the app host: link straight there
  const app = appOriginFor((await headers()).get("host"));
  const links = [
    { href: "/how-it-works", label: t("nav.how") },
    { href: "/security", label: t("nav.security") },
    { href: "/faq", label: t("nav.faq") },
    { href: "/contact", label: t("nav.contact") },
  ];
  const login = { href: `${app}/login`, label: t("nav.login") };
  const go = authed ? { href: `${app}/dashboard`, label: t("nav.myCases") } : { href: `${app}/signup`, label: t("nav.start") };
  const inner = overlay ? "stage-wrap" : "wrap";
  return (
    <NavBar overlay={overlay}>
      <div className={`${inner} flex h-11 items-center justify-between lg:grid lg:grid-cols-[1fr_auto_1fr]`}>
        <Link href="/" className="-mx-3 flex h-11 items-center justify-self-start px-3 focus-visible:rounded-2xl focus-visible:-outline-offset-4" aria-label={t("nav.home")}>
          <Wordmark className="h-4 w-auto" />
        </Link>
        <nav aria-label={t("nav.menu")} className="hidden lg:flex">
          {links.map((l) => <Link key={l.href} href={l.href} className={`${LINK} flex`}>{l.label}</Link>)}
        </nav>
        <div className="flex items-center justify-self-end">
          <LangSwitch />
          {!authed && <Link href={login.href} className={`${LINK} hidden lg:flex`}>{login.label}</Link>}
          {/* 28px tall to the eye, 44px to the finger */}
          <Link href={go.href} className="relative ml-2 hidden h-7 items-center whitespace-nowrap rounded-full bg-ice px-3 text-[12px] tracking-[-0.01em] text-onice transition-colors duration-200 before:absolute before:inset-x-0 before:-inset-y-2 before:content-[''] hover:bg-icehi focus-visible:outline-offset-2 lg:inline-flex">
            {go.label}
          </Link>
          <MobileMenu label={t("nav.menu")} items={[...links, ...(authed ? [] : [login]), go]} inner={inner} />
        </div>
      </div>
    </NavBar>
  );
}
