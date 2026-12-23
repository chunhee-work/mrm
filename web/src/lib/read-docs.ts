import "server-only";
import { splitTallPages } from "./tall-pages";
import { z } from "zod";
import { get } from "@/lib/store";
import type Anthropic from "@anthropic-ai/sdk";
import { FILES_BETA, documentRefusal, trackedParse, zodOutputFormat, uploadPdf, deleteFile, MODEL, type CallCtx } from "./claude";
import { playbookBlock, playbookTag } from "@/lib/playbook/prompt";
import { fixCaseData } from "./case-fixes";
import { PAGE_KINDS, jpjSearchForKeputusan, secondCheck, selectPages, type PageMapItem } from "./second-check";
import { costOf, tokensOf } from "./pricing";
import { badFileName } from "./case-text";
import { runPool } from "./pool";
import { MAX_PDF_BYTES } from "./upload-rules";
import { readUpTo } from "./stored-size";

// Step 1 of the workflow (playbook 01): read the case bundle and return the case data.
// Anthropic compiles the output schema and refuses more than 16 nullable/union fields. So plain text fields are
// strings that are "" when the bundle does not have them; only a few whole objects and one enum stay nullable (6 in all).
// Adjuster Report fields (playbook 04): date of birth, gender and the address split are read here so the worker never guesses them.
const Person = z.object({
  name: z.string(), nric: z.string(), address: z.string(), phone: z.string(),
  dob: z.string().describe("YYYY-MM-DD; from the document, or the NRIC's first six digits (YYMMDD) when it is a 12-digit Malaysian NRIC"),
  gender: z.string().describe("Male or Female. From the document; else the NRIC's last digit (odd = Male, even = Female); \"\" if neither"),
  state: z.string().describe("Merimen's short state name: Terengganu (never Terengganu Darul Iman), Kedah, Selangor, Kuala Lumpur, Pulau Pinang (Island) or (Mainland); \"\" if not in the address"),
  city: z.string(), postcode: z.string().describe("5 digits, \"\" if not in the address"),
});
const Policy = z.object({
  insurer: z.string(),
  policy_no: z.string().describe("Policy number verbatim, slashes kept; Allianz 'N/A' -> E-Cover Note no.; takaful -> certificate no."),
  cover_note_no: z.string(),
  effective: z.string().describe("YYYY-MM-DD"), expiry: z.string().describe("YYYY-MM-DD"),
  cover_type: z.string(),
});
export const CaseData = z.object({
  plate: z.string().describe("Our client's plate, from the document content (not the file name)"),
  client_vehicle: z.object({
    jpj_log_book_no: z.string(), owner: Person, chassis_no: z.string(), engine_no: z.string(),
    cc: z.string(), model: z.string().describe("JPJ Buatan/Nama Model code, never the chassis prefix"),
    status_asal: z.string(), assembly_type: z.enum(["Locally Assembled", "Reconditioned", "New Import"]).nullable(),
    kelas_kegunaan: z.string(), body_type: z.string().describe("As past batches wrote it: 5 Dr Hatch, 4 Dr Sedan, 4 Dr Sal, 5 Dr SUV, MPV, 5 Dr MPV, Pick-up Double Cab (see the formats file), never Hatchback"), year_body: z.string(),
    registration_date: z.string().describe("YYYY-MM-DD"),
    // never read before (batch 13): "" when the documents do not show it
    fuel: z.string().describe("Petrol, Diesel, Hybrid or Electric, from the RC or the photos' badge; \"\" if not shown"),
    veh_class: z.string().describe("Vehicle class from the RC's Kelas Kegunaan: Private, Commercial...; \"\" if not shown"),
    road_tax_expiry: z.string().describe("YYYY-MM-DD, the road tax expiry on the RC or the road tax disc; \"\" if not shown"),
  }),
  client_policy: Policy.nullable().describe("Null when the bundle has no claimant insurance (not a blocker)"),
  police: z.object({
    report_no: z.string().describe("No spaces, e.g. TRAFIKKUANTAN/008375/26"),
    report_datetime: z.string(), place: z.string(), accident_datetime: z.string(),
    blamed_plate: z.string(), client_report_no: z.string(),
    station: z.string().describe("The police station of OUR client's report written as past batches did: TRAFIK <PLACE> in capitals, e.g. TRAFIK KEMAMAN, TRAFIK KUALA TERENGGANU, TRAFIK TIMUR LAUT (see the formats file); \"\" if not stated"),
    loss_state: z.string(), loss_city: z.string(), loss_postcode: z.string().describe("Where the accident happened, as in Person.state/city/postcode"),
    impact: z.string().describe("Where OUR client's car was hit, from the police result / reports: rear, front, side, rear-left, rear-right, front-left, front-right, left-side or right-side; \"\" if not stated"),
  }),
  coll_type: z.string().describe("What the at-fault vehicle is: \"Private Vehicle\" (default), \"Motor Cycle\", \"Commercial Vehicle\", \"Lorry\" or \"Bus\""),
  client_driver: Person.nullable(),
  at_fault: z.object({
    plate: z.string(), policy: Policy.nullable().describe("Policy whose period covers the accident date"),
    owner: Person.nullable(), driver: Person.nullable(),
  }),
  total_loss: z.boolean(),
  missing: z.array(z.string()).describe("Documents truly missing after reading every page, e.g. 'at-fault I-SEARCH page'"),
  notes: z.string(),
  page_map: z.array(z.object({
    kind: z.enum(PAGE_KINDS), file: z.string().describe("The file name exactly as given in \"File: <name>\""), pages: z.array(z.number()).describe("1-based page numbers in that file"),
  })).describe("Where the pages that matter are: keputusan (police result), police_client, police_at_fault, rc, our_policy, isearch (the at-fault plate's page) and up to 4 overview_photo pages (whole car, front and rear). Used by the automatic second check; no page numbers you are unsure of"),
});
export type CaseDataT = z.infer<typeof CaseData>;

// Fields that may stay null; every other leaf is text. "" means "not in the bundle".
const NULLABLE = new Set(["client_policy", "client_driver", "policy", "owner", "driver", "assembly_type"]);
const PLACEHOLDER = /^(?:-+|n\/?a|null|none|nil|unknown|not stated|tiada|tidak ada|undefined)$/i;

/**
 * One way to read stored case data: old rows hold null where new rows hold "". Text leaves become trimmed strings (null or a
 * placeholder like "N/A" or "-" becomes ""), the nullable objects stay as they are. policy_no is kept as written (an Allianz
 * "N/A" has a meaning in the prompt rules). Returns null when the value is not an object.
 */
export function normalizeCaseData(raw: unknown): CaseDataT | null {
  const walk = (v: unknown, key: string): unknown => {
    if (v === null || v === undefined) return NULLABLE.has(key) ? null : key === "missing" ? [] : "";
    if (Array.isArray(v)) return v.map((x) => walk(x, key));
    if (typeof v === "object") return Object.fromEntries(Object.entries(v as Record<string, unknown>).map(([k, x]) => [k, walk(x, k)]));
    if (typeof v === "string") { const t = v.trim(); return key !== "policy_no" && PLACEHOLDER.test(t) ? "" : t; }
    return v;
  };
  return raw && typeof raw === "object" ? (walk(raw, "") as CaseDataT) : null;
}

/**
 * One entry per missing document. The list is stored joined with "; " and counted by it on every page, so a "; " inside a sentence made two
 * documents of one; "none" or "N/A" in the list (empty after normalizeCaseData) is no document, and a case must not wait for it.
 */
export const missingList = (list: string[]): string[] => list.map((m) => m.replace(/\s*;\s*/g, ", ").trim()).filter(Boolean);

const SYSTEM = `You read a Malaysian motor-claim bundle for an adjuster (third-party property damage, TPPD).
Claimant = OUR client = the not-at-fault party. The claim is against the at-fault party's insurer.
THE LINES THAT ARE MOST OFTEN WRONG (batch 13), read these first:
1. An address is the FULL address as printed, ending ", <postcode> <TOWN>, <STATE>" (street, area, then postcode, town, state). Claimant = the owner's "Alamat" on OUR client's RC. The at-fault driver (insured and insured driver) = the address that driver gave in THEIR OWN police report, never the policy's or the RC's. Fill state, city and postcode of each from the same address.
2. police.place = the place exactly as written on the Keputusan "Tempat Kejadian" line (else the police report's place), in CAPITALS, ending ", <STATE>". Do not shorten it.
3. police.loss_postcode = the postcode printed with the accident place, else "" (never guess a postcode: the system takes it from a party's address in the same area or from the town).
4. Phones: every phone number printed in the Butir Pengadu of each police statement (ours, the at-fault driver's, the claimant driver's), digits only. When a statement prints a phone, never leave it empty; the insurance schedule's phone is used ONLY when no statement prints one. The jpj_log_book_no is the code in the TOP-RIGHT corner of the RC (if the scan cuts it, "").
5. at_fault.owner = the holder on the I-SEARCH / JPJ page of the at-fault plate, with the NRIC / company number exactly as that page prints it. at_fault.policy.cover_type = the cover as the schedule / I-SEARCH prints it ("Comprehensive" unless it says Third Party or Fire & Theft). Chain collision: the at-fault plate is the car whose insurance page is in the bundle even when the Keputusan blames a car further back; the automatic second check reads the named plates for it.
Rules:
- Document content beats file names. Read every page of every file before saying anything is missing.
- The bundle usually holds: our client's JPJ RC (Sijil Pemilikan Kenderaan), our client's insurance schedule, the police investigation result (Keputusan Penyiasatan Kes), both police reports, and a JPJ/I-SEARCH page for the at-fault vehicle. Ignore the sketch (Rajah Kasar).
- Lock the at-fault party: the police result names the "disalahkan" plate; the at-fault insurer is the I-SEARCH page for that exact plate. An insurance page naming a different plate is misfiled: ignore it. In a chain collision, claim against the vehicle that directly hit our client, whose insurance is in the bundle.
- No police result (Keputusan) in the bundle but a JPJ SEARCH / I-SEARCH page: the at-fault plate = the plate on that page (even when the two police reports blame each other), police report fields from OUR client's own police report, and the Keputusan is NOT missing (say it in notes).
- mySIKAP shows only the NEXT policy (it starts after the accident) and an NCD page gives the current period: insurer and policy number from mySIKAP, effective/expiry from the NCD page's "Current Policy Period of Cover". Not missing.
- Several policies on the I-SEARCH: pick the one whose period covers the accident date.
- Unclear digit or word that IS in the bundle: zoom mentally and give your best reading.
- People: read date of birth, gender, state, city and postcode of every person you return. A Malaysian 12-digit NRIC gives the date of birth (YYMMDD; 00-29 = 20xx unless the age makes it impossible) and gender (last digit odd = Male, even = Female). Never invent an address part that is not in the bundle.
- at_fault.driver = the at-fault driver as written in THEIR OWN police report (name, NRIC, phone and the address they gave there). at_fault.owner = the at-fault policy holder from the insurance / I-SEARCH page. Never copy the policy address into the driver.
- Read these carefully (the usual misses on real cases): the accident place = the full place text of the police result / our client's report; claimant address = the RC Alamat; the insured and at-fault driver address = the address in THEIR OWN police report; the police station (IPD / balai) of OUR client's report; city and postcode from the last line of an address ("21300 KUALA TERENGGANU"); the loss postcode from the accident place; every phone number in Butir Pengadu of both reports (60 or 0 in front, digits only).
- State names are Merimen's short names: Terengganu, Kedah, Perlis, Pahang, Kelantan, Johor, Perak, Selangor, Negeri Sembilan, Melaka, Sabah, Sarawak, Kuala Lumpur, Pulau Pinang (Island) or (Mainland). Never "Darul ...".
- Insurer names as the policy writes them, in full ("... Berhad"); collision type coll_type = "Private Vehicle" unless the at-fault vehicle is a motorcycle ("Motor Cycle"). fuel, veh_class and road_tax_expiry only when the RC or the photos show them.
- page_map: for the automatic second check, list where the pages that matter are (file name exactly as in "File: <name>", 1-based page numbers).
- When a text field is not in the bundle, return exactly "" (empty text). Never write N/A, -, none, unknown or similar; null only where the field allows it. Dates as YYYY-MM-DD.

${playbookBlock("read_docs")}`;

type Block = Anthropic.Messages.ContentBlockParam;

/**
 * An empty, corrupt or oversize PDF: the user fixes it by sending another file. The message is `bad_file:<name>|<why>` (see case-text.ts).
 * The name is escaped, not cut, so "Replace files" finds the very row. "" = we cannot name one PDF (refused together, a name two
 * files share, or too long together): "Replace files" then takes every PDF out and the customer sends them again.
 */
export class BadFile extends Error {
  constructor(name: string, readonly why: "empty" | "corrupt" | "too_big" | "too_long") { super(`bad_file:${badFileName(name)}|${why}`); this.name = "BadFile"; }
}
const unique = (names: string[], name: string) => names.filter((x) => x === name).length === 1;
// The model's limits on one request: PDF pages ("A maximum of 100 PDF pages may be provided") and length ("prompt is too long")
const TOO_MANY_PAGES = /maximum of \d+ (pdf )?pages|pages? (limit|exceed)|too many (pdf )?pages|exceeds? .*\bpages?\b|prompt is too long|tokens? > \d+ maximum/i; // pages, or more text than the model reads at once
/** Checks the bytes of one PDF before it is sent to the model (B06/B07). */
export function checkPdf(name: string, buf: Uint8Array) {
  if (!buf.length) throw new BadFile(name, "empty");
  if (buf.length > MAX_PDF_BYTES) throw new BadFile(name, "too_big"); // the same limit the upload checks (upload-rules.ts)
  const head = Buffer.from(buf.subarray(0, 1024)).toString("latin1");
  if (!head.includes("%PDF-")) throw new BadFile(name, "corrupt");
  // R2-B03: a real header followed by garbage. A PDF always has objects and a cross-reference table or trailer.
  const all = Buffer.from(buf.buffer, buf.byteOffset, buf.byteLength).toString("latin1");
  if (!all.includes("endobj") && !all.includes("startxref")) throw new BadFile(name, "corrupt");
}

/** The API's own words for a 400 (the body's error.message), not the whole SDK text with its request id. */
function apiMessage(e: unknown): string {
  const err = e as { message?: string; error?: { error?: { message?: unknown } } } | null;
  const inner = err?.error?.error?.message;
  if (typeof inner === "string") return inner;
  const raw = err?.message ?? "";
  return /"message"\s*:\s*"((?:[^"\\]|\\.)*)"/.exec(raw)?.[1] ?? raw;
}
// "document" as a word, not inside a field path of our own request (messages.0.content.1.document.source: …)
const ABOUT_FILE = /pdf|(?<![.\w])document(?![.\w])/i;

/** R2-B03: the model refused the PDF itself (HTTP 400 "could not process PDF" and the like): that is the customer's file, not our fault. */
export function asBadFile(e: unknown, names: string[]): BadFile | null {
  const err = e as { status?: number; message?: string } | null;
  if (!err || err.status !== 400 || !names.length) return null;
  // every 400 says "invalid_request_error" and our own request can be "invalid" or "could not process" too: only a refusal that
  // speaks of the PDF/document counts, else a good PDF would be blamed and removed and the credit kept (also with one PDF, which
  // gets no per-PDF check)
  if (!ABOUT_FILE.test(apiMessage(e))) return null;
  // The refusal does not say which PDF it was. Naming them all would make "Replace files" delete the good ones too.
  return new BadFile(names.length === 1 ? names[0] : "", "corrupt");
}

type Verdict = "refused" | "long" | "accepted" | "unknown";
const tooLong = () => new BadFile("", "too_long");

// U5: one request to the model may weigh 32 MB, and a PDF travels inline as base64 (4 bytes for every 3). Every PDF of a case goes
// in the same request (the reader needs them side by side). Owner 2026-12-09: a set that does not fit inline is NOT refused any more:
// every PDF goes through the Files API (file_id) and the request carries no bytes. The model's own limits (100 pages, the token
// window) still apply and still end as "too long for one case" on the timeline (refusalOf): nothing is cut silently.
export const MAX_REQUEST = 32 * 1024 * 1024;
const INLINE_BUDGET = MAX_REQUEST - 4 * 1024 * 1024; // room for the instructions, the playbook text and the answer schema
/** True when these base64 sizes (summed) can ride in the request body. */
export function fitsInline(sizes: number[]): boolean {
  return sizes.reduce((a, b) => a + b, 0) <= INLINE_BUDGET;
}
/** The Files API takes up to 500 MB a file; our own per-PDF limit is lower, so this only guards the sum held in memory. */
export function checkFits(names: string[], sizes: number[]): void {
  const total = sizes.reduce((a, b) => a + b, 0);
  if (total > 200 * 1024 * 1024) throw tooLong(); // 200 MB of base64 held at once: far past the model's 100 pages anyway; keeps the function's memory safe
  void names;
}

/** What the case shows when a read ran out of time ("Reading took too long. Press Read again."; our failure, the credit goes back). */
export const TIMED_OUT = "Reading timed out";
const READ_MS = 240_000; // when the caller gives no deadline: well under the 300 s a function may run
/**
 * What a refused read becomes, or null when it is not about the PDFs (then the error stays as it is). `verdicts` are the token
 * counter's answers for each PDF alone, in `names` order.
 */
export function refusalOf(e: unknown, names: string[], verdicts?: Verdict[]): Error | null {
  const msg = (e as { message?: string } | null)?.message ?? "";
  // a limit on the whole request (the PDFs' pages together) is not a broken file. Which PDF to shorten is the customer's
  // choice, so none is named: "Replace files" takes every PDF out and the customer sends shorter ones, in the same case.
  // A request too large in bytes (413) is the same: the PDFs are too much for one read, none of them is broken.
  const status = (e as { status?: number } | null)?.status;
  if ((status === 400 && TOO_MANY_PAGES.test(msg)) || status === 413) return tooLong();
  const bad = asBadFile(e, names);
  if (!bad || !verdicts) return bad;
  // only a name no other file of the case has ("Replace files" removes by name); more than one: the next read names the next
  const refused = names.filter((n, i) => verdicts[i] === "refused" && unique(names, n));
  if (refused.length) return new BadFile(refused[0], "corrupt");
  // one PDF is over the page limit alone, or every PDF opens alone (the set is too much): sending the same PDFs again would
  // fail the same way, so the customer sends shorter ones. (A refusal that does not speak of the file never gets here: asBadFile.)
  const allOpen = verdicts.length === names.length && verdicts.every((v) => v === "accepted");
  if (verdicts.includes("long") || allOpen) return tooLong();
  return bad;
}

/**
 * One stored PDF as bytes. S-U4: the size kept with the case is not what decides here. The store says how large the file is
 * before anything is read, and the download itself stops at the limit, so a file far over it (the upload takes 500 MB) is
 * refused as too big without ever being held in memory.
 */
export async function loadPdf(url: string, name = "file.pdf", open: typeof get = get): Promise<Buffer> {
  const r = await open(url, { access: "private" });
  if (!r || r.statusCode !== 200) throw new Error("blob not found");
  if (r.blob.size > MAX_PDF_BYTES) { await r.stream.cancel().catch(() => {}); throw new BadFile(name, "too_big"); }
  const buf = await readUpTo(r.stream, MAX_PDF_BYTES);
  if (!buf) throw new BadFile(name, "too_big");
  checkPdf(name, buf);
  return buf;
}
// owner 2026-12-11 (WUH1984): a very tall scanned page (several A4 sheets in one) is cut into A4-sized pages for the reader only (tall-pages.ts)
const blobBase64 = async (url: string, name = "file.pdf"): Promise<string> => (await splitTallPages(await loadPdf(url, name))).toString("base64");

/**
 * `deadline` (a time in ms): the model call, with its retries, is ended at that time and the read fails as TIMED_OUT. Without
 * it a hung call held the function until the platform killed it and the case stayed on "Reading documents" (U10).
 * `load` and `parse` are replaced in tests only.
 */
type ReadOpts = { deadline?: number; load?: typeof blobBase64; parse?: typeof trackedParse; upload?: typeof uploadPdf; remove?: typeof deleteFile; check?: typeof secondCheck | false };

export async function readCaseDocs(files: { kind: string; blobUrl: string; originalName: string }[], ctx: Omit<CallCtx, "purpose">, opts: ReadOpts = {}) {
  const pdfs = files.filter((f) => f.kind === "pdf");
  if (!pdfs.length) throw new Error("no PDF in this case");
  const deadline = opts.deadline ?? Date.now() + READ_MS;
  const load = opts.load ?? blobBase64;
  const all = pdfs.map((x) => x.originalName);
  const sizes: number[] = [];
  const b64s: string[] = [];
  for (const f of pdfs) {
    // a file two PDFs share the name of is not named ("Replace files" would take both out): it is "one of the PDFs" then
    const data = await load(f.blobUrl, f.originalName).catch((e) => {
      throw e instanceof BadFile && !unique(all, f.originalName) ? new BadFile("", e.why) : e;
    });
    b64s.push(data);
    sizes.push(data.length);
    checkFits(all, sizes);
  }
  const left0 = deadline - Date.now();
  if (left0 < 1000) throw new Error(TIMED_OUT);
  // owner 2026-12-09: a set over one request's 32 MB goes through the Files API (file_id); a small set stays inline (no extra calls)
  const viaFiles = !fitsInline(sizes);
  const uploaded: string[] = [];
  try {
  const content: Block[] = [];
  const docs: { name: string; block: Block }[] = [];
  for (let i = 0; i < pdfs.length; i++) {
    let block: Block;
    if (viaFiles) {
      const id = await (opts.upload ?? uploadPdf)(Buffer.from(b64s[i], "base64"), pdfs[i].originalName, AbortSignal.timeout(Math.max(1000, deadline - Date.now())));
      uploaded.push(id);
      block = { type: "document", source: { type: "file", file_id: id } };
    } else block = { type: "document", source: { type: "base64", media_type: "application/pdf", data: b64s[i] } };
    docs.push({ name: pdfs[i].originalName, block });
    content.push({ type: "text", text: `File: ${pdfs[i].originalName}` }, block);
  }
  content.push({ type: "text", text: "Extract the case data from the files above." });

  const left = deadline - Date.now();
  if (left < 1000) throw new Error(TIMED_OUT); // opening the files used up the time: no call is started that cannot finish
  const signal = AbortSignal.timeout(left); // wall-clock limit over every try (the SDK's own timeout is per try)
  const res = await (opts.parse ?? trackedParse)({ ...ctx, purpose: "read_docs", playbook: playbookTag() }, {
    model: MODEL,
    max_tokens: 16000,
    thinking: { type: "adaptive" },
    output_config: { effort: "high", format: zodOutputFormat(CaseData) },
    system: [{ type: "text", text: SYSTEM, cache_control: { type: "ephemeral" } }],
    messages: [{ role: "user", content }],
  }, { request: { signal, timeout: left, ...(viaFiles ? { headers: FILES_BETA } : {}) } }).catch(async (e) => {
    if (signal.aborted) throw new Error(TIMED_OUT);
    const names = docs.map((d) => d.name);
    if (!refusalOf(e, names)) throw e;
    if (docs.length < 2 || !/^bad_file:\|corrupt$/.test(refusalOf(e, names)!.message)) throw refusalOf(e, names)!; // already decided
    // several PDFs and the refusal does not say which: ask the free token counter about each one alone, so "Replace files"
    // can take out exactly that file (without it the same bad PDF would stay in the case and fail every read)
    const verdicts: Verdict[] = docs.map(() => "unknown");
    const until = Math.min(Date.now() + 60_000, deadline); // no check starts after 60 s or past the read's deadline (one started just before may run 30 s more), so the read ends in time
    await runPool(docs.length, 4, async (i) => {
      if (Date.now() > until) return; // left "unknown"
      const v = await documentRefusal([docs[i].block]).catch(() => undefined); // undefined: the check itself failed (rate limit, network)
      const m = (v as { message?: string } | null | undefined)?.message ?? "";
      verdicts[i] = v === undefined ? "unknown" : v === null ? "accepted" : TOO_MANY_PAGES.test(m) ? "long" : asBadFile(v, [docs[i].name]) ? "refused" : "unknown";
    });
    throw refusalOf(e, names, verdicts) ?? e;
  });
  if (res.stop_reason === "refusal") throw new Error("Claude declined this request");
  if (!res.parsed_output) throw new Error("no structured output (stop_reason: " + res.stop_reason + ")");
  const read = normalizeCaseData(res.parsed_output) as CaseDataT;
  const pageMap = (read.page_map ?? []) as PageMapItem[];
  delete (read as Partial<CaseDataT>).page_map; // only for the check below: not stored with the case
  const fixed = fixCaseData(read);
  let data = fixed.data;
  let notes = [...fixed.changes];
  let usage: Anthropic.Messages.Usage = res.usage;
  let costUsd = costOf(String(res.model || MODEL), tokensOf(res.usage as never)) ?? 0;
  if (opts.check !== false) {
    // the automatic second check (owner 2026-12-09): never fails the read; a problem of its own is a note on the case
    try {
      const pages = await selectPages(docs.map((d, i) => ({ name: d.name, bytes: () => Buffer.from(b64s[i], "base64") })), pageMap);
      if (!pages) notes.push("Second check skipped: the reader named no pages to look at");
      else {
        const r = await (opts.check ?? secondCheck)(data as never, pages, { deadline, ctx, parse: opts.parse });
        // the same code fixes again on what the check changed (state names, insurer names of a re-read policy or address)
        const refixed = fixCaseData(r.data as unknown as CaseDataT);
        data = refixed.data;
        notes.push(...r.notes, ...refixed.changes);
        if (r.missing.length) data = { ...data, missing: [...data.missing, ...r.missing] };
        costUsd += r.costUsd;
        usage = { ...usage, input_tokens: usage.input_tokens + r.usage.input_tokens, output_tokens: usage.output_tokens + r.usage.output_tokens, cache_read_input_tokens: (usage.cache_read_input_tokens ?? 0) + r.usage.cache_read_input_tokens };
      }
    } catch (e) { notes.push("Second check skipped: it could not run"); console.error("second check failed", (e as Error)?.name); }
  }
  // owner 2026-12-10 (playbook 01): no Keputusan but a JPJ SEARCH page -> not pending, at-fault = that page's plate (after the check, which
  // supplies the page's plate)
  notes = jpjSearchForKeputusan(data as never, pageMap.map((m) => m.kind), notes);
  data = fixCaseData(data).data; // a value the check changed gets the same format fixes as the first read
  data = { ...data, missing: missingList(data.missing) };
  return { data, usage, costUsd, notes };
  } finally {
    // the customer's PDFs must not stay at the provider: delete every uploaded file, whatever the read ended in
    await Promise.all(uploaded.map((id) => (opts.remove ?? deleteFile)(id)));
  }
}
