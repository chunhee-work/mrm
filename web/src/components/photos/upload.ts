"use client";
import { typeOf, upload } from "@/lib/store/client";
import { fileIdentity, fileProblem, uploadRefusal, type Photo } from "@/lib/photos/desk-rules";
import { MAX_BYTES, MAX_REGISTER, photoPath } from "@/lib/photos/rules";

// Photo intake in the browser (plan #9, M / AO): per file a ~900 px JPEG copy, then the original, straight to the private
// store; 3 files at a time; each upload retried twice (never after the server said no); one registration per 40 files.

export type UploadReport = { added: Photo[]; duplicates: string[]; failed: { name: string; reason: string }[]; unchecked: number; maybe: number };
type Ready = { blobPath: string; thumbPath: string; name: string; size: number; hash: string | null };

async function thumbOf(file: File): Promise<Blob> {
  const bmp = await createImageBitmap(file, { imageOrientation: "from-image" });
  try {
    const k = Math.min(1, 900 / Math.max(bmp.width, bmp.height));
    const w = Math.max(1, Math.round(bmp.width * k)), h = Math.max(1, Math.round(bmp.height * k));
    const cv = document.createElement("canvas");
    cv.width = w; cv.height = h;
    const g = cv.getContext("2d");
    if (!g) throw new Error("canvas");
    g.drawImage(bmp, 0, 0, w, h);
    return await new Promise<Blob>((res, rej) => cv.toBlob((b) => (b ? res(b) : rej(new Error("canvas"))), "image/jpeg", 0.82));
  } finally { bmp.close(); }
}

class Refused extends Error { constructor(public reason: string) { super(reason); } }

const tokenUrl = (caseId: string) => `/api/cases/${caseId}/photos/token`;

/**
 * Why the server would not let this file up, or null when it would (or cannot be asked right now). `upload()` only ever says
 * "no token", so after a failed try the token route is asked once by hand, the same way `upload()` asks it. A clear "no" is not tried again.
 */
async function refusal(caseId: string, path: string, body: Blob, type: string, hash: string | null): Promise<string | null> {
  try {
    const r = await fetch(tokenUrl(caseId), {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ type: "blob.generate-client-token", payload: { pathname: path, clientPayload: JSON.stringify({ hash }), multipart: false /* a check only: never starts an R2 multipart upload */, size: body.size, contentType: typeOf(path, body, type) } }),
    });
    if (r.status === 401) window.dispatchEvent(new Event("desk:signed-out")); // the desk says so, with a link to log in again
    return uploadRefusal(r.status, ((await r.json().catch(() => ({}))) as { error?: unknown }).error);
  } catch { return null; }
}

async function put(caseId: string, path: string, body: Blob, type: string, hash: string | null): Promise<void> {
  let last: unknown = null;
  const multipart = body.size > 20e6;
  for (const wait of [0, 1000, 3000]) {
    if (wait) await new Promise((r) => setTimeout(r, wait));
    try {
      await upload(path, body, {
        access: "private", contentType: type, multipart,
        handleUploadUrl: tokenUrl(caseId), clientPayload: JSON.stringify({ hash }),
        abortSignal: AbortSignal.timeout(120_000),
      });
      return;
    } catch (e) {
      last = e;
      const why = await refusal(caseId, path, body, type, hash);
      if (why) throw new Refused(why);
    }
  }
  throw last instanceof Error ? last : new Error("upload");
}

const post = (url: string, body: unknown) => fetch(url, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });

export async function uploadPhotos(
  caseId: string, orgId: string, files: File[], onProgress: (done: number, total: number) => void,
): Promise<UploadReport> {
  const report: UploadReport = { added: [], duplicates: [], failed: [], unchecked: 0, maybe: 0 };
  const ready: (Ready | null)[] = new Array(files.length).fill(null);
  let done = 0, next = 0;
  const digest = globalThis.crypto?.subtle ? (a: string, d: ArrayBuffer) => globalThis.crypto.subtle.digest(a, d) : null;
  const strays: string[] = [];

  let closed: string | null = null; // the case is full or can no longer be changed: the files still waiting are not sent at all

  async function one(i: number) {
    const f = files[i];
    const bad = fileProblem(f, MAX_BYTES);
    if (bad) { report.failed.push({ name: f.name, reason: bad }); return; }
    if (closed) { report.failed.push({ name: f.name, reason: closed }); return; }
    const ident = await fileIdentity(() => f.arrayBuffer(), digest, () => Math.random().toString(36).slice(2) + Date.now().toString(36));
    if (!ident.hash) report.unchecked++;
    const thumbPath = photoPath(orgId, caseId, ident.id, "s", f.name.replace(/\.[^.]+$/, "") + ".jpg");
    const blobPath = photoPath(orgId, caseId, ident.id, "f", f.name);
    let thumbUp = false, blobUp = false;
    try {
      const thumb = await thumbOf(f);
      // the small copy and the original go up together (they used to go one after the other)
      const [a, b] = await Promise.allSettled([
        put(caseId, thumbPath, thumb, "image/jpeg", ident.hash).then(() => { thumbUp = true; }),
        put(caseId, blobPath, f, f.type, ident.hash).then(() => { blobUp = true; }),
      ]);
      if (a.status === "rejected" && b.status === "rejected") throw a.reason instanceof Refused ? a.reason : b.reason;
      if (a.status === "rejected") throw a.reason;
      if (b.status === "rejected") throw b.reason;
      ready[i] = { blobPath, thumbPath, name: f.name, size: f.size, hash: ident.hash };
    } catch (e) {
      if (e instanceof Refused && e.reason === "duplicate") report.duplicates.push(f.name);
      else report.failed.push({ name: f.name, reason: e instanceof Refused ? e.reason : "upload" });
      if (e instanceof Refused && (e.reason === "limit" || e.reason === "status")) closed = e.reason;
      if (thumbUp) strays.push(thumbPath); // a file with one failed upload is not registered
      if (blobUp) strays.push(blobPath);
    }
  }
  async function worker() {
    for (;;) {
      const i = next++;
      if (i >= files.length) return;
      await one(i);
      onProgress(++done, files.length);
    }
  }
  await Promise.all(Array.from({ length: 3 }, worker));

  const list = ready.filter((r): r is Ready => r != null); // file order is kept
  for (let i = 0; i < list.length; i += MAX_REGISTER) {
    const chunk = list.slice(i, i + MAX_REGISTER);
    let r: Response | null = null;
    // only a lost request or a fault on the server is tried again (the server takes the same photos twice without harm); a "no" is final
    for (let attempt = 0; attempt < 2 && !(r && r.status < 500); attempt++) r = await post(`/api/cases/${caseId}/photos`, { photos: chunk }).catch(() => null);
    if (r?.ok) {
      // review r10: the server took the photos; a lost answer body is not "N photos failed" (the reload counts them)
      const b = (await r.json().catch(() => null)) as { added: Photo[]; duplicates: string[]; rejected: string[]; limited?: string[] } | null;
      if (!b) { report.maybe += chunk.length; continue; }
      report.added.push(...b.added);
      report.duplicates.push(...b.duplicates);
      for (const name of b.rejected) report.failed.push({ name, reason: "upload" });
      for (const name of b.limited ?? []) report.failed.push({ name, reason: "limit" }); // review r27: past the cap (the server removed their files)
    } else if (!r || r.status >= 500) {
      // review r11/r12: no answer at all, or a server fault (e.g. a time-out after the rows were written): the server may have
      // taken them (never "failed", files kept); the reload shows what arrived
      report.maybe += chunk.length;
    } else {
      const why = ((await r.json().catch(() => ({}))) as { error?: string }).error;
      const reason = why === "limit" || why === "status" ? why : "register";
      // only a clear "no" makes the files strays. With no answer (or a server fault) the register may still be running on the
      // server: deleting its files now would leave photos with no picture behind them. The 24-hour sweep removes real strays.
      for (const c of chunk) { report.failed.push({ name: c.name, reason }); if (r && r.status < 500) strays.push(c.blobPath, c.thumbPath); }
    }
  }
  for (let i = 0; i < strays.length; i += 80) await post(`/api/cases/${caseId}/photos/discard`, { paths: strays.slice(i, i + 80) }).catch(() => null);
  return report;
}
