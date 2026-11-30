"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { localeOf } from "@/lib/i18n";
import { Working } from "./marks";
import { useT } from "@/components/lang-provider";

export type OrderView = {
  id: string;
  createdAt: string;
  packCredits: number;
  amountMinor: number;
  currency: "MYR" | "USD";
  status: "pending" | "paid" | "failed" | "refunded" | "expired";
  testMode: boolean;
};
type PackView = { id: string; credits: number; price: Record<"MYR" | "USD", number> };
type ProviderView = { id: "lemonsqueezy" | "toyyibpay" | "mock"; currency: "MYR" | "USD"; packs: { id: string; available: boolean }[] };
type Props = {
  balance: number;
  orgName: string;
  testMode: boolean;
  providers: ProviderView[];
  packs: PackView[];
  orders: OrderView[];
  watching: { id: string; status: OrderView["status"]; gaveUp?: boolean } | null;
};

const money = (minor: number, cur: "MYR" | "USD", lang: string) =>
  new Intl.NumberFormat(localeOf(lang as "en"), { style: "currency", currency: cur }).format(minor / 100);

export default function Billing(p: Props) {
  const { t, lang } = useT();
  const router = useRouter();
  const first = p.providers[0]?.id ?? null;
  const [provider, setProvider] = useState<string | null>(first);
  const [packId, setPackId] = useState<string>(p.packs[0]?.id ?? "");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [allOrders, setAllOrders] = useState(false); // U7: checkouts that were never completed are folded away

  // A pending order the customer just came back to: refresh until it settles (max ~2 min).
  // R2-B06: the clock is read after mount, never while rendering, so the server HTML and the first client render are the same
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => setNow(Date.now()), []);
  const waiting = p.watching?.status === "pending" || (now !== null && p.orders.some((o) => o.status === "pending" && now - new Date(o.createdAt).getTime() < 3600_000));
  useEffect(() => {
    if (!waiting) return;
    let n = 0;
    const id = setInterval(() => { if (++n > 24) clearInterval(id); else router.refresh(); }, 5000);
    return () => clearInterval(id);
  }, [waiting, router]);

  const cur = p.providers.find((x) => x.id === provider);
  const packAvail = (id: string) => !!cur?.packs.find((k) => k.id === id)?.available;
  useEffect(() => { if (cur && !packAvail(packId)) { const k = cur.packs.find((x) => x.available); if (k) setPackId(k.id); } }, [provider]); // eslint-disable-line react-hooks/exhaustive-deps

  // Back from the payment page with the browser's Back button: the page can come out of the back/forward cache exactly as it was
  // left, with the full-screen "opening the payment page" cover on and nothing to press
  useEffect(() => {
    const back = (e: PageTransitionEvent) => { if (e.persisted) setBusy(false); };
    window.addEventListener("pageshow", back);
    return () => window.removeEventListener("pageshow", back);
  }, []);

  async function go() {
    if (!provider || busy) return;
    setBusy(true); setErr(null);
    try {
      const r = await fetch("/api/payments/checkout", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ provider, packId }) });
      const j = await r.json().catch(() => ({}));
      if (r.ok && j.url) { window.location.href = j.url; return; }
      setErr(t(j.error === "rate_limited" ? "bill.err.rate_limited" : j.error === "unavailable" ? "bill.err.unavailable" : "bill.err.generic"));
    } catch { setErr(t("bill.err.generic")); }
    setBusy(false);
  }

  const wholeCases = Math.floor((p.balance / 1000) * 10) / 10; // how many cases the balance pays for
  const Banner = (
    <>
      {p.testMode && <div role="note" className="mb-5 rounded-[18px] bg-icetint px-5 py-3.5 text-[14px] font-semibold text-ice">{t("bill.test")}</div>}
      {p.watching?.status === "paid" && <div role="status" className="mb-5 rounded-[18px] bg-panel px-5 py-3.5 text-[14px] font-semibold text-fg">{t("bill.thanks")}</div>}
      {p.watching?.status === "pending" && <div role="status" className="mb-5 rounded-[18px] bg-panel px-5 py-3.5 text-[14px] text-fg">{t(p.watching.gaveUp ? "bill.notPaid" : "bill.processing")}</div>}
    </>
  );

  // The customer thinks in cases, not credits: the number of cases is the headline, the credits are the small print
  const Balance = (
    <div className="rounded-[28px] bg-panel p-5 sm:p-7">
      <div className="text-[13px] font-medium text-mute">{t("bill.left")}</div>
      <div className="mt-1 flex items-baseline gap-2 text-fg" data-testid="bill-cases">
        <span className="text-[40px] font-semibold leading-none tabular-nums">{wholeCases.toLocaleString(localeOf(lang))}</span>
        <span className="text-[16px] font-medium">{t(wholeCases === 1 ? "bill.unitOne" : "bill.unitMany")}</span>
      </div>
      <div className="mt-2 text-[13px] text-mute">{t("bill.credits", { n: p.balance.toLocaleString(localeOf(lang)) })} · {t("bill.balanceHint")}</div>
      {p.orgName && <div className="mt-3 truncate text-[13px] text-mute">{t("bill.org", { org: p.orgName })}</div>}
    </div>
  );

  const ProviderPick = !p.providers.length ? (
    <div className="rounded-[28px] bg-panel p-5 sm:p-7"><div className="font-semibold text-fg">{t("bill.none")}</div><div className="mt-1 text-[14px] text-mute">{t("bill.noneSub")}</div></div>
  ) : p.providers.length === 1 ? null : (
    <fieldset className="min-w-0">
      <legend className="mb-2 text-[14px] font-semibold text-mute">{t("bill.pay")}</legend>
      <div className={"grid gap-2 sm:grid-cols-2"}>
        {p.providers.map((x) => (
          <label key={x.id} className={`flex min-h-[56px] cursor-pointer items-center gap-3 rounded-[18px] border px-5 py-2 ${provider === x.id ? "border-ice bg-icetint" : "border-hair bg-panel hover:border-mute"}`}>
            <input type="radio" name="provider" className="accent-ice" checked={provider === x.id} onChange={() => setProvider(x.id)} />
            <span><span className="block text-[15px] font-semibold text-fg">{t(`bill.provider.${x.id}`)}</span><span className="block text-[13px] text-mute">{t(`bill.provider.${x.id}.sub`)}</span></span>
          </label>
        ))}
      </div>
    </fieldset>
  );

  const PackPick = cur ? (
    <fieldset className="min-w-0">
      <legend className="mb-2 text-[14px] font-semibold text-mute">{t("bill.pick")}</legend>
      <div className={"grid gap-2 sm:grid-cols-3"}>
        {p.packs.map((k) => {
          const ok = packAvail(k.id);
          return (
            <label key={k.id} className={`flex cursor-pointer items-center justify-between gap-3 rounded-[18px] border px-5 py-3 sm:flex-col sm:items-start sm:gap-1 ${packId === k.id ? "border-ice bg-icetint" : "border-hair bg-panel hover:border-mute"} ${ok ? "" : "pointer-events-none opacity-45"}`}>
              <input type="radio" name="pack" className="sr-only" disabled={!ok} checked={packId === k.id} onChange={() => setPackId(k.id)} />
              <span className="text-[16px] font-semibold text-fg">{t(`bill.pack.${k.credits / 1000}`)}</span>
              <span className="text-[18px] font-semibold tabular-nums text-fg">{money(k.price[cur.currency], cur.currency, lang)}</span>
            </label>
          );
        })}
      </div>
    </fieldset>
  ) : null;

  const Go = (
    <div>
      {err && <div role="alert" className="mb-3 text-[14px] font-semibold text-fg">⚠ {err}</div>}
      <button type="button" onClick={go} disabled={!provider || !packAvail(packId) || busy} className="btn-primary !h-12 w-full sm:w-auto sm:px-8">{busy ? t("bill.going") : t("bill.go")}</button>
      {/* one way to pay is not a choice: say it in one quiet line instead of a radio button with a single option */}
      {p.providers.length === 1 && cur && <p className="mt-3 text-[13px] text-mute" data-testid="bill-one-way">{t(`bill.provider.${cur.id}`)} · {t(`bill.provider.${cur.id}.sub`)}</p>}
    </div>
  );

  // Each payment is one row of two lines (date + pack on the left, amount + state on the right), so nothing is cut off
  // in the narrow side column or on a phone. The box has a fixed height and scrolls inside.
  const abandoned = p.orders.filter((o) => o.status === "expired").length;
  const shownOrders = allOrders ? p.orders : p.orders.filter((o) => o.status !== "expired");
  const History = (
    <section aria-labelledby="bill-hist">
      <h2 id="bill-hist" className="mb-2 text-[14px] font-semibold text-mute">{t("bill.history")}</h2>
      {!shownOrders.length ? <div className="rounded-[28px] bg-panel p-5 text-[14px] text-mute sm:p-7">{t("bill.noHistory")}</div> : (
        <ul tabIndex={0} aria-labelledby="bill-hist" className="app-scroll max-h-[320px] overflow-y-auto overscroll-contain rounded-[28px] bg-panel focus-visible:outline-offset-[-2px]">
          {shownOrders.map((o) => (
            <li key={o.id} className="flex items-center justify-between gap-4 border-b border-hairsoft px-5 py-3 last:border-b-0 sm:px-6">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[15px] font-medium text-fg">
                  {t("bill.credits", { n: o.packCredits.toLocaleString(localeOf(lang)) })}
                  {o.testMode && <span className="rounded-full border border-hair px-2 py-px text-[11px] font-medium text-mute">{t("bill.tag.test")}</span>}
                </div>
                <div className="mt-0.5 text-[13px] text-mute">{new Date(o.createdAt).toLocaleDateString(localeOf(lang), { day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Kuala_Lumpur" })}</div>
              </div>
              <div className="shrink-0 text-right">
                <div className="text-[15px] font-medium tabular-nums text-fg">{money(o.amountMinor, o.currency, lang)}</div>
                <div className={`mt-0.5 text-[13px] ${o.status === "paid" ? "font-semibold text-go" : "text-mute"}`}>{o.status === "paid" ? "✓ " : ""}{t(`bill.s.${o.status}`)}</div>
              </div>
            </li>
          ))}
        </ul>
      )}
      {abandoned > 0 && <button type="button" className="btn-quiet mt-2" onClick={() => setAllOrders((v) => !v)}>{allOrders ? t("case.showLess") : t("bill.unfinished", { n: String(abandoned) })}</button>}
    </section>
  );

  return (
    <div className="wrap py-8 lg:py-12">
      {/* R2-U08: once the checkout link is ready the browser leaves for the payment page, which can take several seconds to draw:
          keep our own page up with a clear message instead of letting it fall to a blank screen */}
      {busy && (
        <div role="status" className="fixed inset-0 z-[60] flex flex-col items-center justify-center gap-4 bg-panel px-6 text-center">
          <Working className="h-7 w-7 text-scan" />
          <p className="text-[17px] font-semibold text-fg">{t("bill.going")}</p>
          <p className="max-w-[360px] text-[14px] text-mute">{t("bill.goingSub")}</p>
        </div>
      )}
      <h1 className="display-2 mb-6 font-display text-[30px] font-semibold tracking-tight text-fg lg:text-[40px]">{t("bill.title")}</h1>
      {Banner}
      <div className="grid grid-cols-[minmax(0,1fr)] gap-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,340px)] lg:items-start">
        <div className="grid min-w-0 grid-cols-[minmax(0,1fr)] gap-6"><h2 className="font-display text-[21px] font-semibold tracking-tight text-fg">{t("bill.buy")}</h2>{ProviderPick}{PackPick}{p.providers.length > 0 && Go}</div>
        <div className="grid min-w-0 grid-cols-[minmax(0,1fr)] gap-6 lg:sticky lg:top-6">{Balance}{History}</div>
      </div>
    </div>
  );
}
