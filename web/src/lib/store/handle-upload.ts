import { handleUpload as vercelHandleUpload, type HandleUploadBody } from "@vercel/blob/client";
import { keyOf, r2Config, signed, urlOf } from "./r2";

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
  if (Buffer.byteLength(pathname) > 970) throw new UploadRefused("name too long"); // room for a random suffix under R2's 1024 bytes
  if (opts.limits && (size > opts.limits.maximumSizeInBytes || !typeAllowed(type, opts.limits.allowedContentTypes))) throw new UploadRefused("size or type");
  const t = await opts.onBeforeGenerateToken(pathname, p.clientPayload ?? null, !!p.multipart);
  if (t.maximumSizeInBytes != null && size > t.maximumSizeInBytes) throw new UploadRefused("too large");
  if (!typeAllowed(type, t.allowedContentTypes)) throw new UploadRefused("type not allowed");
  const key = t.addRandomSuffix ? withSuffix(pathname) : pathname;
  if (Buffer.byteLength(key) > 1000) throw new UploadRefused("name too long"); // R2 keys stop at 1024 UTF-8 bytes
  const left = t.validUntil ? Math.floor((t.validUntil - Date.now()) / 1000) : 3600;
  if (left <= 0) throw new UploadRefused("expired");
  const headers: Record<string, string> = { "content-type": type, "content-length": String(size) };
  const ticket: R2Ticket = { type: "r2.put", url: signed(r, "PUT", key, { expiresSec: Math.min(left, 3600), headers }), blobUrl: urlOf(r, key), pathname: key, contentType: type };
  return ticket;
}
