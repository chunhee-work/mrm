import "server-only";
import { and, eq } from "drizzle-orm";
import { get, put } from "@/lib/store";
import { db, schema } from "@/db";
import { MAX_BLOB_PATH, unzipBundle } from "@/lib/unzip-bundle";
import { runPool } from "@/lib/pool";

/**
 * The stored path, with the file name cut (its ending kept) so the whole path stays under 1000 UTF-8 bytes (R2 allows 1024) and
 * MAX_BLOB_PATH characters (Vercel Blob). `taken` holds the paths already used for this zip: a cut name that meets one gets
 * `-2`, `-3`, ... before its ending, inside the same limits, so two files never share one stored path.
 */
export function fitPath(folder: string, name: string, taken: Set<string> = new Set(), max = 1000): string {
  const fits = (p: string) => Buffer.byteLength(p) <= max && p.length <= MAX_BLOB_PATH;
  const ext = (/\.[A-Za-z0-9]{1,8}$/.exec(name)?.[0]) ?? "";
  const stem = [...name.slice(0, name.length - ext.length)];
  for (let n = 1; ; n++) {
    const tag = n === 1 ? "" : `-${n}`;
    const s = [...stem];
    while (s.length && !fits(folder + s.join("") + tag + ext)) s.pop();
    const p = folder + s.join("") + tag + ext;
    if (!taken.has(p)) { taken.add(p); return p; }
  }
}

/**
 * A `bundle_zip` case file is opened on the server: its PDFs and photos are stored as ordinary case files
 * (kind pdf / photo) so the reader and the photo desk see them. Safe to repeat: a zip that was already opened is skipped.
 * Throws a plain Error with a short reason when the zip is corrupt, empty or too large (the case then shows Failed).
 * Returns how many files were added.
 */
export async function expandBundles(caseId: string, orgId: string): Promise<number> {
  const rows = await db.select().from(schema.caseFiles).where(eq(schema.caseFiles.caseId, caseId));
  let added = 0;
  for (const z of rows.filter((r) => r.kind === "bundle_zip")) {
    const marker = `/unzipped-${z.id}/`;
    if (rows.some((r) => r.blobUrl.includes(marker))) continue;
    const r = await get(z.blobUrl, { access: "private" });
    if (!r || r.statusCode !== 200) throw new Error(`cannot download ${z.originalName}`);
    const bytes = new Uint8Array(await new Response(r.stream).arrayBuffer());
    let entries;
    try { entries = unzipBundle(bytes); } catch (e) { throw new Error(`${z.originalName}: ${(e as Error).message}`); }
    const seen = new Set<string>();
    const names: string[] = entries.map((e) => {
      let name = e.name; // two folders may hold the same file name
      for (let n = 2; seen.has(name); n++) name = e.name.replace(/(\.[^.]+)?$/, `-${n}$1`);
      seen.add(name);
      return name;
    });
    // One blob store call takes about 1.5 s, so 80 photos one after the other used up most of the call's 300 seconds (a slow day ran
    // out: the case stayed on "Reading documents"). Sixteen at a time; the rows keep the zip's order.
    const opened: (typeof schema.caseFiles.$inferInsert)[] = new Array(entries.length);
    const used = new Set<string>();
    const paths = names.map((n) => fitPath(`${orgId}/${caseId}${marker}`, n, used));
    await runPool(entries.length, 16, async (i) => {
      const e = entries[i];
      const b = await put(paths[i], Buffer.from(e.bytes), { access: "private", contentType: e.type, addRandomSuffix: false, allowOverwrite: true });
      opened[i] = { caseId, kind: e.kind, blobUrl: b.url, originalName: names[i], size: e.bytes.length };
    });
    // All rows in one statement, after every blob is stored: a failure halfway leaves no marker row, so the next read opens
    // the whole zip again (the blobs are overwritten) instead of taking a partial set as "already opened".
    await db.insert(schema.caseFiles).values(opened);
    added += opened.length;
    await db.insert(schema.caseEvents).values({ caseId, step: "read_docs", message: `Opened ${z.originalName}: ${entries.length} file(s)` });
  }
  return added;
}
