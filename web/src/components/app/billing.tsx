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
// One move of credits: a pack bought (+), a case started (-), a case given back (+), a money refund (-)
export type LedgerView = { id: number; delta: number; kind: string; plate: string | null; at: string };
type PackView = { id: string; credits: number; price: Record<"MYR" | "USD", number> };
type ProviderView = { id: "lemonsqueezy" | "toyyibpay" | "mock"; currency: "MYR" | "USD"; packs: { id: string; available: boolean }[] };
type Props = {
  balance: number;
  orgName: string;
  testMode: boolean;
  providers: ProviderView[];
  packs: PackView[];
  orders: OrderView[];
  ledger: LedgerView[];
  look?: "a" | "b" | "c"; // owner picks one (2026-12-08); the others are removed after
  watching: { id: string; status: OrderView["status"]; gaveUp?: boolean } | null;
};

const money = (minor: number, cur: "MYR" | "USD", lang: string) =>
  new Intl.NumberFormat(localeOf(lang as "en"), { style: "currency", currency: cur }).format(minor / 100);
// The saving chip, the "Most popular" badge and the middle card glow so they are seen first (owner 2026-12-08).
const CHIP = { cls: "bg-[#0071E3] text-white", glow: "0 0 0 1px rgba(0,113,227,.55), 0 0 22px 4px rgba(0,113,227,.6)", card: "0 0 0 2px rgba(0,113,227,.95), 0 0 48px 8px rgba(0,113,227,.4)" }; // blue (option B, owner 2026-12-08)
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
  const [tab, setTab] = useState<"all" | "in" | "out">("all");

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
              {dark ? <span className="absolute -top-[18px] left-6 whitespace-nowrap rounded-full bg-[#5AA2F0] px-4 py-1.5 text-[14px] font-semibold text-white lg:left-8">{t("bill.popular")}</span> : null}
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
              <p className={`mt-2 text-[14px] ${soft}`}>{t("bill.perCase", { price: `${sym(cur.currency)}${amount(each, lang)}` })}{saved > 0 ? <> · <span className={`font-semibold ${dark ? "text-onice" : "text-fg"}`}>{t("bill.saveAmt", { amt: `${sym(cur.currency)}${amount(saved, lang)}` })}</span></> : null}</p>
              <button type="button" disabled={!ok || busy} onClick={() => go(k.id)}
                className={`mt-7 inline-flex h-12 w-full items-center justify-center rounded-full text-[15px] font-semibold transition-colors disabled:cursor-not-allowed ${dark ? "bg-onice text-ice hover:opacity-90" : "bg-ice text-onice hover:bg-icehi"}`}>
                {t("bill.choose")}
              </button>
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

  // Every move of credits in one small table (owner 2026-12-08, "small and simple" like her transaction list):
  // + green when cases come in, - red when a case uses one. Counted in cases, the unit the customer thinks in.
  const look = p.look ?? "a";
  const loc = localeOf(lang);
  const shown = p.ledger.filter((r) => tab === "all" || (tab === "in" ? r.delta > 0 : r.delta < 0));
  const casesOf = (d: number) => Math.round((Math.abs(d) / 1000) * 10) / 10;
  const signed = (d: number) => `${d > 0 ? "+" : "−"}${t("bill.cases", { n: casesOf(d).toLocaleString(loc) })}`;
  const what = (r: LedgerView) => r.kind === "purchase" || r.kind === "refund" ? t("bill.what.pack", { n: casesOf(r.delta).toLocaleString(loc) }) : (r.plate ?? "—");
  const act = (r: LedgerView) => t(["purchase", "case", "case-retry", "case-refund", "refund"].includes(r.kind) ? `bill.a.${r.kind}` : "bill.a.other");
  const when = (iso: string) => new Date(iso).toLocaleString(loc, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "Asia/Kuala_Lumpur" });
  const whenShort = (iso: string) => new Date(iso).toLocaleString(loc, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "Asia/Kuala_Lumpur" });
  const tone = (d: number) => (d > 0 ? "text-go" : "text-[#D70015]");
  const left = <span data-testid="bill-cases">{t("bill.leftShort")} <b className="font-semibold tabular-nums text-fg">{t("bill.cases", { n: wholeCases.toLocaleString(loc) })}</b></span>;
  const Tabs = (
    <div role="tablist" className={look === "b" ? "inline-flex rounded-full bg-band p-1" : "flex gap-6 border-b border-hair"}>
      {(["all", "in", "out"] as const).map((k) => (
        <button key={k} role="tab" type="button" aria-selected={tab === k} onClick={() => setTab(k)}
          className={look === "b"
            ? `rounded-full px-4 py-1.5 text-[14px] font-semibold ${tab === k ? "bg-panel text-fg shadow-sm" : "text-mute"}`
            : `-mb-px border-b-2 pb-2.5 text-[15px] font-semibold ${tab === k ? "border-fg text-fg" : "border-transparent text-mute hover:text-fg"}`}>
          {t(`bill.tab.${k}`)}
        </button>
      ))}
    </div>
  );
  const Empty = <p className="px-1 py-6 text-[14px] text-mute">{t("bill.noLedger")}</p>;
  const Table = (
    <div tabIndex={0} className="app-scroll max-h-[420px] overflow-y-auto overscroll-contain focus-visible:outline-offset-[-2px]">
      {!shown.length ? Empty : (
        <table className="w-full table-fixed text-left text-[14px]">
          <thead className="sticky top-0 bg-panel">
            <tr className="border-b-2 border-fg text-[12px] font-semibold uppercase tracking-wide text-mute">
              <th className="w-[34%] py-2.5 pr-3 sm:w-[24%]">{t("bill.col.cases")}</th>
              <th className="py-2.5 pr-3">{t("bill.col.what")}</th>
              <th className="hidden py-2.5 pr-3 sm:table-cell">{t("bill.col.action")}</th>
              <th className="w-[30%] py-2.5 text-right sm:w-[26%] sm:text-left">{t("bill.col.date")}</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((r) => (
              <tr key={r.id} className="border-b border-dashed border-hair last:border-b-0">
                <td className={`py-3 pr-3 font-semibold tabular-nums ${tone(r.delta)}`}>{signed(r.delta)}</td>
                <td className="truncate py-3 pr-3 font-medium text-fg">{what(r)}</td>
                <td className="hidden py-3 pr-3 text-fg sm:table-cell">{act(r)}</td>
                <td className="py-3 text-right text-[13px] text-mute tabular-nums sm:text-left"><span className="sm:hidden">{whenShort(r.at)}</span><span className="hidden sm:inline">{when(r.at)}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
  const Count = <span className="rounded-full border border-fg px-2.5 py-px text-[13px] font-semibold tabular-nums text-fg">{p.ledger.length}</span>;
  const thisMonth = p.ledger.filter((r) => r.delta < 0 && r.kind !== "refund" && r.at.slice(0, 7) === new Date().toISOString().slice(0, 7)).reduce((n, r) => n + casesOf(r.delta), 0);
  const History = look === "b" ? (
    <section aria-labelledby="bill-hist" className="mt-12">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <h2 id="bill-hist" className="text-[18px] font-semibold text-fg">{t("bill.ledger")}</h2>
        {Tabs}
      </div>
      <p className="mb-3 text-[14px] text-mute">{left}</p>
      <ul tabIndex={0} className="app-scroll max-h-[420px] overflow-y-auto overscroll-contain rounded-[28px] bg-panel">
        {!shown.length ? <li className="px-6">{Empty}</li> : shown.map((r) => (
          <li key={r.id} className="flex items-center justify-between gap-4 border-b border-hairsoft px-5 py-3 last:border-b-0 sm:px-6">
            <div className="min-w-0">
              <div className="truncate text-[15px] font-medium text-fg">{what(r)}</div>
              <div className="text-[13px] text-mute">{act(r)} · {when(r.at)}</div>
            </div>
            <div className={`shrink-0 text-[15px] font-semibold tabular-nums ${tone(r.delta)}`}>{signed(r.delta)}</div>
          </li>
        ))}
      </ul>
    </section>
  ) : look === "c" ? (
    <section aria-labelledby="bill-hist" className="mt-12">
      <div className="grid grid-cols-2 gap-3 sm:max-w-[520px]">
        <div className="rounded-[20px] bg-panel px-5 py-4"><div className="text-[13px] text-mute">{t("bill.leftShort")}</div><div className="mt-1 text-[24px] font-semibold tabular-nums text-fg" data-testid="bill-cases">{t("bill.cases", { n: wholeCases.toLocaleString(loc) })}</div></div>
        <div className="rounded-[20px] bg-panel px-5 py-4"><div className="text-[13px] text-mute">{t("bill.usedMonth")}</div><div className="mt-1 text-[24px] font-semibold tabular-nums text-fg">{t("bill.cases", { n: thisMonth.toLocaleString(loc) })}</div></div>
      </div>
      <h2 id="bill-hist" className="mb-2 mt-8 text-[14px] font-semibold text-mute">{t("bill.ledger")}</h2>
      <div className="rounded-[28px] bg-panel px-5 py-2 sm:px-7">{Table}</div>
    </section>
  ) : (
    <section aria-labelledby="bill-hist" className="mt-12">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <h2 id="bill-hist" className="flex items-center gap-2.5 text-[13px] font-semibold uppercase tracking-[0.08em] text-mute">{t("bill.ledger")} {Count}</h2>
        <p className="text-[14px] text-mute">{left}</p>
      </div>
      <div className="rounded-[28px] border-2 border-fg bg-panel px-5 pt-5 pb-2 sm:px-8 sm:pt-6">
        {Tabs}
        {Table}
      </div>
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
      {History}
    </div>
  );
}
