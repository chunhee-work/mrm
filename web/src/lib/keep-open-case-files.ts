import { and, eq, isNull, lt, ne, sql } from "drizzle-orm";
import { db, schema } from "@/db";

/**
 * Open cases keep their files while they are moving (owner 2026-12-09, "豁免"; then: a case stuck for 30 days is removed too, so a case with
 * no activity since its last write is not written again and its files expire like a closed case's). Activity = a worker event, a job, or the case being made. The storage bucket deletes every file 30 days after it was last written
 * (lifecycle rule), so a case that is still open after FIRST_DAYS gets its files written again, by `rewrite`, and then every
 * EVERY_DAYS while it stays open. A closed or deleted case is left alone and its files expire. The last run is remembered in
 * audit_log (action `files.keep`, detail = case id), so no new table is needed.
 */
export const FIRST_DAYS = 20;
export const EVERY_DAYS = 10;
// The FIRST write looks back FIRST_DAYS instead (review r5): nothing is written before day 20, so a case last touched on day 10
// was "idle" on every run from day 20 on and lost its files on day 30, only 20 days after its last activity.
// review r12: after the first write a case is written again only when it had activity AFTER its last write (it was "in the last
// 5 days" before, so activity on day 4.9 after a write was never followed by one, and the files went ~25 days after it). Any
// activity is now followed by a write at or after it, so the files expire 30 days or more after the last activity.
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
      sql`GREATEST(${c.createdAt}, COALESCE((SELECT max(e.at) FROM case_events e WHERE e.case_id = ${c.id}), ${c.createdAt}), COALESCE((SELECT max(j.created_at) FROM jobs j WHERE j.case_id = ${c.id}), ${c.createdAt})) > COALESCE((SELECT max(a.at) FROM audit_log a WHERE a.action = 'files.keep' AND a.detail = ${c.id}::text), ${new Date(now.getTime() - FIRST_DAYS * 86_400_000).toISOString()}::timestamp)`,
      sql`NOT EXISTS (SELECT 1 FROM audit_log a WHERE a.action = 'files.keep' AND a.detail = ${c.id}::text AND a.at > ${new Date(now.getTime() - EVERY_DAYS * 86_400_000).toISOString()}::timestamp)`))
    // oldest case first: it is the closest to its files expiring. A case the last run ran out of time on goes LAST and goes on
    // from where it stopped (`files.keep.try`, detail = "<case id>:<files done>"): before, one big case was first every night,
    // never finished, and no later case was ever reached, so their files expired while they were open (review 2026-12-18).
    .orderBy(sql`EXISTS (SELECT 1 FROM audit_log a WHERE a.action = 'files.keep.try' AND a.detail LIKE ${c.id}::text || ':%' AND a.at > ${new Date(now.getTime() - 2 * 86_400_000).toISOString()}::timestamp)`, c.createdAt)
    .limit(opts.limit ?? 40);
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
      paths.sort(); // one order every run
      // where the last run stopped: the last PATH it finished (not a position: the list changes between runs when a photo is
      // discarded or a file replaced, and a position would then skip a file, which would expire on an open case)
      const tried = await db.select({ d: schema.auditLog.detail }).from(schema.auditLog)
        .where(and(eq(schema.auditLog.action, "files.keep.try"), sql`${schema.auditLog.detail} LIKE ${k.id + ":%"}`, sql`${schema.auditLog.at} > ${new Date(now.getTime() - EVERY_DAYS * 86_400_000).toISOString()}::timestamp`))
        .orderBy(sql`${schema.auditLog.at} DESC`).limit(1);
      const last = tried[0]?.d ? tried[0].d.slice(k.id.length + 1) : "";
      const todo = last ? paths.filter((p) => p > last) : paths;
      const mark = (path: string) => db.insert(schema.auditLog).values({ orgId: k.orgId, userId: null, action: "files.keep.try", detail: `${k.id}:${path}` }).then(() => {}, () => {});
      let n = 0;
      // before the first batch: a run the platform kills inside it (a file too big to finish in time) must still leave a mark, or
      // this case would stay at the front and block every later case, night after night (review 2026-12-18 round 4)
      if (todo.length) await mark(last);
      // the same stopping point for the third night: a file in the next batch outlasts the function every time (review r5). That
      // batch is then done one file at a time, each marked BEFORE it is written, so the run that dies in the big file leaves the
      // mark on it and the next night goes on behind it (that one file is given up, and said in the log), instead of this case
      // never finishing and every file behind it expiring.
      const sameSpot = await db.select({ n: sql<number>`count(*)::int` }).from(schema.auditLog)
        .where(and(eq(schema.auditLog.action, "files.keep.try"), eq(schema.auditLog.detail, `${k.id}:${last}`), sql`${schema.auditLog.at} > ${new Date(now.getTime() - EVERY_DAYS * 86_400_000).toISOString()}::timestamp`));
      let start = 0;
      if (todo.length && (sameSpot[0]?.n ?? 0) >= 3) {
        console.error("keeping the files of an open case: stuck at the same file for 3 runs, going one file at a time", k.id);
        for (; start < Math.min(PARALLEL, todo.length); start++) {
          if (Date.now() - t0 > BUDGET_MS) throw new OutOfTime();
          await mark(todo[start]);
          if (await rewrite(todo[start])) n++;
        }
      }
      for (let i = start; i < todo.length; i += PARALLEL) {
        if (Date.now() - t0 > BUDGET_MS) throw new OutOfTime(); // no `files.keep` mark: the case is not done; the try mark below says where to go on
        const part = todo.slice(i, i + PARALLEL);
        n += (await Promise.all(part.map(rewrite))).filter(Boolean).length;
        // any batch may be the last thing this function does (a big file can outlast the platform's limit): the mark after every
        // batch moves a killed run's case to the back and lets it go on from here
        if (i + PARALLEL < todo.length) await mark(part[part.length - 1]);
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
