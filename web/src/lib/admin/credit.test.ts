import test from "node:test";
import assert from "node:assert/strict";
import { creditLeft } from "./credit";

const cfg = { total: 200, since: "2026-11-20", expires: "2026-12-23", purchasedLeft: 17.73, purchasedAsOf: "2026-12-10" };
test("counts every day from the grant day, across months (one-off, no monthly reset)", () => {
  const c = creditLeft([{ date: "2026-11-19", usd: 56 }, { date: "2026-11-21", usd: 100 }, { date: "2026-12-05", usd: 28.37 }], new Date("2026-12-10T05:00:00Z"), cfg);
  assert.equal(+c.used.toFixed(2), 128.37); assert.equal(+c.left.toFixed(2), 71.63);
  assert.equal(c.expires, "2026-12-23"); assert.equal(c.purchasedLeft, 17.73);
});
test("never below zero", () => {
  assert.equal(creditLeft([{ date: "2026-11-25", usd: 500 }], new Date("2026-11-27T00:00:00Z"), cfg).left, 0);
});
test("after the grant's end nothing is left of it, and the end day's own spend is not grant spend", () => {
  const days = [{ date: "2026-12-01", usd: 50 }, { date: "2026-12-23", usd: 30 }];
  const before = creditLeft(days, new Date("2026-12-22T23:59:00Z"), cfg);
  assert.equal(before.expired, false); assert.equal(before.used, 50); assert.equal(before.left, 150);
  const after = creditLeft(days, new Date("2026-12-23T00:00:00Z"), cfg);
  assert.equal(after.expired, true); assert.equal(after.used, 50); assert.equal(after.left, 0);
});
test("bought credit now: spend after the grant's end and overage after the reading draw on it; overage before the reading does not (review r4)", () => {
  // 300 above the grant, all before the Console reading: the reading already has it
  assert.equal(creditLeft([{ date: "2026-11-25", usd: 500 }], new Date("2026-12-11T00:00:00Z"), cfg).purchasedNow, 17.73);
  // the grant ran out after the reading: only that part is paid from the bought credit
  const over = creditLeft([{ date: "2026-12-01", usd: 195 }, { date: "2026-12-12", usd: 10 }], new Date("2026-12-13T00:00:00Z"), cfg);
  assert.equal(+over.purchasedNow.toFixed(2), 12.73);
  // after the grant's end every day is paid from it, never below 0
  const after = creditLeft([{ date: "2026-12-23", usd: 5 }, { date: "2026-12-24", usd: 40 }], new Date("2026-12-25T00:00:00Z"), cfg);
  assert.equal(after.purchasedNow, 0);
  assert.equal(+creditLeft([{ date: "2026-12-23", usd: 5 }], new Date("2026-12-24T00:00:00Z"), cfg).purchasedNow.toFixed(2), 12.73);
});
