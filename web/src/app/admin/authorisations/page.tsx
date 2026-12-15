import Link from "next/link";
import { requireAdmin } from "@/lib/admin/auth";
import { PAGE } from "@/lib/admin/queries";
import { authorisationList, type AdminAuthRow, type StatusFilter } from "@/lib/authorisation/admin";
import { IconNext, IconPrev, IconSearch } from "../_icons";
import { Shell, Table, int, readSp, when, withScope, type Sp } from "../_ui";

export const dynamic = "force-dynamic";

// Every signed customer authorisation (plan #330): who agreed for which firm, when, and a PDF of the signed text.
export default async function Authorisations({ searchParams }: { searchParams: Sp }) {
  await requireAdmin();
  const { scope, q, page } = await readSp(searchParams);
  const raw = (await searchParams).status;
  const status: StatusFilter = raw === "active" || raw === "revoked" ? raw : "all";
  let r: { total: number; rows: AdminAuthRow[] } | null = null;
  try { r = await authorisationList(q, status, page); } catch { r = null; } // table missing until migration 0024 is applied
  const base = (p: number, s: StatusFilter = status) => `?${new URLSearchParams({ ...(scope.includeInternal ? { internal: "1" } : {}), ...(q ? { q } : {}), ...(s !== "all" ? { status: s } : {}), page: String(p) })}`;
  const from = r?.total ? page * PAGE + 1 : 0, to = r ? Math.min(r.total, (page + 1) * PAGE) : 0;
  const step = "flex h-9 w-9 items-center justify-center rounded-full border border-hair2 bg-panel";
  const pill = (s: StatusFilter, label: string) => (
    <Link key={s} href={base(0, s)} aria-current={status === s ? "true" : undefined} className={`flex h-9 items-center rounded-full border px-4 text-[13px] font-medium ${status === s ? "border-ice bg-ice text-onice" : "border-hair2 bg-panel text-mute hover:text-fg"}`}>{label}</Link>
  );
  return (
    <Shell current="users" scope={scope} title="Signed authorisations" back={{ href: withScope("/admin/users", scope), label: "Users" }}>
      <div className="mb-3 flex flex-wrap items-center gap-3">
        <form className="relative min-w-0 flex-1 sm:max-w-sm" role="search">
          {scope.includeInternal ? <input type="hidden" name="internal" value="1" /> : null}
          {status !== "all" ? <input type="hidden" name="status" value={status} /> : null}
          <IconSearch className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-mute" />
          <input name="q" type="search" defaultValue={q} placeholder="Firm, name or email" aria-label="Search authorisations" className="h-10 w-full rounded-full border border-hair2 bg-panel pl-10 pr-3 text-[15px] placeholder:text-mute" />
        </form>
        <div className="flex items-center gap-2">{pill("all", "All")}{pill("active", "Active")}{pill("revoked", "Ended")}</div>
        <div className="ml-auto flex items-center gap-2">
          <span className="num text-[13px] text-mute">{int(from)}–{int(to)} of {int(r?.total ?? 0)}</span>
          {page > 0 ? <Link href={base(page - 1)} aria-label="Newer" className={`${step} hover:border-fg`}><IconPrev /></Link> : <span className={`${step} opacity-35`}><IconPrev /></span>}
          {r && (page + 1) * PAGE < r.total ? <Link href={base(page + 1)} aria-label="Older" className={`${step} hover:border-fg`}><IconNext /></Link> : <span className={`${step} opacity-35`}><IconNext /></span>}
        </div>
      </div>
      <Table rowKey={(a) => a.id} rows={r?.rows ?? []} empty={r ? (q ? `No one matches “${q}”` : "Nobody has signed yet") : "Not set up yet: the database update has not been applied"} height="max-h-[640px]" cols={[
        { label: "Firm", cell: (a) => (<><span className="block font-medium text-fg">{a.firmName}</span>{a.ssmNo ? <span className="block text-[13px] font-normal text-mute">{a.ssmNo}</span> : null}</>) },
        { label: "Signed by", cell: (a) => (<><span className="block text-fg">{a.signerName}, {a.signerPosition}</span><span className="block text-[13px] font-normal text-mute">{a.accountEmail}</span></>) },
        { label: "Date", cell: (a) => when(a.agreedAt) },
        { label: "Status", cell: (a) => (a.revokedAt ? <span className="text-mute">Ended {when(a.revokedAt)}</span> : <span className="font-medium text-go">Active</span>) },
        { label: "Version", cell: (a) => <span className="font-mono text-[13px] text-mute">{a.version}</span> },
        { label: "PDF", cell: (a) => <a href={`/admin/authorisations/${a.id}/pdf`} className="font-medium text-ice underline underline-offset-2" download>Download</a> },
      ]} />
    </Shell>
  );
}
