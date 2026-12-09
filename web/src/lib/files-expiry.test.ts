import test from "node:test";
import assert from "node:assert/strict";
import { filesLeftDays } from "./files-expiry";

const DAY = 86_400_000;
const now = Date.UTC(2026, 11, 9, 12);
test("no warning until 7 days before the 30th day", () => {
  assert.equal(filesLeftDays(new Date(now - 22 * DAY), now), undefined); // 8 days left
  assert.equal(filesLeftDays(new Date(now - 23 * DAY), now), 7);
});
test("counts down to today, and stays at 0 once past", () => {
  assert.equal(filesLeftDays(new Date(now - 29 * DAY), now), 1);
  assert.equal(filesLeftDays(new Date(now - 29.5 * DAY), now), 1);
  assert.equal(filesLeftDays(new Date(now - 30 * DAY), now), 0);
  assert.equal(filesLeftDays(new Date(now - 45 * DAY), now), 0);
});
