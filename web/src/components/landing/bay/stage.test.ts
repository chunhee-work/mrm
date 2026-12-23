import test from "node:test";
import assert from "node:assert/strict";
import { ROWS, SCANNED, SCAN_FROM, SCAN_REST, STOPS, amberAt, apartAt, carLightAt, carriedAt, fieldFor, headingAt, machineLightAt, scanAhead, scanAt, scanLight, shots, squeezeFor, tickedAt, typedAt, viewAt, viewOf, type View } from "./stage";

// The picture is a pure function of the page's one number. These tests hold the promises the page is written against.

const flat = (v: View) => [...v.pos, ...v.look, v.fov, ...v.shift];
const steps = (n: number) => Array.from({ length: n + 1 }, (_, i) => i / n);
const TAIL_TO_NOSE = [0, 0.25, 0.5, 0.75, 1];

for (const narrow of [false, true]) {
  const name = narrow ? "phone" : "desktop";

  test(`${name}: the camera stands at its place at every stop, and stands still there`, () => {
    STOPS.forEach((t, i) => {
      const there = flat(viewOf(shots(narrow)[i]));
      flat(viewAt(t, narrow)).forEach((x, k) => assert.ok(Math.abs(x - there[k]) < 1e-9, `t ${t}, number ${k}`));
      for (const d of [-0.004, 0.004]) if (t + d >= 0 && t + d <= 1) {
        flat(viewAt(t + d, narrow)).forEach((x, k) => assert.ok(Math.abs(x - there[k]) < 0.01, `t ${t + d}, number ${k}: ${x} and ${there[k]}`));
      }
    });
  });

  test(`${name}: the camera glides, it never jumps`, () => {
    let was = flat(viewAt(0, narrow));
    for (const t of steps(2000)) {
      const now = flat(viewAt(t, narrow));
      now.forEach((x, k) => {
        assert.ok(Number.isFinite(x));
        assert.ok(Math.abs(x - was[k]) < 0.12, `t ${t}, number ${k}`);
      });
      was = now;
    }
  });
}

test("phone: the car stays in the lower half of the picture until the form comes up there, and is out of its way by then", () => {
  const low = viewAt(0.45, true).shift[1], high = viewAt(0.7, true).shift[1];
  assert.ok(low - high > 0.1);
  for (const t of [0.5, 0.55, 0.585]) assert.ok(Math.abs(viewAt(t, true).shift[1] - low) < 1e-9, `t ${t}`);
  for (const t of [0.65, 0.66, 0.8]) assert.ok(Math.abs(viewAt(t, true).shift[1] - high) < 1e-9, `t ${t}`);
});

test("a window narrower than the picture sees the same width of the room, a wider one the same height", () => {
  assert.equal(squeezeFor(16 / 9, false), 1);
  assert.equal(squeezeFor(21 / 9, false), 1);
  assert.ok(Math.abs(fieldFor(28, 16 / 9, false) - 28) < 1e-9);
  assert.ok(Math.abs(fieldFor(28, 21 / 9, false) - 28) < 1e-9);
  const across = (fov: number, aspect: number) => Math.tan((fov * Math.PI) / 360) * aspect;
  assert.ok(Math.abs(across(fieldFor(28, 4 / 3, false), 4 / 3) - across(28, 16 / 9)) < 1e-9);
});

test("the car is whole before the scan is over and at the end, and wholly apart while the form is filled in", () => {
  for (const lag of TAIL_TO_NOSE) {
    for (const t of [0, 0.2, 0.45, 0.499, 1]) assert.equal(apartAt(t, lag), 0, `t ${t}, part ${lag}`);
    for (const t of [0.63, 0.7, 0.8, 0.827]) assert.equal(apartAt(t, lag), 1, `t ${t}, part ${lag}`);
  }
  assert.ok(apartAt(0.54, 0) > apartAt(0.54, 1), "the front sets off first");
  assert.ok(apartAt(0.87, 1) < apartAt(0.87, 0), "the back is home first");
  assert.ok(apartAt(0.9, 0) < 0.2 && apartAt(0.92, 0) === 0, "the last panels are home before the lamps come on");
});

test("the turntable makes one full turn as the car comes apart, and ends with the nose to the viewer", () => {
  assert.ok(Math.abs(headingAt(0.7) - headingAt(0.465) - 360) < 1e-9);
  assert.equal(headingAt(1) % 360, 90);
  let was = headingAt(0);
  for (const t of steps(1000)) { assert.ok(headingAt(t) >= was, "it only ever turns one way"); was = headingAt(t); }
});

test("the light passes once, from the tail to the nose, and is out before the ball leaves", () => {
  assert.equal(scanAt(0.3), SCAN_FROM);
  assert.ok(Math.abs(scanAt(0.45) - SCAN_REST) < 1e-9);
  let was = -Infinity;
  for (const t of steps(1000)) { const at = scanAt(t) + scanAhead(t); assert.ok(at >= was); was = at; }
  assert.equal(scanLight(0.3), 0);
  assert.equal(scanLight(0.4), 1);
  assert.equal(scanLight(0.45), 1, "at the stop the light still rests on the damaged corner");
  assert.equal(scanLight(SCANNED), 0);
});

test("the damaged parts turn amber one after another once the scan has passed, and are their own colour again at the end", () => {
  for (let i = 0; i < ROWS; i++) {
    assert.equal(amberAt(0.45, i), 0);
    assert.equal(amberAt(0.53, i), 1);
    assert.equal(amberAt(1, i), 0);
    if (i) assert.ok(amberAt(0.495, i) < amberAt(0.495, i - 1), `part ${i} waits for the one before it`);
  }
});

test("a row starts to write when the light has brought its part, and every row is ticked before the car closes", () => {
  for (let i = 0; i < ROWS; i++) {
    const lands = steps(5000).find((t) => carriedAt(t, i) >= 1)!;
    assert.ok(typedAt(lands - 0.003, i) === 0 && typedAt(lands + 0.01, i) > 0, `row ${i}`);
    assert.ok(tickedAt(lands, i) === 0);
    assert.equal(tickedAt(0.828, i), 1);
  }
});

test("the light is on the car or on the machine, never on neither", () => {
  for (const t of steps(500)) assert.ok(carLightAt(t) + machineLightAt(t) > 0.7, `t ${t}`);
  for (const t of [0, 0.45, 0.7, 1]) assert.equal(carLightAt(t), 1);
});
