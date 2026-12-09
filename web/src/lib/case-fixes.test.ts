import { test } from "node:test";
import assert from "node:assert/strict";
import { stateName, bodyName, drivingExperience, fixCaseData } from "./case-fixes";
import { merimenInsurer } from "./insurers";

test("state: Merimen's short name, never 'Darul ...'", () => {
  for (const [raw, want] of [["Terengganu Darul Iman", "Terengganu"], ["KEDAH DARUL AMAN", "Kedah"], ["Johor Darul Ta'zim", "Johor"], ["Negeri Sembilan Darul Khusus", "Negeri Sembilan"],
    ["Perlis Indera Kayangan", "Perlis"], ["Pahang Darul Makmur", "Pahang"], ["Selangor", "Selangor"], ["Malacca", "Melaka"], ["Kuala Lumpur", "Wilayah Persekutuan Kuala Lumpur"],
    ["Wilayah Persekutuan Kuala Lumpur", "Wilayah Persekutuan Kuala Lumpur"], ["Penang", "Pulau Pinang (Island)"], ["Pulau Pinang (Mainland)", "Pulau Pinang (Mainland)"], ["", ""]])
    assert.equal(stateName(raw), want, raw);
});
test("body Hatchback -> Hatch; other words stay", () => {
  assert.equal(bodyName("Hatchback"), "Hatch");
  assert.equal(bodyName("4 Dr Hatchback"), "4 Dr Hatch");
  assert.equal(bodyName("Saloon"), "Saloon");
});
test("driving experience = full years of age on the accident date - 18", () => {
  assert.equal(drivingExperience("1990-01-15", "2026-01-10"), 17); // 35 on the accident day
  assert.equal(drivingExperience("1990-01-10", "2026-01-10"), 18); // birthday on the accident day: 36
  assert.equal(drivingExperience("2005-06-01", "2026-01-10"), 2); // 20
  assert.equal(drivingExperience("2008-06-01", "2026-01-10"), 1); // 17: at least 1
  assert.equal(drivingExperience("", "2026-01-10"), null);
});
test("insurer names as Merimen writes them; Tune and Lonpac are known with their COIDs", () => {
  assert.deepEqual(merimenInsurer("Tune Insurance Malaysia Bhd"), { coid: "46", text: "TUNE INSURANCE MALAYSIA BERHAD" });
  assert.equal(merimenInsurer("Lonpac Insurance Berhad")?.coid, "34");
  assert.equal(merimenInsurer("Kurnia Insurans"), null);
});
test("fixCaseData fixes states, body and insurer names on a copy", () => {
  const d = { client_vehicle: { body_type: "Hatchback", owner: { state: "Terengganu Darul Iman" } }, client_driver: null,
    at_fault: { owner: null, driver: { state: "Pahang Darul Makmur" }, policy: { insurer: "Allianz General Insurance Company (Malaysia)" } },
    client_policy: { insurer: "Tune Insurance Malaysia" }, police: { loss_state: "Kedah Darul Aman" } };
  const r = fixCaseData(d);
  assert.equal(r.data.client_vehicle.owner.state, "Terengganu");
  assert.equal(r.data.client_vehicle.body_type, "Hatch");
  assert.equal(r.data.at_fault.driver.state, "Pahang");
  assert.equal(r.data.police.loss_state, "Kedah");
  assert.equal(r.data.client_policy.insurer, "TUNE INSURANCE MALAYSIA BERHAD");
  assert.equal(d.client_vehicle.owner.state, "Terengganu Darul Iman"); // the input is not touched
});
