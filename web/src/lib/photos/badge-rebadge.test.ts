import test from "node:test";
import assert from "node:assert/strict";
import { badgeFix, brandOf } from "./order-rules";

test("review r18: rebadged cars keep the logo on the car (playbook 11), like name_rules.py", () => {
  assert.equal(brandOf("BMW MINI COOPER S"), "MINI");
  assert.equal(badgeFix("Grille Badge (HYUNDAI)", "INOKOM ATOS 1.1"), null);
  assert.equal(badgeFix("Grille Badge (KIA)", "NAZA KIA FORTE"), null);
  assert.equal(badgeFix("Grille Badge (MINI)", "BMW MINI COOPER S"), null);
  assert.equal(badgeFix("Grille Badge (LOGO)", "INOKOM ATOS 1.1"), null); // r19: "Grille Badge (INOKOM)" is not a Merimen name, so the logo name stays for the user
  assert.equal(badgeFix("Tailgate Badge (PERODUA)", "TOYOTA VELLFIRE 2.4")?.name, "Tailgate Badge (TOYOTA)");
});
