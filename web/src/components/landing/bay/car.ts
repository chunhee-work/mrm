import * as THREE from "three";
import type { GLTF } from "three/addons/loaders/GLTFLoader.js";
import { finishName, makeFinish, type Finishes } from "./car-looks";
import { longLines, openEdges, outlinePiece } from "./outlines";

/**
 * The car: modelled in body parts, one node per part, around an inner frame.
 * Car space: nose +x, up +y, the damaged (camera) side is -z, wheels on y = 0, centre of the length at x = 0.
 * The file holds the parts by name (bonnet, doorFL, lampL ...) and each piece of a part names its finish; this module
 * joins the pieces into one mesh per part with its origin at the part's middle, and says how each part behaves:
 *   - where it goes when the car is taken apart (`out`), and when (`lag`: 0 with the first, 1 with the last)
 *   - whether it is one of the five damaged parts that are keyed on the claim form
 * The car is the same on both sides, so the file has one side of it: a right-hand part is the left-hand one turned over
 * by its node, and so is the other half of a part that lies across the middle. The rear wheels are the front ones, moved.
 */

/** the car, and the same car with a third of the faces for a phone */
export const CAR_FILE = "/landing/car-sedan.glb";
export const CAR_FILE_SMALL = "/landing/car-sedan-small.glb";

export type Part = {
  name: string;
  mesh: THREE.Mesh;
  damaged: boolean;
  home: THREE.Vector3;
  /** where it travels when the car comes apart, in metres: straight out, never tipped */
  out: THREE.Vector3;
  /** 0 at the nose, 1 at the tail: the car comes apart from the front to the back */
  lag: number;
  /** the share of their way its neighbours are out before it sets off itself (see `apartAt`) */
  wait: number;
  /** its own slow rhythm, so floating parts do not move as one block */
  phase: number;
  /** the part's outline, as pairs of points in the part's own space */
  edges: Float32Array;
  /** a head lamp's source of light, in the part's own space */
  source: THREE.Vector3;
};

export type Car = {
  group: THREE.Group;
  parts: Part[];
  /** in the order of the rows on the claim form, top to bottom */
  damaged: Part[];
  frame: THREE.Object3D | null;
  /** the frame of this file is built to stand inside the closed car (an older one is a little too large for that) */
  frameFits: boolean;
  /** what shows of it through the windows of the closed car is marked in the file: it is drawn all the time */
  cabin: boolean;
  /** the two head lamps, left then right */
  lamps: Part[];
  /** every material on the car, with the name of its finish; `inside`: it belongs to the inner frame alone */
  materials: { material: THREE.MeshStandardMaterial; finish: string; inside: boolean }[];
  /** how far the head lamps are turned up, 0..1 (`up` in the options); `rest` dims the light every lamp has at rest, and `tail` the red ones */
  lit(amount: number, rest?: number, tail?: number): void;
  /** while the car is shut nobody can see the inner sides of its parts, and they are not drawn */
  open(yes: boolean): void;
  /** what is drawn next is the car in the floor's mirror: of the open car only what a mirror under it can show */
  below(yes: boolean): void;
  dispose(): void;
};

export type CarOptions = {
  finishes: Finishes;
  /** called once for every material: the scene adds its own light and colours to the surface here. `part` is given for a damaged part only (it has materials of its own). `sheet`: some of what has this finish has no other side, so its back can be seen */
  surface(material: THREE.MeshStandardMaterial, finish: string, part: string | null, sheet: boolean): void;
  /** how many times brighter than at rest a lamp's finish is when it is turned up */
  up?: Record<string, number>;
  /** close the pinholes an older file has in its panels */
  mend?: boolean;
};

// The five parts the story follows, top row of the form first.
export const DAMAGED = ["bonnet", "lampL", "grille", "fenderL", "bumperF"] as const;

type V3 = [number, number, number];
// [along the car, up, away from the centre line]: the third number is mirrored for the right-hand part
const OUT: [string, V3][] = [
  ["bumperF", [0.62, 0, 0]],
  ["grille", [0.4, 0, 0]],
  ["lamp", [0.34, 0.14, 0.24]],
  ["bonnet", [0.1, 0.58, 0]],
  ["fender", [0.12, 0, 0.6]],
  ["doorF", [0.05, 0, 0.78]],
  ["doorR", [-0.05, 0, 0.78]],
  ["glassF", [0.05, 0.12, 0.86]],
  ["glassR", [-0.05, 0.12, 0.86]],
  ["mirror", [0.08, 0.08, 1.0]],
  ["sill", [0, 0, 0.45]],
  ["rail", [0, 0.3, 0.28]],
  ["windscreen", [0.22, 0.44, 0]],
  ["roof", [0, 0.74, 0]],
  ["rearGlass", [-0.2, 0.46, 0]],
  ["tailgate", [-0.5, 0.3, 0]],
  ["tail", [-0.42, 0.02, 0.28]],
  ["quarter", [-0.16, 0, 0.6]],
  ["bumperR", [-0.64, 0, 0]],
  ["wheelRR", [0, 0, 0.1]], // further out it stands behind the open door on that side, and looks like a tyre on the back seat
  ["wheel", [0, 0, 0.34]],
  ["under", [0, 0, 0]],
];

/** the finishes that show their back when the car is apart, in a file whose panels have no inside of their own */
const SHEETS = ["paint", "glass", "gloss", "satin", "alloy", "darkChrome", "chrome", "mesh"];

/** -1 for a left-hand part (the camera side), 1 for a right-hand one, 0 on the centre line */
const sideOf = (name: string) => (/L$/.test(name) ? -1 : /R$/.test(name) && name !== "bumperR" ? 1 : 0);

/**
 * Every point of a mesh must face somewhere. A model leaves a few that do not (a sliver of a face, two sheets back to
 * back whose directions cancel), and on a graphics card "no direction" becomes "not a number" over every face that
 * touches the point. Such a point takes the direction of a face it belongs to. Returns how many were mended.
 */
export function soundNormals(geometry: THREE.BufferGeometry): number {
  const pos = geometry.getAttribute("position"), nor = geometry.getAttribute("normal");
  if (!pos || !nor) return 0;
  const lost: number[] = [];
  for (let i = 0; i < nor.count; i++) {
    const l = Math.hypot(nor.getX(i), nor.getY(i), nor.getZ(i));
    if (!(l > 0.5 && l < 2)) lost.push(i); // also catches NaN
  }
  if (!lost.length) return 0;
  const want = new Set(lost), found = new Map<number, THREE.Vector3>();
  const index = geometry.getIndex();
  const count = index ? index.count : pos.count;
  const at = (t: number) => (index ? index.getX(t) : t);
  const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3();
  for (let t = 0; t + 2 < count && found.size < want.size; t += 3) {
    const i = at(t), j = at(t + 1), q = at(t + 2);
    if (!want.has(i) && !want.has(j) && !want.has(q)) continue;
    a.fromBufferAttribute(pos, i); b.fromBufferAttribute(pos, j).sub(a); c.fromBufferAttribute(pos, q).sub(a);
    b.cross(c);
    const l = b.length();
    if (!(l > 1e-12)) continue;
    b.divideScalar(l);
    for (const w of [i, j, q]) if (want.has(w) && !found.has(w)) found.set(w, b.clone());
  }
  for (const i of lost) { const n = found.get(i); if (n) nor.setXYZ(i, n.x, n.y, n.z); else nor.setXYZ(i, 0, 1, 0); }
  nor.needsUpdate = true;
  return lost.length;
}

type Run = { start: number; count: number; materialIndex: number };
type Joined = {
  geometry: THREE.BufferGeometry;
  /** one run of faces per finish */
  finishes: string[];
  tinted: boolean;
  middle: THREE.Vector3;
  /** what is drawn of it while the car is open, what of that shows on the shut car, and what of the open car the floor mirrors */
  open: Run[]; shut: Run[]; floor: Run[];
};

/** The three numbers of every point of an attribute; a small file keeps them as whole numbers. */
function numbers(at: THREE.BufferAttribute | THREE.InterleavedBufferAttribute): Float32Array {
  const n = at.count, out = new Float32Array(n * 3), a = at.array;
  const whole = at.normalized ? (a instanceof Int8Array ? 127 : a instanceof Uint8Array ? 255 : a instanceof Int16Array ? 32767 : a instanceof Uint16Array ? 65535 : 0) : 1;
  if (whole && (at as THREE.BufferAttribute).isBufferAttribute && at.itemSize === 3) for (let i = 0; i < n * 3; i++) out[i] = a[i] / whole;
  else for (let i = 0; i < n; i++) { out[i * 3] = at.getX(i); out[i * 3 + 1] = at.getY(i); out[i * 3 + 2] = at.getZ(i); }
  return out;
}

/**
 * One mesh out of a part's pieces: joined in the car's space and centred on the part, one run of faces per finish, every
 * point with its baked shade. A piece whose node turns it over (the other half of a part) has its faces turned back.
 * Of each finish the pieces that only show on the open car (`deep` in the file) come last, so that they can be left out;
 * the very last are those that are never seen in the floor either (`deep: 2`).
 */
function join(pieces: THREE.Mesh[]): Joined {
  const finishes = [...new Set(pieces.map((p) => (p.material as THREE.Material).name))];
  const deep = (p: THREE.Mesh) => Number(p.geometry.userData.deep ?? 0);
  const order = pieces.map((p) => ({ p, f: finishes.indexOf((p.material as THREE.Material).name) })).sort((a, b) => a.f - b.f || deep(a.p) - deep(b.p));
  let count = 0, corners = 0;
  for (const p of pieces) { const at = p.geometry.getAttribute("position"); count += at.count; corners += p.geometry.getIndex()?.count ?? at.count; }
  const tinted = pieces.some((p) => p.geometry.hasAttribute("color"));
  const pos = new Float32Array(count * 3), nor = new Int16Array(count * 4), index = count > 65535 ? new Uint32Array(corners) : new Uint16Array(corners);
  const shade = tinted ? new Uint8Array(count * 4).fill(255) : null;
  const open: Run[] = [], shut: Run[] = [], floor: Run[] = [];
  const nm = new THREE.Matrix3(), low = [Infinity, Infinity, Infinity], high = [-Infinity, -Infinity, -Infinity];
  let vo = 0, io = 0;
  for (const { p, f } of order) {
    const g = p.geometry, n = g.getAttribute("position").count, gi = g.getIndex(), gc = g.getAttribute("color");
    const at = numbers(g.getAttribute("position")), to = numbers(g.getAttribute("normal")), tint = shade && gc ? numbers(gc) : null;
    const m = p.matrixWorld.elements, d = nm.getNormalMatrix(p.matrixWorld).elements, over = p.matrixWorld.determinant() < 0;
    for (let i = 0; i < n; i++) {
      const o = (vo + i) * 3, q = (vo + i) * 4, x = at[i * 3], y = at[i * 3 + 1], z = at[i * 3 + 2], u = to[i * 3], v = to[i * 3 + 1], w = to[i * 3 + 2];
      for (let k = 0; k < 3; k++) {
        const c = m[k] * x + m[k + 4] * y + m[k + 8] * z + m[k + 12];
        pos[o + k] = c;
        if (c < low[k]) low[k] = c;
        if (c > high[k]) high[k] = c;
      }
      let a = d[0] * u + d[3] * v + d[6] * w, b = d[1] * u + d[4] * v + d[7] * w, c = d[2] * u + d[5] * v + d[8] * w;
      const l = Math.hypot(a, b, c);
      // a normal of no length turns into a black (or blown-out) pixel under the lights: give it one that points up
      if (!(l > 1e-6)) { a = 0; b = 1; c = 0; } else { a /= l; b /= l; c /= l; }
      nor[q] = Math.round(a * 32767); nor[q + 1] = Math.round(b * 32767); nor[q + 2] = Math.round(c * 32767);
      if (shade && tint) for (let k = 0; k < 3; k++) shade[q + k] = Math.round(tint[i * 3 + k] * 255);
    }
    const c = gi ? gi.count : n;
    for (let i = 0; i < c; i += 3) for (let k = 0; k < 3; k++) { const j = i + (over && k ? 3 - k : k); index[io + i + k] = (gi ? gi.array[j] : j) + vo; }
    const last = open[open.length - 1];
    if (last?.materialIndex === f) last.count += c; else { open.push({ start: io, count: c, materialIndex: f }); for (const l of [shut, floor]) l.push({ start: io, count: 0, materialIndex: f }); }
    if (deep(p) < 1) shut[shut.length - 1].count += c;
    if (deep(p) < 2) floor[floor.length - 1].count += c;
    vo += n; io += c;
  }
  const middle = new THREE.Vector3(...low).add(new THREE.Vector3(...high)).multiplyScalar(0.5);
  for (let i = 0; i < count; i++) { pos[i * 3] -= middle.x; pos[i * 3 + 1] -= middle.y; pos[i * 3 + 2] -= middle.z; }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  geometry.setAttribute("normal", new THREE.BufferAttribute(nor, 4, true));
  if (shade) geometry.setAttribute("color", new THREE.BufferAttribute(shade, 4, true));
  geometry.setIndex(new THREE.BufferAttribute(index, 1));
  geometry.groups = open;
  return { geometry, finishes, tinted, middle, open, shut: shut.filter((r) => r.count), floor: floor.filter((r) => r.count) };
}

/** Fills a hole of three or four points; its face looks the way the points around it do. */
function fill({ geometry, open, shut, floor }: Joined, holes: number[][], group: number) {
  const pos = geometry.getAttribute("position"), nor = geometry.getAttribute("normal"), index = geometry.getIndex()!;
  const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3(), n = new THREE.Vector3();
  const add: number[] = [];
  for (const h of holes) for (let k = 1; k + 1 < h.length; k++) {
    const [i, j, l] = [h[0], h[k], h[k + 1]];
    a.fromBufferAttribute(pos, i); b.fromBufferAttribute(pos, j).sub(a); c.fromBufferAttribute(pos, l).sub(a);
    n.fromBufferAttribute(nor, i).add(a.fromBufferAttribute(nor, j)).add(a.fromBufferAttribute(nor, l));
    if (b.cross(c).dot(n) >= 0) add.push(i, j, l); else add.push(i, l, j);
  }
  const all = new Uint32Array(index.count + add.length);
  all.set(index.array); all.set(add, index.count);
  const run = { start: index.count, count: add.length, materialIndex: group };
  open.push(run); shut.push(run); floor.push(run);
  geometry.setIndex(new THREE.BufferAttribute(all, 1));
}

/** The middle of one piece of a part, in the part's own space. */
function middleOf(j: Joined, finish: string): THREE.Vector3 | null {
  const g = j.open[j.finishes.indexOf(finish)];
  if (!g) return null;
  const pos = j.geometry.getAttribute("position"), index = j.geometry.getIndex()!;
  const mid = new THREE.Vector3(), v = new THREE.Vector3();
  for (let i = 0; i < g.count; i++) mid.add(v.fromBufferAttribute(pos, index.getX(g.start + i)));
  return mid.divideScalar(Math.max(1, g.count));
}

/** How one of two like-built things stands to the other when it is only moved, or moved and turned over sideways; null when there is more to it. */
function twinOf(pieces: THREE.Mesh[], like: { geometry: THREE.BufferGeometry; world: THREE.Matrix4 }[]): THREE.Matrix4 | null {
  if (like.length !== pieces.length || !like.every((l, i) => l.geometry === pieces[i].geometry)) return null;
  const way = like[0].world.clone().invert().premultiply(pieces[0].matrixWorld), m = way.elements, at = new THREE.Matrix4();
  const only = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, Math.sign(m[10]), 0, m[12], m[13], m[14], 1];
  if (!only.every((x, i) => Math.abs(x - m[i]) < 1e-5)) return null;
  return like.every((l, i) => at.multiplyMatrices(way, l.world).elements.every((x, k) => Math.abs(x - pieces[i].matrixWorld.elements[k]) < 1e-5)) ? way : null;
}

export function buildCar(gltf: GLTF, { finishes, surface, up = {}, mend = false }: CarOptions): Car {
  const group = new THREE.Group();
  const parts: Part[] = [];
  const all: Joined[] = [];
  const like: { was: { geometry: THREE.BufferGeometry; world: THREE.Matrix4 }[]; joined: Joined }[] = [];
  const made = new Map<string, Car["materials"][number]>();
  const scans: THREE.MeshStandardMaterial[] = [];
  const old: THREE.BufferGeometry[] = [];
  let frame: THREE.Object3D | null = null;
  let frameFits = false, cabin = false;
  let apart = true;
  gltf.scene.updateMatrixWorld(true);
  const nodes = [...gltf.scene.children];
  // outlines that came with the model, one node per part ("<part>_line")
  const drawn = new Map<string, THREE.LineSegments>();
  // a file whose panels have an inside face of their own is made of closed shells, and it says itself which finishes are on a mere sheet
  let closed = false;
  const sheets = new Set<string>();
  gltf.scene.traverse((o) => {
    if (o.name.endsWith("_line") && (o as THREE.LineSegments).geometry) { drawn.set(o.name.slice(0, -5), o as THREE.LineSegments); return; }
    const m = (o as THREE.Mesh).material as THREE.Material | undefined;
    if (!m || Array.isArray(m)) return;
    if (m.name === "inner") closed = true;
    if (m.side === THREE.DoubleSide) sheets.add(m.name);
  });

  const material = (piece: string, part: string | null, tinted: boolean, inside: boolean) => {
    const finish = finishName(piece, finishes);
    const key = `${finish}|${part ?? ""}|${tinted ? 1 : 0}|${inside ? 1 : 0}`;
    let e = made.get(key);
    if (!e) {
      e = { material: makeFinish(finishes[finish]), finish, inside };
      e.material.vertexColors = tinted;
      surface(e.material, finish, part, closed ? sheets.has(piece) : SHEETS.includes(finish));
      made.set(key, e);
    }
    return e.material;
  };
  const meshOf = (name: string, pieces: THREE.Mesh[], own: string | null) => {
    // the right-hand door is the left-hand one seen in a mirror, a rear wheel is a front one further back: they share one shape
    let j: Joined | null = null, way: THREE.Matrix4 | null = null;
    for (const l of like) if ((way = twinOf(pieces, l.was))) { j = l.joined; break; }
    if (!j) {
      const was = pieces.map((p) => ({ geometry: p.geometry, world: p.matrixWorld.clone() }));
      j = join(pieces);
      like.push({ was, joined: j });
      all.push(j);
    }
    const mesh = new THREE.Mesh(j.geometry, j.finishes.map((f) => material(f, own, j.tinted, name === "frame")));
    mesh.name = name;
    mesh.position.copy(j.middle);
    if (way) { mesh.position.applyMatrix4(way); mesh.scale.z = Math.sign(way.elements[10]); }
    group.add(mesh);
    return { mesh, joined: j };
  };
  /** the part's outline in its own space: from the model where it has one, otherwise the open edge of the panel */
  const edgesOf = (name: string, mesh: THREE.Mesh, j: Joined): Float32Array => {
    const line = drawn.get(name);
    if (line) {
      const at = line.geometry.getAttribute("position"), index = line.geometry.getIndex();
      const out = new Float32Array((index ? index.count : at.count) * 3);
      const v = new THREE.Vector3();
      for (let i = 0; i < out.length / 3; i++) v.fromBufferAttribute(at, index ? index.getX(i) : i).applyMatrix4(line.matrixWorld).sub(mesh.position).multiply(mesh.scale).toArray(out, i * 3);
      return longLines(out);
    }
    const piece = drawn.size ? null : outlinePiece(name);
    const g = piece ? j.finishes.indexOf(piece) : -1;
    if (g < 0) return new Float32Array(0);
    const { start, count } = j.open[g];
    const holes: number[][] = [];
    const edges = openEdges(j.geometry.getAttribute("position").array, j.geometry.getIndex()!.array, start, count, undefined, holes);
    if (mend && holes.length) fill(j, holes, g);
    return edges;
  };

  let k = 0;
  for (const node of nodes) {
    const name = node.name;
    const pieces: THREE.Mesh[] = [];
    node.traverse((o) => { if ((o as THREE.Mesh).isMesh) pieces.push(o as THREE.Mesh); });
    if (!pieces.length || name.endsWith("_line")) continue;
    if (name === "frame") {
      if (pieces.every((p) => !(p.material as THREE.MeshStandardMaterial).map)) {
        // the body-in-white, engine and seats, in the look's own finishes
        const inside = meshOf(name, pieces, null);
        frame = inside.mesh;
        frameFits = true;
        cabin = pieces.some((p) => p.geometry.userData.deep) && inside.joined.shut.length > 0;
      } else {
        // an older frame with a photographed skin: its shape is kept, its skin is only a little of the colour
        frame = node;
        group.add(node);
        for (const p of pieces) { old.push(p.geometry); scans.push(p.material as THREE.MeshStandardMaterial); }
      }
      frame.visible = cabin;
      continue;
    }
    const damaged = (DAMAGED as readonly string[]).includes(name);
    const { mesh, joined } = meshOf(name, pieces, damaged ? name : null);
    const o = OUT.find(([prefix]) => name.startsWith(prefix))?.[1] ?? [0, 0, 0];
    parts.push({
      name, mesh, damaged,
      home: mesh.position.clone(),
      out: new THREE.Vector3(o[0], o[1], o[2] * sideOf(name)),
      lag: 0,
      wait: name.startsWith("lamp") ? 0.2 : 0, // the bumper reaches round the head lamp: together they would cut through each other
      phase: (k++ * 2.399) % (Math.PI * 2),
      edges: edgesOf(name, mesh, joined),
      source: (middleOf(joined, "headGlow") ?? new THREE.Vector3()).multiply(mesh.scale),
    });
  }
  // the order the parts leave in: by where they sit along the car
  const xs = parts.map((p) => p.home.x);
  const front = Math.max(...xs), back = Math.min(...xs);
  for (const p of parts) p.lag = (front - p.home.x) / Math.max(1e-6, front - back);
  // a tail lamp sits in the corner of the boot lid: it sets off just before the lid and goes in just after it. No sooner than it
  // has to, or it hangs in the air alone behind a boot that is still shut
  for (const p of parts) if (/^tail[LR]$/.test(p.name)) p.lag = 0.6;

  const byName = (names: readonly string[]) => names.map((n) => parts.find((p) => p.name === n)).filter((p): p is Part => !!p);
  const materials = [...made.values()];
  const lit = materials.filter((m) => finishes[m.finish].emissiveIntensity).map((m) => ({ m: m.material, rest: m.material.emissiveIntensity, red: m.finish.startsWith("tail"), more: (up[m.finish] ?? 1) - 1 }));
  return {
    group, parts, frame, frameFits, cabin, materials,
    damaged: byName(DAMAGED),
    lamps: byName(["lampL", "lampR"]),
    lit(amount, rest = 1, tail = 1) { for (const l of lit) l.m.emissiveIntensity = l.rest * rest * (l.red ? tail : 1 + amount * l.more); },
    open(yes) { apart = yes; for (const j of all) j.geometry.groups = yes ? j.open : j.shut; },
    below(yes) { if (apart) for (const j of all) j.geometry.groups = yes ? j.floor : j.open; },
    dispose() {
      for (const j of all) j.geometry.dispose();
      for (const g of old) g.dispose();
      for (const m of materials) m.material.dispose();
      for (const m of scans) { for (const t of [m.map, m.normalMap, m.roughnessMap, m.metalnessMap, m.emissiveMap]) t?.dispose(); m.dispose(); }
    },
  };
}
