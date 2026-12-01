// owner 2026-12-01: with two or more workshops the workshop is picked and confirmed in the upload box, on the first upload.
// Needs a LOCAL Postgres with the migrations applied; skipped otherwise.
import test from "node:test";
import assert from "node:assert/strict";

const local = /@(localhost|127\.0\.0\.1)[:/]/.test(process.env.DATABASE_URL ?? "");
const opts = { skip: local ? false : "needs a local Postgres (DATABASE_URL on localhost)" };
let seq = 0;
async function org(slots: number[]) {
  const { db, schema } = await import("../src/db");
  const id = `org_wsup_${Date.now()}_${++seq}`;
  await db.insert(schema.organizations).values({ id, name: "Test" });
  if (slots.length) await db.insert(schema.merimenWorkshops).values(slots.map((n) => ({ orgId: id, slot: n, name: `Bengkel ${n}` })));
  return id;
}

test("two workshops + confirmed in the upload box: the row is confirmed on the picked slot (1 included)", opts, async () => {
  const { newCaseWorkshop } = await import("../src/lib/ext/workshops");
  const o = await org([1, 2]);
  const two = await newCaseWorkshop(o, 2, true);
  assert.ok(two && two !== "unknown" && two.slot === 2 && two.confirmedAt && two.name === "Bengkel 2");
  const one = await newCaseWorkshop(o, undefined, true); // workshop 1 picked: sent without a number, still confirmed
  assert.ok(one && one !== "unknown" && one.slot === 1 && one.confirmedAt);
  assert.equal(await newCaseWorkshop(o, 3, true), "unknown");
});

test("not confirmed (an old page) or fewer than two workshops: as before, nothing confirmed", opts, async () => {
  const { newCaseWorkshop } = await import("../src/lib/ext/workshops");
  const o = await org([1, 2]);
  assert.equal(await newCaseWorkshop(o, undefined, undefined), null);
  const two = await newCaseWorkshop(o, 2, false);
  assert.ok(two && two !== "unknown" && two.slot === 2 && two.confirmedAt === null);
  const single = await org([1]);
  assert.equal(await newCaseWorkshop(single, undefined, true), null);
});
