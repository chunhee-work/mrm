import test from "node:test";
import assert from "node:assert/strict";
import { softMin } from "./math";

test("a soft limit: nothing goes past it, far from it nothing changes, and the way into it has no corner", () => {
  const limit = 0.9, r = 0.1, step = 0.001;
  let was = softMin(-step, limit, r), pace = step;
  for (let x = 0; x < 2; x += step) {
    const now = softMin(x, limit, r);
    assert.ok(now <= Math.min(x, limit) + 1e-12, `${x} gives ${now}`);
    if (x < limit - r) assert.ok(Math.abs(now - x) < 1e-12);
    if (x > limit + r) assert.ok(Math.abs(now - limit) < 1e-12);
    assert.ok(Math.abs(now - was - pace) < step / 50, `at ${x} it changes its pace at once`);
    pace = now - was; was = now;
  }
});
