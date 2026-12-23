import * as THREE from "three";
import type { GLTF } from "three/addons/loaders/GLTFLoader.js";
import { finishName, makeFinish, type Finishes } from "./car-looks";
import { longLines, openEdges, outlinePiece } from "./outlines";

/**
 * The car: modelled in body parts, one node per part, around an inner frame.
 * Car space: nose +x, up +y, the damaged (camera) side is -z, wheels on y = 0, centre of the length at x = 0.
 * The file holds the parts by name (bonnet, doorFL, lampL ...) and each piece of a part names its finish; this module
 * joins the pieces into one mesh per part with its origin at the part's middle, and says how each part behaves:
 *   - where it goes when the car is taken apart (`out`), and when (`lag`)
 *   - whether it is one of the five damaged parts that are keyed on the claim form
 */

export const CAR_FILE = "/landing/car-sedan.glb";

export type Part = {
  name: string;
  mesh: THREE.Mesh;
  damaged: boolean;
  home: THREE.Vector3;
  /** where it travels when the car comes apart, in metres: straight out, never tipped */
  out: THREE.Vector3;
  /** 0 at the nose, 1 at the tail: the car comes apart from the front to the back */
  lag: number;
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
  /** the two head lamps, left then right */
  lamps: Part[];
  /** every material on the car, with the name of its finish; `inside`: it belongs to the inner frame alone */
  materials: { material: THREE.MeshStandardMaterial; finish: string; inside: boolean }[];
  /** how far the head lamps are turned up, 0..1 (`up` in the options); `rest` dims the light every lamp has at rest, and `tail` the red ones */
  lit(amount: number, rest?: number, tail?: number): void;
  dispose(): void;
};

export type CarOptions = {
  finishes: Finishes;
  /** called once for every material: the scene adds its own light and colours to the surface here. `part` is given for a damaged part only (it has materials of its own) */
  surface(material: THREE.MeshStandardMaterial, finish: string, part: string | null, closed: boolean): void;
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
  ["lamp", [0.34, 0.05, 0.24]],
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
  ["tail", [-0.42, 0.1, 0.14]],
  ["quarter", [-0.16, 0, 0.6]],
  ["bumperR", [-0.64, 0, 0]],
  ["wheel", [0, 0, 0.34]],
  ["under", [0, 0, 0]],
];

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

type Joined = { geometry: THREE.BufferGeometry; finishes: string[]; tinted: boolean; middle: THREE.Vector3 };

/** One mesh out of a part's pieces: joined in the car's space and centred on the part, each piece keeping its finish and its baked shade. */
function join(pieces: THREE.Mesh[]): Joined {
  const v = new THREE.Vector3(), nm = new THREE.Matrix3(), box = new THREE.Box3(), middle = new THREE.Vector3();
  let count = 0, tris = 0;
  for (const p of pieces) { const at = p.geometry.getAttribute("position"); count += at.count; tris += p.geometry.getIndex()?.count ?? at.count; }
  const tinted = pieces.some((p) => p.geometry.hasAttribute("color"));
  const pos = new Float32Array(count * 3), nor = new Float32Array(count * 3), index = new Uint32Array(tris);
  const shade = tinted ? new Float32Array(count * 3).fill(1) : null;
  const geometry = new THREE.BufferGeometry();
  const finishes: string[] = [];
  let vo = 0, io = 0;
  for (const p of pieces) {
    const gp = p.geometry.getAttribute("position"), gn = p.geometry.getAttribute("normal"), gc = p.geometry.getAttribute("color"), gi = p.geometry.getIndex();
    nm.getNormalMatrix(p.matrixWorld);
    for (let i = 0; i < gp.count; i++) {
      const o = (vo + i) * 3;
      v.fromBufferAttribute(gp, i).applyMatrix4(p.matrixWorld); box.expandByPoint(v);
      pos[o] = v.x; pos[o + 1] = v.y; pos[o + 2] = v.z;
      v.fromBufferAttribute(gn, i).applyMatrix3(nm);
      // a normal of no length turns into a black (or blown-out) pixel under the lights: give it one that points up
      if (v.lengthSq() < 1e-12) v.set(0, 1, 0); else v.normalize();
      nor[o] = v.x; nor[o + 1] = v.y; nor[o + 2] = v.z;
      if (shade && gc) { shade[o] = gc.getX(i); shade[o + 1] = gc.getY(i); shade[o + 2] = gc.getZ(i); }
    }
    const n = gi ? gi.count : gp.count;
    for (let i = 0; i < n; i++) index[io + i] = (gi ? gi.getX(i) : i) + vo;
    geometry.addGroup(io, n, finishes.length);
    finishes.push((p.material as THREE.Material).name);
    vo += gp.count; io += n;
    p.geometry.dispose();
  }
  box.getCenter(middle);
  for (let i = 0; i < count; i++) { pos[i * 3] -= middle.x; pos[i * 3 + 1] -= middle.y; pos[i * 3 + 2] -= middle.z; }
  geometry.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  geometry.setAttribute("normal", new THREE.BufferAttribute(nor, 3));
  if (shade) geometry.setAttribute("color", new THREE.BufferAttribute(shade, 3));
  geometry.setIndex(new THREE.BufferAttribute(index, 1));
  return { geometry, finishes, tinted, middle };
}

/** Fills a hole of three or four points; its face looks the way the points around it do. */
function fill(geometry: THREE.BufferGeometry, holes: number[][], group: number) {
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
  geometry.addGroup(index.count, add.length, group);
  geometry.setIndex(new THREE.BufferAttribute(all, 1));
}

/** The middle of one piece of a part, in the part's own space. */
function middleOf(j: Joined, finish: string): THREE.Vector3 | null {
  const g = j.geometry.groups[j.finishes.indexOf(finish)];
  if (!g) return null;
  const pos = j.geometry.getAttribute("position"), index = j.geometry.getIndex()!;
  const mid = new THREE.Vector3(), v = new THREE.Vector3();
  for (let i = 0; i < g.count; i++) mid.add(v.fromBufferAttribute(pos, index.getX(g.start + i)));
  return mid.divideScalar(Math.max(1, g.count));
}

export function buildCar(gltf: GLTF, { finishes, surface, up = {}, mend = false }: CarOptions): Car {
  const group = new THREE.Group();
  const parts: Part[] = [];
  const geometries: THREE.BufferGeometry[] = [];
  const made = new Map<string, Car["materials"][number]>();
  const scans: THREE.MeshStandardMaterial[] = [];
  let frame: THREE.Object3D | null = null;
  let frameFits = false;
  gltf.scene.updateMatrixWorld(true);
  const nodes = [...gltf.scene.children];
  // outlines that came with the model, one node per part ("<part>_line")
  const drawn = new Map<string, THREE.LineSegments>();
  gltf.scene.traverse((o) => { if (o.name.endsWith("_line") && (o as THREE.LineSegments).geometry) drawn.set(o.name.slice(0, -5), o as THREE.LineSegments); });
  // a file whose panels have an inside face of their own is made of closed shells: nobody ever sees the back of a face
  let closed = false;
  gltf.scene.traverse((o) => { const m = (o as THREE.Mesh).material as THREE.Material | undefined; if (m && !Array.isArray(m) && m.name === "inner") closed = true; });

  const material = (piece: string, part: string | null, tinted: boolean, inside: boolean) => {
    const finish = finishName(piece, finishes);
    const key = `${finish}|${part ?? ""}|${tinted ? 1 : 0}|${inside ? 1 : 0}`;
    let e = made.get(key);
    if (!e) {
      e = { material: makeFinish(finishes[finish]), finish, inside };
      e.material.vertexColors = tinted;
      surface(e.material, finish, part, closed);
      made.set(key, e);
    }
    return e.material;
  };
  const meshOf = (name: string, pieces: THREE.Mesh[], own: string | null) => {
    const j = join(pieces);
    geometries.push(j.geometry);
    const mesh = new THREE.Mesh(j.geometry, j.finishes.map((f) => material(f, own, j.tinted, name === "frame")));
    mesh.name = name;
    mesh.position.copy(j.middle);
    group.add(mesh);
    return { mesh, joined: j };
  };
  /** the part's outline in its own space: from the model where it has one, otherwise the open edge of the panel */
  const edgesOf = (name: string, j: Joined): Float32Array => {
    const line = drawn.get(name);
    if (line) {
      const at = line.geometry.getAttribute("position"), index = line.geometry.getIndex();
      const out = new Float32Array((index ? index.count : at.count) * 3);
      const v = new THREE.Vector3();
      for (let i = 0; i < out.length / 3; i++) v.fromBufferAttribute(at, index ? index.getX(i) : i).applyMatrix4(line.matrixWorld).sub(j.middle).toArray(out, i * 3);
      line.geometry.dispose();
      return longLines(out);
    }
    const piece = outlinePiece(name);
    const g = piece ? j.finishes.indexOf(piece) : -1;
    if (g < 0) return new Float32Array(0);
    const { start, count } = j.geometry.groups[g];
    const holes: number[][] = [];
    const edges = openEdges(j.geometry.getAttribute("position").array, j.geometry.getIndex()!.array, start, count, undefined, holes);
    if (mend && holes.length) fill(j.geometry, holes, g);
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
        frame = meshOf(name, pieces, null).mesh;
        frameFits = true;
      } else {
        // an older frame with a photographed skin: its shape is kept, its skin is only a little of the colour
        frame = node;
        group.add(node);
        for (const p of pieces) { geometries.push(p.geometry); scans.push(p.material as THREE.MeshStandardMaterial); }
      }
      frame.visible = false;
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
      phase: (k++ * 2.399) % (Math.PI * 2),
      edges: edgesOf(name, joined),
      source: middleOf(joined, "headGlow") ?? new THREE.Vector3(),
    });
  }
  // the order the parts leave in: by where they sit along the car
  const xs = parts.map((p) => p.home.x);
  const front = Math.max(...xs), back = Math.min(...xs);
  for (const p of parts) p.lag = (front - p.home.x) / Math.max(1e-6, front - back);

  const byName = (names: readonly string[]) => names.map((n) => parts.find((p) => p.name === n)).filter((p): p is Part => !!p);
  const materials = [...made.values()];
  const lit = materials.filter((m) => finishes[m.finish].emissiveIntensity).map((m) => ({ m: m.material, rest: m.material.emissiveIntensity, red: m.finish.startsWith("tail"), more: (up[m.finish] ?? 1) - 1 }));
  return {
    group, parts, frame, frameFits, materials,
    damaged: byName(DAMAGED),
    lamps: byName(["lampL", "lampR"]),
    lit(amount, rest = 1, tail = 1) { for (const l of lit) l.m.emissiveIntensity = l.rest * rest * (l.red ? tail : 1 + amount * l.more); },
    dispose() {
      for (const g of geometries) g.dispose();
      for (const m of materials) m.material.dispose();
      for (const m of scans) { for (const t of [m.map, m.normalMap, m.roughnessMap, m.metalnessMap, m.emissiveMap]) t?.dispose(); m.dispose(); }
    },
  };
}
