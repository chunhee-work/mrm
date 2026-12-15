import "server-only";
import { sql } from "drizzle-orm";
import { db } from "@/db";
import { PAGE } from "@/lib/admin/queries";

export type AdminAuthRow = { id: string; firmName: string; ssmNo: string | null; signerName: string; signerPosition: string; accountEmail: string; agreedAt: string; revokedAt: string | null; version: string };
export type StatusFilter = "all" | "active" | "revoked";
// the database column has no time zone and the raw driver returns it as text: read it as UTC, whatever zone the server runs in
const utc = (v: unknown) => (v instanceof Date ? v : new Date(String(v).replace(" ", "T") + "Z"));
const esc = (s: string) => s.replace(/[\\%_]/g, (c) => `\\${c}`);

/** The owner's list of signed forms. Search looks in firm, signer, position and account email; status filters active / ended. */
export async function authorisationList(q: string, status: StatusFilter, page: number) {
  const like = q.trim() ? `%${esc(q.trim())}%` : null;
  const st = status === "active" ? sql`a.revoked_at IS NULL` : status === "revoked" ? sql`a.revoked_at IS NOT NULL` : sql`true`;
  const where = sql`${st} AND (${like}::text IS NULL OR a.firm_name ILIKE ${like} OR a.signer_name ILIKE ${like} OR a.signer_position ILIKE ${like} OR a.account_email ILIKE ${like} OR a.ssm_no ILIKE ${like})`;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const run = async (s: any) => ((await db.execute(s)) as any).rows ?? [];
  const [list, tot] = await Promise.all([
    run(sql`SELECT a.id, a.firm_name, a.ssm_no, a.signer_name, a.signer_position, a.account_email, a.agreed_at, a.revoked_at, a.wording_version FROM login_authorisations a WHERE ${where} ORDER BY a.agreed_at DESC LIMIT ${PAGE} OFFSET ${Math.max(0, page) * PAGE}`),
    run(sql`SELECT count(*)::int n FROM login_authorisations a WHERE ${where}`),
  ]);
  return {
    total: Number(tot[0]?.n ?? 0),
    rows: list.map((r: Record<string, unknown>): AdminAuthRow => ({
      id: String(r.id), firmName: String(r.firm_name), ssmNo: (r.ssm_no as string | null) ?? null, signerName: String(r.signer_name), signerPosition: String(r.signer_position),
      accountEmail: String(r.account_email), agreedAt: utc(r.agreed_at).toISOString(), revokedAt: r.revoked_at ? utc(r.revoked_at).toISOString() : null, version: String(r.wording_version),
    })),
  };
}
