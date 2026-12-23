import "server-only";
import { z } from "zod";
import { PDFDocument } from "pdf-lib";
import type Anthropic from "@anthropic-ai/sdk";
import { trackedParse, zodOutputFormat, MODEL, type CallCtx } from "./claude";
import { merimenInsurer } from "./insurers";
import { costOf, tokensOf } from "./pricing";
import { playbookTag } from "@/lib/playbook/prompt";

// Owner 2026-12-09 (playbook 01 "Second check"): the site has no Claude checking each case, so after the read ONE more call looks at only the
// pages that matter and says what it reads for the fields below; where it differs from the reader a THIRD call looks at those fields only.
// The first read's value stays; what is still in doubt is a note in the case's record. A field that cannot be changed after the case is saved
// (insurer, claim type, at-fault policy, at-fault plate) makes the case wait like a missing document only when the first read also fails codeTest().
// Colour is not checked here: it comes from the photos through Jev (owner 2026-11-27), not from the documents.

export const PAGE_KINDS = ["keputusan", "police_client", "police_at_fault", "rc", "our_policy", "isearch", "overview_photo"] as const;
type Loose = Record<string, unknown>;

export type CheckField = {
  key: string; label: string; path: string[]; cmp: "text" | "digits" | "insurer" | "impact";
  /** cannot be changed in Merimen after the case is saved: in doubt AND the first read fails codeTest() = the case waits like a missing document */
  locked: boolean; ask: string; doc: string;
};
export const CHECK_FIELDS: CheckField[] = [
  { key: "impact", label: "impact", path: ["police", "impact"], cmp: "impact", locked: false, doc: "police result", ask: "Where our client's car was hit, in the words front, rear, side, rear-left, rear-right, front-left, front-right, left-side or right-side, from the Keputusan / police reports. Say the side too when the reports give it. lossDescCat follows: front = Head on collision, rear = Head to Rear, side = Head to Side." },
  { key: "coll_type", label: "claim type (collType)", path: ["coll_type"], cmp: "text", locked: true, doc: "police result", ask: "The collision type = what the at-fault vehicle is: \"Private Vehicle\", \"Motor Cycle\", \"Commercial Vehicle\", \"Lorry\" or \"Bus\"." },
  { key: "atfault_plate", label: "at-fault plate", path: ["at_fault", "plate"], cmp: "text", locked: true, doc: "police result", ask: "The plate the Keputusan says is at fault (disalahkan), letters and digits only." },
  { key: "atfault_policy", label: "at-fault policy number", path: ["at_fault", "policy", "policy_no"], cmp: "text", locked: true, doc: "I-SEARCH", ask: "The policy number on the I-SEARCH page of that plate whose period covers the accident date (cover note / certificate number for Allianz N/A and takaful)." },
  { key: "atfault_insurer", label: "at-fault insurer", path: ["at_fault", "policy", "insurer"], cmp: "insurer", locked: true, doc: "I-SEARCH", ask: "The insurer on that same I-SEARCH policy line, name as written." },
  { key: "client_insurer", label: "claimant insurer", path: ["client_policy", "insurer"], cmp: "insurer", locked: false, doc: "our policy", ask: "The insurer on OUR client's policy schedule, name as written." },
  { key: "claimant_address", label: "claimant address", path: ["client_vehicle", "owner", "address"], cmp: "text", locked: false, doc: "RC", ask: "The owner's address (Alamat) on our client's RC, as one line." },
  { key: "insured_address", label: "insured address", path: ["at_fault", "driver", "address"], cmp: "text", locked: false, doc: "at-fault police report", ask: "The at-fault driver's address in THEIR OWN police report (never the policy's address)." },
  { key: "jpj_log_book", label: "JPJ log book no.", path: ["client_vehicle", "jpj_log_book_no"], cmp: "text", locked: false, doc: "RC", ask: "The code in the TOP-RIGHT corner of our client's RC." },
  { key: "loss_postcode", label: "loss postcode", path: ["police", "loss_postcode"], cmp: "digits", locked: false, doc: "police report", ask: "The 5-digit postcode of where the accident happened (from the place text), \"\" if none." },
  { key: "claimant_phone", label: "claimant phone", path: ["client_vehicle", "owner", "phone"], cmp: "digits", locked: false, doc: "police report", ask: "Our client's (the claimant's) phone in their own police report (Butir Pengadu); the policy schedule's phone ONLY when no statement prints one." },
  { key: "client_driver_phone", label: "our client's driver phone", path: ["client_driver", "phone"], cmp: "digits", locked: false, doc: "police report", ask: "The phone of the driver of OUR client's car in their own police report (Butir Pengadu); the policy schedule's phone ONLY when no statement prints one." },
  { key: "atfault_owner_nric", label: "at-fault owner NRIC / company no.", path: ["at_fault", "owner", "nric"], cmp: "digits", locked: false, doc: "I-SEARCH / JPJ page", ask: "The NRIC or company number of the OWNER on the I-SEARCH / JPJ page of the at-fault vehicle, exactly as that page prints it; NEVER the driver's number from a police statement (the owner and the driver may be different people)." },
  { key: "atfault_phone", label: "at-fault driver phone", path: ["at_fault", "driver", "phone"], cmp: "digits", locked: false, doc: "at-fault police report", ask: "The at-fault driver's phone in their own police report." },
];

const FILL_WHEN_EMPTY = new Set(["claimant_phone", "atfault_phone", "client_driver_phone", "jpj_log_book"]);
const getPath = (d: Loose, p: string[]): unknown => p.reduce<unknown>((o, k) => (o && typeof o === "object" ? (o as Loose)[k] : undefined), d);
const SIDES: [RegExp, string][] = [[/front|head\s*on|depan/i, "front"], [/rear|head\s*to\s*rear|belakang/i, "rear"], [/side|corner|kiri|kanan|left|right/i, "side"]];
/** front-left, rear-right, left-side ...: the direction and, when given, the side (rear-left and rear-right ARE a disagreement, lessons 2026-12-09). */
function canonImpact(t: string): string {
  const base = SIDES.find(([rx]) => rx.test(t))?.[1] ?? t.toLowerCase();
  const lr = /left|kiri/i.test(t) ? "left" : /right|kanan/i.test(t) ? "right" : "";
  return base === "side" ? (lr ? `${lr}-side` : "side") : lr ? `${base}-${lr}` : base;
}
/** One comparable form of a value: texts by their letters and digits, phones and postcodes by digits (+60 = 0), insurers by Merimen COID, impact by side. */
export function norm(cmp: CheckField["cmp"], v: unknown): string {
  const t = typeof v === "string" ? v.trim() : "";
  if (!t) return "";
  if (cmp === "digits") { const x = t.replace(/\D/g, ""); return x.startsWith("60") && x.length > 9 ? "0" + x.slice(2) : x; }
  if (cmp === "insurer") return merimenInsurer(t)?.coid ?? t.toLowerCase().replace(/[^a-z0-9]/g, "");
  if (cmp === "impact") return canonImpact(t);
  return t.toLowerCase().replace(/[^a-z0-9]/g, "");
}

/** A plain code test of the FIRST read for a locked field: "fail" only when the read itself is inconsistent, "pass" or "unknown" otherwise. */
export function codeTest(key: string, d: Loose): "pass" | "fail" | "unknown" | "chain" {
  const s = (v: unknown) => String(v ?? "").toLowerCase().replace(/[^a-z0-9]/g, "");
  if (key === "atfault_plate") {
    // PASS = the plate the Keputusan blames, or (chain collision, playbook 01) the plate whose insurance page is in the bundle AND that a police report names.
    const plate = s(getPath(d, ["at_fault", "plate"])), blamed = s(getPath(d, ["police", "blamed_plate"]));
    if (!plate) return "fail";
    if (blamed && plate === blamed) return "pass";
    const named = getPath(d, ["police", "plates_named"]), page = getPath(d, ["at_fault", "policy_plate"]);
    // owner 2026-12-10 (playbook 01, TAX9985): no Keputusan (no blamed plate) but a JPJ SEARCH page -> the at-fault party IS that page's plate
    if (!blamed && page !== undefined && s(page) === plate) return "pass";
    if (!Array.isArray(named) || page === undefined) return "unknown"; // an older read without these fields: never decided here
    const onInsurancePage = s(page) === plate, inReports = named.some((x) => s(x) === plate);
    if (onInsurancePage && inReports) return "chain";
    return onInsurancePage || inReports ? "unknown" : "fail"; // "fail" = on neither the Keputusan, an insurance page, nor any police report of the bundle
  }
  if (key === "atfault_policy") {
    const no = s(getPath(d, ["at_fault", "policy", "policy_no"]));
    if (!no) return "fail";
    const from = String(getPath(d, ["at_fault", "policy", "effective"]) ?? ""), to = String(getPath(d, ["at_fault", "policy", "expiry"]) ?? "");
    const acc = String(getPath(d, ["police", "accident_datetime"]) ?? "").slice(0, 10);
    return from && to && /^\d{4}-\d{2}-\d{2}$/.test(acc) ? (from <= acc && acc <= to ? "pass" : "fail") : "unknown";
  }
  if (key === "atfault_insurer") return merimenInsurer(String(getPath(d, ["at_fault", "policy", "insurer"]) ?? "")) ? "pass" : "fail";
  if (key === "coll_type") return ["private vehicle", "motor cycle", "commercial vehicle", "lorry", "bus"].includes(String(getPath(d, ["coll_type"]) ?? "").toLowerCase()) ? "pass" : "fail";
  return "unknown";
}

/** Asked of the second reader together with the fields: facts the reader's own schema cannot hold (it would be over the grammar limit). */
const SUPPLY = `
Also give these (no first value to check; "" when the pages do not show it):
- plates_named: EVERY vehicle plate named in the Keputusan or in either police report, letters and digits only, in ONE string separated by commas.
- policy_plate: the plate printed on the at-fault I-SEARCH / JPJ insurance page, letters and digits only.
- office_postcode: the 5-digit postcode in the address of the investigating police office (the Keputusan letter header, e.g. 21600 MARANG).
- accident_area: the village / area (kampung, taman, a "batu" marker such as KG BATU 14) that a POLICE STATEMENT names for where the accident happened, in capitals, NOT the whole place line and not the town; "" when no statement names one.
- sched_model: the vehicle make and model text exactly as OUR client's insurance schedule / policy prints it (e.g. HONDA CITY S), "" when no schedule page shows it.`;

export const Answer = z.object({ values: z.array(z.object({ key: z.string(), value: z.string().describe("What the pages say; \"\" if they do not show it"), unsure: z.boolean().describe("true when the pages are unclear or contradict each other") })) });

const SYSTEM = `You are the second reader of a Malaysian motor-claim case (third-party property damage). Claimant = OUR client = the not-at-fault party.
You get only the pages that matter: the police result (Keputusan Penyiasatan), both police reports, our client's RC and policy, the at-fault I-SEARCH page and some overview photos.
For each field asked, say what the PAGES say, in your own reading. Do not guess: when the pages do not show it or are unclear, give "" or set unsure=true.
The at-fault vehicle is the plate the police result names as disalahkan; its insurer and policy are on the I-SEARCH page of exactly that plate, the policy whose period covers the accident date.
Answer only with the JSON asked for.`;

type Block = Anthropic.Messages.ContentBlockParam;
export type PageMapItem = { kind: string; file: string; pages: number[] };
export type CheckResult = { data: Loose; notes: string[]; missing: string[]; costUsd: number; usage: { input_tokens: number; output_tokens: number; cache_read_input_tokens: number } };
export type CheckDeps = { parse?: typeof trackedParse; deadline: number; ctx: Omit<CallCtx, "purpose"> };

/** The pages the reader says matter, as one small PDF (4 overview photos at most); null when none can be found. */
export async function selectPages(pdfs: { name: string; bytes: () => Buffer }[], map: PageMapItem[]): Promise<Buffer | null> {
  const want = new Map<string, Set<number>>();
  let photos = 0;
  for (const m of map) {
    if (!(PAGE_KINDS as readonly string[]).includes(m.kind)) continue;
    for (const pg of m.pages) {
      if (!Number.isInteger(pg) || pg < 1) continue;
      if (m.kind === "overview_photo" && photos++ >= 4) continue;
      (want.get(m.file) ?? want.set(m.file, new Set()).get(m.file)!).add(pg);
    }
  }
  if (!want.size) return null;
  const out = await PDFDocument.create();
  let n = 0;
  for (const f of pdfs) {
    const pages = want.get(f.name);
    if (!pages) continue;
    const src = await PDFDocument.load(f.bytes(), { ignoreEncryption: true, updateMetadata: false });
    const idx = [...pages].filter((p) => p <= src.getPageCount()).sort((a, b) => a - b).map((p) => p - 1);
    if (!idx.length) continue;
    for (const p of await out.copyPages(src, idx)) { out.addPage(p); n++; }
  }
  return n ? Buffer.from(await out.save()) : null;
}

const ask = (fields: CheckField[], reader: Record<string, string>, extra: Record<string, string> = {}) =>
  fields.map((f) => `- ${f.key}: ${f.ask}${key(reader, f.key, "The reader wrote", extra)}`).join("\n");
const key = (reader: Record<string, string>, k: string, label: string, extra: Record<string, string>) =>
  ` (${label}: ${JSON.stringify(reader[k] ?? "")}${extra[k] !== undefined ? `; the second reader wrote: ${JSON.stringify(extra[k])}` : ""})`;

/**
 * Runs the second check on a read case. Returns the (possibly corrected) data, the notes for the case's activity, the fields that now
 * make the case wait for a document, and what the calls cost. Never throws for a problem of the check itself: then the case goes on with a note.
 */
export async function secondCheck(first: Loose, pagePdf: Buffer, deps: CheckDeps): Promise<CheckResult> {
  const parse = deps.parse ?? trackedParse;
  const data = structuredClone(first);
  const notes: string[] = [], missing: string[] = [];
  const tot = { input_tokens: 0, output_tokens: 0, cache_read_input_tokens: 0 };
  let costUsd = 0;
  const call = async (prompt: string) => {
    const left = deps.deadline - Date.now();
    if (left < 20_000) throw new Error("no time left");
    const content: Block[] = [{ type: "document", source: { type: "base64", media_type: "application/pdf", data: pagePdf.toString("base64") } }, { type: "text", text: prompt }];
    const res = await parse({ ...deps.ctx, purpose: "read_docs", playbook: playbookTag() }, {
      model: MODEL, max_tokens: 4000, thinking: { type: "adaptive" },
      output_config: { effort: "medium", format: zodOutputFormat(Answer) },
      system: [{ type: "text", text: SYSTEM, cache_control: { type: "ephemeral" } }],
      messages: [{ role: "user", content }],
    }, { request: { signal: AbortSignal.timeout(left), timeout: left } });
    const t = tokensOf(res.usage as never);
    costUsd += costOf(String(res.model || MODEL), t) ?? 0;
    tot.input_tokens += res.usage.input_tokens ?? 0; tot.output_tokens += res.usage.output_tokens ?? 0; tot.cache_read_input_tokens += res.usage.cache_read_input_tokens ?? 0;
    if (!res.parsed_output) throw new Error("no output");
    return new Map(res.parsed_output.values.map((v) => [v.key, v] as const));
  };
  // the reader's value per field (a field under a null parent, such as no at-fault driver, is not checked)
  const reader: Record<string, string> = {};
  const live = CHECK_FIELDS.filter((f) => {
    const parent = getPath(data, f.path.slice(0, -1));
    // the at-fault OWNER is asked even when the first read left it null (batch 13 on 8025387c, 2 cases: owner null, so the key was never asked
    // and the owner NRIC stayed empty), as long as there is an at-fault party at all
    const ownerAsk = f.key === "atfault_owner_nric" && !!data.at_fault && typeof data.at_fault === "object";
    if (f.path.length > 1 && (parent === null || parent === undefined) && !ownerAsk) return false;
    reader[f.key] = String(getPath(data, f.path) ?? "");
    return true;
  });
  let second: Map<string, { key: string; value: string; unsure: boolean }>;
  try { second = await call(`Fields to read from the pages (the first reader's value is in brackets, check it, do not copy it):\n${ask(live, reader)}${SUPPLY}`); }
  catch (e) { return { data, notes: [`Second check skipped: ${(e as Error)?.message === "no time left" ? "no time left" : "the check call failed"}`], missing, costUsd, usage: tot }; }
  // The raw answer, values MASKED (first character and length only), so a test run shows what the second reader said per key (batch 13: the JPJ code stayed empty).
  console.info("second-check answer", JSON.stringify([...second.values()].map((v) => ({ k: v.key, len: String(v.value ?? "").length, head: String(v.value ?? "").slice(0, 1), unsure: !!v.unsure }))));
  // Hotfix 2026-12-09: these three are NOT in the reader's output schema (it went over the API's grammar limit); the second reader supplies them
  // (they are new facts, not a change of anything the first read said), and codeTest / the worker use them when present.
  // Mac b16 2026-12-10: sched_model = the schedule's model text, so the worker's model picker takes the grade from it when the RC names
  // none (playbook 12); held as client_policy.vehicle_model, the key create_spec already reads, and only filled when empty
  for (const [k, path] of [["plates_named", ["police", "plates_named"]], ["policy_plate", ["at_fault", "policy_plate"]], ["office_postcode", ["police", "office_postcode"]], ["accident_area", ["police", "area"]], ["sched_model", ["client_policy", "vehicle_model"]]] as const) {
    const v = second.get(k)?.value;
    if (typeof v !== "string" || !v.trim()) continue; // an empty answer supplies nothing
    const parent = getPath(data, path.slice(0, -1) as string[]);
    if (!parent || typeof parent !== "object") continue;
    if (k === "sched_model" && String((parent as Loose).vehicle_model ?? "").trim()) continue;
    (parent as Loose)[path[path.length - 1]] = k === "plates_named" ? v.split(/[,;\n]/).map((x) => x.trim()).filter(Boolean) : v.trim();
  }
  // A phone or the JPJ code the first read left EMPTY while the second reader finds it printed: filled (owner 2026-12-09: never empty when any document prints one).
  // Only an empty value is ever filled; a value the first read has is never changed.
  for (const f of CHECK_FIELDS.filter((x) => FILL_WHEN_EMPTY.has(x.key))) {
    const v = second.get(f.key);
    const parent = getPath(data, f.path.slice(0, -1));
    // an UNSURE answer still fills an EMPTY value (batch 13: the reader marked the RC's top-right code unsure and the field stayed empty; empty is never better), but it says so
    if (!v || (v.unsure && f.key !== "jpj_log_book") || !String(v.value ?? "").trim() || !parent || typeof parent !== "object") continue;
    if (String((parent as Loose)[f.path[f.path.length - 1]] ?? "").trim()) continue;
    (parent as Loose)[f.path[f.path.length - 1]] = f.cmp === "digits" ? v.value.replace(/[^\d+]/g, "") : v.value.trim();
    reader[f.key] = String(getPath(data, f.path) ?? "");
    notes.push(`${f.label} was empty in the first read; filled from the check read (${f.doc})${v.unsure ? ", the check read was unsure of it: please look" : ""}`);
  }
  // At-fault OWNER NRIC (batch 13, WVF4608: it came from another person). Note-only field. The page text is not available to code (no PDF text library), so the code
  // test is: the owner's number must not be the at-fault DRIVER's number unless it is the same person. When the first read fails it and the check read passes
  // it (a different, non-empty number), the check read is used, with a note. Never a reason to wait.
  {
    const f = CHECK_FIELDS.find((x) => x.key === "atfault_owner_nric")!;
    const v = second.get(f.key);
    const digits = (x: unknown) => String(x ?? "").replace(/\D/g, ""), name = (x: unknown) => String(x ?? "").toLowerCase().replace(/[^a-z0-9]/g, "");
    const af = getPath(data, ["at_fault"]) as Loose | null | undefined;
    let owner = getPath(data, ["at_fault", "owner"]) as Loose | null | undefined;
    const drv = getPath(data, ["at_fault", "driver"]) as Loose | null | undefined;
    // an owner the first read left EMPTY (null, or no name and no number): the check read is taken even when it is the driver's number
    // (owner = driver is the common case: 8 of the 12 batch-13 cases); the worker still takes the insured's name / address from the driver
    const blank = !owner || typeof owner !== "object" || (!name(owner.name) && !digits(owner.nric));
    if (blank && af && typeof af === "object" && v && !v.unsure && digits(v.value)) {
      owner = { name: "", nric: "", address: "", phone: "", dob: "", gender: "", state: "", city: "", postcode: "", ...(owner && typeof owner === "object" ? owner : {}) };
      af.owner = owner;
    }
    if (owner && typeof owner === "object" && v && !v.unsure && digits(v.value)) {
      const sameWho = blank || !drv || !name(drv.name) || name(drv.name) === name(owner.name);
      const drvNo = drv ? digits(drv.nric) : "";
      const firstFails = !digits(owner.nric) || (!sameWho && !!drvNo && digits(owner.nric) === drvNo);
      const checkPasses = sameWho || !drvNo || digits(v.value) !== drvNo;
      if (firstFails && checkPasses && digits(v.value) !== digits(owner.nric)) {
        notes.push(blank ? `${f.label}: the first read left the owner empty; the check read of the ${f.doc} says ${JSON.stringify(v.value)}, used${drv && digits(drv.nric) === digits(v.value) ? " (the same number as the driver's)" : ""}`
          : `${f.label}: first read ${JSON.stringify(String(owner.nric ?? ""))} is the driver's number or empty; the check read of the ${f.doc} says ${JSON.stringify(v.value)}, used`);
        owner.nric = v.value.trim();
      }
    }
    reader[f.key] = String(getPath(data, f.path) ?? "");
  }
  // a field the second reader is unsure of but reads the same as the first reader is not a disagreement
  // An empty answer from the second reader means "the pages do not show it" (often a page missing from the map): that is no evidence
  // against the first reader's value, so it is never a dispute and can never blank a field.
  const disputed = live.filter((f) => { const s = second.get(f.key); return s && norm(f.cmp, s.value) !== "" && norm(f.cmp, s.value) !== norm(f.cmp, reader[f.key]); });
  let third = new Map<string, { key: string; value: string; unsure: boolean }>();
  let thirdFailed = false;
  if (disputed.length) {
    try {
      const sv = Object.fromEntries(disputed.map((f) => [f.key, second.get(f.key)!.value]));
      third = await call(`Two readers disagree on these fields. Decide each from the pages: give the value the pages really show, or unsure=true when they do not settle it.\n${ask(disputed, reader, sv)}`);
    } catch { thirdFailed = true; } // a late or failed third call is a problem of the check, not of a document: nothing is blocked, said below
  }
  // PR #282 follow-up (batch-13 on the owner's Mac): the check NEVER changes the first read (it moved the score by one field and made some
  // fields worse). It only adds a note "please check X". A locked field makes the case wait only when a plain code test of the first read
  // also fails (see codeTest), so a doubt of the model alone can never stop a case.
  if (codeTest("atfault_plate", data) === "chain") { // not a problem: the claim goes against the car that directly hit our client (playbook 01)
    notes.push(`Chain collision: claim against ${String(getPath(data, ["at_fault", "plate"]))}, police blamed ${String(getPath(data, ["police", "blamed_plate"]))} (playbook 01)`);
  }
  if (thirdFailed) notes.push(`Second check: the deciding call did not finish for ${disputed.length} field(s); the first read is kept, please look at them`);
  for (const f of disputed) {
    const a = reader[f.key], b = second.get(f.key)!.value, t = third.get(f.key);
    const pick = t && !t.unsure && norm(f.cmp, t.value) !== "" ? norm(f.cmp, t.value) : null; // an empty third answer decides nothing
    if (pick !== null && pick === norm(f.cmp, a)) continue; // two of three agree with the first read: nothing to say
    const where = `${f.doc}`;
    notes.push(`Please check ${f.label}: first read ${JSON.stringify(a)}, check read ${JSON.stringify(b)} (${where})`);
    if (f.locked && !thirdFailed && codeTest(f.key, data) === "fail") { // "chain", "pass" and "unknown" never wait
      missing.push(`${f.label} (unclear in the ${f.doc}, send a clearer copy)`);
      notes.push(`${f.label} cannot be changed after the case is saved and the first read fails the code check, so the case waits for a clearer ${f.doc}`);
    }
  }
  return { data, notes, missing, costUsd, usage: tot };
}

const KEPUTUSAN = /keputusan|investigation result|penyiasatan|police result/i;
const plateOf = (v: unknown) => String(v ?? "").toUpperCase().replace(/[^A-Z0-9]/g, "");

/**
 * Owner 2026-12-10 (playbook 00 + 01, Mac TAX9985: "I have said"): NO police result (Keputusan) in the bundle but a JPJ SEARCH / I-SEARCH
 * page -> the case is NOT pending. The at-fault party = the plate on that JPJ SEARCH page (the workshop ordered that search for the party
 * at fault), even when the two police reports blame each other; the police fields come from our client's own police report.
 * `kinds` = the page kinds the reader mapped. Applies only when no Keputusan page was mapped, no blamed plate was read, a JPJ SEARCH page
 * is there (mapped, or its plate supplied by the second reader) and the at-fault policy was read. Drops the Keputusan line(s) from
 * `missing` (and an at-fault-plate wait the page now settles), sets the at-fault plate to the page's plate when the second reader gave
 * one, and returns the notes for the case: `earlier` (what the check said before) without the sentences this rule made untrue, then its own.
 * Every other missing document stays (no at-fault insurance is still pending).
 */
export function jpjSearchForKeputusan(data: Loose, kinds: string[], earlier: string[] = []): string[] {
  const police = getPath(data, ["police"]) as Loose | null | undefined, af = getPath(data, ["at_fault"]) as Loose | null | undefined;
  if (!police || typeof police !== "object" || !af || typeof af !== "object") return earlier;
  if (plateOf(police.blamed_plate) || kinds.includes("keputusan")) return earlier; // a Keputusan is there: the normal rules
  const page = plateOf(af.policy_plate);
  if (!(kinds.includes("isearch") || page) || !af.policy || typeof af.policy !== "object") return earlier;
  let notes = [...earlier];
  if (page && plateOf(af.plate) !== page) {
    notes = notes.filter((n) => !n.startsWith("Please check at-fault plate:")); // it names the first read's plate as the one we used
    notes.push(`At-fault plate set to ${page}, the plate on the JPJ SEARCH page (first read ${JSON.stringify(String(af.plate ?? ""))}); no Keputusan in the bundle (playbook 01)`);
    af.plate = page;
  }
  const missing = Array.isArray(data.missing) ? (data.missing as unknown[]).map(String) : [];
  const settled = !!page && plateOf(af.plate) === page;
  const kept = missing.filter((m) => !KEPUTUSAN.test(m) && !(settled && /^at-fault plate\b/i.test(m)));
  data.missing = kept;
  // "… so the case waits for a clearer police result": said only while the case really waits for it
  notes = notes.filter((n) => { const m = n.match(/^(.+?) cannot be changed after the case is saved/); return !m || kept.some((k) => k.startsWith(`${m[1]} (unclear in the `)); });
  notes.push(`No police result (Keputusan) but a JPJ SEARCH page: at-fault = ${plateOf(af.plate) || "the JPJ SEARCH plate"}, not pending; police report no., date, time and place from our client's own police report (playbook 01, owner 2026-12-10)`);
  return notes;
}
