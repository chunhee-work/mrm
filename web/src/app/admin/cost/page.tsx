import Link from "next/link";
import { requireAdmin } from "@/lib/admin/auth";
import { orgSpend } from "@/lib/admin/anthropic-admin";
import { costPage, jevSpend } from "@/lib/admin/queries";
import { liveCost, ownSpendSince } from "@/lib/admin/live";
import { ago, day as dayLabel } from "@/lib/admin/format";
import { creditLeft } from "@/lib/admin/credit";
import { AutoRefresh } from "./auto-refresh";
import { PRICES, pricesStale } from "@/lib/pricing";
import { IconCases, IconChip, IconCost, IconErrors, IconUsers } from "../_icons";
import { Bars, Card, CaseId, Empty, Shell, Stat, Status, Table, Tag, int, readSp, usd, when, withScope, words, type Sp } from "../_ui";

export default async function Cost({ searchParams }: { searchParams: Sp }) {
  await requireAdmin();
  const { scope } = await readSp(searchParams);
  const [c, org, live, jev] = await Promise.all([costPage(scope), orgSpend(), liveCost(scope), jevSpend(scope)]);
  const orgDays = org.state === "ok" ? org.days : org.state === "unavailable" ? org.days ?? [] : [];
  const orgTotal = orgDays.reduce((a, d) => a + d.usd, 0);
  const total = c.byDay.reduce((a, d) => a + d.usd, 0);
  const calls = c.byDay.reduce((a, d) => a + d.calls, 0);
  const today = new Date().toISOString().slice(0, 10);
  const week = new Date(Date.now() - 6 * 86400000).toISOString().slice(0, 10);
  const sum = (from: string) => c.byDay.filter((d) => d.date >= from).reduce((a, d) => a + d.usd, 0);
  const orgKeys = org.state === "ok" || org.state === "unavailable" ? org.keys ?? [] : [];
  const refreshedAt = org.state === "ok" || org.state === "unavailable" ? org.refreshedAt ?? null : null;
  const appKey = orgKeys.find((k) => k.isApp);
  // With the app's own key known, compare like with like (that key vs our count); otherwise the whole organization vs our count.
  const compareTo = appKey ? appKey.usd : orgTotal;
  // Anthropic's bill covers every account, so it is compared with our count of every account (the tiles keep the chosen scope);
  // else the owner's own test spend showed as "not counted by this app"
  const totalAll = scope.includeInternal ? total : (await costPage({ ...scope, includeInternal: true }).catch(() => null))?.byDay.reduce((a, d) => a + d.usd, 0) ?? total;
  const diff = compareTo - totalAll;
  // no days at all = Anthropic did not answer and no kept copy: unknown, never "the whole credit is left"
  const credit = org.state === "not_connected" || !orgDays.length ? null : creditLeft(org.creditDays ?? orgDays);
  // Anthropic lags by hours: add what this app has spent since its numbers stopped being complete, so the balance moves at once (an estimate).
  const pending = credit && refreshedAt ? await ownSpendSince(new Date(refreshedAt)).catch(() => 0) : 0;
  const creditNow = credit ? Math.max(0, credit.left - pending) : 0;
  // spend not yet on Anthropic's bill comes off the free credit first; what the free credit cannot cover (all of it once ended) comes off the bought credit
  const boughtNow = credit ? Math.max(0, credit.purchasedNow - Math.max(0, pending - credit.left)) : 0;
  return (
    <Shell current="cost" scope={scope} title={<>Cost <span className="ml-1 font-sans text-[14px] font-normal text-mute">Last 30 days</span> <span className="ml-2 align-middle font-sans"><AutoRefresh /></span></>}>
      {pricesStale() ? (
        <details className="mb-4 rounded-[18px] bg-ambertint px-5 py-3 text-[14px]">
          <summary className="flex items-center gap-2.5 font-medium text-fg"><IconErrors className="text-amber" />AI prices have not been checked against Anthropic’s price list</summary>
          <p className="mt-2 pl-7 text-mute">{Object.entries(PRICES).map(([m, p]) => `${m}: ${p.lastVerified ? "last checked " + p.lastVerified : "never checked"}`).join("; ")}. The numbers below use these prices; a developer updates them in the price table.</p>
        </details>
      ) : null}
      <div className="mb-3 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat icon={<IconCost />} label="Last 5 minutes" value={usd(live.last5min.usd)} sub={`${int(live.last5min.calls)} AI calls`} />
        <Stat icon={<IconCost />} label="Last hour" value={usd(live.lastHour.usd)} sub={`${int(live.lastHour.calls)} calls`} alert={live.lastHour.failed ? `${int(live.lastHour.calls)} calls, ${int(live.lastHour.failed)} failed` : false} />
        <Stat icon={<IconChip />} label="Last AI call" value={live.lastCallAt ? ago(live.lastCallAt) : "–"} sub={live.lastCallAt ? when(live.lastCallAt) : "No calls yet"} />
        <Stat icon={<IconCost />} label={appKey ? "Anthropic today (this app's key)" : "Anthropic today"} value={org.state === "not_connected" ? "–" : usd(appKey ? appKey.today : orgDays.find((d) => d.date === today)?.usd ?? 0)} sub={refreshedAt ? `complete until ${when(refreshedAt)}` : "delayed by Anthropic"} />
      </div>
      {jev.calls > 0 ? (
        <div className="mb-3">
          <Stat icon={<IconChip />} label="TypeSafe (Jev), 30 days" value={jev.unpriced === jev.calls ? `${int(jev.calls)} calls` : usd(jev.usd)} sub={`${int(jev.calls)} calls · ${int(jev.today)} today${jev.failed ? ` · ${int(jev.failed)} failed` : ""}${jev.unpriced ? ` · ${int(jev.unpriced)} without a price` : ""}${jev.lastAt ? ` · last ${when(jev.lastAt)}` : ""}`} />
        </div>
      ) : null}
      {credit ? (
        <div className="mb-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
          {credit.expired
            ? <Stat icon={<IconCost />} label="Free credit (one-off)" value="Ended" sub={`${usd(credit.used)} of ${usd(credit.total)} used from ${dayLabel(credit.since)} to ${dayLabel(credit.expires)} 8:00 (GMT+8), no renewal`} alert="The free credit has ended: every call is paid from the bought credit" />
            : <Stat icon={<IconCost />} label="Free credit left (one-off)" value={`${pending > 0 ? "≈ " : ""}${usd(creditNow)}`} sub={`${usd(credit.used + pending)} of ${usd(credit.total)} used since ${dayLabel(credit.since)} · ends ${dayLabel(credit.expires)} 8:00 (GMT+8), no renewal${pending > 0 ? ` · incl. ${usd(pending)} not yet on the Anthropic bill` : ""}`} alert={creditNow < credit.total * 0.1 ? "Less than 10% of the credit is left" : false} />}
          <Stat icon={<IconCost />} label="Bought credit left" value={`≈ ${usd(boughtNow)}`} sub={`${usd(credit.purchasedLeft)} read in the Claude Console on ${dayLabel(credit.purchasedAsOf)} (Anthropic's API cannot read it)${boughtNow < credit.purchasedLeft ? `, less about ${usd(credit.purchasedLeft - boughtNow)} spent from it since` : ""} · total balance ≈ ${usd(creditNow + boughtNow)}`} alert={boughtNow < 5 ? "Bought credit is almost used up: top up in the Claude Console or every case will fail at reading" : false} />
        </div>
      ) : null}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat icon={<IconCost />} label="Today" value={usd(sum(today))} />
        <Stat icon={<IconCost />} label="7 days" value={usd(sum(week))} />
        <Stat icon={<IconCost />} label="30 days" value={usd(total)} />
        <Stat icon={<IconChip />} label="Per AI call" value={usd(calls ? total / calls : 0)} sub={`${int(calls)} calls`} />
      </div>
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card icon={<IconCost />} title="Our count, per day" info="Counted by this app as each AI call finishes, so it is up to the minute. Days are UTC days. A call Anthropic charged for but our server never saw finish is missing here; the Anthropic bill next to it shows such a gap.">
          <Bars label="Our cost per day" data={c.byDay.map((d) => ({ date: d.date, v: d.usd }))} fmt={usd} />
        </Card>
        <Card icon={<IconCost />} title="Anthropic bill, per day" info="What Anthropic bills, per day. Anthropic publishes its numbers with a delay (usually under 4 hours, sometimes up to 24), so the newest hours are missing; the 'complete until' time says where its data ends. Our own count above is live. Keys other than this app's are anything else on the same Anthropic account.">
          {org.state === "not_connected" ? <Empty>Not connected yet</Empty> : null}
          {org.state === "unavailable" ? <p className="mb-2 text-[14px]"><Tag warn>Not available right now</Tag> <span className="text-mute">{org.staleAt ? `Showing ${when(new Date(org.staleAt).toISOString())}` : org.reason}</span></p> : null}
          {orgDays.length ? <>
            <Bars label="Anthropic cost per day" data={orgDays.map((d) => ({ date: d.date, v: d.usd }))} fmt={usd} />
            <p className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-[14px]"><span className="num font-semibold">{usd(compareTo)}</span>
              {Math.abs(diff) < 0.01 ? <Tag>Matches our count</Tag> : diff > 0 ? <Tag warn>{usd(diff)} not counted by this app</Tag> : <Tag warn>{usd(-diff)} less than our count</Tag>}
              {appKey ? <span className="text-mute">this app’s key only (bars: whole account)</span> : <span className="text-mute">whole account</span>}</p>
            {diff > 0.01 ? <p className="mt-1 text-[13px] text-mute">This page counts only the website’s own AI calls. The rest is Claude use it cannot see: the Mac mini planning parts and labour, the GitHub checks and security scan, and anything else on the same Anthropic account. Whole account {usd(orgTotal)} = this app’s key {usd(compareTo)} + other keys {usd(Math.max(0, orgTotal - compareTo))}; our count (every account) {usd(totalAll)}.</p> : null}
            {refreshedAt ? <p className="mt-1 text-[13px] text-mute">Anthropic data complete until {when(refreshedAt)}</p> : null}
          </> : null}
        </Card>
      </div>
      {orgKeys.length ? (
        <div className="mt-4">
          <Card icon={<IconChip />} title="Anthropic bill, per API key" info="Spend per API key on the Anthropic account for the last 30 days. The row marked This app is the key the app uses (matched by the key's visible start and end only). A row with no name is spend not tied to any key.">
            <Table rowKey={(r) => r.id ?? "none"} rows={orgKeys} empty="No spend yet" height="max-h-[260px]" cols={[
              { label: "Key", cell: (r) => <>{r.name ?? r.id ?? "No key"}{r.hint ? <span className="ml-1.5 font-mono text-[12px] text-mute">{r.hint}</span> : null}{r.isApp ? <> <Tag>This app</Tag></> : null}</> },
              { label: "Today", cell: (r) => usd(r.today), right: true },
              { label: "30 days", cell: (r) => usd(r.usd), right: true },
            ]} />
          </Card>
        </div>
      ) : null}
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card icon={<IconChip />} title="By task">
          <Table rowKey={(r) => r.purpose} rows={c.byPurpose} empty="No AI calls yet" height="max-h-[260px]" cols={[
            { label: "Task", cell: (r) => words(r.purpose) }, { label: "Calls", cell: (r) => int(r.calls), right: true }, { label: "Cost", cell: (r) => usd(r.usd), right: true },
          ]} />
        </Card>
        <Card icon={<IconChip />} title="By model">
          <Table rowKey={(r) => r.model} rows={c.byModel} empty="No AI calls yet" height="max-h-[260px]" cols={[
            { label: "Model", cell: (r) => <>{r.model}{r.unpriced ? <> <Tag warn>{r.unpriced} without a price</Tag></> : null}</> },
            { label: "Calls", cell: (r) => int(r.calls), right: true },
            { label: "Cost", cell: (r) => usd(r.usd), right: true },
          ]} />
        </Card>
        <Card icon={<IconCost />} title="Latest AI calls">
          <Table rowKey={(r) => r.at + r.model + (r.caseId ?? "")} rows={live.recent} empty="No AI calls yet" height="max-h-[300px]" cols={[
            { label: "When", cell: (r) => when(r.at) }, { label: "Task", cell: (r) => <>{words(r.purpose)}{r.ok ? null : <> <Tag warn>failed</Tag></>}</> },
            { label: "Cost", cell: (r) => usd(r.usd), right: true },
          ]} />
        </Card>
        <Card icon={<IconUsers />} title="Top users">
          <Table rowKey={(r) => r.userId ?? "system"} rows={c.byUser} empty="No AI calls yet" height="max-h-[300px]" cols={[
            { label: "User", cell: (r) => (r.userId ? <Link className="font-medium text-link hover:underline" href={withScope(`/admin/users/${r.userId}`, scope)}>{r.email ?? r.userId}</Link> : "System") },
            { label: "Calls", cell: (r) => int(r.calls), right: true }, { label: "Cost", cell: (r) => usd(r.usd), right: true },
          ]} />
        </Card>
        <Card icon={<IconCases />} title="Most expensive cases">
          <Table rowKey={(r) => r.caseId} rows={c.topCases} empty="No AI calls yet" height="max-h-[300px]" cols={[
            { label: "Car", cell: (r) => <>{r.carModel ?? "–"} <CaseId id={r.caseId} /></> }, { label: "Status", cell: (r) => <Status s={r.status} /> }, { label: "Cost", cell: (r) => usd(r.usd), right: true },
          ]} />
        </Card>
      </div>
    </Shell>
  );
}
