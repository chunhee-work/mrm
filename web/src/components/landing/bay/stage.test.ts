import test from "node:test";
import assert from "node:assert/strict";
import { KEYED, ROWS, SCANNED, SCAN_FROM, SCAN_REST, STOPS, acrossStill, amberAt, apartAt, carLightAt, carriedAt, clearOf, fieldFor, flashAt, formGoneAt, formUpAt, headingAt, lampsAt, levelAt, machineLightAt, ringAt, scanAhead, scanAt, scanLight, settledAt, shots, signedAt, squeezeFor, tickedAt, typedAt, viewAt, viewOf, wordAt, type View } from "./stage";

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

test("in a narrower window the ball keeps its height in the picture, in the window it was made for its height in the frame", () => {
  const middle = 0.624;
  assert.equal(levelAt(0.5, middle, squeezeFor(16 / 9, false)), 0.5);
  assert.equal(levelAt(0.5, middle, squeezeFor(21 / 9, false)), 0.5);
  assert.ok(Math.abs(levelAt(0.5, middle, squeezeFor(4 / 3, false)) - 0.531) < 1e-9);
  assert.equal(levelAt(middle, middle, 0.5), middle);
});

test("a still picture has the ball where the live scene has it, but in a window of another shape than its own", () => {
  const near = (a: number, b: number) => assert.ok(Math.abs(a - b) < 1e-3, `${a} and ${b}`);
  near(acrossStill(0.13, 0.542, 16 / 9, 16 / 9, false), 0.13);
  near(acrossStill(0.13, 0.542, 16 / 9, 4 / 3, false), 0.13); // the whole picture, as wide as the window
  near(acrossStill(0.17, 0.546, 390 / 844, 390 / 844, true), 0.17);
  near(acrossStill(0.13, 0.542, 2.1, 3440 / 1305, false), 0.2138); // the widest picture in a very wide window
  near(acrossStill(0.17, 0.546, 0.7, 673 / 770, true), 0.245); // a phone unfolded
});

test("the car is whole before the scan is over and at the end, and wholly apart while the form is filled in", () => {
  for (const lag of TAIL_TO_NOSE) {
    for (const t of [0, 0.2, 0.45, 0.499, 1]) assert.equal(apartAt(t, lag), 0, `t ${t}, part ${lag}`);
    // the last row is ticked at .776 now, so the car may close from .8 on; it did from .828, and was still in pieces as the lamps came on
    for (const t of [0.63, 0.7, KEYED, 0.799]) assert.equal(apartAt(t, lag), 1, `t ${t}, part ${lag}`);
  }
  assert.ok(apartAt(0.54, 0) > apartAt(0.54, 1), "the front sets off first");
  assert.ok(apartAt(0.84, 1) < apartAt(0.84, 0), "the back is home first");
  for (const t of steps(2000)) if (lampsAt(t) > 0 || ringAt(t) > 0.01) for (const lag of TAIL_TO_NOSE) assert.equal(apartAt(t, lag), 0, `t ${t}: every panel is home before the lamps come on and the ring closes`);
});

test("a head lamp stays where it is until the bumper is out of its way, and is home before the bumper closes over it", () => {
  let gone = 0, back = 0;
  for (const t of steps(4000)) {
    const bumper = apartAt(t, 0), lamp = apartAt(t, 0, 0.2);
    assert.ok(lamp <= bumper + 1e-12, `t ${t}: never ahead of the bumper`);
    if (bumper <= 0.2) assert.equal(lamp, 0, `t ${t}: the bumper has only gone ${bumper.toFixed(2)} of its way`);
    if (bumper === 1) assert.equal(lamp, 1, `t ${t}`);
    gone = Math.max(gone, lamp - apartAt(t - 1 / 4000, 0, 0.2)); back = Math.max(back, apartAt(t - 1 / 4000, 0, 0.2) - lamp);
  }
  // it catches up without a jerk: its quickest step is not much longer than the bumper's own
  const quick = Math.max(...steps(4000).map((t) => Math.abs(apartAt(t, 0) - apartAt(t - 1 / 4000, 0))));
  assert.ok(Math.max(gone, back) < quick * 1.6, `${(Math.max(gone, back) / quick).toFixed(2)} times the bumper's quickest step`);
});

test("the turntable makes one full turn as the car comes apart, and ends with the nose to the viewer", () => {
  // a full turn and the first few degrees of the slow one that goes on while the form is filled in: the picture beside the form stood still for a tenth of the page
  const turned = headingAt(0.7) - headingAt(0.465);
  assert.ok(turned >= 360 && turned < 372, `${turned}`);
  assert.ok(Math.abs((headingAt(1) % 360) - 90) < 1e-9);
  const slow = headingAt(0.798) - headingAt(0.64);
  assert.ok(slow > 6 && slow < 10, `${slow}`);
  for (const t of steps(1000)) if (t > 0.48 && t < 0.93) assert.ok(headingAt(t + 0.001) - headingAt(t) > 0.02, `t ${t}: between the two turns it never stands`);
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
    assert.equal(tickedAt(KEYED + 1e-9, i), 1);
  }
  assert.ok(KEYED < 0.8);
});

test("one light is in the air at a time, and none where the page comes to rest", () => {
  const flying = (t: number) => Array.from({ length: ROWS }, (_, i) => carriedAt(t, i)).filter((x) => x > 0 && x < 1).length;
  for (const t of steps(5000)) assert.ok(flying(t) <= 1, `t ${t}`);
  for (const t of STOPS) assert.equal(flying(t), 0, `t ${t}`);
});

test("a part answers its own tick: its outline lights up once and it is settled, none before its row is ticked", () => {
  for (let i = 0; i < ROWS; i++) {
    const ticks = steps(5000).find((t) => tickedAt(t, i) > 0)!, done = steps(5000).find((t) => tickedAt(t, i) >= 1)!;
    assert.ok(flashAt(ticks - 0.001, i) === 0 && settledAt(ticks - 0.001, i) === 0, `row ${i}`);
    assert.equal(flashAt(done + 0.001, i), 1);
    assert.ok(flashAt(done + 0.03, i) === 0 && settledAt(done + 0.03, i) === 1, `row ${i}`);
  }
});

test("the finished form stands beside the car for a while, and has left before the word is there", () => {
  const signed = steps(5000).find((t) => signedAt(t) >= 1)!, leaves = steps(5000).find((t) => formGoneAt(t) > 0)!, gone = steps(5000).find((t) => formGoneAt(t) >= 1)!;
  assert.equal(formUpAt(0.612), 0); // the car's tail turns out of its place first
  assert.equal(formUpAt(0.64), 1); // and the first light finds it standing
  assert.ok(leaves - signed >= 0.025, `${signed} to ${leaves}`);
  assert.ok(wordAt(leaves) < 0.15 && wordAt(gone) < 0.95, "it goes as the word comes");
  assert.equal(lampsAt(gone - 0.001), 0);
});

test("the car keeps its size at the ending unless the words need the room, and then its roof stays clear of them", () => {
  const middle = 0.704;
  assert.deepEqual(clearOf(0.46, middle, 1), { size: 1, lower: 0 });
  for (const words of [0.5, 0.52, 0.56, 0.6]) {
    const { size, lower } = clearOf(words, middle, 1);
    assert.ok(size > 0.5 && size <= 1);
    assert.ok(middle + lower - 0.18 * size >= words + 0.045 - 1e-9, `words end at ${words}`);
    assert.ok(Math.abs(middle + lower + 0.268 * size - (middle + 0.268)) < 1e-9, "its foot stays where it was");
  }
});

test("the light is on the car or on the machine, never on neither", () => {
  for (const t of steps(500)) assert.ok(carLightAt(t) + machineLightAt(t) > 0.7, `t ${t}`);
  for (const t of [0, 0.45, 0.7, 1]) assert.equal(carLightAt(t), 1);
});
