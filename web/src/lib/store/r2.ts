import { presignUrl, s3Escape, type Creds } from "./sigv4";

// Cloudflare R2 through its S3 API. Every call is a short-lived presigned URL (sigv4.ts), so the secret never leaves the server
// and never sits in a header that a log could print. Set all four of R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY and
// R2_BUCKET to use it; with any of them missing the app keeps using Vercel Blob (index.ts).

export type R2 = Creds & { host: string; bucket: string };

export function r2Config(env: NodeJS.ProcessEnv = process.env): R2 | null {
  const account = env.R2_ACCOUNT_ID?.trim(), key = env.R2_ACCESS_KEY_ID?.trim(), secret = env.R2_SECRET_ACCESS_KEY?.trim();
  const bucket = env.R2_BUCKET?.trim();
  if (!account || !key || !secret || !bucket) return null;
  if (!/^[a-f0-9]{32}$/i.test(account) || !/^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$/.test(bucket)) return null;
  return { accessKeyId: key, secretAccessKey: secret, region: "auto", bucket, host: `${bucket}.${account.toLowerCase()}.r2.cloudflarestorage.com` };
}

/** The object key of a stored file, from its pathname (`org/case/a.pdf`) or a full URL of either store (old Vercel Blob URLs too). */
export function keyOf(urlOrPath: string, r: R2 | null = r2Config()): string {
  let key: string;
  if (/^http:\/\//i.test(urlOrPath)) throw new Error("not a file store URL"); // no store of ours is plain http (the worker agrees)
  if (!/^https:\/\//i.test(urlOrPath)) key = urlOrPath.replace(/^\/+/, "");
  else {
    const u = new URL(urlOrPath);
    if (u.hostname !== r?.host && !u.hostname.endsWith(".blob.vercel-storage.com")) throw new Error("not a file store URL");
    try { key = decodeURIComponent(u.pathname).replace(/^\/+/, ""); } catch { throw new Error("bad file path"); }
  }
  // fetch would fold `.` and `..` away and send another path than the one signed; no stored file has them. A backslash (zip
  // entries made on Windows) is fine: it is sent escaped (%5C), so the URL parser never takes it for a slash
  if (!key || key.split("/").some((p) => p === "." || p === "..")) throw new Error("bad file path");
  return key;
}

export const urlOf = (r: R2, key: string) => `https://${r.host}/${s3Escape(key, true)}`;

export const signed = (r: R2, method: string, key: string, opts: { expiresSec?: number; query?: Record<string, string>; headers?: Record<string, string> } = {}) =>
  presignUrl(r, { method, host: r.host, path: `/${key}`, query: opts.query, headers: opts.headers, expiresSec: opts.expiresSec ?? 300 });

export class R2Error extends Error {
  constructor(public status: number, what: string) { super(`r2 ${what}: HTTP ${status}`); this.name = "R2Error"; }
}

/** A 404 is "no such file" only for get and head; for the bucket-wide calls it means the bucket itself is wrong. */
async function call(url: string, init: RequestInit, what: string, missingOk = true): Promise<Response> {
  // every call here is safe to send again (get, head, list, delete, and a put of the same bytes to the same key): a dropped
  // connection or a fault on R2's side is tried twice more, as the Vercel Blob client did
  let res: Response | null = null;
  for (const pause of [500, 2000, -1]) {
    try {
      res = await fetch(url, { ...init, cache: "no-store" });
      if ((res.status < 500 && res.status !== 429 && res.status !== 408) || pause < 0) break; // 429 = R2's "slow down": also worth a pause
      await res.body?.cancel().catch(() => {});
    } catch (e) {
      if (init.signal?.aborted) throw e;
      if (pause < 0) throw Object.assign(new R2Error(0, what), { cause: e }); // R2 out of reach: a store failure, not a refusal
    }
    await new Promise<void>((done) => { // a call called off stops waiting at once
      const t = setTimeout(() => { init.signal?.removeEventListener("abort", stop); done(); }, pause);
      const stop = () => { clearTimeout(t); done(); };
      init.signal?.addEventListener("abort", stop, { once: true });
    });
    if (init.signal?.aborted) throw new DOMException("aborted", "AbortError");
  }
  if (!res) throw new R2Error(0, what);
  if (!res.ok && (res.status !== 404 || !missingOk)) {
    await res.body?.cancel().catch(() => {});
    throw new R2Error(res.status, what);
  }
  return res;
}

export async function r2Get(r: R2, key: string, signal?: AbortSignal) {
  const res = await call(signed(r, "GET", key), { signal }, "get");
  if (res.status === 404) {
    if ((await res.text().catch(() => "")).includes("NoSuchBucket")) throw new R2Error(404, "get: no such bucket");
    return null;
  }
  if (!res.body) return null;
  // the size callers check a download against: from the answer, or (a chunked answer has none) from a HEAD of the same file
  const told = res.headers.get("content-length");
  const size = told != null ? Number(told) : (await r2Head(r, key, signal))?.size ?? NaN;
  // no known size would get past every size limit: a failed download, not a file of any size
  if (!Number.isFinite(size) || size < 0) { await res.body.cancel().catch(() => {}); throw new R2Error(0, "get: size unknown"); }
  return { stream: res.body, contentType: res.headers.get("content-type") || "", size };
}

const bucketSeen = new Set<string>();
/** Tests only: forget which buckets were checked. */
export const forgetBucketChecks = () => bucketSeen.clear();

export async function r2Head(r: R2, key: string, signal?: AbortSignal): Promise<{ size: number; contentType: string } | null> {
  const res = await call(signed(r, "HEAD", key), { method: "HEAD", signal }, "head");
  await res.body?.cancel().catch(() => {});
  if (res.status === 404) {
    // a HEAD has no body to tell "no such file" from "no such bucket": the bucket is checked once per server (a wrong one throws)
    if (!bucketSeen.has(r.host)) { await r2List(r, key, undefined, 1, signal); bucketSeen.add(r.host); }
    return null;
  }
  return { size: Number(res.headers.get("content-length") ?? NaN), contentType: res.headers.get("content-type") || "" };
}

export async function r2Put(r: R2, key: string, body: Uint8Array | Blob | ArrayBuffer | string, contentType: string): Promise<void> {
  const res = await call(signed(r, "PUT", key, { headers: { "content-type": contentType } }), {
    method: "PUT", body: body as BodyInit, headers: { "content-type": contentType },
  }, "put");
  if (res.status === 404) { await res.body?.cancel().catch(() => {}); throw new R2Error(404, "put"); }
  await res.body?.cancel().catch(() => {});
}

/** Deleting a file that is not there is a success (S3 answers 204 either way). */
export async function r2Delete(r: R2, key: string): Promise<void> {
  const res = await call(signed(r, "DELETE", key), { method: "DELETE" }, "delete", false);
  await res.body?.cancel().catch(() => {});
}

const xmlText = (s: string) => s
  .replace(/&#x([0-9a-f]+);/gi, (_, h: string) => String.fromCodePoint(parseInt(h, 16)))
  .replace(/&#([0-9]+);/g, (_, d: string) => String.fromCodePoint(parseInt(d, 10)))
  .replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&apos;/g, "'").replace(/&amp;/g, "&");

/** Starts an S3 multipart upload of `key`; the browser then sends the parts (handle-upload.ts). Tried again on a fault like every
 *  call here: a start sent twice only leaves one unused upload, which R2 drops by itself after 7 days. */
export async function r2StartMultipart(r: R2, key: string, contentType: string): Promise<string> {
  const headers = { "content-type": contentType };
  const res = await call(signed(r, "POST", key, { query: { uploads: "" }, headers }), { method: "POST", headers }, "start multipart", false);
  const id = /<UploadId>([\s\S]*?)<\/UploadId>/.exec(await res.text())?.[1];
  if (!id) throw new R2Error(res.status, "start multipart");
  return xmlText(id);
}

export async function r2List(r: R2, prefix: string, cursor?: string, limit = 1000, signal?: AbortSignal) {
  const query: Record<string, string> = { "list-type": "2", prefix, "max-keys": String(limit) };
  if (cursor) query["continuation-token"] = cursor;
  const res = await call(presignUrl(r, { method: "GET", host: r.host, path: "/", query, expiresSec: 300 }), { signal }, "list", false);
  const xml = await res.text();
  const keys = [...xml.matchAll(/<Contents>[\s\S]*?<Key>([\s\S]*?)<\/Key>[\s\S]*?<\/Contents>/g)].map((m) => xmlText(m[1]));
  const next = /<NextContinuationToken>([\s\S]*?)<\/NextContinuationToken>/.exec(xml)?.[1];
  const more = /<IsTruncated>true<\/IsTruncated>/.test(xml) && !!next;
  return { keys, hasMore: more, cursor: more ? xmlText(next!) : undefined };
}

/** Like r2List, with each object's size: for the admin Platforms page's storage total. */
export async function r2ListSized(r: R2, prefix: string, cursor?: string, limit = 1000, signal?: AbortSignal) {
  const query: Record<string, string> = { "list-type": "2", prefix, "max-keys": String(limit) };
  if (cursor) query["continuation-token"] = cursor;
  const res = await call(presignUrl(r, { method: "GET", host: r.host, path: "/", query, expiresSec: 300 }), { signal }, "list", false);
  const xml = await res.text();
  const items = [...xml.matchAll(/<Contents>([\s\S]*?)<\/Contents>/g)].map((m) => ({ size: Number(/<Size>(\d+)<\/Size>/.exec(m[1])?.[1] ?? 0) }));
  const next = /<NextContinuationToken>([\s\S]*?)<\/NextContinuationToken>/.exec(xml)?.[1];
  const more = /<IsTruncated>true<\/IsTruncated>/.test(xml) && !!next;
  return { items, hasMore: more, cursor: more ? xmlText(next!) : undefined };
}
