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
// The saving chip, the "Most popular" badge and the middle card glow so they are seen first (owner 2026-12-08).
const CHIP = { cls: "bg-[#FFB020] text-[#1D1D1F]", glow: "0 0 0 1px rgba(255,176,32,.55), 0 0 22px 4px rgba(255,176,32,.6)", card: "0 0 0 2px rgba(255,176,32,.95), 0 0 48px 8px rgba(255,176,32,.4)" }; // gold (option A, owner 2026-12-08); B blue #0071E3, C green #12B76A
const sym = (cur: "MYR" | "USD") => (cur === "MYR" ? "RM" : "US$");
/** RM25, RM20, RM12.50: no ".00" on a whole number */
const amount = (minor: number, lang: string) =>
  new Intl.NumberFormat(localeOf(lang as "en"), { minimumFractionDigits: minor % 100 ? 2 : 0, maximumFractionDigits: 2 }).format(minor / 100);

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

  async function go(pack = packId) {
    if (!provider || busy) return;
    setPackId(pack); setBusy(true); setErr(null);
    try {
      const r = await fetch("/api/payments/checkout", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ provider, packId: pack }) });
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

  // Three cards side by side (owner 2026-12-08, the "growth plans" layout without the yearly switch). Each card's button goes
  // straight to payment for that pack. The middle pack is the recommended one; the saving is against buying 1 case at a time.
  const unit = (k: PackView, c: "MYR" | "USD") => k.price[c] / (k.credits / 1000);
  const base = cur ? Math.max(...p.packs.map((k) => unit(k, cur.currency))) : 0;
  const best = p.packs[Math.floor(p.packs.length / 2)]?.id;
  const PackPick = cur ? (
    <section aria-labelledby="bill-plans" className="text-center">
      <h2 id="bill-plans" className="font-display text-[26px] font-semibold tracking-tight text-fg lg:text-[34px]">{t("bill.plansTitle")}</h2>
      <div className="mt-8 grid grid-cols-[minmax(0,1fr)] items-stretch gap-4 lg:grid-cols-3 lg:gap-5">
        {p.packs.map((k) => {
          const ok = packAvail(k.id);
          const n = k.credits / 1000;
          const each = unit(k, cur.currency);
          const pct = base ? Math.round((1 - each / base) * 100) : 0;
          const saved = base * n - k.price[cur.currency];
          const dark = k.id === best;
          const soft = dark ? "text-onice/70" : "text-mute";
          return (
            <div key={k.id} data-testid={`pack-${k.id}`} style={dark ? { boxShadow: CHIP.card } : undefined} className={`relative flex flex-col rounded-[28px] p-7 text-left lg:p-8 ${dark ? "mt-3 bg-ice text-onice lg:-my-3 lg:py-11" : "bg-panel text-fg"} ${ok ? "" : "opacity-45"}`}>
              {dark ? <span className={`absolute -top-4 left-1/2 -translate-x-1/2 whitespace-nowrap rounded-full px-4 py-1.5 text-[13px] font-bold ${CHIP.cls}`} style={{ boxShadow: CHIP.glow }}>{t("bill.popular")}</span> : null}
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h3 className="text-[18px] font-semibold">{t(`bill.pack.${n}`)}</h3>
                  <p className={`mt-1 text-[14px] ${soft}`}>{t(`bill.packDesc.${n}`)}</p>
                </div>
                {pct > 0 ? <span className={`shrink-0 rounded-full px-3 py-1 text-[13px] font-bold ${CHIP.cls}`} style={{ boxShadow: CHIP.glow }}>{t("bill.save", { pct: String(pct) })}</span> : null}
              </div>
              <div className="mt-7 flex items-baseline gap-1.5">
                <span className={`text-[20px] font-medium ${soft}`}>{sym(cur.currency)}</span>
                <span className="text-[48px] font-semibold leading-none tabular-nums">{amount(k.price[cur.currency], lang)}</span>
              </div>
              <p className={`mt-2 text-[14px] ${soft}`}>{t("bill.perCase", { price: `${sym(cur.currency)}${amount(each, lang)}` })}</p>
              <button type="button" disabled={!ok || busy} onClick={() => go(k.id)}
                className={`mt-7 inline-flex h-12 w-full items-center justify-center rounded-full text-[15px] font-semibold transition-colors disabled:cursor-not-allowed ${dark ? "bg-onice text-ice hover:opacity-90" : "bg-ice text-onice hover:bg-icehi"}`}>
                {t("bill.choose")}
              </button>
              <ul className={`mt-7 space-y-3 border-t pt-7 text-[14px] ${dark ? "border-onice/20" : "border-hair"}`}>
                {[saved > 0 ? t("bill.saveAmt", { amt: `${sym(cur.currency)}${amount(saved, lang)}` }) : t("bill.payGo")].map((f) => (
                  <li key={f} className={`flex items-start gap-3 ${dark ? "text-onice/85" : "text-fg"}`}>
                    <svg aria-hidden viewBox="0 0 16 16" className="mt-[3px] h-4 w-4 shrink-0" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M3 8.5l3 3 7-7" /></svg>
                    {f}
                  </li>
                ))}
              </ul>
            </div>
          );
        })}
      </div>
    </section>
  ) : null;

  const Go = (
    <div className="text-center lg:mt-4">
      {err && <div role="alert" className="mb-3 text-[14px] font-semibold text-fg">⚠ {err}</div>}
      {/* one way to pay is not a choice: say it in one quiet line instead of a radio button with a single option */}
      {p.providers.length === 1 && cur && <p className="text-[13px] text-mute" data-testid="bill-one-way">{t(`bill.provider.${cur.id}`)} · {t(`bill.provider.${cur.id}.sub`)}</p>}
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
      <div className="grid min-w-0 grid-cols-[minmax(0,1fr)] gap-6">{ProviderPick}{PackPick}{p.providers.length > 0 && Go}</div>
      <div className="mt-12 grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-2 lg:items-start">{Balance}{History}</div>
    </div>
  );
}
