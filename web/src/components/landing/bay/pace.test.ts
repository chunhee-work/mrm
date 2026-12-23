import test from "node:test";
import assert from "node:assert/strict";
import { pace } from "./pace";

/** A picture that writes down what it is told. `has` are the steps this screen has: a desktop has none between, some screens have nothing to gain at all. */
function picture(has = [2]) {
  const told: string[] = [];
  return { told, sharpen(step: number) { if (step > 0 && !has.includes(step)) return false; told.push(["back", "smooth edges", "sharper"][step]); return true; }, degrade() { told.push("lighter"); return told.filter((x) => x === "lighter").length < 3; } };
}
const go = (beat: (ms: number, still: boolean) => void, frames: number, ms: number, still = true) => { for (let i = 0; i < frames; i++) beat(ms, still); };

test("a device that draws evenly gets the screen's own dots, once", () => {
  const p = picture(); const beat = pace(p);
  go(beat, 400, 16.7);
  assert.deepEqual(p.told, ["sharper"]);
});

test("the change waits until nobody is scrolling", () => {
  const p = picture(); const beat = pace(p);
  go(beat, 200, 16.7, false);
  assert.deepEqual(p.told, []);
  go(beat, 1, 16.7, true);
  assert.deepEqual(p.told, ["sharper"]);
});

test("a hitch while the room is being set up only starts the count again", () => {
  const p = picture(); const beat = pace(p);
  go(beat, 40, 16.7); beat(120, true); go(beat, 40, 16.7);
  assert.deepEqual(p.told, []);
  go(beat, 10, 16.7);
  assert.deepEqual(p.told, ["sharper"]);
});

test("where the sharper picture costs smoothness it goes back, and is not tried again", () => {
  const p = picture(); const beat = pace(p);
  go(beat, 60, 16.7); go(beat, 80, 25); go(beat, 600, 16.7);
  assert.deepEqual(p.told, ["sharper", "back"]);
});

test("the first frames after the change are not held against it", () => {
  const p = picture(); const beat = pace(p);
  go(beat, 45, 16.7); go(beat, 3, 90); go(beat, 300, 16.7);
  assert.deepEqual(p.told, ["sharper"]);
});

test("a fast screen may fall from 120 to 80 pictures a second for it, not under 57", () => {
  const p = picture(); const beat = pace(p);
  go(beat, 60, 8.3); go(beat, 200, 12.5);
  assert.deepEqual(p.told, ["sharper"]);
  go(beat, 60, 19);
  assert.deepEqual(p.told, ["sharper", "back"]);
});

test("a device that draws 30 pictures a second is left as it is", () => {
  const p = picture(); const beat = pace(p);
  go(beat, 500, 33);
  assert.deepEqual(p.told, []);
});

test("a device that cannot keep up gets a lighter picture step by step, and never a sharper one", () => {
  const p = picture(); const beat = pace(p);
  go(beat, 25, 60); go(beat, 25, 60); go(beat, 300, 16.7);
  assert.deepEqual(p.told, ["lighter", "lighter"]);
});

test("a sharp picture that starts to stutter goes back first, and only then gets lighter", () => {
  const p = picture(); const beat = pace(p);
  go(beat, 60, 16.7); go(beat, 100, 60);
  assert.deepEqual(p.told.slice(0, 3), ["sharper", "back", "lighter"]);
});

test("a phone that cannot carry the screen's own dots keeps its smooth edges if it can carry those", () => {
  const p = picture([1, 2]); const beat = pace(p);
  go(beat, 60, 16.7); go(beat, 21, 26); go(beat, 600, 16.7);
  assert.deepEqual(p.told, ["sharper", "smooth edges"]);
  const q = picture([1, 2]); const slow = pace(q);
  go(slow, 60, 16.7); go(slow, 120, 26); go(slow, 600, 16.7);
  assert.deepEqual(q.told, ["sharper", "smooth edges", "back"]);
});

test("a phone whose screen has no more dots to give still gets its smooth edges", () => {
  const p = picture([1]); const beat = pace(p);
  go(beat, 400, 16.7);
  assert.deepEqual(p.told, ["smooth edges"]);
});

test("a screen with nothing to gain is not asked twice", () => {
  const p = picture([]); const asked: number[] = [];
  const beat = pace({ sharpen(step) { asked.push(step); return p.sharpen(step); }, degrade: p.degrade });
  go(beat, 500, 16.7);
  assert.deepEqual(asked, [2, 1]);
  assert.deepEqual(p.told, []);
});

test("a pause does not count: the first frame after it comes with no time", () => {
  const p = picture(); const beat = pace(p);
  for (let i = 0; i < 100; i++) beat(0, true);
  assert.deepEqual(p.told, []);
});
