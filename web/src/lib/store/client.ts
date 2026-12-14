"use client";
import { put as vercelPut } from "@vercel/blob/client";

// The browser half of an upload (handle-upload.ts is the server half). It asks `handleUploadUrl` for a ticket with the file's
// size and type; with R2 the answer is a presigned PUT URL the file goes to directly, otherwise a Vercel Blob client token.

const EXT_TYPES: Record<string, string> = {
  pdf: "application/pdf", zip: "application/zip", jpg: "image/jpeg", jpeg: "image/jpeg", png: "image/png", webp: "image/webp", heic: "image/heic",
};

/** What the file is: the type given, else from its name's ending (as Vercel Blob decides it), else what the browser says. */
export function typeOf(path: string, body: Blob, given?: string): string {
  if (given) return given;
  const ext = path.toLowerCase().match(/\.([a-z0-9]+)$/)?.[1] ?? "";
  return EXT_TYPES[ext] || body.type || "application/octet-stream";
}

export type UploadOptions = {
  access: "private";
  handleUploadUrl: string;
  clientPayload?: string;
  contentType?: string;
  multipart?: boolean;
  abortSignal?: AbortSignal;
  onUploadProgress?: (p: { loaded: number; total: number; percentage: number }) => void;
  /** R2: the PUT starts again from 0 (a dropped connection); progress before it no longer counts. */
  onRetry?: () => void;
  /** A ticket got ahead of time (fetchTickets): the file goes straight up, no ticket request of its own. */
  ticket?: Ticket;
};

/** status 0 = the network dropped, 5xx = R2's fault: both are tried again. */
class PutFailed extends Error { constructor(public status: number) { super(status ? `upload failed: HTTP ${status}` : "upload failed: network"); } }
const RETRY_WAITS = [2000, 6000];
/** A pause that ends at once, as an AbortError, when the upload is called off. */
const wait = (ms: number, signal?: AbortSignal) => new Promise<void>((resolve, reject) => {
  const t = setTimeout(() => { signal?.removeEventListener("abort", off); resolve(); }, ms);
  const off = () => { clearTimeout(t); reject(new DOMException("aborted", "AbortError")); };
  signal?.addEventListener("abort", off, { once: true });
});

/** One request with a body; resolves with the answer's ETag (a part's, for multipart) and text. */
function xhrSend(method: string, url: string, body: Blob | string, type: string | undefined, signal: AbortSignal | undefined,
  progress?: (loaded: number) => void): Promise<{ etag: string; text: string }> {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open(method, url);
    if (type) x.setRequestHeader("content-type", type);
    x.upload.onprogress = (e) => progress?.(e.loaded);
    x.onload = () => (x.status >= 200 && x.status < 300 ? resolve({ etag: x.getResponseHeader("etag") ?? "", text: x.responseText }) : reject(new PutFailed(x.status)));
    x.onerror = () => reject(new PutFailed(0));
    x.onabort = () => reject(new DOMException("aborted", "AbortError"));
    if (signal) {
      if (signal.aborted) { reject(new DOMException("aborted", "AbortError")); return; }
      const stop = () => x.abort();
      signal.addEventListener("abort", stop, { once: true });
      x.onloadend = () => signal.removeEventListener("abort", stop);
    }
    x.send(body);
  });
}

const retryable = (e: unknown) => e instanceof PutFailed && (e.status === 0 || e.status >= 500);

/** Up to 3 tries: a dropped connection or a server fault waits and goes again (same URL, same bytes); anything else is final. */
async function tries<T>(go: () => Promise<T>, signal: AbortSignal | undefined, again: () => void): Promise<T> {
  for (let i = 0; ; i++) {
    try { return await go(); } catch (e) {
      if (!retryable(e) || i >= RETRY_WAITS.length || signal?.aborted) throw e;
      await wait(RETRY_WAITS[i], signal);
      again();
    }
  }
}

/** Is the joined file on R2, at its full size? */
async function isThere(check: string, size: number, signal?: AbortSignal): Promise<boolean> {
  try {
    const r = await fetch(check, { method: "HEAD", signal, cache: "no-store" });
    return r.ok && Number(r.headers.get("content-length")) === size;
  } catch { return false; }
}

const xmlEscape = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

/**
 * A big file in parts, three at a time. A part that fails is sent again on its own (the parts already up stay up); when one
 * part cannot go up at all, the others stop and the upload is dropped on R2, so no half file is left behind.
 */
async function sendParts(t: MultiTicket, body: Blob, opts: UploadOptions): Promise<void> {
  const stop = new AbortController();
  const off = () => stop.abort();
  opts.abortSignal?.addEventListener("abort", off, { once: true });
  if (opts.abortSignal?.aborted) stop.abort();
  const sent = t.parts.map(() => 0), etags: string[] = [];
  const report = () => {
    const loaded = Math.min(body.size, sent.reduce((a, b) => a + b, 0));
    opts.onUploadProgress?.({ loaded, total: body.size, percentage: Math.round((loaded / body.size) * 10000) / 100 });
  };
  let next = 0;
  const lane = async () => {
    while (next < t.parts.length && !stop.signal.aborted) {
      const i = next++;
      const part = body.slice(i * t.partSize, Math.min((i + 1) * t.partSize, body.size));
      const r = await tries(() => xhrSend("PUT", t.parts[i], part, undefined, stop.signal, (n) => { sent[i] = n; report(); }), stop.signal,
        () => { sent[i] = 0; report(); opts.onRetry?.(); });
      if (!r.etag) throw new Error("upload: R2 gave no ETag for a part (bucket CORS must expose ETag)");
      etags[i] = r.etag; sent[i] = part.size; report();
    }
  };
  try {
    report();
    await Promise.all([lane(), lane(), lane()].map((p) => p.catch((e) => { stop.abort(); throw e; })));
    if (stop.signal.aborted) throw new DOMException("aborted", "AbortError");
    opts.onRetry?.(); // the join sends no bytes: a new start for a stall guard, not a stall
    const xml = `<CompleteMultipartUpload>${etags.map((e, i) => `<Part><PartNumber>${i + 1}</PartNumber><ETag>${xmlEscape(e)}</ETag></Part>`).join("")}</CompleteMultipartUpload>`;
    // a join sent again after its answer was lost finds the upload already gone (404): it counts only when the file is there, whole
    let sentOnce = false;
    await tries(async () => {
      try {
        const r = await xhrSend("POST", t.complete, xml, "application/xml", opts.abortSignal);
        if (/<Error>/.test(r.text)) throw new PutFailed(500); // S3 can answer 200 and still fail the join: tried again like a 5xx
        return r;
      } catch (e) {
        if (sentOnce && e instanceof PutFailed && e.status === 404 && await isThere(t.check, body.size, opts.abortSignal)) return { etag: "", text: "" };
        throw e;
      } finally { sentOnce = true; }
    }, opts.abortSignal, () => {});
  } catch (e) {
    void fetch(t.abort, { method: "DELETE" }).catch(() => {}); // best effort: R2 also drops unfinished uploads by itself after 7 days
    throw e;
  } finally {
    opts.abortSignal?.removeEventListener("abort", off);
  }
}

export type Ticket = { type?: string; url?: string; blobUrl?: string; pathname?: string; clientToken?: string };
type MultiTicket = { type: "r2.multipart"; parts: string[]; partSize: number; complete: string; abort: string; check: string; blobUrl: string; pathname: string };

async function ticketFor(pathname: string, body: Blob, type: string, opts: UploadOptions): Promise<Ticket> {
  const res = await fetch(opts.handleUploadUrl, {
    method: "POST", headers: { "content-type": "application/json" }, signal: opts.abortSignal,
    body: JSON.stringify({ type: "blob.generate-client-token", payload: { pathname, clientPayload: opts.clientPayload ?? null, multipart: !!opts.multipart, size: body.size, contentType: type } }),
  });
  if (!res.ok) throw new Error(`upload token refused: HTTP ${res.status}`);
  return (await res.json()) as Ticket;
}

/** Tickets for many files in ONE request (R2 only). Any failure answers null: each file then asks for its own ticket as before. */
export async function fetchTickets(handleUploadUrl: string, items: { pathname: string; body: Blob; contentType?: string; multipart?: boolean; clientPayload?: string }[], signal?: AbortSignal): Promise<(Ticket | null)[] | null> {
  try {
    signal ??= typeof AbortSignal.timeout === "function" ? AbortSignal.timeout(20_000) : undefined; // older browsers: no timeout, still no throw
    const res = await fetch(handleUploadUrl, {
      method: "POST", headers: { "content-type": "application/json" }, signal,
      body: JSON.stringify({ type: "r2.batch", items: items.map((i) => ({ pathname: i.pathname, clientPayload: i.clientPayload ?? null, multipart: !!i.multipart, size: i.body.size, contentType: typeOf(i.pathname, i.body, i.contentType) })) }),
    });
    if (!res.ok) return null;
    const j = (await res.json()) as { tickets?: (Ticket | null)[] };
    return Array.isArray(j.tickets) && j.tickets.length === items.length ? j.tickets : null;
  } catch { return null; }
}

/**
 * One file up. With R2 a dropped connection or a server fault is tried twice more with the SAME ticket (same key, so a PUT that
 * did land but lost its answer is only overwritten, never left behind as a second copy); a refusal (4xx) is final.
 * A big file asked for as multipart comes back as parts (sendParts): only a part that failed is sent again.
 */
export async function upload(pathname: string, body: Blob, opts: UploadOptions): Promise<{ url: string; pathname: string }> {
  if (!opts.ticket) return uploadWith(pathname, body, opts);
  try { return await uploadWith(pathname, body, opts); } catch (e) {
    // a ticket got ahead of time can be too old by now (R2 answers 403): ask for a fresh one and go again, once
    if (e instanceof PutFailed && e.status === 403 && !opts.abortSignal?.aborted) { opts.onRetry?.(); return uploadWith(pathname, body, { ...opts, ticket: undefined }); }
    throw e;
  }
}

async function uploadWith(pathname: string, body: Blob, opts: UploadOptions): Promise<{ url: string; pathname: string }> {
  const type = typeOf(pathname, body, opts.contentType);
  const t = opts.ticket ?? await ticketFor(pathname, body, type, opts);
  if (t.clientToken && t.type !== "r2.put" && t.type !== "r2.multipart") {
    const b = await vercelPut(pathname, body, {
      access: "private", token: t.clientToken, contentType: type, multipart: opts.multipart,
      abortSignal: opts.abortSignal, onUploadProgress: opts.onUploadProgress,
    });
    return { url: b.url, pathname: b.pathname };
  }
  if (t.type === "r2.multipart") {
    const m = t as unknown as MultiTicket;
    if (!Array.isArray(m.parts) || !m.parts.length || !(m.partSize > 0) || !m.complete || !m.abort || !m.check || !m.blobUrl || !m.pathname) throw new Error("upload token: unknown answer");
    await sendParts(m, body, opts);
    return { url: m.blobUrl, pathname: m.pathname };
  }
  if (t.type !== "r2.put" || !t.url || !t.blobUrl || !t.pathname) throw new Error("upload token: unknown answer");
  const url = t.url;
  await tries(async () => {
    opts.onUploadProgress?.({ loaded: 0, total: body.size, percentage: 0 });
    await xhrSend("PUT", url, body, type, opts.abortSignal, (n) => opts.onUploadProgress?.({ loaded: n, total: body.size, percentage: Math.round((n / body.size) * 10000) / 100 }));
  }, opts.abortSignal, () => opts.onRetry?.());
  opts.onUploadProgress?.({ loaded: body.size, total: body.size, percentage: 100 });
  return { url: t.blobUrl, pathname: t.pathname };
}
