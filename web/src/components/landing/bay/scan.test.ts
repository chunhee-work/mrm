import assert from "node:assert/strict";
import { test } from "node:test";
import * as THREE from "three";
import { fanOf, onBar, outlineOf } from "./scan";

/** a smooth body the size of a car: a ball of 2.3 x 0.6 x 0.9 metres, its middle 0.7 above the floor */
const SIZE = { x: 2.3, y: 0.6, z: 0.9 }, UP = 0.7;
const body = () => {
  const geometry = new THREE.SphereGeometry(1, 96, 64).scale(SIZE.x, SIZE.y, SIZE.z);
  geometry.addGroup(0, geometry.getIndex()!.count, 0);
  return outlineOf([{ name: "roof", mesh: new THREE.Mesh(geometry), home: new THREE.Vector3(0, UP, 0) }]);
};
const outline = body();
const eye = { x: 4.9, y: 1.6, z: -4.5 };
const bar = (x: number) => (u: number) => ({ x: x + (u - 0.5) * 0.1, y: 1.95, z: -0.6 + (0.5 - u) * 0.18 });
const cuts = Array.from({ length: 941 }, (_, i) => -2.4 + i * 0.005);
const close = (a: number, b: number, much: number, what: string) => assert.ok(Math.abs(a - b) < much, `${what}: ${a} is not ${b}`);

test("the outline is as far out as the body's skin", () => {
  close(outline.at(0, Math.PI), UP + SIZE.y - 0.42, 0.01, "straight up");
  close(outline.at(0, Math.PI / 2), SIZE.z * Math.sqrt(1 - ((0.42 - UP) / SIZE.y) ** 2), 0.01, "to the side");
  assert.equal(outline.at(0.4, -1), outline.at(0.4, 1), "both sides are the same");
});

test("every ray of the fan ends on the skin or, past the car, on the floor", () => {
  for (const at of [-1.6, -0.7, 0, 0.9, 1.7]) {
    const fan = fanOf(outline, at, bar(at), eye), room = Math.sqrt(1 - (at / SIZE.x) ** 2);
    let skin = 0, floor = 0;
    for (let i = 0; i < fan.across.length; i++) {
      const y = fan.spots[i * 2], z = fan.spots[i * 2 + 1];
      if (Math.abs(y) < 1e-6) { floor++; continue; }
      close(Math.hypot((y - UP) / SIZE.y, z / SIZE.z), room, 0.03, `ray ${i} at ${at}`);
      skin++;
    }
    assert.ok(skin > 30 && floor > 2, `${skin} on the skin, ${floor} on the floor`);
    assert.ok(fan.to < fan.from && fan.from < -0.5, "the floor is lit beside the car, on the viewer's side");
  }
});

test("the rays spread and never cross, and the sheet moves without a jump", () => {
  let was: number[] | undefined;
  for (const at of cuts) {
    const fan = fanOf(outline, at, bar(at), eye), n = fan.across.length;
    for (const list of [fan.spots, fan.across, fan.skin, [fan.from, fan.to, fan.fromAcross, fan.nearest, fan.farthest]]) for (const v of list) assert.ok(Number.isFinite(v), `a number at ${at}`);
    const ray = (i: number) => {
      const from = bar(at)(fan.across[i]), y = fan.spots[i * 2] - from.y, z = fan.spots[i * 2 + 1] - from.z, long = Math.hypot(y, z);
      return { y: from.y, z: from.z, dy: y / long, dz: z / long, long };
    };
    for (let i = 1; i < n; i++) {
      assert.ok(fan.across[i] >= fan.across[i - 1]);
      // at any distance from the bar the next ray is on the viewer's side of the one before
      const a = ray(i - 1), b = ray(i);
      for (const r of [0.3, 1, Math.min(a.long, b.long)]) assert.ok(b.dy * (b.z + b.dz * r - a.z - a.dz * r) - b.dz * (b.y + b.dy * r - a.y - a.dy * r) > -1e-4, `ray ${i} crosses the one before at ${at}`);
    }
    const ends = [0, n - 1].map((i) => Math.atan2(ray(i).dz, -ray(i).dy));
    if (was) ends.forEach((v, k) => close(v, was![k], 0.06, `an end of the sheet at ${at}`));
    was = ends;
  }
});

test("off the end of the car all of the light is on the floor", () => {
  const fan = fanOf(outline, 2.3, bar(1.8), eye);
  for (let i = 0; i < fan.across.length; i++) close(fan.spots[i * 2], 0, 1e-6, `ray ${i}`);
});

test("the fan starts on the bar in the visor, from its left end to its right one", () => {
  const p = new THREE.Vector3(), r = onBar(0, 0, p).length();
  let was = -Infinity;
  for (let u = -1; u <= 1; u += 0.1) { onBar(u, 0.3, p); close(p.length(), r, 1e-9, "on the visor"); assert.ok(p.x > was && p.z > 0); was = p.x; }
});
