import { test } from "node:test";
import assert from "node:assert/strict";
import { zodOutputFormat } from "@anthropic-ai/sdk/helpers/zod";
import { CaseData, normalizeCaseData } from "./read-docs";
import { DICTS } from "./i18n";

// Anthropic refuses an output schema with more than 16 nullable / union fields (it failed every real case: it counted 24).
test("the schema sent to Claude stays under the limit of 16 union fields (6 today)", () => {
  const sent = JSON.parse(JSON.stringify(zodOutputFormat(CaseData))); // the exact payload readCaseDocs sends
  let unions = 0;
  const walk = (n: unknown): void => {
    if (Array.isArray(n)) return n.forEach(walk);
    if (!n || typeof n !== "object") return;
    const o = n as Record<string, unknown>;
    if (Array.isArray(o.anyOf) || Array.isArray(o.oneOf) || Array.isArray(o.type)) unions++;
    Object.values(o).forEach(walk);
  };
  walk(sent);
  assert.ok(unions <= 16, `${unions} union fields (limit 16)`);
  assert.ok(unions >= 1 && unions <= 12, `count drifted: ${unions} (was 6 on the object schema)`);
});

test("old rows (null text) and new rows ('') read the same; placeholders become empty; policy_no kept", () => {
  const old = { plate: null, client_vehicle: { model: null, owner: { name: "Tan", nric: null } }, client_policy: { insurer: " N/A ", policy_no: "N/A" }, police: { report_no: "-", place: " KL " }, at_fault: { plate: null, policy: null, owner: null }, missing: null, total_loss: false };
  const n = normalizeCaseData(old)!;
  assert.equal(n.plate, ""); assert.equal(n.client_vehicle.model, ""); assert.equal(n.client_vehicle.owner.nric, "");
  assert.equal(n.client_policy?.insurer, ""); assert.equal(n.client_policy?.policy_no, "N/A");
  assert.equal(n.police.report_no, ""); assert.equal(n.police.place, "KL");
  assert.equal(n.at_fault.policy, null); assert.equal(n.at_fault.owner, null); assert.deepEqual(n.missing, []); assert.equal(n.total_loss, false);
  assert.equal(normalizeCaseData(null), null); assert.equal(normalizeCaseData("x"), null);
});

test("the new case-page texts exist in all three languages with the same placeholders", () => {
  const keys = Object.keys(DICTS.en).filter((k) => k.startsWith("case."));
  assert.ok(keys.length > 20);
  for (const lang of ["zh", "ms"] as const) for (const k of keys) {
    const d = DICTS[lang] as Record<string, string>; const e = DICTS.en as Record<string, string>;
    assert.ok(d[k], `${lang} is missing ${k}`);
    assert.deepEqual(d[k].match(/\{\w+\}/g) ?? [], e[k].match(/\{\w+\}/g) ?? [], `${lang} ${k} placeholders differ`);
  }
});

import { checkPdf, BadFile } from "./read-docs";
import { MAX_PDF_BYTES } from "./upload-rules";
import { bodyProblem } from "./case-body";
test("B06/B07 checkPdf: empty, corrupt and oversize PDFs are refused with the file name; a real header passes", () => {
  const why = (f: () => void) => { try { f(); } catch (e) { return e instanceof BadFile ? e.message : "other"; } return "ok"; };
  assert.equal(why(() => checkPdf("a.pdf", new Uint8Array(0))), "bad_file:a.pdf|empty");
  assert.equal(why(() => checkPdf("b.pdf", Buffer.from("not a pdf"))), "bad_file:b.pdf|corrupt");
  assert.equal(why(() => checkPdf("c.pdf", new Uint8Array(51 * 1024 * 1024).fill(37))), "bad_file:c.pdf|too_big");
  // one limit for a PDF, the same at upload and at reading: what the upload takes, the reader takes, and nothing more
  const pdf = (bytes: number) => { const b = Buffer.alloc(bytes, 32); b.write("%PDF-1.7\n1 0 obj<<>>endobj\nstartxref\n"); return b; };
  assert.equal(MAX_PDF_BYTES, 50 * 1024 * 1024); // owner 2026-12-09: 50 MB accepted, 51 MB refused
  assert.equal(why(() => checkPdf("f.pdf", pdf(MAX_PDF_BYTES))), "ok");
  assert.equal(why(() => checkPdf("g.pdf", pdf(MAX_PDF_BYTES + 1))), "bad_file:g.pdf|too_big");
  const token = process.env.BLOB_READ_WRITE_TOKEN;
  process.env.BLOB_READ_WRITE_TOKEN = "vercel_blob_rw_s_madeUpForThisTest"; // the made-up store of the URLs below
  try {
    assert.equal(bodyProblem({ files: [{ kind: "pdf", url: "https://s.private.blob.vercel-storage.com/org1/b/f.pdf", name: "f.pdf", size: MAX_PDF_BYTES }] }, "org1"), null);
    assert.equal(bodyProblem({ files: [{ kind: "pdf", url: "https://s.private.blob.vercel-storage.com/org1/b/g.pdf", name: "g.pdf", size: MAX_PDF_BYTES + 1 }] }, "org1"), "pdf_big");
  } finally { if (token === undefined) delete process.env.BLOB_READ_WRITE_TOKEN; else process.env.BLOB_READ_WRITE_TOKEN = token; }
  assert.equal(why(() => checkPdf("h.pdf", pdf(51 * 1024 * 1024))), "bad_file:h.pdf|too_big");
  assert.equal(why(() => checkPdf("i.pdf", pdf(24.1 * 1024 * 1024 | 0))), "ok"); // the 24.1 MB scanned PDF of batch 13
  assert.equal(why(() => checkPdf("d.pdf", Buffer.from("%PDF-1.7\n1 0 obj<<>>endobj\ntrailer<<>>\nstartxref\n0\n%%EOF"))), "ok");
  // R2-B03: a valid header followed by garbage is the customer's file too
  assert.equal(why(() => checkPdf("e.pdf", Buffer.from("%PDF-1.7\n\u0000\u0001garbage garbage"))), "bad_file:e.pdf|corrupt");
});

import { asBadFile } from "./read-docs";
import { badFileNames } from "./case-text";
test("R2-B03 a 400 from the model about the PDF is the customer's file; other errors stay ours", () => {
  const e400 = Object.assign(new Error("400 invalid_request_error: Could not process PDF"), { status: 400 });
  // several PDFs: the refusal does not say which one, so none is named (and "Replace files" removes nothing)
  assert.equal(asBadFile(e400, ["a.pdf", "b.pdf"])?.message, "bad_file:|corrupt");
  assert.equal(asBadFile(e400, ["a.pdf"])?.message, "bad_file:a.pdf|corrupt");
  // every 400 says invalid_request_error: that alone is not about the PDF
  assert.equal(asBadFile(Object.assign(new Error('400 {"type":"error","error":{"type":"invalid_request_error","message":"max_tokens: too big"}}'), { status: 400 }), ["a.pdf"]), null);
  // a long name with | or ; is kept whole, so it still matches the stored file name
  const long = `${"n".repeat(200)}|x; y.pdf`;
  assert.deepEqual(badFileNames(asBadFile(e400, [long])!.message), [long]);
  assert.equal(asBadFile(Object.assign(new Error("overloaded"), { status: 529 }), ["a.pdf"]), null);
  assert.equal(asBadFile(Object.assign(new Error("400 max_tokens too large"), { status: 400 }), ["a.pdf"]), null);
  assert.equal(asBadFile(new Error("network"), ["a.pdf"]), null);
});

import { refusalOf } from "./read-docs";
test("a refused read: page limits are not a broken file; the counter names one PDF, or says the set is too long", () => {
  const pdf400 = Object.assign(new Error('400 {"error":{"type":"invalid_request_error","message":"The PDF specified could not be processed"}}'), { status: 400 });
  const pages400 = Object.assign(new Error('400 {"error":{"type":"invalid_request_error","message":"A maximum of 100 PDF pages may be provided."}}'), { status: 400 });
  // the page limit: never a bad file, with one PDF or several
  assert.equal(refusalOf(pages400, ["a.pdf"])!.message, "bad_file:|too_long");
  assert.equal(refusalOf(pages400, ["a.pdf", "b.pdf"])!.message, "bad_file:|too_long");
  // not about the PDFs: left as it is
  assert.equal(refusalOf(Object.assign(new Error("overloaded"), { status: 529 }), ["a.pdf"]), null);
  // one PDF refused alone: that one is named
  assert.equal(refusalOf(pdf400, ["a.pdf", "b.pdf"], ["accepted", "refused"])!.message, "bad_file:b.pdf|corrupt");
  // refused but its name is shared: not named
  assert.equal(refusalOf(pdf400, ["a.pdf", "a.pdf", "c.pdf"], ["refused", "accepted", "accepted"])!.message, "bad_file:|corrupt");
  // every PDF opens alone: the set is too long, not "one of them is broken"
  assert.equal(refusalOf(pdf400, ["a.pdf", "b.pdf"], ["accepted", "accepted"])!.message, "bad_file:|too_long");
  // one PDF is over the page limit alone: shorter PDFs, not "cannot be opened"
  assert.equal(refusalOf(pdf400, ["a.pdf", "b.pdf"], ["accepted", "long"])!.message, "bad_file:|too_long");
  // more text than the model reads at once: the same
  assert.equal(refusalOf(Object.assign(new Error('400 {"error":{"type":"invalid_request_error","message":"prompt is too long: 250000 tokens > 200000 maximum"}}'), { status: 400 }), ["a.pdf", "b.pdf"])!.message, "bad_file:|too_long");
  // too large in bytes for one request: the same
  assert.equal(refusalOf(Object.assign(new Error("413 request_too_large"), { status: 413 }), ["a.pdf", "b.pdf"])!.message, "bad_file:|too_long");
  // a 400 about our own request ("invalid" but not about PDFs): never "too long"
  const ours = Object.assign(new Error('400 {"error":{"type":"invalid_request_error","message":"output_config: invalid schema"}}'), { status: 400 });
  assert.equal(refusalOf(ours, ["a.pdf", "b.pdf"], ["accepted", "accepted"]), null); // stays our error: refund, "Read again"
  assert.equal(refusalOf(ours, ["a.pdf"]), null); // one PDF: not named broken either
  // words about the file that do not say PDF, and every PDF opens alone: ours too
  const proc = Object.assign(new Error('400 {"error":{"type":"invalid_request_error","message":"could not process request"}}'), { status: 400 });
  assert.equal(refusalOf(proc, ["a.pdf", "b.pdf"], ["accepted", "accepted"]), null);
  assert.equal(refusalOf(proc, ["a.pdf"]), null); // one PDF (no per-PDF check): not blamed either
  // our own request: a field path that has "document" in it, or a request id that happens to hold "pdf"
  const path = Object.assign(new Error('400 {"type":"error","error":{"type":"invalid_request_error","message":"messages.0.content.1.document.source.data: Field required"},"request_id":"req_1"}'), { status: 400 });
  assert.equal(refusalOf(path, ["a.pdf"]), null);
  const rid = Object.assign(new Error('400 {"type":"error","error":{"type":"invalid_request_error","message":"tools: unexpected value"},"request_id":"req_011PdFx"}'), { status: 400 });
  assert.equal(refusalOf(rid, ["a.pdf"]), null);
  // the SDK's parsed body wins over the text
  const parsed = Object.assign(new Error("400 status code"), { status: 400, error: { error: { message: "The PDF specified was not valid" } } });
  assert.equal(refusalOf(parsed, ["a.pdf"])!.message, "bad_file:a.pdf|corrupt");
  // the counter could not answer for one: we cannot tell
  assert.equal(refusalOf(pdf400, ["a.pdf", "b.pdf"], ["accepted", "unknown"])!.message, "bad_file:|corrupt");
});

import { checkFits, fitsInline, readCaseDocs, TIMED_OUT } from "./read-docs";
test("U5/owner 2026-12-09: what fits one request goes inline; a bigger set goes through the Files API; only an absurd set is refused", () => {
  const MB = 1024 * 1024;
  const why = (names: string[], sizes: number[]) => { try { checkFits(names, sizes); } catch (e) { return e instanceof BadFile ? e.message : "other"; } return "ok"; };
  assert.equal(fitsInline([20 * MB]), true);
  assert.equal(fitsInline([14 * MB, 14 * MB]), true);
  assert.equal(fitsInline([14 * MB, 14 * MB, 5 * MB]), false); // over the request: Files API, no longer a refusal
  assert.equal(fitsInline([33 * MB]), false);
  assert.equal(why(["a.pdf", "b.pdf", "c.pdf"], [14 * MB, 14 * MB, 5 * MB]), "ok");
  assert.equal(why(["big.pdf"], [67 * MB]), "ok"); // a 50 MB PDF is 67 MB of base64
  assert.equal(why(["a.pdf", "b.pdf", "c.pdf", "d.pdf"], [67 * MB, 67 * MB, 67 * MB, 67 * MB]), "bad_file:|too_long");
});

test("owner 2026-12-09: a 24.1 MB scanned PDF is read: it goes through the Files API, the request holds a file_id and no bytes, the file is deleted afterwards", async () => {
  const MB = 1024 * 1024;
  const files = [{ kind: "pdf", blobUrl: "a", originalName: "a.pdf" }, { kind: "pdf", blobUrl: "b", originalName: "b.pdf" }];
  const load = async () => Buffer.alloc(18 * MB, 65).toString("base64"); // 2 x 24 MB of base64: too much inline
  const up: string[] = [], gone: string[] = [];
  let seen: { content?: { source?: { type?: string; file_id?: string; data?: string } }[] } = {};
  let hdr: Record<string, string> | undefined;
  const parse = (async (_c: unknown, params: { messages: { content: never[] }[] }, deps: { request?: { headers?: Record<string, string> } }) => {
    seen = { content: params.messages[0].content }; hdr = deps.request?.headers;
    return { stop_reason: "end_turn", parsed_output: { plate: "X1", missing: [] }, usage: {}, model: "m" };
  }) as never;
  const r = await readCaseDocs(files, { userId: null, orgId: null, caseId: null }, { load, parse, upload: (async (_b: Buffer, n: string) => { up.push(n); return `file_${up.length}`; }) as never, remove: (async (id: string) => { gone.push(id); }) as never });
  assert.deepEqual(up, ["a.pdf", "b.pdf"]);
  const docs = (seen.content ?? []).filter((b) => b.source);
  assert.deepEqual(docs.map((b) => [b.source!.type, b.source!.file_id, b.source!.data]), [["file", "file_1", undefined], ["file", "file_2", undefined]]);
  assert.ok(hdr?.["anthropic-beta"]?.includes("files-api"));
  assert.deepEqual(gone.sort(), ["file_1", "file_2"]);
  assert.equal(r.data.plate, "X1");
  // a small set stays inline: no upload at all
  up.length = 0; gone.length = 0;
  await readCaseDocs(files.slice(0, 1), { userId: null, orgId: null, caseId: null }, { load: async () => "JVBERi0=", parse, upload: (async () => { up.push("x"); return "f"; }) as never, remove: (async (id: string) => { gone.push(id); }) as never });
  assert.deepEqual([up.length, gone.length], [0, 0]);
  // the files are deleted even when the read fails
  gone.length = 0;
  await assert.rejects(readCaseDocs(files, { userId: null, orgId: null, caseId: null }, { load, parse: (async () => { throw Object.assign(new Error("overloaded"), { status: 529 }); }) as never, upload: (async () => "f1") as never, remove: (async (id: string) => { gone.push(id); }) as never }), /overloaded/);
  assert.deepEqual(gone, ["f1", "f1"]);
});

test("a missing document is one entry whatever its sentence holds, and a placeholder is no document (the case would wait for nothing)", async () => {
  const read = async (missing: string[]) => {
    const parse = (async () => ({ stop_reason: "end_turn", parsed_output: { plate: "X1", missing }, usage: {}, model: "m" })) as never;
    return (await readCaseDocs([{ kind: "pdf", blobUrl: "a", originalName: "a.pdf" }], { userId: null, orgId: null, caseId: null }, { load: async () => "JVBERi0=", parse, check: false } as never)).data.missing;
  };
  assert.deepEqual(await read(["at-fault I-SEARCH page; the insurer line is cut off", "claimant RC"]), ["at-fault I-SEARCH page, the insurer line is cut off", "claimant RC"]);
  assert.deepEqual(await read(["None", "N/A", " "]), []);
});

import { loadPdf } from "./read-docs";
for (const k of ["R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET", "VERCEL_BLOB_STORE_ID"]) delete process.env[k]; // the made-up Vercel store below, never R2
test("S-U4: a stored PDF over the limit is refused as too big before it is held in memory, whatever size the case wrote down", async () => {
  const MB = 1024 * 1024;
  const endless = () => { const seen = { pulled: 0, cancelled: false }; return { seen, stream: new ReadableStream<Uint8Array>({ pull(c) { seen.pulled++; c.enqueue(new Uint8Array(MB).fill(32)); }, cancel() { seen.cancelled = true; } }, { highWaterMark: 0 }) }; };
  const store = (stream: ReadableStream<Uint8Array>, size?: number) => (async () => ({ statusCode: 200, stream, blob: { size } })) as never;
  // the store says how large it is: nothing is read
  const sized = endless();
  await assert.rejects(loadPdf("u", "big.pdf", store(sized.stream, 400 * MB)), /^BadFile: bad_file:big\.pdf\|too_big$/);
  assert.deepEqual([sized.seen.pulled, sized.seen.cancelled], [0, true]);
  // the store does not say: the download stops just past the limit
  const silent = endless();
  await assert.rejects(loadPdf("u", "big.pdf", store(silent.stream)), /^BadFile: bad_file:big\.pdf\|too_big$/);
  assert.ok(silent.seen.cancelled && silent.seen.pulled <= MAX_PDF_BYTES / MB + 2, `stopped after ${silent.seen.pulled} MB`);
  // a real PDF within the limit comes back whole; a missing file is our failure, not a bad file
  const pdf = Buffer.from("%PDF-1.7\n1 0 obj<<>>endobj\ntrailer<<>>\nstartxref\n0\n%%EOF");
  assert.deepEqual(await loadPdf("u", "ok.pdf", store(new Response(pdf).body!, pdf.length)), pdf);
  await assert.rejects(loadPdf("u", "gone.pdf", (async () => null) as never), /^Error: blob not found$/);
});

test("U10: the model call is ended at the read's deadline and the read fails as 'Reading timed out'; a deadline already passed starts no call", async () => {
  const files = [{ kind: "pdf", blobUrl: "a", originalName: "a.pdf" }];
  const load = async () => "JVBERi0=";
  let seen: { signal?: AbortSignal; timeout?: number } | undefined;
  // a call that hangs until its signal fires, as the SDK does
  const hang = ((_ctx: unknown, _params: unknown, deps: { request?: { signal?: AbortSignal; timeout?: number } }) => new Promise((_, reject) => {
    seen = deps.request;
    const open = setTimeout(() => {}, 10_000); // an open connection keeps the process alive; the signal's own timer does not
    deps.request?.signal?.addEventListener("abort", () => { clearTimeout(open); reject(Object.assign(new Error("Request was aborted."), { name: "APIUserAbortError" })); });
  })) as never;
  const t0 = Date.now();
  await assert.rejects(readCaseDocs(files, { userId: null, orgId: null, caseId: null }, { load, parse: hang, deadline: Date.now() + 1300 }), (e: Error) => e.message === TIMED_OUT);
  assert.ok(Date.now() - t0 < 5000, "ended at the deadline, not at the platform's limit");
  assert.ok(seen?.signal && typeof seen.timeout === "number" && seen.timeout <= 1300 && seen.timeout > 0);
  let called = 0;
  await assert.rejects(readCaseDocs(files, { userId: null, orgId: null, caseId: null }, { load, parse: (async () => { called++; }) as never, deadline: Date.now() - 1 }), (e: Error) => e.message === TIMED_OUT);
  assert.equal(called, 0);
  // an error that is not the deadline stays what it was
  const boom = (async () => { throw Object.assign(new Error("overloaded"), { status: 529 }); }) as never;
  await assert.rejects(readCaseDocs(files, { userId: null, orgId: null, caseId: null }, { load, parse: boom, deadline: Date.now() + 60_000 }), /overloaded/);
});
