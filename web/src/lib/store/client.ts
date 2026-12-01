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

function xhrPut(url: string, body: Blob, type: string, opts: UploadOptions): Promise<void> {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open("PUT", url);
    x.setRequestHeader("content-type", type);
    x.upload.onprogress = (e) => {
      if (e.lengthComputable) opts.onUploadProgress?.({ loaded: e.loaded, total: e.total, percentage: Math.round((e.loaded / e.total) * 10000) / 100 });
    };
    x.onload = () => (x.status >= 200 && x.status < 300 ? resolve() : reject(new PutFailed(x.status)));
    x.onerror = () => reject(new PutFailed(0));
    x.onabort = () => reject(new DOMException("aborted", "AbortError"));
    if (opts.abortSignal) {
      if (opts.abortSignal.aborted) { reject(new DOMException("aborted", "AbortError")); return; }
      const stop = () => x.abort();
      opts.abortSignal.addEventListener("abort", stop, { once: true });
      x.onloadend = () => opts.abortSignal?.removeEventListener("abort", stop);
    }
    x.send(body);
  });
}

type Ticket = { type?: string; url?: string; blobUrl?: string; pathname?: string; clientToken?: string };

async function ticketFor(pathname: string, body: Blob, type: string, opts: UploadOptions): Promise<Ticket> {
  const res = await fetch(opts.handleUploadUrl, {
    method: "POST", headers: { "content-type": "application/json" }, signal: opts.abortSignal,
    body: JSON.stringify({ type: "blob.generate-client-token", payload: { pathname, clientPayload: opts.clientPayload ?? null, multipart: !!opts.multipart, size: body.size, contentType: type } }),
  });
  if (!res.ok) throw new Error(`upload token refused: HTTP ${res.status}`);
  return (await res.json()) as Ticket;
}

/**
 * One file up. With R2 a dropped connection or a server fault is tried twice more with the SAME ticket (same key, so a PUT that
 * did land but lost its answer is only overwritten, never left behind as a second copy); a refusal (4xx) is final.
 */
export async function upload(pathname: string, body: Blob, opts: UploadOptions): Promise<{ url: string; pathname: string }> {
  const type = typeOf(pathname, body, opts.contentType);
  const t = await ticketFor(pathname, body, type, opts);
  if (t.clientToken && t.type !== "r2.put") {
    const b = await vercelPut(pathname, body, {
      access: "private", token: t.clientToken, contentType: type, multipart: opts.multipart,
      abortSignal: opts.abortSignal, onUploadProgress: opts.onUploadProgress,
    });
    return { url: b.url, pathname: b.pathname };
  }
  for (let i = 0; ; i++) {
    if (t.type !== "r2.put" || !t.url || !t.blobUrl || !t.pathname) throw new Error("upload token: unknown answer");
    try {
      opts.onUploadProgress?.({ loaded: 0, total: body.size, percentage: 0 });
      await xhrPut(t.url, body, type, opts);
      opts.onUploadProgress?.({ loaded: body.size, total: body.size, percentage: 100 });
      return { url: t.blobUrl, pathname: t.pathname };
    } catch (e) {
      const again = e instanceof PutFailed && (e.status === 0 || e.status >= 500) && i < RETRY_WAITS.length && !opts.abortSignal?.aborted;
      if (!again) throw e;
      await wait(RETRY_WAITS[i], opts.abortSignal);
      opts.onRetry?.();
    }
  }
}
