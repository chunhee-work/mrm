import "server-only";
import { and, eq } from "drizzle-orm";
import { get, put } from "@/lib/store";
import { db, schema } from "@/db";
import { unzipBundle } from "@/lib/unzip-bundle";
import { runPool } from "@/lib/pool";

/**
 * A `bundle_zip` case file is opened on the server: its PDFs and photos are stored as ordinary case files
 * (kind pdf / photo) so the reader and the photo desk see them. Safe to repeat: a zip that was already opened is skipped.
 * Throws a plain Error with a short reason when the zip is corrupt, empty or too large (the case then shows Failed).
 * Returns how many files were added.
 */
/** The stored path, with the file name cut (its ending kept) so the whole path stays under 1000 UTF-8 bytes (R2's limit is 1024). */
export function fitPath(folder: string, name: string, max = 1000): string {
  if (Buffer.byteLength(folder + name) <= max) return folder + name;
  const ext = (/\.[A-Za-z0-9]{1,8}$/.exec(name)?.[0]) ?? "";
  let stem = [...name.slice(0, name.length - ext.length)];
  while (stem.length && Buffer.byteLength(folder + stem.join("") + ext) > max) stem.pop();
  return folder + stem.join("") + ext;
}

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
    await runPool(entries.length, 16, async (i) => {
      const e = entries[i];
      const b = await put(fitPath(`${orgId}/${caseId}${marker}`, names[i]), Buffer.from(e.bytes), { access: "private", contentType: e.type, addRandomSuffix: false, allowOverwrite: true });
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
