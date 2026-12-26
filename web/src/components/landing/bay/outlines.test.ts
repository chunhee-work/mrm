import test from "node:test";
import assert from "node:assert/strict";
import * as THREE from "three";
import { lineMaterial, longLines, neighbours, openEdges, outlinePiece } from "./outlines";

const long = (e: Float32Array) => {
  let sum = 0;
  for (let i = 0; i < e.length; i += 6) sum += Math.hypot(e[i] - e[i + 3], e[i + 1] - e[i + 4], e[i + 2] - e[i + 5]);
  return sum;
};
const edges = (g: THREE.BufferGeometry, shortest?: number, holes?: number[][]) => {
  const index = g.getIndex()!;
  return openEdges(g.getAttribute("position").array, index.array, 0, index.count, shortest, holes);
};

test("the outline of an open panel is its rim, with a point only where the rim turns", () => {
  const e = edges(new THREE.PlaneGeometry(1.2, 0.8, 6, 4));
  assert.ok(Math.abs(long(e) - 4) < 1e-5, "all the way round, once");
  assert.equal(e.length / 6, 4, "four straight sides");
});

test("a rim is found also where the panel's points are doubled, as they are along a sharp bend", () => {
  const g = new THREE.PlaneGeometry(1.2, 0.8, 6, 4).toNonIndexed();
  const all = Array.from({ length: g.getAttribute("position").count }, (_, i) => i);
  assert.ok(Math.abs(long(openEdges(g.getAttribute("position").array, all)) - 4) < 1e-5);
});

test("a closed shell has no open edge, and a small hole is no outline", () => {
  const box = new THREE.BoxGeometry(1, 1, 1, 2, 2, 2);
  assert.equal(edges(box).length, 0);
  // one triangle is missing from a panel of small ones: the rim stays, the hole is handed over to be closed
  const g = new THREE.PlaneGeometry(1, 1, 20, 20);
  const index = Array.from(g.getIndex()!.array);
  index.splice(3 * 410, 3);
  const holes: number[][] = [];
  const e = openEdges(g.getAttribute("position").array, index, 0, index.length, undefined, holes);
  assert.ok(Math.abs(long(e) - 4) < 1e-5);
  assert.equal(holes.length, 1);
  assert.equal(holes[0].length, 3);
});

test("of the lines a model brings, a lone little loop is left out", () => {
  const ring = (side: number, x: number) => [[0, 0], [side, 0], [side, side], [0, side]].flatMap(([a, b], i, c) => [x + a, b, 0, x + c[(i + 1) % 4][0], c[(i + 1) % 4][1], 0]);
  const both = new Float32Array([...ring(0.08, 3), ...ring(1, 0)]);
  const kept = longLines(both);
  assert.ok(Math.abs(long(kept) - 4) < 1e-5);
  assert.deepEqual(kept, new Float32Array(ring(1, 0)));
  assert.equal(longLines(new Float32Array(0)).length, 0);
});

test("each piece of a line knows the point before it and the point after it, whichever way round the pieces were stored", () => {
  // 0-1-2-3 along x, the middle piece stored backwards, and a fourth piece that forks off at 2
  const p = (x: number, y = 0) => [x, y, 0];
  const three = new Float32Array([...p(0), ...p(1), ...p(2), ...p(1), ...p(2), ...p(3)]);
  let n = neighbours(three);
  assert.deepEqual([...n.before], [...p(0), ...p(3), ...p(1)], "an end has nothing before it but itself");
  assert.deepEqual([...n.after], [...p(2), ...p(0), ...p(3)]);
  n = neighbours(new Float32Array([...three, ...p(2), ...p(2, 5)]));
  assert.deepEqual([...n.before], [...p(0), ...p(2), ...p(2), ...p(2)], "at a fork nobody joins");
  assert.equal(neighbours(new Float32Array(0)).before.length, 0);
});

test("wheels, mirrors and the floor pan have no outline, a lamp has that of its glass", () => {
  for (const p of ["wheelFL", "underF", "mirrorL"]) assert.equal(outlinePiece(p), null);
  assert.equal(outlinePiece("lampL"), "headCover");
  assert.equal(outlinePiece("doorFL"), "paint");
});

test("the library's line still has the words the outlines change, and its light is capped", () => {
  const look = { width: 1.25, feather: 0.9, color: new THREE.Color(1, 1, 1), warm: new THREE.Color(1, 0.5, 0), add: true };
  const m = lineMaterial(look); // it throws when the library's shader reads differently
  assert.ok(m.fragmentShader.includes("gl_FragColor = capped("));
  assert.ok(m.vertexShader.includes("vAlong"));
  assert.ok(m.vertexShader.includes("offset = vec2( middle.y, - middle.x )"), "two pieces that meet end on one line");
  assert.ok(!m.vertexShader.includes("dir = normalize( dir );"), "a piece seen end on has no direction to take");
  assert.equal(m.blending, THREE.AdditiveBlending);
  assert.equal(lineMaterial({ ...look, add: false }).blending, THREE.NormalBlending);
});
