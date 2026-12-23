import { getT } from "@/lib/i18n-server";
import { pageMeta } from "@/lib/meta";
import { SITE, showCompany, whatsappHref } from "@/lib/site";

export const generateMetadata = () => pageMeta("contact.title", { desc: "meta.d.contact" });

// both drawings are pulled left by the air at their own side, so they start on one line with the words under them
function IconChat() {
  return (
    <svg className="-ml-[4.5px]" width="40" height="40" viewBox="0 0 40 40" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
      <path d="M5.25 33.75l2.2-7.1A14.75 14.75 0 1 1 13 32.2z" />
      <path d="M14.5 14.25c0 6 5.25 11.25 11.25 11.25l1.5-3.5-4-2-1.75 1.75c-1.75-.75-3.5-2.5-4.25-4.25L19 15.75l-2-4z" />
    </svg>
  );
}
function IconMail() {
  return (
    <svg className="-ml-[3px]" width="40" height="40" viewBox="0 0 40 40" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
      <path d="M3.75 8.75h32.5v22.5H3.75z" />
      <path d="M3.75 8.75L20 22.5 36.25 8.75" />
    </svg>
  );
}

export default async function Contact() {
  const { t } = await getT();
  const company = showCompany();
  // the hours stay in one piece: a narrow column breaks after the days, not inside a time
  const [days, hours] = t("contact.hours").split(/(?<=[,，]) ?/);
  const card = "group flex flex-col justify-between gap-12 rounded-[28px] bg-panel p-7 lg:min-h-[300px] lg:p-10";
  const label = "text-[17px] tracking-[-0.022em] text-mute";
  return (
    <div className="phrases wrap pb-[90px] pt-12 lg:pb-36 lg:pt-20">
      <h1 className="page-title">{t("contact.title")}</h1>
      <p className="mt-4 text-balance text-[19px] leading-[1.38] text-mute md:mt-5 md:text-[21px]">{t("contact.sub")}</p>

      {/* ways in: WhatsApp always; email once the company details are real */}
      <div className={`mt-8 grid gap-5 lg:mt-12 ${company ? "lg:grid-cols-3" : ""}`}>
        {/* the whole card is the link; the button inside it is what says "press here" */}
        <a href={whatsappHref(t("wa.msg"))} target="_blank" rel="noopener noreferrer" className={`${card} ${company ? "lg:col-span-2" : ""}`}>
          <IconChat />
          <span className="flex flex-col gap-6 sm:flex-row sm:items-end sm:justify-between">
            <span>
              <span className={`block ${label}`}>{t("contact.chat")}</span>
              <span className="mt-1 block whitespace-nowrap font-display text-[clamp(30px,4vw,48px)] font-semibold leading-[1.1] tracking-[-0.01em]">{SITE.whatsapp}</span>
            </span>
            <span className="btn-pill self-start group-hover:bg-icehi sm:self-auto">{t("contact.open")}</span>
          </span>
        </a>
        {company && (
          <a href={`mailto:${SITE.email}`} className={card}>
            <IconMail />
            <span>
              <span className={`block ${label}`}>{t("contact.write")}</span>
              <span className="mt-1 block font-display text-[21px] font-semibold leading-[1.3] text-link underline decoration-transparent underline-offset-4 transition-colors [overflow-wrap:anywhere] group-hover:decoration-link">{SITE.email}</span>
            </span>
          </a>
        )}
      </div>

      {/* when someone answers, and who you are talking to */}
      <address className="mt-10 not-italic lg:mt-12">
        <dl className="grid gap-x-5 gap-y-6 text-[17px] leading-[1.38] tracking-[-0.022em] sm:grid-cols-2 lg:grid-cols-3">
          <div>
            <dt className="text-mute">{t("contact.hoursLabel")}</dt>
            <dd className="mt-1">{days}{days.endsWith(",") && " "}<span className="inline-block">{hours}</span></dd>
          </div>
          {company && (
            <>
              <div>
                <dt className="text-mute">{t("contact.company")}</dt>
                <dd className="mt-1">{SITE.legalName}</dd>
                <dd>{t("footer.reg")} <span className="num inline-block">{SITE.regNo}</span></dd>
              </div>
              <div>
                <dt className="text-mute">{t("contact.office")}</dt>
                <dd className="mt-1">{SITE.address}</dd>
              </div>
            </>
          )}
        </dl>
      </address>
    </div>
  );
}
