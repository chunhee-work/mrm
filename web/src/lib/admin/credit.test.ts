import test from "node:test";
import assert from "node:assert/strict";
import { creditConfig, creditLeft, grantsUntil } from "./credit";

const cfg = creditConfig({});
const at = (s: string) => new Date(s);
const r2 = (n: number) => +n.toFixed(2);

test("the owner's Console on 2026-12-23: the new grant is untouched and nothing was paid this month", () => {
  const c = creditLeft([{ date: "2026-11-25", usd: 4.5 }, { date: "2026-12-05", usd: 150 }, { date: "2026-12-21", usd: 41.03 }], at("2026-12-23T06:48:00Z"), cfg);
  assert.equal(c.total, 200); assert.equal(c.used, 0); assert.equal(c.left, 200);
  assert.equal(c.since, "2026-12-20"); assert.equal(c.expires, "2027-01-20T04:30:00Z"); assert.equal(c.assumed, false);
  assert.equal(c.expired, false); assert.equal(c.paidMonth, 0); assert.equal(c.purchasedNow, 89.36);
});
test("only what no grant covers is our cost and comes off the bought credit, never below 0", () => {
  const c = creditLeft([{ date: "2026-12-24", usd: 210 }, { date: "2026-12-26", usd: 5 }], at("2026-12-27T00:00:00Z"), cfg);
  assert.equal(c.left, 0); assert.equal(c.paidMonth, 15); assert.equal(r2(c.purchasedNow), 74.36);
  assert.equal(creditLeft([{ date: "2026-12-25", usd: 900 }], at("2026-12-27T00:00:00Z"), cfg).purchasedNow, 0);
});
test("a new month or a new grant never gives spent credit back (interrogate 2026-12-23)", () => {
  const days = [{ date: "2026-12-21", usd: 150 }, { date: "2026-12-24", usd: 200 }, { date: "2026-12-28", usd: 50 }];
  for (const now of ["2026-12-31T12:00:00Z", "2027-01-01T12:00:00Z", "2027-01-19T12:00:00Z"]) assert.equal(creditLeft(days, at(now), cfg).left, 0, now);
  for (const now of ["2026-12-31T12:00:00Z", "2027-02-01T12:00:00Z", "2027-06-01T12:00:00Z"]) assert.equal(r2(creditLeft(days, at(now), cfg).purchasedNow), 39.36, now);
  assert.equal(creditLeft(days, at("2026-12-31T12:00:00Z"), cfg).paidMonth, 50); assert.equal(creditLeft(days, at("2027-01-01T12:00:00Z"), cfg).paidMonth, 0);
});
test("later cycles repeat monthly, are marked as assumed, and own the renewal day", () => {
  const c = creditLeft([{ date: "2027-01-10", usd: 60 }, { date: "2027-01-20", usd: 50 }, { date: "2027-01-25", usd: 12 }], at("2027-01-26T00:00:00Z"), cfg);
  assert.equal(c.since, "2027-01-20"); assert.equal(c.expires, "2027-02-20T04:30:00.000Z"); assert.equal(c.assumed, true);
  assert.equal(c.used, 62); assert.equal(c.left, 138);
  assert.equal(creditLeft([{ date: "2027-01-20", usd: 50 }], at("2027-01-20T11:00:00Z"), cfg).used, 50);
  assert.equal(grantsUntil(at("2027-03-21T00:00:00Z"), cfg).length, 4);
});
test("ANTHROPIC_CREDIT_USD=0 (plan stopped): after the last known grant nothing is free", () => {
  const c = creditLeft([{ date: "2027-01-25", usd: 12 }], at("2027-01-26T00:00:00Z"), creditConfig({ ANTHROPIC_CREDIT_USD: "0" }));
  assert.equal(c.expired, true); assert.equal(c.left, 0); assert.equal(c.paidMonth, 12);
});
