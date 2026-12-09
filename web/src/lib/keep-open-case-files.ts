import { and, eq, isNull, lt, ne, sql } from "drizzle-orm";
import { db, schema } from "@/db";

/**
 * Open cases keep their files while they are moving (owner 2026-12-09, "豁免"; then: a case stuck for 30 days is removed too, so a case with
 * no activity for IDLE_DAYS is not written again and its files expire like a closed case's). Activity = a worker event, a job, or the case being made. The storage bucket deletes every file 30 days after it was last written
 * (lifecycle rule), so a case that is still open after FIRST_DAYS gets its files written again, by `rewrite`, and then every
 * EVERY_DAYS while it stays open. A closed or deleted case is left alone and its files expire. The last run is remembered in
 * audit_log (action `files.keep`, detail = case id), so no new table is needed.
 */
export const FIRST_DAYS = 20;
export const EVERY_DAYS = 10;
export const IDLE_DAYS = 5; // not written again once nothing happened for this long: the files then expire 30 days after the last write, about 30-35 days after the last activity
export type KeepResult = { cases: number; files: number; failed: number; partial?: number };
const PARALLEL = 8;
class OutOfTime extends Error {}

const BUDGET_MS = 45_000;
const bareOf = (p: string) => { try { return /^https?:\/\//.test(p) ? decodeURIComponent(new URL(p).pathname.replace(/^\//, "")) : p; } catch { return p; } };

export async function keepOpenCaseFiles(rewrite: (path: string) => Promise<boolean>, opts: { now?: Date; limit?: number; listPrefix?: (prefix: string) => Promise<string[]> } = {}): Promise<KeepResult> {
  const now = opts.now ?? new Date();
  const c = schema.cases;
  const due = await db.select({ id: c.id, orgId: c.orgId }).from(c)
    .where(and(isNull(c.deletedAt), ne(c.status, "done"), lt(c.createdAt, new Date(now.getTime() - FIRST_DAYS * 86_400_000)),
      sql`GREATEST(${c.createdAt}, COALESCE((SELECT max(e.at) FROM case_events e WHERE e.case_id = ${c.id}), ${c.createdAt}), COALESCE((SELECT max(j.created_at) FROM jobs j WHERE j.case_id = ${c.id}), ${c.createdAt})) > ${new Date(now.getTime() - IDLE_DAYS * 86_400_000).toISOString()}::timestamp`,
      sql`NOT EXISTS (SELECT 1 FROM audit_log a WHERE a.action = 'files.keep' AND a.detail = ${c.id}::text AND a.at > ${new Date(now.getTime() - EVERY_DAYS * 86_400_000).toISOString()}::timestamp)`))
    .orderBy(c.createdAt).limit(opts.limit ?? 40); // oldest case first: it is the closest to its files expiring
  const out: KeepResult = { cases: 0, files: 0, failed: 0 };
  const t0 = Date.now();
  for (const k of due) {
    if (Date.now() - t0 > BUDGET_MS) break; // the rest is picked up by the next run (well inside the 30 days)
    try {
      const files = await db.select({ p: schema.caseFiles.blobUrl }).from(schema.caseFiles).where(eq(schema.caseFiles.caseId, k.id));
      const photos = await db.select({ p: schema.casePhotos.blobPath, t: schema.casePhotos.thumbPath }).from(schema.casePhotos).where(eq(schema.casePhotos.caseId, k.id));
      const shots = await db.select({ p: schema.caseScreenshots.blobPathname }).from(schema.caseScreenshots).where(eq(schema.caseScreenshots.caseId, k.id));
      const ups = await db.select({ p: schema.photoUploads.path }).from(schema.photoUploads).where(eq(schema.photoUploads.caseId, k.id));
      const stray = opts.listPrefix ? [...await opts.listPrefix(`${k.orgId}/${k.id}/`), ...await opts.listPrefix(`${k.orgId}/${k.id}-add-`)] : [];
      const paths = [...new Set([...stray, ...files.map((f) => f.p), ...photos.flatMap((p) => [p.p, p.t]), ...shots.map((s) => s.p), ...ups.map((u) => u.p)].filter(Boolean).map((p) => bareOf(p as string)))];
      let n = 0;
      for (let i = 0; i < paths.length; i += PARALLEL) {
        if (Date.now() - t0 > BUDGET_MS) throw new OutOfTime(); // no mark is written: the case is first in line again next run
        n += (await Promise.all(paths.slice(i, i + PARALLEL).map(rewrite))).filter(Boolean).length;
      }
      await db.insert(schema.auditLog).values({ orgId: k.orgId, userId: null, action: "files.keep", detail: k.id }); // last: a failed case is tried again
      out.cases++; out.files += n;
    } catch (e) {
      if (e instanceof OutOfTime) { out.partial = (out.partial ?? 0) + 1; break; } // not a failure: the run only ran out of time
      out.failed++;
      console.error("keeping the files of an open case failed", k.id, e);
    }
  }
  return out;
}
