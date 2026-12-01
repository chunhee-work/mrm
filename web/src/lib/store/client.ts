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
};

function xhrPut(url: string, body: Blob, type: string, opts: UploadOptions): Promise<void> {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open("PUT", url);
    x.setRequestHeader("content-type", type);
    x.upload.onprogress = (e) => {
      if (e.lengthComputable) opts.onUploadProgress?.({ loaded: e.loaded, total: e.total, percentage: Math.round((e.loaded / e.total) * 10000) / 100 });
    };
    x.onload = () => (x.status >= 200 && x.status < 300 ? resolve() : reject(new Error(`upload failed: HTTP ${x.status}`)));
    x.onerror = () => reject(new Error("upload failed: network"));
    x.onabort = () => reject(new DOMException("aborted", "AbortError"));
    if (opts.abortSignal) {
      if (opts.abortSignal.aborted) { reject(new DOMException("aborted", "AbortError")); return; }
      opts.abortSignal.addEventListener("abort", () => x.abort(), { once: true });
    }
    x.send(body);
  });
}

export async function upload(pathname: string, body: Blob, opts: UploadOptions): Promise<{ url: string; pathname: string }> {
  const type = typeOf(pathname, body, opts.contentType);
  const res = await fetch(opts.handleUploadUrl, {
    method: "POST", headers: { "content-type": "application/json" }, signal: opts.abortSignal,
    body: JSON.stringify({ type: "blob.generate-client-token", payload: { pathname, clientPayload: opts.clientPayload ?? null, multipart: !!opts.multipart, size: body.size, contentType: type } }),
  });
  if (!res.ok) throw new Error(`upload token refused: HTTP ${res.status}`);
  const t = (await res.json()) as { type?: string; url?: string; blobUrl?: string; pathname?: string; clientToken?: string };
  if (t.type === "r2.put" && t.url && t.blobUrl && t.pathname) {
    opts.onUploadProgress?.({ loaded: 0, total: body.size, percentage: 0 });
    await xhrPut(t.url, body, type, opts);
    opts.onUploadProgress?.({ loaded: body.size, total: body.size, percentage: 100 });
    return { url: t.blobUrl, pathname: t.pathname };
  }
  if (t.clientToken) {
    const b = await vercelPut(pathname, body, {
      access: "private", token: t.clientToken, contentType: type, multipart: opts.multipart,
      abortSignal: opts.abortSignal, onUploadProgress: opts.onUploadProgress,
    });
    return { url: b.url, pathname: b.pathname };
  }
  throw new Error("upload token: unknown answer");
}
