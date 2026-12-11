import "./globals.css";
import type { Metadata, Viewport } from "next";
import { Inter, Outfit } from "next/font/google";
import { getT } from "@/lib/i18n-server";
import { htmlLang, localeOf } from "@/lib/i18n";
import { SITE } from "@/lib/site";
import { savedLoginOn } from "@/lib/ext/worker-gate";
import { LangProvider } from "@/components/lang-provider";
import { TabIcon } from "@/components/tab-icon";
import { SpeedInsights } from "@vercel/speed-insights/next";
import { Analytics } from "@vercel/analytics/next";

// Text and display: the system SF Pro stack (brand guide, docs/brand-guide.md; see tailwind.config.ts).
// Brand: Outfit, the face the wordmark is drawn in, for the landing page's big lettering only.
// Inter: the guide's stand-in for SF Pro on devices that do not have it (Windows, Android).
const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });
const brand = Outfit({ subsets: ["latin"], variable: "--font-brand", display: "swap" });

export async function generateMetadata(): Promise<Metadata> {
  const { lang, t } = await getT();
  const title = t("meta.title");
  const description = t("meta.desc");
  return {
    metadataBase: new URL(SITE.url),
    title: { default: title, template: `%s · ${SITE.brand}` },
    description,
    applicationName: SITE.brand,
    openGraph: { type: "website", siteName: SITE.brand, title, description, url: "/", locale: localeOf(lang).replace("-", "_") },
    twitter: { card: "summary_large_image", title, description },
    formatDetection: { telephone: false },
  };
}

export const viewport: Viewport = { themeColor: "#07090C", colorScheme: "dark" };

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const { lang, t } = await getT();
  return (
    <html lang={htmlLang(lang)} suppressHydrationWarning className={`${inter.variable} ${brand.variable}`}>
      <body>
        <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-[3px] focus:bg-ice focus:px-4 focus:py-3 focus:text-[15px] focus:font-semibold focus:text-onice">
          {t("nav.skip")}
        </a>
        <LangProvider lang={lang} worker={savedLoginOn()}>{children}</LangProvider>
        <TabIcon />
        {/* Vercel Speed Insights: script and reports are served from our own /_vercel path, so the CSP ('self') already allows them */}
        <SpeedInsights />
        {/* Vercel Web Analytics: cookieless page-visit counts, same-origin /_vercel/insights path (CSP 'self'); privacy notice lists it */}
        <Analytics />
      </body>
    </html>
  );
}
