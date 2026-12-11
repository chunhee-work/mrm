import { test } from "node:test";
import assert from "node:assert/strict";
import { earlyVehicleOn, readEarlyVehicle, sameVehicleClass, vehicleClass } from "./early-vehicle";

const doc = [{ name: "a.pdf", base64: "JVBERi0=" }];
const ctx = { userId: null, orgId: null, caseId: "c1" };
const answer = (o: unknown) => (async () => ({ parsed_output: o })) as never;

test("early vehicle: off unless EARLY_VEHICLE=on", () => {
  assert.equal(earlyVehicleOn({}), false);
  assert.equal(earlyVehicleOn({ EARLY_VEHICLE: "on" }), true);
  assert.equal(earlyVehicleOn({ EARLY_VEHICLE: "off" }), false);
});

test("early vehicle: the card's text when found; null when not found, empty, failed or no files", async () => {
  assert.equal(await readEarlyVehicle(doc, ctx, { parse: answer({ found: true, model: "PERODUA / MYVI - 1.3 EZI (AUTO)" }) }), "PERODUA / MYVI - 1.3 EZI (AUTO)");
  assert.equal(await readEarlyVehicle(doc, ctx, { parse: answer({ found: false, model: "PERODUA / MYVI" }) }), null);
  assert.equal(await readEarlyVehicle(doc, ctx, { parse: answer({ found: true, model: "  " }) }), null);
  assert.equal(await readEarlyVehicle(doc, ctx, { parse: answer(null) }), null);
  assert.equal(await readEarlyVehicle(doc, ctx, { parse: (async () => { throw new Error("overloaded"); }) as never }), null);
  assert.equal(await readEarlyVehicle([], ctx, { parse: answer({ found: true, model: "X" }) }), null);
});

test("early vehicle: same class = the photo model's VEHICLE rules come out the same (make, family, body, lorry)", () => {
  // b16: the early read gave the full read's exact text on 13 of 14 cases
  assert.ok(sameVehicleClass("PERODUA / MYVI - 1.3 EZi (AUTO)", "PERODUA / MYVI - 1.3 EZI (AUTO)"));
  assert.ok(sameVehicleClass("TOYOTA / ALPHARD (DBA-AGH30W)", "TOYOTA ALPHARD (DBA-AGH30W)"));
  assert.ok(!sameVehicleClass("PERODUA / MYVI - 1.3", "PERODUA / AXIA - 1000 SE"));  // another family (model bans, lamp models)
  assert.ok(!sameVehicleClass("PROTON / SAGA", "PERODUA / BEZZA"));  // another make (Perodua part rules)
  assert.ok(!sameVehicleClass("HONDA CITY 4 DR SAL", "HONDA CITY 5 DR HATCH"));  // boot lid vs tailgate
  assert.ok(!sameVehicleClass("ISUZU NPR LORRY", "ISUZU NPR"));
  assert.ok(!sameVehicleClass("", "PERODUA / MYVI"));
  assert.equal(vehicleClass("PERODUA / MYVI - 1.3 EZI (AUTO)"), "PERODUA|MYVI||");
});
