import test from "node:test";
import assert from "node:assert/strict";
import { creditConfig, creditLeft, creditSince, grantsUntil } from "./credit";

const cfg = creditConfig({});
const at = (s: string) => new Date(s);
const r2 = (n: number) => +n.toFixed(2);

test("the owner's Console on 2026-12-23: the new grant is untouched and nothing was paid this month", () => {
  const c = creditLeft([{ date: "2026-11-25", usd: 4.5 }, { date: "2026-12-05", usd: 150 }, { date: "2026-12-21", usd: 41.03 }], at("2026-12-23T06:48:00Z"), cfg);
  assert.equal(c.total, 200); assert.equal(c.used, 0); assert.equal(c.left, 200);
  assert.equal(c.since, "2026-12-20"); assert.equal(c.expires, "2027-01-20T04:30:00Z"); assert.equal(c.assumed, false);
  assert.equal(c.expired, false); assert.equal(c.older, null);
  assert.equal(c.paidMonth, 0); assert.equal(c.purchasedNow, 89.36);
});
test("while two grants overlap, the one that ends first is spent first and both count as left", () => {
  const c = creditLeft([{ date: "2026-12-01", usd: 190 }, { date: "2026-12-21", usd: 5 }], at("2026-12-22T00:00:00Z"), cfg);
  assert.equal(c.used, 0); assert.equal(c.left, 205); assert.deepEqual(c.older, { left: 5, expires: "2026-12-23T00:00:00Z" });
  const over = creditLeft([{ date: "2026-12-01", usd: 190 }, { date: "2026-12-21", usd: 25 }], at("2026-12-22T00:00:00Z"), cfg);
  assert.equal(over.used, 15); assert.equal(over.left, 185); assert.equal(over.paidMonth, 0);
});
test("only what no grant covers is our cost, and only after the reading does it come off the bought credit", () => {
  const before = creditLeft([{ date: "2026-12-05", usd: 230 }], at("2026-12-23T06:00:00Z"), cfg);
  assert.equal(before.paidMonth, 30); assert.equal(before.purchasedNow, 89.36);
  const after = creditLeft([{ date: "2026-12-24", usd: 210 }, { date: "2026-12-26", usd: 5 }], at("2026-12-27T00:00:00Z"), cfg);
  assert.equal(after.left, 0); assert.equal(after.paidMonth, 15); assert.equal(r2(after.purchasedNow), 74.36);
  assert.equal(creditLeft([{ date: "2026-12-25", usd: 900 }], at("2026-12-27T00:00:00Z"), cfg).purchasedNow, 0);
});
test("spend paid last month is not this month's cost", () => {
  const c = creditLeft([{ date: "2026-12-25", usd: 220 }, { date: "2027-01-02", usd: 3 }], at("2027-01-03T00:00:00Z"), cfg);
  assert.equal(c.paidMonth, 3);
});
test("later cycles repeat monthly and are marked as assumed", () => {
  const c = creditLeft([{ date: "2027-01-10", usd: 60 }, { date: "2027-01-25", usd: 12 }], at("2027-01-26T00:00:00Z"), cfg);
  assert.equal(c.since, "2027-01-20"); assert.equal(c.expires, "2027-02-20T04:30:00.000Z"); assert.equal(c.assumed, true);
  assert.equal(c.used, 12); assert.equal(c.left, 188);
  assert.equal(grantsUntil(at("2027-03-21T00:00:00Z"), cfg).length, 5);
});
test("ANTHROPIC_CREDIT_USD=0 (plan stopped): after the last known grant nothing is free", () => {
  const c = creditLeft([{ date: "2027-01-25", usd: 12 }], at("2027-01-26T00:00:00Z"), creditConfig({ ANTHROPIC_CREDIT_USD: "0" }));
  assert.equal(c.expired, true); assert.equal(c.left, 0); assert.equal(c.paidMonth, 12);
});
test("the bill is asked from the oldest grant that can pay for this month", () => {
  assert.equal(creditSince(at("2026-12-23T06:00:00Z"), cfg), "2026-11-20");
  assert.equal(creditSince(at("2027-01-05T00:00:00Z"), cfg), "2026-12-20");
  assert.equal(creditSince(at("2027-02-10T00:00:00Z"), cfg), "2027-01-20");
});
