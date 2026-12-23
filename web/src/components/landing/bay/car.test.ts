import test from "node:test";
import assert from "node:assert/strict";
import * as THREE from "three";
import type { GLTF } from "three/addons/loaders/GLTFLoader.js";
import { buildCar, type Part } from "./car";
import { LOOKS } from "./looks";

// The car's file holds one side of the car; the loader turns it over for the other one. These build a small file by hand.

const finish = (name: string, sheet = false) => { const m = new THREE.MeshStandardMaterial({ side: sheet ? THREE.DoubleSide : THREE.FrontSide }); m.name = name; return m; };
/** a slab that lies to the left of the car's middle, with a shade that differs from point to point */
const slab = (x = 1, z = -0.7) => {
  const g = new THREE.BoxGeometry(0.6, 0.4, 0.2).translate(x, 0.5, z);
  const n = g.getAttribute("position").count;
  g.setAttribute("color", new THREE.BufferAttribute(new Uint8Array(n * 3).map((_, i) => (i % 3 ? 90 : 200)), 3, true));
  return g;
};
const node = (name: string, geometry: THREE.BufferGeometry, material: THREE.Material, over = false, x = 0) => {
  const m = new THREE.Mesh(geometry, material);
  m.name = name; m.position.x = x; m.scale.z = over ? -1 : 1;
  return m;
};
const both = (name: string, ...children: THREE.Object3D[]) => { const g = new THREE.Group(); g.name = name; g.add(...children); return g; };

function car(...nodes: THREE.Object3D[]) {
  const scene = new THREE.Group();
  scene.add(...nodes);
  const sheets = new Map<string, boolean>();
  const built = buildCar({ scene } as unknown as GLTF, { finishes: LOOKS.night.car, surface: (_, name, part, sheet) => { sheets.set(name, sheet); } });
  built.group.updateMatrixWorld(true);
  return { ...built, sheets, part: (name: string) => built.parts.find((p) => p.name === name)! };
}
/** the corners of a part's faces where they stand in the car, in the order the graphics card walks round them */
function faces(p: Part) {
  const pos = p.mesh.geometry.getAttribute("position"), nor = p.mesh.geometry.getAttribute("normal"), index = p.mesh.geometry.getIndex()!;
  const turned = p.mesh.matrixWorld.determinant() < 0, nm = new THREE.Matrix3().getNormalMatrix(p.mesh.matrixWorld);
  const drawn = p.mesh.geometry.groups.flatMap((g) => Array.from({ length: g.count / 3 }, (_, i) => g.start + i * 3));
  return drawn.map((t) => {
    const c = [0, 1, 2].map((k) => new THREE.Vector3().fromBufferAttribute(pos, index.getX(t + k)).applyMatrix4(p.mesh.matrixWorld));
    const n = new THREE.Vector3().fromBufferAttribute(nor, index.getX(t)).applyMatrix3(nm);
    const way = new THREE.Vector3().subVectors(c[1], c[0]).cross(new THREE.Vector3().subVectors(c[2], c[0])).multiplyScalar(turned ? -1 : 1);
    return { mid: c[0].clone().add(c[1]).add(c[2]).divideScalar(3), way, n };
  });
}

test("a part that lies across the middle is one mesh, and its turned-over half still faces outward", () => {
  const g = slab();
  const c = car(both("bumperF", node("bumperF_l", g, finish("paint")), node("bumperF_r", g, finish("paint"), true)));
  const p = c.part("bumperF"), f = faces(p);
  assert.equal(p.mesh.geometry.groups.length, 1, "one run of faces for one finish, so one draw");
  assert.equal(f.length, 24);
  assert.deepEqual([Math.min(...f.map((x) => x.mid.z)).toFixed(3), Math.max(...f.map((x) => x.mid.z)).toFixed(3)], ["-0.800", "0.800"]);
  for (const x of f) assert.ok(x.way.dot(x.n) > 0, "the face and its light point the same way");
  assert.ok(Math.abs(p.home.z) < 1e-6);
});

test("the right-hand door is the left-hand one seen in a mirror, a rear wheel the front one further back", () => {
  const door = slab(), wheel = slab(1.4);
  door.computeBoundingBox();
  const c = car(node("doorFL", door, finish("paint")), node("doorFR", door, finish("paint"), true), node("wheelFL", wheel, finish("tyre")), node("wheelRR", wheel, finish("tyre"), true, -2.5));
  const [l, r, fl, rr] = ["doorFL", "doorFR", "wheelFL", "wheelRR"].map(c.part);
  assert.equal(l.mesh.geometry, r.mesh.geometry, "they share one shape on the graphics card");
  assert.equal(fl.mesh.geometry, rr.mesh.geometry);
  assert.ok(r.home.distanceTo(new THREE.Vector3(l.home.x, l.home.y, -l.home.z)) < 1e-6);
  assert.ok(rr.home.distanceTo(new THREE.Vector3(fl.home.x - 2.5, fl.home.y, -fl.home.z)) < 1e-6);
  assert.equal(Math.sign(l.out.z), -1);
  assert.equal(Math.sign(r.out.z), 1);
  const a = faces(l), b = faces(r);
  a.forEach((x, i) => {
    assert.ok(b[i].mid.distanceTo(x.mid.clone().setZ(-x.mid.z)) < 1e-5);
    assert.ok(b[i].way.dot(b[i].n) > 0);
  });
});

test("a door that is no mirror image gets a shape of its own", () => {
  const g = slab();
  const c = car(node("doorFL", g, finish("paint")), node("doorFR", slab(1, 0.7), finish("paint")));
  assert.notEqual(c.part("doorFL").mesh.geometry, c.part("doorFR").mesh.geometry);
  const bent = node("doorRR", g, finish("paint"), true);
  bent.rotation.y = 0.2;
  const d = car(node("doorRL", g, finish("paint")), bent);
  assert.notEqual(d.part("doorRL").mesh.geometry, d.part("doorRR").mesh.geometry);
});

test("what nobody can see of the shut car is only drawn once it opens", () => {
  const inside = slab(0.4);
  inside.userData.deep = 1;
  const c = car(both("doorFL", node("a", inside, finish("paint")), node("b", slab(), finish("paint")), node("c", inside, finish("inner"))));
  const p = c.part("doorFL");
  c.open(false);
  assert.equal(faces(p).length, 12);
  assert.ok(faces(p).every((f) => f.mid.x > 0.6), "the outer slab");
  c.open(true);
  assert.equal(faces(p).length, 36);
  assert.equal(p.mesh.geometry.groups.length, 2, "still one draw per finish");
});

test("the floor mirrors the open car without what no mirror under it can show", () => {
  const deep = (x: number, level: number) => { const g = slab(x); g.userData.deep = level; return g; };
  const c = car(both("doorFL", node("a", deep(0.4, 2), finish("paint")), node("b", deep(-0.4, 1), finish("paint")), node("c", slab(), finish("paint")), node("d", deep(0.4, 2), finish("inner"))));
  const p = c.part("doorFL"), seen = () => [...new Set(faces(p).map((f) => (f.mid.x > 0.65 ? "outside" : f.mid.x < 0.05 ? "below" : "within")))].sort();
  c.open(true);
  assert.deepEqual([seen(), faces(p).length], [["below", "outside", "within"], 48]);
  c.below(true);
  assert.deepEqual([seen(), faces(p).length], [["below", "outside"], 24]);
  c.below(false);
  assert.equal(faces(p).length, 48, "and the car itself is whole again");
  c.open(false);
  c.below(true);
  assert.deepEqual(seen(), ["outside"], "the shut car is the same in both");
  c.below(false);
  assert.deepEqual(seen(), ["outside"]);
});

test("the file says which finishes are on a mere sheet, an older file is taken for sheets", () => {
  const c = car(node("doorFL", slab(), finish("paint")), node("doorRL", slab(-1), finish("inner")), node("grille", slab(), finish("rubber", true)));
  assert.deepEqual([c.sheets.get("paint"), c.sheets.get("inner"), c.sheets.get("rubber")], [false, false, true]);
  const older = car(node("doorFL", slab(), finish("paint")), node("grille", slab(), finish("tyre")));
  assert.deepEqual([older.sheets.get("paint"), older.sheets.get("tyre")], [true, false]);
});

test("the outline and the source of light of a right-hand lamp are those of the left one, turned over", () => {
  const g = slab(), lamp = new THREE.BoxGeometry(0.02, 0.02, 0.02).translate(1.1, 0.55, -0.6);
  const rim = new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute([0.7, 0.3, -0.6, 1.3, 0.3, -0.6, 1.3, 0.3, -0.6, 1.3, 0.7, -0.6], 3));
  const lines = ["lampL", "lampR"].map((n) => { const l = new THREE.LineSegments(rim); l.name = n + "_line"; l.scale.z = n === "lampR" ? -1 : 1; return l; });
  const c = car(both("lampL", node("a", g, finish("inner")), node("b", lamp, finish("headGlow"))), both("lampR", node("c", g, finish("inner"), true), node("d", lamp, finish("headGlow"), true)), ...lines);
  const at = (p: Part, x: number, y: number, z: number) => p.mesh.localToWorld(new THREE.Vector3(x, y, z));
  for (const [name, side] of [["lampL", -1], ["lampR", 1]] as const) {
    const p = c.part(name);
    assert.ok(p.source.clone().add(p.home).distanceTo(new THREE.Vector3(1.1, 0.55, 0.6 * side)) < 1e-5, name);
    assert.ok(at(p, p.edges[0], p.edges[1], p.edges[2]).distanceTo(new THREE.Vector3(0.7, 0.3, 0.6 * side)) < 1e-5, name);
  }
});
