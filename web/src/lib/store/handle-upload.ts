import { handleUpload as vercelHandleUpload, type HandleUploadBody } from "@vercel/blob/client";
import { keyOf, r2Config, r2StartMultipart, signed, urlOf } from "./r2";

// The server half of a browser upload. With R2 the browser gets one presigned PUT URL for exactly this path, this type and this
// size (all three are signed, so R2 refuses anything else). Without R2 it is Vercel Blob's own handleUpload, unchanged.
// The request body is Vercel's shape (`blob.generate-client-token`) plus the file's size and type, so one page code serves both.

export type TokenOptions = {
  allowedContentTypes?: readonly string[];
  maximumSizeInBytes?: number;
  addRandomSuffix?: boolean;
  /** Not enforced on R2: every route here either overwrites on purpose or adds a random suffix. */
  allowOverwrite?: boolean;
  validUntil?: number;
};

export type UploadBody = HandleUploadBody & { payload?: { pathname?: string; clientPayload?: string | null; multipart?: boolean; size?: number; contentType?: string } };

export type R2Ticket = { type: "r2.put"; url: string; blobUrl: string; pathname: string; contentType: string };
/** A big file goes up in parts of `partSize` bytes (the last one shorter), each with its own URL signed for its length, so a
 *  dropped connection only sends that part again. `complete` joins them (body: the parts' ETags), `abort` drops them. */
export type R2MultiTicket = {
  type: "r2.multipart"; parts: string[]; partSize: number; complete: string; abort: string; check: string; blobUrl: string; pathname: string; contentType: string;
};

/** Parts of 10 MiB (R2 wants all but the last the same size, at least 5 MiB); a file of two parts or less goes up in one PUT. */
export const PART_SIZE = 10 * 1024 * 1024;
/** Joining or dropping the parts is signed for a day: a slow upload whose last part only just made it can still be joined.
 *  Only parts already sent with their own (shorter) URLs can be joined, so this lets nothing new in. */
const JOIN_SECS = 24 * 3600;
export const partSizes = (size: number, part = PART_SIZE) =>
  Array.from({ length: Math.ceil(size / part) }, (_, i) => Math.min(part, size - i * part));

/** A case keeps a file's URL in at most 1000 characters (case-body.ts). */
const MAX_URL = 1000;

export class UploadRefused extends Error { constructor(m: string) { super(m); this.name = "UploadRefused"; } }

const randomSuffix = () => {
  const abc = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789";
  return Array.from(crypto.getRandomValues(new Uint8Array(21)), (b) => abc[b % abc.length]).join("");
};

/** `a/b/report.pdf` -> `a/b/report-<21 letters>.pdf`, as Vercel Blob names a file with a random suffix. */
export const withSuffix = (path: string, suffix = randomSuffix()) => {
  const slash = path.lastIndexOf("/"), dot = path.lastIndexOf(".");
  return dot > slash + 1 ? `${path.slice(0, dot)}-${suffix}${path.slice(dot)}` : `${path}-${suffix}`;
};

export const typeAllowed = (type: string, allowed?: readonly string[]) =>
  !allowed || allowed.some((a) => a === type || (a.endsWith("/*") && type.startsWith(a.slice(0, -1))));

export async function handleUpload(opts: {
  body: UploadBody;
  request: Request;
  onBeforeGenerateToken: (pathname: string, clientPayload: string | null, multipart: boolean) => Promise<TokenOptions>;
  /** The route's fixed limits, checked before onBeforeGenerateToken (which counts tokens and notes the upload). */
  limits?: { allowedContentTypes: readonly string[]; maximumSizeInBytes: number };
}): Promise<unknown> {
  const r = r2Config();
  if (!r) return vercelHandleUpload(opts as Parameters<typeof vercelHandleUpload>[0]);
  const b = opts.body;
  if (!b || b.type !== "blob.generate-client-token" || !b.payload || typeof b.payload.pathname !== "string") throw new UploadRefused("bad request");
  const p = b.payload;
  let pathname: string;
  try { pathname = keyOf(p.pathname!, r); } catch { throw new UploadRefused("bad path"); }
  const size = p.size, type = String(p.contentType ?? "");
  // checked before the route's own checks, which count an upload token and note the upload
  if (typeof size !== "number" || !Number.isSafeInteger(size) || size <= 0) throw new UploadRefused("no size");
  if (!type) throw new UploadRefused("no type");
  // room for a random suffix under R2's 1024 bytes, and under the 1000 characters a case keeps for a file's URL
  if (Buffer.byteLength(pathname) > 970 || urlOf(r, pathname).length > MAX_URL - 22) throw new UploadRefused("name too long");
  if (opts.limits && (size > opts.limits.maximumSizeInBytes || !typeAllowed(type, opts.limits.allowedContentTypes))) throw new UploadRefused("size or type");
  const t = await opts.onBeforeGenerateToken(pathname, p.clientPayload ?? null, !!p.multipart);
  if (t.maximumSizeInBytes != null && size > t.maximumSizeInBytes) throw new UploadRefused("too large");
  if (!typeAllowed(type, t.allowedContentTypes)) throw new UploadRefused("type not allowed");
  const key = t.addRandomSuffix ? withSuffix(pathname) : pathname;
  if (Buffer.byteLength(key) > 1000 || urlOf(r, key).length > MAX_URL) throw new UploadRefused("name too long"); // R2 keys stop at 1024 UTF-8 bytes
  const left = t.validUntil ? Math.floor((t.validUntil - Date.now()) / 1000) : Infinity;
  if (left <= 0) throw new UploadRefused("expired");
  // a route that sets no end: a part URL lasts a day (a big file on a slow line can take hours; an upload id is used once), a
  // single PUT an hour, as Vercel's token did (it could be sent again). A route's own end (photos: 3 minutes) holds for all of them,
  // the join and drop a few minutes past it at most, so a stored photo can never be written over long after.
  const expiresSec = Math.min(left, 3600);
  const partSecs = Math.min(left, JOIN_SECS), joinSecs = Math.min(left + 300, JOIN_SECS);
  if (p.multipart && size > 2 * PART_SIZE) {
    const uploadId = await r2StartMultipart(r, key, type);
    const parts = partSizes(size).map((n, i) => signed(r, "PUT", key, { expiresSec: partSecs, query: { partNumber: String(i + 1), uploadId }, headers: { "content-length": String(n) } }));
    const ticket: R2MultiTicket = {
      type: "r2.multipart", parts, partSize: PART_SIZE, blobUrl: urlOf(r, key), pathname: key, contentType: type,
      complete: signed(r, "POST", key, { expiresSec: joinSecs, query: { uploadId } }), // type not signed: some browsers add ";charset=UTF-8"
      abort: signed(r, "DELETE", key, { expiresSec: joinSecs, query: { uploadId } }),
      check: signed(r, "HEAD", key, { expiresSec: joinSecs }),
    };
    return ticket;
  }
  const headers: Record<string, string> = { "content-type": type, "content-length": String(size) };
  const ticket: R2Ticket = { type: "r2.put", url: signed(r, "PUT", key, { expiresSec, headers }), blobUrl: urlOf(r, key), pathname: key, contentType: type };
  return ticket;
}
