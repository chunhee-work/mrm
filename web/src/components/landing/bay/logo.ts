import * as THREE from "three";
import { SVGLoader } from "three/addons/loaders/SVGLoader.js";
import { WORDMARK as W } from "../../brand-data";
import type { Look } from "./looks";
import { CAPPED } from "./hdr";
import { clamp01, smooth } from "./math";

/**
 * The logo as an object in the room: the wordmark's own outlines in plain white, given a little thickness. The face of a letter
 * is a drawing of it (see faces()), so its edge is as smooth as the page's own text; behind it stands a thin body, a hair
 * smaller all round, that shows while the letters swing up into place and is out of sight once they stand. Its first "o" is either a plain ring the ball sits in, like a lens in its mount, or nothing at all:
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

// The word stands high above the middle of the picture and is seen a little from below: a thick letter shows its underside, in the
// same white, and the dot of an "i" is then taller than it is wide. So it is thin, and its body keeps back behind the face.
const DEPTH = 26;
const BEVEL = 5;
/** how much smaller than the face the body is, all round */
const BACK = 5;
/** the drawing of the faces: how many dots across, and how much room is round the word in it, in the drawing's units */
const DRAWN = 2048, ROOM = 60;
/** how bright a face is: with this the white comes out of the picture's tone curve as the page's white */
const WHITE = 1.62;
/** the ring's hole, and the ball in it */
const O_INNER = 172;
const O_BALL = 160;

/**
 * The whole word, drawn once by the browser the way it draws text, for the letters' faces to take their edges from. How much of
 * a dot is covered is squared where it is read: the picture's tone curve lifts half-covered dots, and the edge would come out fat.
 */
function faces(cy: number): THREE.CanvasTexture {
  const canvas = document.createElement("canvas");
  const k = DRAWN / (W.width + ROOM * 2);
  canvas.width = DRAWN; canvas.height = Math.ceil((W.height + ROOM * 2) * k);
  const g = canvas.getContext("2d", { willReadFrequently: true })!;
  g.fillStyle = "#000"; g.fillRect(0, 0, canvas.width, canvas.height);
  g.setTransform(k, 0, 0, -k, ROOM * k, canvas.height / 2 + cy * k);
  g.fillStyle = "#fff"; g.fill(new Path2D(W.letters));
  const texture = new THREE.CanvasTexture(canvas);
  texture.anisotropy = 8;
  return texture;
}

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
  const drawing = faces(cy), tall = drawing.image.height * ((W.width + ROOM * 2) / DRAWN);
  disposables.push(drawing);
  const skins = letters.map(() => { const m = material.clone(); disposables.push(m); return m; });
  // half faded in, a letter would show its own sides through its face: an unseen copy goes first and keeps only what is in front
  const front = new THREE.MeshBasicMaterial({ colorWrite: false });
  disposables.push(front);
  const pivots = letters.map((l, i) => {
    const geo = new THREE.ExtrudeGeometry(l.shapes, { depth: DEPTH - BEVEL * 2, bevelEnabled: true, bevelThickness: BEVEL, bevelSize: BEVEL, bevelOffset: -BEVEL - BACK, bevelSegments: 2, curveSegments: 24 });
    disposables.push(geo);
    const mid = (l.x0 + l.x1) / 2;
    // each letter turns about the foot of its own column, on the baseline
    geo.translate(-mid, 0, -(DEPTH - BEVEL) - 1);
    const pivot = new THREE.Group();
    pivot.position.set(mid - cx, -cy, 0);
    const first = new THREE.Mesh(geo, front);
    first.renderOrder = 2;
    pivot.add(first, new THREE.Mesh(geo, skins[i]));
    // the face: a flat piece just over the letter's own column, with the drawing of the letter on it
    const x0 = l.x0 - 14, x1 = l.x1 + 14;
    const flat = new THREE.PlaneGeometry(x1 - x0, tall);
    const uv = flat.getAttribute("uv");
    for (let v = 0; v < uv.count; v++) uv.setX(v, (x0 + uv.getX(v) * (x1 - x0) + ROOM) / (W.width + ROOM * 2));
    flat.translate((x0 + x1) / 2 - mid, cy, 0);
    const face = new THREE.Mesh(flat, new THREE.ShaderMaterial({
      transparent: true, depthWrite: false,
      uniforms: { uMap: { value: drawing }, uSeen: { value: 0 } },
      vertexShader: "varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 ); }",
      fragmentShader: `
        uniform sampler2D uMap; uniform float uSeen; varying vec2 vUv;
        ${CAPPED}
        void main() { float a = texture2D( uMap, vUv ).g; gl_FragColor = capped( vec4( vec3( ${WHITE} ), a * a * uSeen ) ); }`,
    }));
    face.renderOrder = 3;
    disposables.push(flat, face.material);
    pivot.add(face);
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
      const seen = smooth(clamp01((e - 0.2) / 0.5));
      p.visible = seen > 0.002;
      skins[i].opacity = seen;
      p.children[0].visible = seen < 0.999;
      ((p.children[2] as THREE.Mesh).material as THREE.ShaderMaterial).uniforms.uSeen.value = seen;
      // leaning back; then up on its feet
      p.rotation.x = -(1 - e) * 0.8;
      p.position.y = -cy - (1 - e) * 60;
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
