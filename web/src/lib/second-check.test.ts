import { test } from "node:test";
import assert from "node:assert/strict";
import { PDFDocument } from "pdf-lib";
import { secondCheck, selectPages, norm } from "./second-check";

const base = () => ({
  plate: "ABC1234", impact: "", coll_type: "Private Vehicle",
  client_vehicle: { jpj_log_book_no: "A111", owner: { address: "NO 1 JALAN SATU 21300 KUALA TERENGGANU", phone: "0123456789" } },
  client_policy: { insurer: "Allianz General Insurance Company (Malaysia) Berhad" },
  at_fault: { plate: "WXY9999", policy: { policy_no: "P/123/45", insurer: "Etiqa General Insurance Berhad" }, driver: { address: "LOT 2 KG DUA", phone: "0139998888" } },
  police: { impact: "rear", loss_postcode: "21300" },
  missing: [] as string[],
});
type V = { key: string; value: string; unsure?: boolean };
const reply = (vals: V[]) => ({ model: "claude-opus-5-5", usage: { input_tokens: 1000, output_tokens: 200 }, parsed_output: { values: vals.map((v) => ({ unsure: false, ...v })) } });
const run = (first: ReturnType<typeof base>, answers: V[][]) => {
  let n = 0; const asked: string[] = [];
  const parse = (async (_c: unknown, params: { messages: { content: { text?: string }[] }[] }) => { asked.push(params.messages[0].content[1].text ?? ""); return reply(answers[n++] ?? []); }) as never;
  return secondCheck(first as never, Buffer.from("%PDF"), { parse, deadline: Date.now() + 120_000, ctx: { userId: null, orgId: null, caseId: null } }).then((r) => ({ r, calls: n, asked }));
};
const same = (d: ReturnType<typeof base>): V[] => [
  { key: "impact", value: "rear" }, { key: "coll_type", value: "Private Vehicle" }, { key: "atfault_plate", value: "WXY 9999" }, { key: "atfault_policy", value: "P/123/45" },
  { key: "atfault_insurer", value: "Etiqa General Insurance" }, { key: "client_insurer", value: "Allianz" }, { key: "claimant_address", value: d.client_vehicle.owner.address },
  { key: "insured_address", value: "Lot 2, Kg Dua" }, { key: "jpj_log_book", value: "A111" }, { key: "loss_postcode", value: "21300" },
  { key: "claimant_phone", value: "+60123456789" }, { key: "atfault_phone", value: "013-999 8888" },
];

test("second check: everything agrees -> one call, nothing changed, no note", async () => {
  const { r, calls } = await run(base(), [same(base())]);
  assert.equal(calls, 1);
  assert.deepEqual([r.notes, r.missing], [[], []]);
  assert.deepEqual(r.data, base());
  assert.ok(r.costUsd > 0 && r.usage.input_tokens === 1000);
});

test("second check: a disagreement goes to a third call; it sides with the second reader -> the value changes, one note", async () => {
  const second = same(base()).map((v) => (v.key === "loss_postcode" ? { ...v, value: "21400" } : v));
  const { r, calls, asked } = await run(base(), [second, [{ key: "loss_postcode", value: "21400" }, { key: "loss_postcode.state", value: "Terengganu" }, { key: "loss_postcode.city", value: "Kuala Nerus" }]]);
  assert.equal(calls, 2);
  assert.match(asked[1], /disagree/);
  assert.ok(!asked[1].includes("impact:"), "the third call is only about the disputed fields");
  assert.equal((r.data as ReturnType<typeof base>).police.loss_postcode, "21400");
  assert.deepEqual(r.notes, ["Second check changed loss postcode (with its state, city)"]);
  assert.deepEqual(r.missing, []);
});

test("second check: the third call sides with the reader -> nothing changes", async () => {
  const second = same(base()).map((v) => (v.key === "claimant_phone" ? { ...v, value: "0199999999" } : v));
  const { r } = await run(base(), [second, [{ key: "claimant_phone", value: "0123456789" }]]);
  assert.equal((r.data as ReturnType<typeof base>).client_vehicle.owner.phone, "0123456789");
  assert.deepEqual([r.notes, r.missing], [[], []]);
});

test("second check: still unsure -> a field that cannot change after save waits like a missing document; another field only gets a note", async () => {
  const second = same(base()).map((v) => (v.key === "atfault_policy" ? { ...v, value: "P/123/46" } : v.key === "insured_address" ? { ...v, value: "Lot 9 Kg Tiga" } : v));
  const { r } = await run(base(), [second, [{ key: "atfault_policy", value: "", unsure: true }, { key: "insured_address", value: "", unsure: true }]]);
  assert.equal((r.data as ReturnType<typeof base>).at_fault.policy.policy_no, "P/123/45", "unsure: the reader's value is kept");
  assert.equal(r.missing.length, 1);
  assert.match(r.missing[0], /^at-fault policy number/);
  assert.equal(r.notes.length, 2);
  assert.match(r.notes.join("|"), /insured address: kept as read/);
});

test("second check: an empty second or third answer never blanks a field", async () => {
  const second = same(base()).map((v) => (v.key === "loss_postcode" ? { ...v, value: "" } : v));
  const a = await run(base(), [second]);
  assert.equal(a.calls, 1, "an empty second answer is not a dispute");
  assert.equal((a.r.data as ReturnType<typeof base>).police.loss_postcode, "21300");
  const second2 = same(base()).map((v) => (v.key === "claimant_phone" ? { ...v, value: "0199999999" } : v));
  const b = await run(base(), [second2, [{ key: "claimant_phone", value: "" }]]);
  assert.equal((b.r.data as ReturnType<typeof base>).client_vehicle.owner.phone, "0123456789");
});

test("second check: a failed third call -> note, nothing changed, no pending; no time left skips the check with a note", async () => {
  const second = same(base()).map((v) => (v.key === "coll_type" ? { ...v, value: "Motor Cycle" } : v));
  let n = 0;
  const parse = (async () => { if (n++ === 0) return reply(second); throw new Error("overloaded"); }) as never;
  const r = await secondCheck(base() as never, Buffer.from("%PDF"), { parse, deadline: Date.now() + 120_000, ctx: { userId: null, orgId: null, caseId: null } });
  assert.equal(r.data.coll_type, "Private Vehicle");
  assert.deepEqual(r.missing, []);
  assert.ok(r.notes.length >= 1);
  const late = await secondCheck(base() as never, Buffer.from("%PDF"), { parse: (async () => { throw new Error("never"); }) as never, deadline: Date.now() + 1000, ctx: { userId: null, orgId: null, caseId: null } });
  assert.deepEqual(late.notes, ["Second check skipped: no time left"]);
  assert.deepEqual(late.data, base());
});

test("second check: a null parent (no at-fault driver) is not checked; comparison forms", async () => {
  const d = base() as Record<string, any>; d.at_fault.driver = null;
  const { r, asked } = await run(d as never, [same(base()).filter((v) => !/insured_address|atfault_phone/.test(v.key))]);
  assert.ok(!asked[0].includes("insured_address") && !asked[0].includes("atfault_phone"));
  assert.deepEqual(r.notes, []);
  assert.equal(norm("digits", "+60 12-345 6789"), "0123456789");
  assert.equal(norm("insurer", "Tune Insurance Malaysia Bhd"), norm("insurer", "TUNE INSURANCE MALAYSIA BERHAD"));
  assert.equal(norm("impact", "Head to Rear"), "rear");
  assert.notEqual(norm("impact", "rear-left"), norm("impact", "rear-right"));
  assert.equal(norm("impact", "Left side"), "left-side");
});

test("selectPages: only the named pages of the named files, 4 overview photos at most; none named -> null", async () => {
  const mk = async (n: number) => { const p = await PDFDocument.create(); for (let i = 0; i < n; i++) p.addPage([100 + i, 100]); return Buffer.from(await p.save()); };
  const a = await mk(6), b = await mk(3);
  const pdfs = [{ name: "a.pdf", bytes: () => a }, { name: "b.pdf", bytes: () => b }];
  const out = await selectPages(pdfs, [{ kind: "rc", file: "a.pdf", pages: [2] }, { kind: "keputusan", file: "b.pdf", pages: [1, 9] }, { kind: "overview_photo", file: "a.pdf", pages: [3, 4, 5, 6, 6] }, { kind: "other", file: "a.pdf", pages: [1] }]);
  const doc = await PDFDocument.load(out!);
  assert.equal(doc.getPageCount(), 6); // a.pdf pages 2 (rc) and 3-6 (four overview photos), b.pdf page 1; page 9 does not exist, the 'other' kind is ignored
  assert.deepEqual(doc.getPages().map((pg) => pg.getWidth()), [101, 102, 103, 104, 105, 100]);
  assert.equal(await selectPages(pdfs, []), null);
  assert.equal(await selectPages(pdfs, [{ kind: "rc", file: "nope.pdf", pages: [1] }]), null);
});

test("second check: a changed at-fault policy comes with its own dates, cover type and holder; without them nothing changes and the case waits", async () => {
  const d = base() as Record<string, any>;
  d.at_fault.policy = { ...d.at_fault.policy, cover_note_no: "", effective: "2025-01-01", expiry: "2025-12-31", cover_type: "Comprehensive" };
  d.at_fault.owner = { name: "OLD HOLDER", nric: "800101011111" };
  const second = same(base()).map((v) => (v.key === "atfault_policy" ? { ...v, value: "Q/999" } : v));
  const row = [{ key: "atfault_policy", value: "Q/999" }, { key: "atfault_policy.insurer", value: "Etiqa General Insurance Berhad" }, { key: "atfault_policy.cover_note_no", value: "" },
    { key: "atfault_policy.effective", value: "2026-02-01" }, { key: "atfault_policy.expiry", value: "2027-01-31" }, { key: "atfault_policy.cover_type", value: "Third Party" },
    { key: "atfault_policy.holder_name", value: "NEW HOLDER" }, { key: "atfault_policy.holder_nric", value: "900202022222" }];
  const { r, asked } = await run(structuredClone(d) as never, [second, row]);
  assert.match(asked[1], /atfault_policy\.effective/);
  const af = (r.data as Record<string, any>).at_fault;
  assert.deepEqual([af.policy.policy_no, af.policy.effective, af.policy.expiry, af.policy.cover_type, af.owner.name, af.owner.nric], ["Q/999", "2026-02-01", "2027-01-31", "Third Party", "NEW HOLDER", "900202022222"]);
  assert.deepEqual(r.missing, []);
  const noDates = await run(structuredClone(d) as never, [second, row.map((v) => (v.key === "atfault_policy.expiry" ? { ...v, value: "" } : v))]);
  const af2 = (noDates.r.data as Record<string, any>).at_fault;
  assert.deepEqual([af2.policy.policy_no, af2.policy.expiry, af2.owner.name], ["P/123/45", "2025-12-31", "OLD HOLDER"], "all or nothing: the first policy stays whole");
  assert.match(noDates.r.missing[0], /^at-fault policy number/);
});

test("second check: a changed address comes with its state, city and postcode", async () => {
  const d = base() as Record<string, any>;
  Object.assign(d.client_vehicle.owner, { state: "Terengganu", city: "KUALA TERENGGANU", postcode: "21300" });
  const second = same(base()).map((v) => (v.key === "claimant_address" ? { ...v, value: "NO 5 JALAN DUA 24000 KEMAMAN" } : v));
  const { r } = await run(d as never, [second, [{ key: "claimant_address", value: "NO 5 JALAN DUA 24000 KEMAMAN" }, { key: "claimant_address.state", value: "Terengganu" },
    { key: "claimant_address.city", value: "KEMAMAN" }, { key: "claimant_address.postcode", value: "24000" }]]);
  const o = (r.data as Record<string, any>).client_vehicle.owner;
  assert.deepEqual([o.address, o.city, o.postcode], ["NO 5 JALAN DUA 24000 KEMAMAN", "KEMAMAN", "24000"]);
  assert.match(r.notes[0], /claimant address \(with its state, city, postcode\)/);
  const unsure = await run(structuredClone(d) as never, [second, [{ key: "claimant_address", value: "NO 5 JALAN DUA 24000 KEMAMAN" }]]);
  assert.equal((unsure.r.data as Record<string, any>).client_vehicle.owner.postcode, "21300");
  assert.match(unsure.r.notes[0], /claimant address: kept as read/);
});

test("second check: a corrected at-fault plate brings that vehicle's own policy, holder and driver; without its I-SEARCH line nothing changes and the case waits", async () => {
  const d = base() as Record<string, any>;
  d.at_fault.policy = { ...d.at_fault.policy, cover_note_no: "", effective: "2025-01-01", expiry: "2025-12-31", cover_type: "Comprehensive" };
  d.at_fault.owner = { name: "OLD HOLDER", nric: "800101011111" };
  Object.assign(d.at_fault.driver, { name: "OLD DRIVER", nric: "810101011111", state: "Terengganu", city: "KUALA TERENGGANU", postcode: "21300" });
  d.police.blamed_plate = "WXY9999";
  // the second reader reads another plate but (from the first vehicle's I-SEARCH page) the same policy: only the plate is disputed
  const second = same(base()).map((v) => (v.key === "atfault_plate" ? { ...v, value: "VBC 1111" } : v));
  const row = [{ key: "atfault_plate", value: "VBC1111" }, { key: "atfault_plate.policy_no", value: "R/777" }, { key: "atfault_plate.insurer", value: "Lonpac Insurance Bhd" },
    { key: "atfault_plate.cover_note_no", value: "" }, { key: "atfault_plate.effective", value: "2026-03-01" }, { key: "atfault_plate.expiry", value: "2027-02-28" },
    { key: "atfault_plate.cover_type", value: "Third Party" }, { key: "atfault_plate.holder_name", value: "NEW HOLDER" }, { key: "atfault_plate.holder_nric", value: "900202022222" },
    { key: "atfault_plate.driver_name", value: "NEW DRIVER" }, { key: "atfault_plate.driver_nric", value: "910202022222" }, { key: "atfault_plate.driver_phone", value: "0177777777" },
    { key: "atfault_plate.driver_address", value: "NO 7 JALAN TUJUH 24000 KEMAMAN" }, { key: "atfault_plate.driver_state", value: "Terengganu" },
    { key: "atfault_plate.driver_city", value: "KEMAMAN" }, { key: "atfault_plate.driver_postcode", value: "24000" }, { key: "atfault_plate.blamed_plate", value: "VBC1111" }];
  const { r, asked } = await run(structuredClone(d) as never, [second, row]);
  assert.match(asked[1], /atfault_plate\.policy_no/);
  assert.match(asked[1], /atfault_plate\.driver_address/);
  const out = r.data as Record<string, any>, af = out.at_fault;
  assert.deepEqual([af.plate, af.policy.policy_no, af.policy.insurer, af.policy.effective, af.policy.expiry, af.owner.name, af.driver.name, af.driver.phone, af.driver.postcode, out.police.blamed_plate],
    ["VBC 1111", "R/777", "Lonpac Insurance Bhd", "2026-03-01", "2027-02-28", "NEW HOLDER", "NEW DRIVER", "0177777777", "24000", "VBC1111"]);
  assert.deepEqual(r.missing, []);
  // the chosen pages only hold the first vehicle's I-SEARCH: no policy line for the corrected plate -> nothing changes, the case waits
  const noIsearch = await run(structuredClone(d) as never, [second, row.map((v) => (/policy_no|insurer|effective|expiry/.test(v.key) ? { ...v, value: "" } : v))]);
  const af2 = (noIsearch.r.data as Record<string, any>).at_fault;
  assert.deepEqual([af2.plate, af2.policy.policy_no, af2.owner.name, af2.driver.name], ["WXY9999", "P/123/45", "OLD HOLDER", "OLD DRIVER"]);
  assert.equal(noIsearch.r.missing.length, 1);
  assert.match(noIsearch.r.missing[0], /^at-fault plate: the pages show "VBC 1111"/);
});

test("second check: after a plate correction the first vehicle's disputed policy is not decided on its own", async () => {
  const d = base() as Record<string, any>;
  d.at_fault.policy = { ...d.at_fault.policy, cover_note_no: "", effective: "2025-01-01", expiry: "2025-12-31", cover_type: "" };
  d.at_fault.owner = { name: "", nric: "" };
  const second = same(base()).map((v) => (v.key === "atfault_plate" ? { ...v, value: "VBC1111" } : v.key === "atfault_policy" ? { ...v, value: "Q/1" } : v));
  const parts = ["policy_no:R/777", "insurer:Lonpac", "cover_note_no:", "effective:2026-03-01", "expiry:2027-02-28", "cover_type:", "holder_name:", "holder_nric:",
    "driver_name:", "driver_nric:", "driver_phone:", "driver_address:", "driver_state:", "driver_city:", "driver_postcode:", "blamed_plate:VBC1111"]
    .map((x) => { const [k, v] = x.split(":"); return { key: `atfault_plate.${k}`, value: v }; });
  const { r } = await run(structuredClone(d) as never, [second, [{ key: "atfault_plate", value: "VBC1111" }, ...parts, { key: "atfault_policy", value: "", unsure: true }]]);
  assert.equal((r.data as Record<string, any>).at_fault.policy.policy_no, "R/777");
  assert.deepEqual(r.missing, []);
});

test("second check: a corrected loss postcode brings the loss town and state of the same place", async () => {
  const d = base() as Record<string, any>; d.police.loss_city = "Kuala Terengganu"; d.police.loss_state = "Terengganu";
  const second = same(base()).map((v) => (v.key === "loss_postcode" ? { ...v, value: "24000" } : v));
  const { r } = await run(d as never, [second, [
    { key: "loss_postcode", value: "24000" }, { key: "loss_postcode.state", value: "Terengganu" }, { key: "loss_postcode.city", value: "Kemaman" },
  ]]);
  const out = r.data as Record<string, any>;
  assert.deepEqual([out.police.loss_postcode, out.police.loss_city, out.police.loss_state], ["24000", "Kemaman", "Terengganu"]);
});
