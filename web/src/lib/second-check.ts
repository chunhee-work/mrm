import "server-only";
import { z } from "zod";
import { PDFDocument } from "pdf-lib";
import type Anthropic from "@anthropic-ai/sdk";
import { trackedParse, zodOutputFormat, MODEL, type CallCtx } from "./claude";
import { merimenInsurer } from "./insurers";
import { costOf, tokensOf } from "./pricing";
import { playbookTag } from "@/lib/playbook/prompt";

// Owner 2026-12-09 (playbook 01 "Second check"): the site has no Claude checking each case, so after the read ONE more call looks at only the
// pages that matter and says what it reads for the fields below; where it differs from the reader a THIRD call decides on those fields only.
// Still unsure: said on the case's activity. Fields that cannot be changed after the case is saved (insurer, claim type, at-fault policy) then
// stop the case as "pending" like a missing document; the others go on with the note (playbook 00: only two waits).
// Colour is not checked here: it comes from the photos through Jev (owner 2026-11-27), not from the documents.

export const PAGE_KINDS = ["keputusan", "police_client", "police_at_fault", "rc", "our_policy", "isearch", "overview_photo"] as const;
type Loose = Record<string, unknown>;

/** A field that belongs to the same source as a checked field (the policy row, the address): re-read with it when that field changes. */
export type Companion = { key: string; path: string[]; ask: string; /** "" is not an answer: the change is not made without it */ required?: boolean };
export type CheckField = {
  key: string; label: string; path: string[]; cmp: "text" | "digits" | "insurer" | "impact";
  /** cannot be changed in Merimen after the case is saved: unsure = the case waits like a missing document */
  locked: boolean; ask: string; doc: string;
  /** read again by the deciding call; a change is made only with all of them, so the case never mixes two policies or two addresses */
  with?: Companion[];
};
const ADDRESS_PARTS = (who: string[]): Companion[] => [
  { key: "state", path: [...who, "state"], ask: "Merimen's short state name of that address (Terengganu, Kedah, Selangor, Kuala Lumpur, Pulau Pinang (Island) or (Mainland)); \"\" if not in it" },
  { key: "city", path: [...who, "city"], ask: "the town of that address, from its last line; \"\" if not in it" },
  { key: "postcode", path: [...who, "postcode"], ask: "the 5-digit postcode of that address; \"\" if not in it" },
];
// The at-fault policy line and its holder, as on the I-SEARCH page (the policy number and the insurer are the field and its first part).
const POLICY_PARTS: Companion[] = [
  { key: "cover_note_no", path: ["at_fault", "policy", "cover_note_no"], ask: "the cover note number on that same policy line; \"\" if none" },
  { key: "effective", path: ["at_fault", "policy", "effective"], ask: "that policy's start date, YYYY-MM-DD", required: true },
  { key: "expiry", path: ["at_fault", "policy", "expiry"], ask: "that policy's end date, YYYY-MM-DD", required: true },
  { key: "cover_type", path: ["at_fault", "policy", "cover_type"], ask: "that policy's cover type as written; \"\" if not shown" },
  { key: "holder_name", path: ["at_fault", "owner", "name"], ask: "that policy's holder name as written; \"\" if not shown" },
  { key: "holder_nric", path: ["at_fault", "owner", "nric"], ask: "that policy holder's NRIC / company number; \"\" if not shown" },
];
/** Fields read from the at-fault vehicle's own pages: a corrected plate brings all of them again (the pages first chosen may be of the wrong vehicle). */
const AT_FAULT_FIELDS = ["atfault_policy", "atfault_insurer", "insured_address", "atfault_phone"];
export const CHECK_FIELDS: CheckField[] = [
  { key: "impact", label: "impact", path: ["police", "impact"], cmp: "impact", locked: false, doc: "police result", ask: "Where our client's car was hit, in the words front, rear, side, rear-left, rear-right, front-left, front-right, left-side or right-side, from the Keputusan / police reports. Say the side too when the reports give it. lossDescCat follows: front = Head on collision, rear = Head to Rear, side = Head to Side." },
  { key: "coll_type", label: "claim type (collType)", path: ["coll_type"], cmp: "text", locked: true, doc: "police result", ask: "The collision type = what the at-fault vehicle is: \"Private Vehicle\", \"Motor Cycle\", \"Commercial Vehicle\", \"Lorry\" or \"Bus\"." },
  { key: "atfault_plate", label: "at-fault plate", path: ["at_fault", "plate"], cmp: "text", locked: true, doc: "police result", ask: "The plate the Keputusan says is at fault (disalahkan), letters and digits only.",
    // Codex PR #282: a corrected plate never keeps the first vehicle's policy, holder or driver; without that plate's own I-SEARCH line the case waits
    with: [
      { key: "policy_no", path: ["at_fault", "policy", "policy_no"], ask: "the policy number on the I-SEARCH page of THAT plate whose period covers the accident date (cover note / certificate number for Allianz N/A and takaful); \"\" if that plate's I-SEARCH page is not among these pages", required: true },
      { key: "insurer", path: ["at_fault", "policy", "insurer"], ask: "the insurer on that same policy line, name as written", required: true },
      ...POLICY_PARTS,
      { key: "driver_name", path: ["at_fault", "driver", "name"], ask: "the name of the driver of THAT plate in their own police report; \"\" if not shown" },
      { key: "driver_nric", path: ["at_fault", "driver", "nric"], ask: "that driver's NRIC in their own police report; \"\" if not shown" },
      { key: "driver_phone", path: ["at_fault", "driver", "phone"], ask: "that driver's phone in their own police report; \"\" if not shown" },
      { key: "driver_address", path: ["at_fault", "driver", "address"], ask: "the address that driver gave in their own police report (never the policy's address), as one line; \"\" if not shown" },
      ...ADDRESS_PARTS(["at_fault", "driver"]).map((c) => ({ ...c, key: `driver_${c.key}`, ask: c.ask.replace("that address", "that driver's address") })),
      { key: "blamed_plate", path: ["police", "blamed_plate"], ask: "the same plate again, as the police result writes it" },
    ] },
  { key: "atfault_policy", label: "at-fault policy number", path: ["at_fault", "policy", "policy_no"], cmp: "text", locked: true, doc: "I-SEARCH", ask: "The policy number on the I-SEARCH page of that plate whose period covers the accident date (cover note / certificate number for Allianz N/A and takaful).",
    with: [
      { key: "insurer", path: ["at_fault", "policy", "insurer"], ask: "the insurer on that same policy line, name as written", required: true },
      ...POLICY_PARTS,
    ] },
  { key: "atfault_insurer", label: "at-fault insurer", path: ["at_fault", "policy", "insurer"], cmp: "insurer", locked: true, doc: "I-SEARCH", ask: "The insurer on that same I-SEARCH policy line, name as written." },
  { key: "client_insurer", label: "claimant insurer", path: ["client_policy", "insurer"], cmp: "insurer", locked: false, doc: "our policy", ask: "The insurer on OUR client's policy schedule, name as written." },
  { key: "claimant_address", label: "claimant address", path: ["client_vehicle", "owner", "address"], cmp: "text", locked: false, doc: "RC", ask: "The owner's address (Alamat) on our client's RC, as one line.", with: ADDRESS_PARTS(["client_vehicle", "owner"]) },
  { key: "insured_address", label: "insured address", path: ["at_fault", "driver", "address"], cmp: "text", locked: false, doc: "at-fault police report", ask: "The at-fault driver's address in THEIR OWN police report (never the policy's address).", with: ADDRESS_PARTS(["at_fault", "driver"]) },
  { key: "jpj_log_book", label: "JPJ log book no.", path: ["client_vehicle", "jpj_log_book_no"], cmp: "text", locked: false, doc: "RC", ask: "The code in the TOP-RIGHT corner of our client's RC." },
  { key: "loss_postcode", label: "loss postcode", path: ["police", "loss_postcode"], cmp: "digits", locked: false, doc: "police report", ask: "The 5-digit postcode of where the accident happened (from the place text), \"\" if none.",
    // Codex PR #282 round 5: a corrected loss postcode brings the town and state of that place again, so the first read's city never stays beside it
    with: [
      { key: "state", path: ["police", "loss_state"], ask: "Merimen's short state name of the accident place; \"\" if not shown" },
      { key: "city", path: ["police", "loss_city"], ask: "the town of the accident place; \"\" if not shown" },
    ] },
  { key: "claimant_phone", label: "claimant phone", path: ["client_vehicle", "owner", "phone"], cmp: "digits", locked: false, doc: "police report", ask: "Our client's phone in their own police report (Butir Pengadu)." },
  { key: "atfault_phone", label: "at-fault driver phone", path: ["at_fault", "driver", "phone"], cmp: "digits", locked: false, doc: "at-fault police report", ask: "The at-fault driver's phone in their own police report." },
];

const getPath = (d: Loose, p: string[]): unknown => p.reduce<unknown>((o, k) => (o && typeof o === "object" ? (o as Loose)[k] : undefined), d);
function setPath(d: Loose, p: string[], v: string): boolean {
  let o: unknown = d;
  for (const k of p.slice(0, -1)) { o = o && typeof o === "object" ? (o as Loose)[k] : undefined; }
  if (!o || typeof o !== "object") return false; // a nullable parent that is null: nothing to correct
  (o as Loose)[p[p.length - 1]] = v;
  return true;
}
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

const Answer = z.object({ values: z.array(z.object({ key: z.string(), value: z.string().describe("What the pages say; \"\" if they do not show it"), unsure: z.boolean().describe("true when the pages are unclear or contradict each other") })) });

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

const ask = (fields: CheckField[], reader: Record<string, string>, extra: Record<string, string> = {}, companions = false) =>
  fields.map((f) => `- ${f.key}: ${f.ask}${key(reader, f.key, "The reader wrote", extra)}` +
    (companions && f.with ? f.with.map((c) => `\n- ${f.key}.${c.key}: for the ${f.key} you give, ${c.ask}`).join("") : "")).join("\n");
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
    if (f.path.length > 1 && (parent === null || parent === undefined)) return false;
    reader[f.key] = String(getPath(data, f.path) ?? "");
    return true;
  });
  let second: Map<string, { key: string; value: string; unsure: boolean }>;
  try { second = await call(`Fields to read from the pages (the first reader's value is in brackets, check it, do not copy it):\n${ask(live, reader)}`); }
  catch (e) { return { data, notes: [`Second check skipped: ${(e as Error)?.message === "no time left" ? "no time left" : "the check call failed"}`], missing, costUsd, usage: tot }; }
  // a field the second reader is unsure of but reads the same as the first reader is not a disagreement
  // An empty answer from the second reader means "the pages do not show it" (often a page missing from the map): that is no evidence
  // against the first reader's value, so it is never a dispute and can never blank a field.
  const disputed = live.filter((f) => { const s = second.get(f.key); return s && norm(f.cmp, s.value) !== "" && norm(f.cmp, s.value) !== norm(f.cmp, reader[f.key]); });
  const unsure = new Set<string>();
  let third = new Map<string, { key: string; value: string; unsure: boolean }>();
  let thirdFailed = false;
  if (disputed.length) {
    try {
      const sv = Object.fromEntries(disputed.map((f) => [f.key, second.get(f.key)!.value]));
      third = await call(`Two readers disagree on these fields. Decide each from the pages: give the value the pages really show, or unsure=true when they do not settle it.\n${ask(disputed, reader, sv, true)}\nFor every "<field>.<part>" line give the part that belongs to the value you give for that field (the same policy line, the same address), from the pages.`);
    } catch { thirdFailed = true; } // a late or failed third call is a problem of the check, not of a document: nothing is blocked, said below
  }
  let plateChanged = false;
  const noParts = new Map<string, string>(); // fields whose new value came without its own details: the value the pages show
  for (const f of disputed) {
    // the plate was corrected with all its vehicle's details: the reads of the first vehicle's policy and driver no longer apply
    if (plateChanged && AT_FAULT_FIELDS.includes(f.key)) continue;
    const a = reader[f.key], b = second.get(f.key)!.value, t = third.get(f.key);
    const pick = t && !t.unsure && norm(f.cmp, t.value) !== "" ? norm(f.cmp, t.value) : null; // an empty third answer decides nothing
    if (pick !== null && pick === norm(f.cmp, b)) { // the third call sides with the second reader: the value changes
      // the parts of the same policy / address come with it, all or nothing (Codex PR #282: never a case with details of two policies)
      const parts = (f.with ?? []).map((c) => ({ c, a: third.get(`${f.key}.${c.key}`) }));
      if (parts.some(({ c, a }) => !a || a.unsure || (c.required && !a.value.trim()))) { unsure.add(f.key); noParts.set(f.key, b); continue; }
      if (setPath(data, f.path, f.cmp === "impact" ? canonImpact(b) : b)) {
        for (const { c, a } of parts) setPath(data, c.path, a!.value.trim());
        if (f.key === "atfault_plate") plateChanged = true;
        notes.push(`Second check changed ${f.label}${parts.length ? ` (with its ${parts.map(({ c }) => c.key.replace(/_/g, " ")).join(", ")})` : ""}`);
      }
    } else if (pick !== null && pick === norm(f.cmp, a)) { /* the first read stands: two of three agree, nothing to say */ }
    else unsure.add(f.key);
  }
  if (thirdFailed) {
    notes.push(`Second check skipped for ${disputed.length} field(s): the deciding call did not finish; kept as read, please look at them`);
    return { data, notes, missing, costUsd, usage: tot };
  }
  for (const f of CHECK_FIELDS) {
    if (!unsure.has(f.key)) continue;
    const nv = noParts.get(f.key);
    if (f.locked && nv !== undefined) {
      missing.push(`${f.label}: the pages show ${JSON.stringify(nv)}, but not all of its own details (policy line, dates, holder), send its I-SEARCH page`);
      notes.push(`Second check reads ${f.label} as ${JSON.stringify(nv)}, not ${JSON.stringify(reader[f.key])}, but could not confirm its details: nothing changed and the case waits`);
    } else if (f.locked) { missing.push(`${f.label} (unclear in the ${f.doc}, send a clearer copy)`); notes.push(`Second check not sure about ${f.label}: it cannot be changed after the case is saved, so the case waits for a clearer ${f.doc}`); }
    else notes.push(`Second check not sure about ${f.label}: kept as read, please look at it`);
  }
  return { data, notes, missing, costUsd, usage: tot };
}
