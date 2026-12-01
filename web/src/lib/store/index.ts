import * as vercel from "@vercel/blob";
import { BlobNotFoundError } from "@vercel/blob";
import { keyOf, r2Config, r2Delete, r2Get, r2Head, r2List, r2Put, urlOf } from "./r2";

// The one door to the private file store for the server. Cloudflare R2 when R2_* is set (r2.ts), Vercel Blob otherwise
// (local tests, and production until the R2 keys are in). Same shapes as the @vercel/blob calls the app used before, so
// callers did not change. Old Vercel URLs still in the database are read from R2 by their pathname (the files are copied
// over under the same pathnames).

export { BlobNotFoundError };

type Body = Buffer | Uint8Array | Blob | ArrayBuffer | string;

export const usingR2 = () => r2Config() !== null;

/**
 * While old files may still sit only in Vercel Blob (before the copy, or uploaded between the copy and the switch), a file R2
 * does not have is looked for there too, as long as the Vercel token is still set. A locked store, a revoked token or a missing
 * file there counts as "not found"; a time-out or a fault is thrown.
 */
const vercelToo = () => !!process.env.BLOB_READ_WRITE_TOKEN?.trim();
/** A bare pathname or a Vercel URL can have an old copy in Vercel; an R2 URL never does. */
const mayBeInVercel = (u: string) => !/^https?:/i.test(u) || /^https:\/\/[^/]+\.blob\.vercel-storage\.com\//i.test(u);
/** Only "not there" (or the locked old store) means not found; a time-out or a fault is thrown, so callers can try again. */
const notFound = <T>(v: T) => (e: unknown): T => {
  // (a revoked old token too: whatever is there cannot be reached any more)
  if (e instanceof BlobNotFoundError || e instanceof vercel.BlobStoreSuspendedError || e instanceof vercel.BlobStoreNotFoundError || e instanceof vercel.BlobAccessError) return v;
  // get() reports a locked store or a missing file only as a plain BlobError naming the status
  if (e instanceof vercel.BlobError && /\b(403|404)\b/.test(e.message)) return v;
  throw e;
};

export async function get(urlOrPath: string, opts: { access: "private"; abortSignal?: AbortSignal }) {
  const r = r2Config();
  if (!r) return vercel.get(urlOrPath, opts);
  const key = keyOf(urlOrPath);
  const o = await r2Get(r, key, opts.abortSignal);
  if (!o) return vercelToo() && mayBeInVercel(urlOrPath) ? vercel.get(urlOrPath, opts).catch(notFound(null)) : null;
  return { statusCode: 200 as const, stream: o.stream, blob: { contentType: o.contentType, size: o.size, pathname: key, url: urlOf(r, key) } };
}

export async function head(urlOrPath: string, opts: { abortSignal?: AbortSignal } = {}): Promise<{ size: number; contentType: string }> {
  const r = r2Config();
  if (!r) return vercel.head(urlOrPath, opts);
  const o = await r2Head(r, keyOf(urlOrPath), opts.abortSignal);
  if (!o) {
    const v = vercelToo() && mayBeInVercel(urlOrPath) ? await vercel.head(urlOrPath, opts).catch(notFound(null)) : null;
    if (v) return v;
    throw new BlobNotFoundError();
  }
  return o;
}

/** Always private, never a random suffix, overwrites (every server-side caller wants exactly that). */
export async function put(pathname: string, body: Body, opts: { contentType: string; access?: "private"; addRandomSuffix?: false; allowOverwrite?: true }): Promise<{ url: string; pathname: string }> {
  const r = r2Config();
  if (!r) {
    const b = await vercel.put(pathname, body as Buffer, { access: "private", contentType: opts.contentType, addRandomSuffix: false, allowOverwrite: true });
    return { url: b.url, pathname: b.pathname };
  }
  const key = keyOf(pathname);
  await r2Put(r, key, body instanceof Buffer ? new Uint8Array(body.buffer, body.byteOffset, body.byteLength) : body, opts.contentType);
  return { url: urlOf(r, key), pathname: key };
}

/** One or many; a file that is already gone is fine. */
export async function del(urlOrPaths: string | string[]): Promise<void> {
  const r = r2Config();
  if (!r) return vercel.del(urlOrPaths);
  const all = Array.isArray(urlOrPaths) ? urlOrPaths : [urlOrPaths];
  const keys = all.map((u) => keyOf(u, r)); // every key checked before anything is deleted
  for (let i = 0; i < keys.length; i += 16) await Promise.all(keys.slice(i, i + 16).map((k) => r2Delete(r, k)));
  // while old files still sit in Vercel Blob too, their Vercel copy goes as well, by URL or by pathname (best effort: that store
  // may be locked; R2-only URLs are not sent there)
  const old = all.filter(mayBeInVercel);
  // the old copy from before R2 must go too: while the token is set, a read that misses R2 still looks there, so a copy left behind
  // would bring the file back. A locked or gone old store is fine (nothing can be read from it either); any other failure is thrown
  // so the caller keeps its rows and tries again (deleting from R2 again is harmless)
  if (old.length && vercelToo()) await vercel.del(old).catch(notFound(undefined));
}

export async function list(opts: { prefix: string; cursor?: string; limit?: number }): Promise<{ blobs: { pathname: string; url: string }[]; hasMore: boolean; cursor?: string }> {
  const r = r2Config();
  if (!r) {
    const p = await vercel.list(opts);
    return { blobs: p.blobs.map((b) => ({ pathname: b.pathname, url: b.url })), hasMore: p.hasMore, cursor: p.cursor };
  }
  // while old files may still sit in Vercel only, the R2 pages are followed by Vercel's (cursor "v:<theirs>"). Callers delete
  // what they list by pathname-bearing URL: an R2 URL for R2 files, the Vercel URL for Vercel ones, so del() reaches both
  if (opts.cursor?.startsWith("v:")) {
    const p = await vercel.list({ prefix: opts.prefix, cursor: opts.cursor.slice(2) || undefined, limit: opts.limit }).catch(notFound(null));
    if (!p) return { blobs: [], hasMore: false };
    return { blobs: p.blobs.map((b) => ({ pathname: b.pathname, url: b.url })), hasMore: p.hasMore, cursor: p.hasMore && p.cursor ? `v:${p.cursor}` : undefined };
  }
  const p = await r2List(r, opts.prefix, opts.cursor, opts.limit ?? 1000);
  const blobs = p.keys.map((k) => ({ pathname: k, url: urlOf(r, k) }));
  if (!p.hasMore && vercelToo()) return { blobs, hasMore: true, cursor: "v:" };
  return { blobs, hasMore: p.hasMore, cursor: p.cursor };
}
export const notFoundForTest = notFound;
