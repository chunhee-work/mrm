import * as THREE from "three";
import { SVGLoader } from "three/addons/loaders/SVGLoader.js";
import { WORDMARK as W } from "../../brand-data";
import type { Look } from "./looks";
import { clamp01, smooth } from "./math";

/**
 * The logo as an object in the room: the wordmark's own outlines, given a thickness and a bevelled edge, in plain white. Its first "o" is either a plain ring the ball sits in, like a lens in its mount, or nothing at all:
 * then the ball itself is the "o", as the mascot's face is in the flat logo.
 * One unit of the group is one unit of the drawing (the word is `width` wide); the origin is the middle of its box,
 * and the front of the letters is the plane z = 0.
 */
export type Logo3D = {
  group: THREE.Group;
  /** the middle of the first "o", in the group's own space: where the ball comes to rest */
  o: THREE.Vector3;
  /** how big the ball is in there, in the drawing's units */
  ballRadius: number;
  width: number;
  /** from the middle of the word to the top of its tallest letters, in the drawing's units */
  rise: number;
  /** k 0..1: the letters stand up out of the dark one after another, left to right */
  set(k: number): void;
  dispose(): void;
};

// thin enough that the word reads as the flat logo with an edge to it, not as a row of blocks
const DEPTH = 70;
const BEVEL = 11;
/** the ring's hole, and the ball in it */
const O_INNER = 172;
const O_BALL = 160;

export function buildLogo(opts: { ring: boolean; look: Look["logo"]; env: THREE.Texture }): Logo3D {
  const group = new THREE.Group();
  const [, vy, , vh] = W.viewBox.split(" ").map(Number);
  const cx = W.width / 2;
  const cy = -(vy + vh / 2); // the drawing is y up, its box is written y down

  const data = new SVGLoader().parse(`<svg xmlns="http://www.w3.org/2000/svg"><path d="${W.letters}"/></svg>`);
  const shapes = data.paths.flatMap((p) => SVGLoader.createShapes(p));
  // one outline is one stroke of a letter; outlines that share a column are one letter (the stem of an i and its dot)
  const spans = shapes.map((shape) => {
    const box = new THREE.Box2().setFromPoints(shape.getPoints(6));
    return { shape, x0: box.min.x, x1: box.max.x };
  }).sort((a, b) => a.x0 - b.x0);
  const letters: { shapes: THREE.Shape[]; x0: number; x1: number }[] = [];
  for (const s of spans) {
    const last = letters[letters.length - 1];
    if (last && s.x0 < last.x1 - 4) { last.shapes.push(s.shape); last.x1 = Math.max(last.x1, s.x1); }
    else letters.push({ shapes: [s.shape], x0: s.x0, x1: s.x1 });
  }

  // white first of all: most of its brightness is its own, the room only gives its edges their shape
  const { color, roughness, coat, lift } = opts.look;
  const material = new THREE.MeshPhysicalMaterial({ color, roughness, metalness: 0, clearcoat: coat, clearcoatRoughness: 0.3, emissive: color, emissiveIntensity: lift, envMap: opts.env, envMapIntensity: opts.look.env, transparent: true });
  const disposables: { dispose(): void }[] = [material];
  if (opts.ring) {
    const ring = new THREE.Shape().absarc(W.o.cx, W.o.cy, W.o.r, 0, Math.PI * 2, false);
    ring.holes.push(new THREE.Path().absarc(W.o.cx, W.o.cy, O_INNER, 0, Math.PI * 2, true));
    letters.push({ shapes: [ring], x0: W.o.cx - W.o.r, x1: W.o.cx + W.o.r });
    letters.sort((a, b) => a.x0 - b.x0);
  }

  // every letter has the same finish, but comes out of the dark in its own time
  const skins = letters.map(() => { const m = material.clone(); disposables.push(m); return m; });
  // half faded in, a letter would show its own sides through its face: an unseen copy goes first and keeps only what is in front
  const front = new THREE.MeshBasicMaterial({ colorWrite: false });
  disposables.push(front);
  const pivots = letters.map((l, i) => {
    const geo = new THREE.ExtrudeGeometry(l.shapes, { depth: DEPTH - BEVEL * 2, bevelEnabled: true, bevelThickness: BEVEL, bevelSize: BEVEL, bevelOffset: -BEVEL, bevelSegments: 3, curveSegments: 14 });
    disposables.push(geo);
    const mid = (l.x0 + l.x1) / 2;
    // each letter turns about the foot of its own column, on the baseline
    geo.translate(-mid, 0, -(DEPTH - BEVEL));
    const pivot = new THREE.Group();
    pivot.position.set(mid - cx, -cy, 0);
    const first = new THREE.Mesh(geo, front);
    first.renderOrder = 2;
    pivot.add(first, new THREE.Mesh(geo, skins[i]));
    group.add(pivot);
    return pivot;
  });

  const n = pivots.length;
  function set(k: number) {
    group.visible = k > 0.001;
    if (!group.visible) return;
    for (let i = 0; i < n; i++) {
      const e = smooth(clamp01((k * (1 + 0.55) - (i / (n - 1)) * 0.55) / 1));
      const p = pivots[i];
      const seen = smooth(clamp01((e - 0.12) / 0.6));
      p.visible = seen > 0.002;
      skins[i].opacity = seen;
      p.children[0].visible = seen < 0.999;
      // leaning back; then up on its feet
      p.rotation.x = -(1 - e) * 0.9;
      p.position.y = -cy - (1 - e) * 70;
    }
  }
  set(0);

  return {
    group,
    o: new THREE.Vector3(W.o.cx - cx, W.o.cy - cy, -DEPTH / 2),
    // on its own the ball is as big as the "o" it stands for
    ballRadius: opts.ring ? O_BALL : W.o.r,
    width: W.width,
    rise: vh / 2,
    set,
    dispose() { for (const d of disposables) d.dispose(); },
  };
}
