import { test } from "node:test";
import assert from "node:assert/strict";
import { PDFDocument } from "pdf-lib";
import { secondCheck, selectPages, norm, codeTest, jpjSearchForKeputusan } from "./second-check";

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

test("second check: never changes the first read; a disagreement the third call settles for the second reader is only a note", async () => {
  const second = same(base()).map((v) => (v.key === "loss_postcode" ? { ...v, value: "21400" } : v.key === "claimant_phone" ? { ...v, value: "0199999999" } : v));
  const { r, calls, asked } = await run(base(), [second, [{ key: "loss_postcode", value: "21400" }, { key: "claimant_phone", value: "0199999999" }]]);
  assert.equal(calls, 2);
  assert.match(asked[1], /disagree/);
  assert.ok(!asked[1].includes("impact:"), "the third call is only about the disputed fields");
  assert.deepEqual(r.data, base(), "the data is exactly what the first reader wrote");
  assert.equal(r.notes.length, 2);
  assert.match(r.notes.join("|"), /Please check loss postcode: first read "21300", check read "21400"/);
  assert.match(r.notes.join("|"), /Please check claimant phone/);
  assert.deepEqual(r.missing, []);
});

test("second check: the third call sides with the first reader -> nothing at all", async () => {
  const second = same(base()).map((v) => (v.key === "claimant_phone" ? { ...v, value: "0199999999" } : v));
  const { r } = await run(base(), [second, [{ key: "claimant_phone", value: "0123456789" }]]);
  assert.deepEqual(r.data, base());
  assert.deepEqual([r.notes, r.missing], [[], []]);
});

test("second check: a locked field waits ONLY when the first read also fails the code test", async () => {
  // plate agrees with the Keputusan's blamed plate -> the doubt of the model is a note, the case does not wait
  const d1 = base() as Record<string, any>; d1.police.blamed_plate = "WXY 9999"; d1.police.accident_datetime = "2026-05-01 10:00";
  d1.at_fault.policy.effective = "2026-01-01"; d1.at_fault.policy.expiry = "2026-12-31";
  const doubt = (keys: string[]) => same(base()).map((v) => (keys.includes(v.key) ? { ...v, value: "ZZZ 1111" } : v));
  const a = await run(d1 as never, [doubt(["atfault_plate"]), [{ key: "atfault_plate", value: "ZZZ 1111", unsure: true }]]);
  assert.deepEqual(a.r.missing, [], "code test passes: note only");
  assert.deepEqual(a.r.data, d1);
  assert.match(a.r.notes[0], /Please check at-fault plate/);
  // the plate differs from the blamed one and the new fields are not there (an older read): unknown, never waits
  const d2 = structuredClone(d1); d2.at_fault.plate = "WXY1111";
  const b0 = await run(d2 as never, [doubt(["atfault_plate"]), [{ key: "atfault_plate", value: "ZZZ 1111", unsure: true }]]);
  assert.deepEqual(b0.r.missing, []);
  // chain collision: another plate is blamed, but ours is on the bundle's insurance page AND named by a police report -> pass, with a note
  const d2c = structuredClone(d2); d2c.police.plates_named = ["WXY 1111", "KLM 5555", "BBB 2222"]; d2c.at_fault.policy_plate = "WXY1111";
  const bc = await run(d2c as never, [doubt(["atfault_plate"]), [{ key: "atfault_plate", value: "ZZZ 1111", unsure: true }]]);
  assert.deepEqual(bc.r.missing, [], "a chain collision never waits");
  assert.ok(bc.r.notes.some((n) => /^Chain collision: claim against WXY1111, police blamed WXY 9999 \(playbook 01\)$/.test(n)), bc.r.notes.join("|"));
  // on neither an insurance page nor a police report -> the case waits
  const d2f = structuredClone(d2); d2f.police.plates_named = ["KLM 5555"]; d2f.at_fault.policy_plate = "QQQ7777";
  const b = await run(d2f as never, [doubt(["atfault_plate"]), [{ key: "atfault_plate", value: "ZZZ 1111", unsure: true }]]);
  assert.equal(b.r.missing.length, 1);
  assert.match(b.r.missing[0], /^at-fault plate/);
  // on one of the two only: unknown, a note
  const d2m = structuredClone(d2); d2m.police.plates_named = ["WXY1111"]; d2m.at_fault.policy_plate = "QQQ7777";
  assert.deepEqual((await run(d2m as never, [doubt(["atfault_plate"]), [{ key: "atfault_plate", value: "ZZZ 1111", unsure: true }]])).r.missing, []);
  // a policy that does not cover the accident date fails; one that does passes
  const d3 = structuredClone(d1); d3.at_fault.policy.expiry = "2026-03-01";
  const c = await run(d3 as never, [doubt(["atfault_policy"]), [{ key: "atfault_policy", value: "P/9", unsure: true }]]);
  assert.match(c.r.missing[0] ?? "", /^at-fault policy number/);
  const d = await run(d1 as never, [doubt(["atfault_policy"]), [{ key: "atfault_policy", value: "P/9", unsure: true }]]);
  assert.deepEqual(d.r.missing, []);
  // a field that is not locked never waits, whatever the code test says
  const e = await run(base(), [same(base()).map((v) => (v.key === "insured_address" ? { ...v, value: "Lot 9 Kg Tiga" } : v)), [{ key: "insured_address", value: "", unsure: true }]]);
  assert.deepEqual(e.r.missing, []);
  assert.match(e.r.notes.join("|"), /Please check insured address/);
});

test("second check: an empty second or third answer is no dispute and no decision", async () => {
  const second = same(base()).map((v) => (v.key === "loss_postcode" ? { ...v, value: "" } : v));
  const a = await run(base(), [second]);
  assert.equal(a.calls, 1, "an empty second answer is not a dispute");
  assert.deepEqual(a.r.data, base());
  const second2 = same(base()).map((v) => (v.key === "claimant_phone" ? { ...v, value: "0199999999" } : v));
  const b = await run(base(), [second2, [{ key: "claimant_phone", value: "" }]]);
  assert.deepEqual(b.r.data, base());
  assert.match(b.r.notes[0], /Please check claimant phone/);
});

test("second check: a failed third call -> a note, nothing changed, nothing waits; no time left skips the check with a note", async () => {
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

test("hotfix: the three chain-collision facts come from the second reader, not the reader's schema", async () => {
  const f = base() as never as { at_fault: { plate: string }; police: Record<string, unknown> };
  f.at_fault.plate = "QQQ7777"; f.police.blamed_plate = "KLM5555";
  const ans = [...same(base()), { key: "atfault_plate", value: "KLM 5555" },
    { key: "plates_named", value: "KLM5555, QQQ 7777" }, { key: "policy_plate", value: "QQQ7777" }, { key: "office_postcode", value: "21600" }];
  const { r, asked } = await run(f as never, [ans.filter((v, i) => !(v.key === "atfault_plate" && i < 12))]);
  const d = r.data as { police: { plates_named: string[]; office_postcode: string }; at_fault: { policy_plate: string } };
  assert.deepEqual(d.police.plates_named, ["KLM5555", "QQQ 7777"]);
  assert.equal(d.at_fault.policy_plate, "QQQ7777"); assert.equal(d.police.office_postcode, "21600");
  assert.ok(r.notes.some((n) => /Chain collision: claim against QQQ7777, police blamed KLM5555/.test(n)));
  assert.deepEqual(r.missing, []);
  assert.match(asked[0], /plates_named/);
});

test("hotfix: an empty supplement answer adds nothing and never blanks a field", async () => {
  const f = base() as never as { police: Record<string, unknown> };
  f.police.office_postcode = "20000";
  const { r } = await run(f as never, [[...same(base()), { key: "office_postcode", value: "" }, { key: "plates_named", value: "" }]]);
  assert.equal((r.data as { police: Record<string, unknown> }).police.office_postcode, "20000");
  assert.equal((r.data as { police: Record<string, unknown> }).police.plates_named, undefined);
});

test("follow-up: the accident area is supplied; an empty phone or JPJ code is filled, a present one never changed", async () => {
  const f = base() as never as { client_vehicle: { jpj_log_book_no?: string; owner: { phone: string } }; police: Record<string, unknown>; at_fault: { driver: { phone: string } } };
  f.client_vehicle.owner.phone = ""; f.client_vehicle.jpj_log_book_no = ""; // at-fault phone stays as read (0139998888)
  const ans = same(base()).map((v) => v.key === "claimant_phone" ? { key: "claimant_phone", value: "012-345 6789" } : v.key === "atfault_phone" ? { key: "atfault_phone", value: "0111111111" } : v)
    .concat([{ key: "accident_area", value: "KG BATU 14" }, { key: "jpj_log_book", value: "B222" }]).filter((v, i, a) => v.key !== "jpj_log_book" || a.findIndex((x) => x.key === "jpj_log_book") === i || v.value === "B222");
  const { r } = await run(f as never, [ans.filter((v) => !(v.key === "jpj_log_book" && v.value === "A111"))]);
  const d = r.data as { client_vehicle: { jpj_log_book_no: string; owner: { phone: string } }; police: { area: string }; at_fault: { driver: { phone: string } } };
  assert.equal(d.police.area, "KG BATU 14");
  assert.equal(d.client_vehicle.owner.phone, "0123456789"); assert.equal(d.client_vehicle.jpj_log_book_no, "B222");
  assert.equal(d.at_fault.driver.phone, "0139998888"); // present in the first read: only a note
  assert.ok(r.notes.some((n) => /claimant phone was empty in the first read/.test(n)));
});

test("follow-up 3: an at-fault owner NRIC that is the driver's number is replaced by the check read; a good one is kept; an unsure JPJ code still fills an empty one", async () => {
  const mk = (ownerNric: string) => { const f = base() as never as { at_fault: Record<string, unknown>; client_vehicle: { jpj_log_book_no?: string } };
    f.at_fault.owner = { name: "SYARIKAT AB SDN BHD", nric: ownerNric }; (f.at_fault.driver as Record<string, unknown>).name = "ALI BIN ABU"; (f.at_fault.driver as Record<string, unknown>).nric = "900101-11-1111";
    f.client_vehicle.jpj_log_book_no = ""; return f; };
  const ans = [...same(base()).filter((v) => v.key !== "jpj_log_book"), { key: "atfault_owner_nric", value: "201001012345" }, { key: "jpj_log_book", value: "C333", unsure: true }];
  const a = await run(mk("900101111111") as never, [ans]);
  const d = a.r.data as { at_fault: { owner: { nric: string } }; client_vehicle: { jpj_log_book_no: string } };
  assert.equal(d.at_fault.owner.nric, "201001012345");
  assert.ok(a.r.notes.some((n) => /owner NRIC.*used/.test(n)));
  assert.equal(d.client_vehicle.jpj_log_book_no, "C333");
  assert.ok(a.r.notes.some((n) => /JPJ log book no\. was empty.*unsure/.test(n)));
  assert.deepEqual(a.r.missing, []);
  const b = await run(mk("200505055555") as never, [ans]);
  assert.equal((b.r.data as { at_fault: { owner: { nric: string } } }).at_fault.owner.nric, "200505055555");
});

test("follow-up 4: an at-fault owner the first read left NULL is still asked and filled, even with the driver's own number (owner = driver)", async () => {
  const f = base() as never as { at_fault: Record<string, unknown> };
  f.at_fault.owner = null; (f.at_fault.driver as Record<string, unknown>).name = "ALI BIN ABU"; (f.at_fault.driver as Record<string, unknown>).nric = "900101-11-1111";
  const ans = [...same(base()), { key: "atfault_owner_nric", value: "900101111111" }];
  const a = await run(f as never, [ans]);
  assert.match(a.asked[0], /atfault_owner_nric/, "asked although the owner was null");
  const d = a.r.data as { at_fault: { owner: { nric: string; name: string } } };
  assert.equal(d.at_fault.owner.nric, "900101111111");
  assert.equal(d.at_fault.owner.name, "");
  assert.ok(a.r.notes.some((n) => /left the owner empty.*same number as the driver/.test(n)));
  assert.deepEqual(a.r.missing, []);
  // an unsure or empty answer leaves the null owner alone
  const g = base() as never as { at_fault: Record<string, unknown> }; g.at_fault.owner = null;
  const b = await run(g as never, [[...same(base()), { key: "atfault_owner_nric", value: "", unsure: true }]]);
  assert.equal((b.r.data as { at_fault: { owner: unknown } }).at_fault.owner, null);
  // no at-fault party at all: not asked
  const h = base() as never as Record<string, unknown>; h.at_fault = null;
  const c = await run(h as never, [same(base())]);
  assert.ok(!/atfault_owner_nric/.test(c.asked[0]));
});

// Owner 2026-12-10 (playbook 01, Mac TAX9985): no Keputusan but a JPJ SEARCH page -> not pending, at-fault = that page's plate. Made-up plates.
test("JPJ SEARCH instead of a Keputusan: the Keputusan line leaves missing, the plate is the page's, other missing documents stay", () => {
  const d = base() as Record<string, any>;
  d.police.blamed_plate = ""; d.at_fault.plate = "KLM5555"; d.at_fault.policy_plate = "WXY 9999";
  d.missing = ["Keputusan Penyiasatan (police investigation result)", "at-fault plate (unclear in the police result, send a clearer copy)", "claimant RC back page"];
  const notes = jpjSearchForKeputusan(d, ["police_client", "isearch", "rc"]);
  assert.equal(d.at_fault.plate, "WXY9999");
  assert.deepEqual(d.missing, ["claimant RC back page"]);
  assert.ok(notes.some((n) => /At-fault plate set to WXY9999, the plate on the JPJ SEARCH page \(first read "KLM5555"\)/.test(n)), notes.join("|"));
  assert.ok(notes.some((n) => /^No police result \(Keputusan\) but a JPJ SEARCH page: at-fault = WXY9999, not pending/.test(n)));
  assert.equal(codeTest("atfault_plate", d), "pass", "the JPJ SEARCH plate passes the code test with no blamed plate");
});

test("JPJ SEARCH instead of a Keputusan: an I-SEARCH page mapped (no page plate) still clears the Keputusan line and keeps the plate", () => {
  const d = base() as Record<string, any>;
  d.police.blamed_plate = ""; d.missing = ["police result (Keputusan)"];
  const notes = jpjSearchForKeputusan(d, ["isearch"]);
  assert.deepEqual(d.missing, []); assert.equal(d.at_fault.plate, "WXY9999"); assert.equal(notes.length, 1);
});

test("JPJ SEARCH instead of a Keputusan: not applied with a Keputusan, a blamed plate, no JPJ SEARCH page or no at-fault policy", () => {
  const cases: [Record<string, any>, string[]][] = [];
  const a = base() as Record<string, any>; a.police.blamed_plate = "WXY9999"; a.missing = ["Keputusan page 2"]; cases.push([a, ["isearch"]]);
  const b = base() as Record<string, any>; b.missing = ["Keputusan"]; cases.push([b, ["isearch", "keputusan"]]);
  const c = base() as Record<string, any>; c.missing = ["Keputusan"]; cases.push([c, ["rc", "police_client"]]);
  const e = base() as Record<string, any>; e.at_fault.policy = null; e.at_fault.policy_plate = "WXY9999"; e.missing = ["Keputusan", "at-fault insurance"]; cases.push([e, ["isearch"]]);
  for (const [d, kinds] of cases) {
    const before = structuredClone(d);
    assert.deepEqual(jpjSearchForKeputusan(d, kinds), []);
    assert.deepEqual(d, before, "nothing changed");
  }
});

test("JPJ SEARCH instead of a Keputusan: what the check said before about the replaced plate and about a wait that ended is not kept", () => {
  const wait = "cannot be changed after the case is saved and the first read fails the code check, so the case waits for a clearer";
  const d = base() as Record<string, any>;
  d.police.blamed_plate = ""; d.at_fault.plate = "KLM5555"; d.at_fault.policy_plate = "WXY9999";
  d.missing = ["at-fault plate (unclear in the police result, send a clearer copy)", "at-fault policy number (unclear in the I-SEARCH, send a clearer copy)"];
  const plate = 'Please check at-fault plate: first read "KLM5555", check read "WXY9999" (police result)', phone = 'Please check claimant phone: first read "1", check read "2" (police report)';
  const notes = jpjSearchForKeputusan(d, ["isearch"], ["state fixed", plate, `at-fault plate ${wait} police result`, phone, `at-fault policy number ${wait} I-SEARCH`]);
  assert.deepEqual(notes.slice(0, 3), ["state fixed", phone, `at-fault policy number ${wait} I-SEARCH`]); // the policy number is still waited for
  assert.match(notes[3], /^At-fault plate set to WXY9999/);
  assert.equal(notes.length, 5);
  assert.deepEqual(d.missing, ["at-fault policy number (unclear in the I-SEARCH, send a clearer copy)"]);
  // the page's plate is the first read's: a second look that read another one is still worth a line
  const same = base() as Record<string, any>; same.police.blamed_plate = ""; same.at_fault.policy_plate = "WXY9999";
  assert.equal(jpjSearchForKeputusan(same, ["isearch"], [plate])[0], plate);
  // a Keputusan is there: the rule says nothing, and takes nothing away
  const k = base() as Record<string, any>; k.police.blamed_plate = "WXY9999";
  assert.deepEqual(jpjSearchForKeputusan(k, ["isearch", "keputusan"], [plate, phone]), [plate, phone]);
});

test("second check supplies the schedule's model text as client_policy.vehicle_model, never over a value already there", async () => {
  const { r } = await run(base(), [[...same(base()), { key: "sched_model", value: "HONDA CITY S" }]]);
  assert.equal((r.data as { client_policy: Record<string, unknown> }).client_policy.vehicle_model, "HONDA CITY S");
  const f = base() as Record<string, any>; f.client_policy.vehicle_model = "PROTON SAGA";
  const k = await run(f as never, [[...same(base()), { key: "sched_model", value: "HONDA CITY S" }]]);
  assert.equal((k.r.data as { client_policy: Record<string, unknown> }).client_policy.vehicle_model, "PROTON SAGA");
});
