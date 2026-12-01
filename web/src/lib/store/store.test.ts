import { test } from "node:test";
import assert from "node:assert/strict";
import { BlobError, BlobStoreSuspendedError } from "@vercel/blob";
import { del, get, head, list, put, BlobNotFoundError, notFoundForTest } from "./index";
import { handleUpload, withSuffix, typeAllowed, UploadRefused, partSizes, PART_SIZE } from "./handle-upload";
import { upload } from "./client";
import { forgetBucketChecks, keyOf } from "./r2";

const ACC = "0123456789abcdef0123456789abcdef";
const HOST = `cases.${ACC}.r2.cloudflarestorage.com`;

function withR2<T>(fn: (calls: { method: string; url: URL; headers: Headers; body?: unknown }[]) => Promise<T>, answer: (m: string, u: URL) => Response) {
  return async () => {
    const keep = { t: process.env.BLOB_READ_WRITE_TOKEN, s: process.env.VERCEL_BLOB_STORE_ID };
    delete process.env.BLOB_READ_WRITE_TOKEN; delete process.env.VERCEL_BLOB_STORE_ID; // the Vercel fallback only where a test sets it
    Object.assign(process.env, { R2_ACCOUNT_ID: ACC, R2_ACCESS_KEY_ID: "AKID", R2_SECRET_ACCESS_KEY: "SECRET-never-in-url", R2_BUCKET: "cases" });
    const real = globalThis.fetch;
    const calls: { method: string; url: URL; headers: Headers; body?: unknown }[] = [];
    globalThis.fetch = (async (input: string, init: RequestInit = {}) => {
      const u = new URL(input);
      const method = init.method ?? "GET";
      calls.push({ method, url: u, headers: new Headers(init.headers), body: init.body });
      return answer(method, u);
    }) as typeof fetch;
    try { return await fn(calls); } finally {
      globalThis.fetch = real;
      for (const k of ["R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET", "BLOB_READ_WRITE_TOKEN", "VERCEL_BLOB_STORE_ID"]) delete process.env[k];
      if (keep.t !== undefined) process.env.BLOB_READ_WRITE_TOKEN = keep.t;
      if (keep.s !== undefined) process.env.VERCEL_BLOB_STORE_ID = keep.s;
    }
  };
}

test("put, get, head and delete go to our bucket by pathname, signed, without the secret in the URL", withR2(async (calls) => {
  const b = await put("org1/c1/a b.pdf", Buffer.from("%PDF"), { access: "private", contentType: "application/pdf" });
  assert.equal(b.url, `https://${HOST}/org1/c1/a%20b.pdf`);
  assert.equal(calls[0].method, "PUT");
  assert.equal(calls[0].url.host, HOST);
  assert.equal(calls[0].url.pathname, "/org1/c1/a%20b.pdf");
  assert.ok(calls[0].url.searchParams.get("X-Amz-Signature"));
  assert.ok(!calls[0].url.href.includes("SECRET"));
  const g = await get(b.url, { access: "private" });
  assert.equal(g?.statusCode, 200);
  assert.equal(await new Response(g!.stream).text(), "%PDF");
  // an old Vercel URL is read from R2 under the same pathname
  await get("https://abc.private.blob.vercel-storage.com/org1/c1/old.pdf", { access: "private" });
  assert.equal(calls.at(-1)!.url.pathname, "/org1/c1/old.pdf");
  assert.equal(calls.at(-1)!.url.host, HOST);
  assert.equal((await head("org1/c1/a b.pdf")).size, 4);
  await assert.rejects(head("org1/c1/missing.pdf"), BlobNotFoundError);
  assert.equal(await get("org1/c1/missing.pdf", { access: "private" }), null);
  await del([b.url, "org1/c1/x.jpg"]);
  assert.deepEqual(calls.filter((c) => c.method === "DELETE").map((c) => c.url.pathname).sort(), ["/org1/c1/a%20b.pdf", "/org1/c1/x.jpg"]);
}, (m, u) => {
  if (u.pathname.includes("missing")) return new Response(null, { status: 404 });
  if (m === "PUT") return new Response(null, { status: 200 });
  if (m === "DELETE") return new Response(null, { status: 204 });
  return new Response(m === "HEAD" ? null : "%PDF", { status: 200, headers: { "content-length": "4", "content-type": "application/pdf" } });
}));

test("list pages through ListObjectsV2", withR2(async (calls) => {
  const p1 = await list({ prefix: "org1/c1/" });
  assert.deepEqual(p1.blobs.map((b) => b.pathname), ["org1/c1/a&b.jpg", "org1/c1/b.jpg"]);
  assert.equal(p1.hasMore, true);
  assert.equal(p1.cursor, "tok/1");
  assert.equal(calls[0].url.searchParams.get("list-type"), "2");
  assert.equal(calls[0].url.searchParams.get("prefix"), "org1/c1/");
  const p2 = await list({ prefix: "org1/c1/", cursor: p1.cursor });
  assert.equal(calls[1].url.searchParams.get("continuation-token"), "tok/1");
  assert.equal(p2.hasMore, false);
}, (_m, u) => new Response(u.searchParams.get("continuation-token")
  ? "<ListBucketResult><IsTruncated>false</IsTruncated></ListBucketResult>"
  : "<ListBucketResult><IsTruncated>true</IsTruncated><Contents><Key>org1/c1/a&amp;b.jpg</Key><Size>1</Size></Contents><Contents><Key>org1/c1/b.jpg</Key></Contents><NextContinuationToken>tok/1</NextContinuationToken></ListBucketResult>")));

test("a browser upload gets one PUT URL signed for its path, size and type", withR2(async () => {
  const req = new Request("https://app.example/api/upload", { method: "POST" });
  const asked: string[] = [];
  const t = (await handleUpload({
    request: req,
    body: { type: "blob.generate-client-token", payload: { pathname: "org1/b1/report.pdf", clientPayload: null, multipart: false, size: 1234, contentType: "application/pdf" } } as never,
    onBeforeGenerateToken: async (p) => { asked.push(p); return { allowedContentTypes: ["application/pdf"], maximumSizeInBytes: 5000, addRandomSuffix: true }; },
  })) as { type: string; url: string; blobUrl: string; pathname: string };
  assert.deepEqual(asked, ["org1/b1/report.pdf"]);
  assert.equal(t.type, "r2.put");
  assert.match(t.pathname, /^org1\/b1\/report-[A-Za-z0-9]{21}\.pdf$/);
  assert.equal(t.blobUrl, `https://${HOST}/${t.pathname}`);
  const u = new URL(t.url);
  assert.equal(u.searchParams.get("X-Amz-SignedHeaders"), "content-length;content-type;host");
  const refuse = (payload: object, opts = {}) => handleUpload({ request: req, body: { type: "blob.generate-client-token", payload } as never,
    onBeforeGenerateToken: async () => ({ allowedContentTypes: ["image/jpeg"], maximumSizeInBytes: 100, ...opts }) });
  await assert.rejects(refuse({ pathname: "org1/a.jpg", size: 101, contentType: "image/jpeg" }), UploadRefused);
  await assert.rejects(refuse({ pathname: "org1/a.jpg", size: 10, contentType: "application/pdf" }), UploadRefused);
  await assert.rejects(refuse({ pathname: "org1/a.jpg", contentType: "image/jpeg" }), UploadRefused); // no size: never an unsized URL
  await assert.rejects(refuse({ pathname: "org1/a.jpg", size: 10, contentType: "image/jpeg" }, { validUntil: Date.now() - 1 }), UploadRefused);
}, () => new Response(null)));

test("helpers", () => {
  assert.equal(withSuffix("a/b/report.pdf", "X"), "a/b/report-X.pdf");
  assert.equal(withSuffix("a/b.c/noext", "X"), "a/b.c/noext-X");
  assert.ok(typeAllowed("image/png", ["image/*"]));
  assert.ok(!typeAllowed("application/pdf", ["image/jpeg"]));
  assert.equal(keyOf("https://x.private.blob.vercel-storage.com/org1/a%20b.pdf"), "org1/a b.pdf");
  assert.throws(() => keyOf("https://evil.example/org2/a.pdf"));
  assert.equal(keyOf("/org1/x"), "org1/x");
});

test("the route's fixed limits are checked before its own callback runs; a bad path is a refusal", withR2(async () => {
  const req = new Request("https://app.example/api/upload", { method: "POST" });
  let ran = 0;
  const go = (payload: object) => handleUpload({ request: req, body: { type: "blob.generate-client-token", payload } as never,
    limits: { allowedContentTypes: ["image/jpeg"], maximumSizeInBytes: 100 },
    onBeforeGenerateToken: async () => { ran++; return {}; } });
  await assert.rejects(go({ pathname: "org1/a.jpg", size: 101, contentType: "image/jpeg" }), UploadRefused);
  await assert.rejects(go({ pathname: "org1/a.jpg", size: 10, contentType: "application/pdf" }), UploadRefused);
  await assert.rejects(go({ pathname: "https://evil.example/org1/a.jpg", size: 10, contentType: "image/jpeg" }), UploadRefused);
  assert.equal(ran, 0);
}, () => new Response(null)));

test("a wrong bucket is an error for list, delete and get, not an empty answer", withR2(async () => {
  await assert.rejects(list({ prefix: "org1/" }), /HTTP 404/);
  await assert.rejects(del("org1/a.jpg"), /HTTP 404/);
  await assert.rejects(get("org1/a.jpg", { access: "private" }), /no such bucket/);
  forgetBucketChecks();
  await assert.rejects(head("org1/a.jpg"), /HTTP 404/); // not "no such file"
}, () => new Response("<Error><Code>NoSuchBucket</Code></Error>", { status: 404 })));

test("a backslash in a key is sent escaped; a dot step is refused", withR2(async (calls) => {
  await put("org1/c1/CAR1\\a.pdf", Buffer.from("x"), { contentType: "application/pdf" });
  assert.equal(calls[0].url.pathname, "/org1/c1/CAR1%5Ca.pdf");
  await assert.rejects(put("org1/../org2/a.pdf", Buffer.from("x"), { contentType: "application/pdf" }), /bad file path/);
}, () => new Response(null)));

test("del checks every key first: one bad URL deletes nothing", withR2(async (calls) => {
  await assert.rejects(del(["org1/a.jpg", "https://evil.example/org1/b.jpg"]));
  assert.equal(calls.length, 0);
}, () => new Response(null, { status: 204 })));

test("while the Vercel token is set: a missing R2 URL is just missing, listing ends with Vercel's pages", withR2(async () => {
  process.env.BLOB_READ_WRITE_TOKEN = "vercel_blob_rw_store1_x";
  try {
    assert.equal(await get(`https://${HOST}/org1/c1/gone.pdf`, { access: "private" }), null); // never asked of Vercel
    const p1 = await list({ prefix: "org1/c1/" });
    assert.equal(p1.hasMore, true);
    assert.equal(p1.cursor, "v:");
  } finally { delete process.env.BLOB_READ_WRITE_TOKEN; }
}, (_m, u) => u.pathname === "/" ? new Response("<ListBucketResult><IsTruncated>false</IsTruncated></ListBucketResult>") : new Response(null, { status: 404 })));

test("the old store's refusals: locked or missing is 'not there', anything else is thrown", async () => {
  assert.equal(notFoundForTest(null)(new BlobError("Failed to fetch blob: 403 Forbidden")), null);
  assert.equal(notFoundForTest(null)(new BlobStoreSuspendedError()), null);
  assert.throws(() => notFoundForTest(null)(new BlobError("Failed to fetch blob: 502 Bad Gateway")));
  assert.throws(() => notFoundForTest(null)(new Error("network")));
});

test("a stored path is cut to R2's byte limit, keeping the file's ending", async () => {
  const { fitPath } = await import("../expand-bundles");
  const long = "名".repeat(400) + ".pdf";
  const p = fitPath("org1/case1/unzipped-1/", long);
  assert.ok(Buffer.byteLength(p) <= 1000 && p.endsWith(".pdf") && p.startsWith("org1/case1/unzipped-1/名"));
  assert.equal(fitPath("a/", "b.pdf"), "a/b.pdf");
  const used = new Set<string>();
  const a = fitPath("o/c/u/", "名".repeat(400) + "_page1.pdf", used), b = fitPath("o/c/u/", "名".repeat(400) + "_page2.pdf", used);
  assert.notEqual(a, b);
  assert.ok(b.endsWith("-2.pdf") && Buffer.byteLength(b) <= 1000);
});

test("a big multipart upload gets one URL per part, each signed for its length, plus join and drop URLs", withR2(async (calls) => {
  const size = 2 * PART_SIZE + 5;
  const t = (await handleUpload({
    request: new Request("https://app.example/api/upload", { method: "POST" }),
    body: { type: "blob.generate-client-token", payload: { pathname: "org1/b1/big.zip", clientPayload: null, multipart: true, size, contentType: "application/zip" } } as never,
    onBeforeGenerateToken: async () => ({ allowedContentTypes: ["application/zip"], maximumSizeInBytes: 500e6 }),
  })) as { type: string; parts: string[]; partSize: number; complete: string; abort: string; pathname: string };
  assert.equal(t.type, "r2.multipart");
  assert.equal(calls[0].method, "POST"); assert.ok(calls[0].url.searchParams.has("uploads"));
  assert.deepEqual(partSizes(size), [PART_SIZE, PART_SIZE, 5]);
  assert.equal(t.parts.length, 3);
  const p3 = new URL(t.parts[2]);
  assert.equal(p3.searchParams.get("partNumber"), "3"); assert.equal(p3.searchParams.get("uploadId"), "UP+1");
  assert.equal(p3.searchParams.get("X-Amz-SignedHeaders"), "content-length;host");
  assert.equal(new URL(t.complete).searchParams.get("uploadId"), "UP+1");
  assert.ok(!t.parts.join().includes("SECRET"));
  // a small file asked as multipart still goes up in one PUT
  const one = (await handleUpload({ request: new Request("https://x/"), body: { type: "blob.generate-client-token", payload: { pathname: "org1/s.zip", multipart: true, size: 100, contentType: "application/zip" } } as never,
    onBeforeGenerateToken: async () => ({}) })) as { type: string };
  assert.equal(one.type, "r2.put");
}, (m, u) => (m === "POST" && u.searchParams.has("uploads") ? new Response("<InitiateMultipartUploadResult><UploadId>UP+1</UploadId></InitiateMultipartUploadResult>") : new Response(null))));

test("browser: a part that drops is sent again on its own; the parts are joined in order", async () => {
  const realX = (globalThis as Record<string, unknown>).XMLHttpRequest, realFetch = globalThis.fetch;
  const sends: { method: string; url: string; body: unknown }[] = [];
  let failed = false;
  class FakeX {
    method = ""; url = ""; status = 0; responseText = ""; upload: { onprogress?: (e: { loaded: number }) => void } = {};
    onload?: () => void; onerror?: () => void; onabort?: () => void; onloadend?: () => void;
    open(m: string, u: string) { this.method = m; this.url = u; }
    setRequestHeader() {}
    getResponseHeader(h: string) { return h === "etag" ? `"e-${new URL(this.url).searchParams.get("partNumber")}"` : null; }
    abort() { this.onabort?.(); }
    send(b: unknown) {
      sends.push({ method: this.method, url: this.url, body: b });
      setTimeout(() => {
        if (this.url.includes("partNumber=2") && !failed) { failed = true; this.onerror?.(); return; }
        this.status = 200; this.responseText = "<CompleteMultipartUploadResult/>"; this.onload?.(); this.onloadend?.();
      }, 1);
    }
  }
  (globalThis as Record<string, unknown>).XMLHttpRequest = FakeX;
  const origSetTimeout = globalThis.setTimeout;
  globalThis.setTimeout = ((fn: () => void, ms?: number) => origSetTimeout(fn, ms && ms > 10 ? 1 : ms)) as typeof setTimeout; // no real 2 s pause
  const ticket = { type: "r2.multipart", parts: ["https://r/k?partNumber=1", "https://r/k?partNumber=2", "https://r/k?partNumber=3"], partSize: 4,
    complete: "https://r/k?uploadId=U", abort: "https://r/k?uploadId=U&x=abort", check: "https://r/k?check", blobUrl: "https://r/k", pathname: "k" };
  globalThis.fetch = (async () => new Response(JSON.stringify(ticket))) as typeof fetch;
  let retries = 0;
  try {
    const r = await upload("k", new Blob(["0123456789"]), { access: "private", handleUploadUrl: "/api/upload", multipart: true, onRetry: () => retries++ });
    assert.equal(r.pathname, "k");
    assert.equal(sends.filter((x) => x.url.includes("partNumber=2")).length, 2);
    assert.equal(sends.filter((x) => x.url.includes("partNumber=1")).length, 1);
    assert.equal(retries, 2); // the dropped part, and the join (no bytes: a new start for the stall guard)
    const join = sends.find((x) => x.method === "POST")!;
    assert.equal(join.body, '<CompleteMultipartUpload><Part><PartNumber>1</PartNumber><ETag>&quot;e-1&quot;</ETag></Part><Part><PartNumber>2</PartNumber><ETag>&quot;e-2&quot;</ETag></Part><Part><PartNumber>3</PartNumber><ETag>&quot;e-3&quot;</ETag></Part></CompleteMultipartUpload>');
  } finally {
    (globalThis as Record<string, unknown>).XMLHttpRequest = realX; globalThis.fetch = realFetch; globalThis.setTimeout = origSetTimeout;
  }
});

test("a name whose R2 URL would not fit in a case (1000 characters) is refused at the ticket", withR2(async () => {
  const go = (name: string) => handleUpload({ request: new Request("https://x/"), body: { type: "blob.generate-client-token", payload: { pathname: `org1/b1/${name}`, size: 10, contentType: "application/pdf" } } as never,
    onBeforeGenerateToken: async () => ({ addRandomSuffix: true }) });
  await assert.rejects(go("车".repeat(100) + ".pdf"), UploadRefused); // 300 bytes, but 900 URL characters
  await go("车".repeat(20) + ".pdf");
}, () => new Response(null)));

test("a route's short end (photos) holds for the parts and the join of a big file too", withR2(async () => {
  const t = (await handleUpload({ request: new Request("https://x/"), body: { type: "blob.generate-client-token", payload: { pathname: "org1/c/p.jpg", multipart: true, size: 3 * PART_SIZE, contentType: "image/jpeg" } } as never,
    onBeforeGenerateToken: async () => ({ validUntil: Date.now() + 180_000 }) })) as { parts: string[]; complete: string };
  assert.ok(Number(new URL(t.parts[0]).searchParams.get("X-Amz-Expires")) <= 180);
  assert.ok(Number(new URL(t.complete).searchParams.get("X-Amz-Expires")) <= 480);
}, (m, u) => (m === "POST" && u.searchParams.has("uploads") ? new Response("<UploadId>U</UploadId>") : new Response(null))));
