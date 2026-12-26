import * as THREE from "three";
import { CAPPED } from "./hdr";
import type { Look } from "./looks";
import { clamp01, lerp, rng, seg, smooth } from "./math";
import { buildPlinth } from "./plinth";
import { MACHINE, machineLightAt } from "./stage";

/**
 * The machine that reads the case file (a small white document scanner, see plinth.ts), and the file itself: a few sheets
 * one over another in front of the viewer, the pages an adjuster knows (ownership certificate, insurance schedule, police
 * report, sketch plan, search result) and the damage photos. At the Upload stop the first of them stands half in the
 * slot and the next is on its way; scroll on and the rest follow, one after another.
 */

const RAD = Math.PI / 180;
/** how far the machine is turned to the viewer */
const TURN = { wide: -0.36, narrow: -0.2 };
// the picture of the case file: 4 x 3 cells; six pages first, then six photos. The two sheets that hang nearest the
// viewer have a sharper picture of their own (cells 12 and 13).
const DOCS = 6;
const HERO_PAGE = 12;
const HERO_PHOTO = 13;

/**
 * How the case file hangs in front of the viewer. Listed from the back to the front.
 *   x, y    where its middle shows in the frame (0..1 from the top left)      h      its height, in frame heights
 *   depth   metres from the viewer                                            turn   pitch, yaw, roll in degrees
 *   blur    how far out of focus, in sheet widths                             dim    how much of the light reaches it
 *   bend    how much it curls, in turns of 1/m, and which way the curl runs, in degrees from upright
 *   go      its turn to go into the machine, 0 first
 */
type Sheet = { cell: number; x: number; y: number; h: number; depth: number; turn: [number, number, number]; blur: number; dim: number; bend: [number, number]; go: number };
const SHEETS_WIDE: Sheet[] = [
  { cell: 3, x: 0.084, y: 0.345, h: 0.2, depth: 5.0, turn: [-3, 26, 4], blur: 0.0085, dim: 0.5, bend: [-1.1, 14], go: 5 },
  { cell: 9, x: 0.108, y: 0.755, h: 0.1, depth: 4.8, turn: [6, 20, -6], blur: 0.0085, dim: 0.55, bend: [0.9, -20], go: 4 },
  { cell: 2, x: 0.36, y: 0.3, h: 0.2, depth: 4.6, turn: [-6, -10, -5], blur: 0, dim: 0.7, bend: [0.8, 10], go: 0 },
  { cell: 1, x: 0.135, y: 0.52, h: 0.34, depth: 4.25, turn: [-3, 16, -3], blur: 0.003, dim: 0.7, bend: [-0.75, -12], go: 6 },
  { cell: 8, x: 0.345, y: 0.29, h: 0.105, depth: 4.1, turn: [-6, -8, -4], blur: 0, dim: 0.86, bend: [-0.9, 12], go: 1 },
  { cell: 5, x: 0.3, y: 0.47, h: 0.31, depth: 4.0, turn: [-4, 13, 3], blur: 0, dim: 0.84, bend: [0.7, 9], go: 3 },
  { cell: 7, x: 0.342, y: 0.6, h: 0.13, depth: 3.84, turn: [-3, 10, -3], blur: 0, dim: 0.94, bend: [-1.1, 12], go: 2 },
  { cell: HERO_PAGE, x: 0.215, y: 0.49, h: 0.36, depth: 3.7, turn: [-3, 11, -1.2], blur: 0, dim: 1, bend: [-0.85, 8], go: 7 },
  { cell: HERO_PHOTO, x: 0.262, y: 0.655, h: 0.16, depth: 3.5, turn: [-2, 9, 1.6], blur: 0, dim: 1, bend: [-1.2, -14], go: 8 },
];
// a phone's frame is tall: the words are above, the machine below, the file between them
const SHEETS_NARROW: Sheet[] = [
  { cell: 3, x: 0.14, y: 0.4, h: 0.14, depth: 5.0, turn: [-3, 26, 4], blur: 0.0085, dim: 0.5, bend: [-1.1, 14], go: 5 },
  { cell: 9, x: 0.16, y: 0.655, h: 0.06, depth: 4.8, turn: [6, 20, -6], blur: 0.0085, dim: 0.55, bend: [0.9, -20], go: 4 },
  { cell: 2, x: 0.8, y: 0.36, h: 0.12, depth: 4.6, turn: [-6, -10, -5], blur: 0, dim: 0.7, bend: [0.8, 10], go: 0 },
  { cell: 1, x: 0.24, y: 0.5, h: 0.24, depth: 4.25, turn: [-3, 14, -3], blur: 0.003, dim: 0.7, bend: [-0.75, -12], go: 6 },
  { cell: 8, x: 0.83, y: 0.37, h: 0.062, depth: 4.1, turn: [-6, -8, -4], blur: 0, dim: 0.86, bend: [-0.9, 12], go: 1 },
  { cell: 5, x: 0.66, y: 0.46, h: 0.21, depth: 4.0, turn: [-4, 11, 3], blur: 0, dim: 0.84, bend: [0.7, 9], go: 3 },
  { cell: 7, x: 0.76, y: 0.55, h: 0.085, depth: 3.84, turn: [-3, 9, -3], blur: 0, dim: 0.94, bend: [-1.1, 12], go: 2 },
  { cell: HERO_PAGE, x: 0.43, y: 0.47, h: 0.25, depth: 3.7, turn: [-3, 9, -1.2], blur: 0, dim: 1, bend: [-0.85, 8], go: 7 },
  { cell: HERO_PHOTO, x: 0.58, y: 0.58, h: 0.105, depth: 3.5, turn: [-2, 7, 1.6], blur: 0, dim: 1, bend: [-1.2, -14], go: 8 },
];
const PAGE_ASPECT = 880 / 1168;
const PHOTO_ASPECT = 1168 / 880;
const isPage = (cell: number) => cell < DOCS || cell === HERO_PAGE;
/** a sheet's height as it stands in the slot, in metres */
const TALL = { page: 0.46, photo: 0.32 };
// the file gathers on the way to the Upload stop and goes into the machine from there on
const FILE_IN: [number, number] = [0.05, 0.172];
/** When a sheet sets off, when its lower edge is at the slot, when it is all in. The first one is half in at the stop; the others follow at one pace, never two in the slot at once. */
export function feedAt(go: number): [number, number, number] {
  if (go === 0) return [0.158, 0.184, 0.2145];
  const lands = 0.2155 + (go - 1) * 0.0094;
  return [lands - 0.0275, lands, lands + 0.0088];
}
const FILE_OUT: [number, number] = [0.158, 0.29];
/** between these two moments the machine comes in from the side, and leaves again once the last sheet is in: the car needs the floor */
const ASIDE = { in: [0.03, 0.14] as const, out: [0.2905, 0.334] as const, far: 2.3 };

/** What the scene tells the machine about the viewer each frame, so the file can hang in front of them. */
export type Viewer = {
  /** the point `depth` metres in front of the viewer that shows at (fx, fy) of the frame */
  at(fx: number, fy: number, depth: number, out: THREE.Vector3): THREE.Vector3;
  /** how tall the frame is at that depth, in metres */
  tall(depth: number): number;
  /** how much smaller things show in a window narrower than the one their places were chosen for, and the height in the frame they shrink towards */
  squeeze: number; middle: number;
  quat: THREE.Quaternion;
  up: THREE.Vector3;
  /** how far away from the viewer a place in the room is, along the way they look */
  away(p: THREE.Vector3): number;
};

export type Console = {
  group: THREE.Group;
  /** the block alone, for measuring where it shows */
  body: THREE.Object3D;
  set(t: number, time: number, viewer: Viewer): void;
  /** world position of the slot the case file drops into */
  slotWorld(out: THREE.Vector3): THREE.Vector3;
  dispose(): void;
};

const NX = 12, NY = 16; // steps across a sheet and along it

export function buildConsole(narrow: boolean, casefile: THREE.Texture, hero: THREE.Texture, look: Look, env: THREE.Texture, layer: number): Console {
  const group = new THREE.Group();
  group.position.set(...MACHINE);
  group.rotation.y = narrow ? TURN.narrow : TURN.wide;
  const disposables: { dispose(): void }[] = [];
  const keep = <T extends { dispose(): void }>(x: T) => { disposables.push(x); return x; };

  const plinth = keep(buildPlinth(look.machine, env));
  group.add(plinth.body, plinth.shadow);
  plinth.shadow.layers.set(layer);

  // ── the case file: pages and photos in one mesh; each sheet is a piece of one of the two pictures, bent point by point below
  for (const tex of [casefile, hero]) { tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 8; }
  const SHEETS = narrow ? SHEETS_NARROW : SHEETS_WIDE;
  const N = SHEETS.length, ROW = NX + 1, EACH = ROW * (NY + 1);
  const pos = new Float32Array(N * EACH * 3), nor = new Float32Array(N * EACH * 3), uv = new Float32Array(N * EACH * 2), who = new Float32Array(N * EACH);
  const flatIndex = new Uint16Array(NX * NY * 6), index = new Uint16Array(N * flatIndex.length);
  for (let y = 0, k = 0; y < NY; y++) for (let x = 0; x < NX; x++) { const a = y * ROW + x; flatIndex.set([a, a + 1, a + ROW, a + 1, a + ROW + 1, a + ROW], k); k += 6; }
  const r = rng(11);
  const seed: number[] = [], spin: THREE.Quaternion[] = [], rest: THREE.Quaternion[] = [], from: THREE.Vector3[] = [], margin: number[] = [];
  for (let i = 0; i < N; i++) {
    const sh = SHEETS[i];
    seed.push(r() * 10);
    spin.push(new THREE.Quaternion().setFromEuler(new THREE.Euler((r() - 0.5) * 0.9, (r() - 0.5) * 1.3, (r() - 0.5) * 0.8)));
    rest.push(new THREE.Quaternion().setFromEuler(new THREE.Euler(sh.turn[0] * RAD, sh.turn[1] * RAD, sh.turn[2] * RAD, "YXZ")));
    // where it comes from: out of the frame, below and to the side, and nearer than where it will hang
    from.push(new THREE.Vector3(sh.x + (r() - 0.62) * 0.5, 1.2 + sh.h * 0.6 + r() * 0.4, sh.depth * (0.7 + r() * 0.15)));
    // the mesh reaches a little past the sheet: its edge is drawn inside that, as soft as its print
    margin.push(Math.max(sh.blur * 1.5, 0.006));
    for (let v = 0; v <= NY; v++) for (let u = 0; u <= NX; u++) {
      const at = i * EACH + v * ROW + u;
      uv[at * 2] = lerp(-margin[i], 1 + margin[i], u / NX); uv[at * 2 + 1] = lerp(-margin[i], 1 + margin[i], v / NY);
      who[at] = i; nor[at * 3 + 2] = 1;
    }
  }
  const cardGeo = keep(new THREE.BufferGeometry());
  const moving = <T extends THREE.BufferAttribute>(a: T) => { a.setUsage(THREE.DynamicDrawUsage); return a; };
  const posAttr = moving(new THREE.BufferAttribute(pos, 3)), norAttr = moving(new THREE.BufferAttribute(nor, 3)), indexAttr = moving(new THREE.BufferAttribute(index, 1));
  cardGeo.setAttribute("position", posAttr);
  cardGeo.setAttribute("normal", norAttr);
  cardGeo.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
  cardGeo.setAttribute("aWho", new THREE.BufferAttribute(who, 1));
  cardGeo.setIndex(indexAttr);
  const vec4s = () => Array.from({ length: N }, () => new THREE.Vector4());
  const uniforms = {
    uMap: { value: casefile }, uHero: { value: hero }, uLight: { value: new THREE.Vector2(look.papers.light, look.papers.sheen) },
    /** for each sheet: how much of it is there, how far out of focus, how much light it gets; and which picture it is */
    uIs: { value: vec4s() },
    /** the same sheets as plain rectangles, for the shadows they throw on one another: the middle; which way is across, and half the width; which way is up, and half the height */
    uMid: { value: vec4s() }, uAcross: { value: vec4s() }, uUp: { value: vec4s() },
    /** which way the light comes from */
    uKey: { value: new THREE.Vector3(0, 0, 1) },
    /** the bar of light in the slot: its two ends, and its colour */
    uBarA: { value: new THREE.Vector3() }, uBarB: { value: new THREE.Vector3() }, uBar: { value: new THREE.Color() },
  };
  const cardMat = keep(new THREE.ShaderMaterial({
    side: THREE.DoubleSide,
    transparent: true,
    uniforms,
    vertexShader: `
      attribute float aWho; uniform vec4 uIs[${N}];
      varying vec2 vUv; varying vec3 vN; varying vec3 vW; flat varying vec4 vIs; flat varying int vWho;
      void main(){
        int who = int(aWho + 0.5);
        vUv = uv; vWho = who; vIs = uIs[who]; vN = normal; vW = position;
        gl_Position = projectionMatrix * viewMatrix * vec4(position, 1.0);
      }`,
    fragmentShader: `
      uniform sampler2D uMap; uniform sampler2D uHero; uniform vec2 uLight; uniform vec3 uKey; uniform vec3 uBarA; uniform vec3 uBarB; uniform vec3 uBar;
      uniform vec4 uMid[${N}]; uniform vec4 uAcross[${N}]; uniform vec4 uUp[${N}];
      varying vec2 vUv; varying vec3 vN; varying vec3 vW; flat varying vec4 vIs; flat varying int vWho;
      const vec3 PAPER = vec3(0.94, 0.94, 0.95);
      ${CAPPED}
      // the sheet's own picture at uv: a page fills its sheet, and so does a photo (no white border round the print).
      // dx, dy say how coarse a copy of the picture to read; they are worked out once, outside any branch.
      vec3 sheet(vec2 uv, vec2 dx, vec2 dy){
        uv = clamp(uv, 0.0, 1.0);
        bool heroCell = vIs.w > 11.5;
        bool photo = heroCell ? vIs.w > 12.5 : vIs.w > 5.5;
        vec2 q = clamp(uv, 0.004, 0.996);
        vec3 c;
        if (heroCell) {
          vec2 a = photo ? vec2(880.0 + q.x * 1168.0, (1.0 - q.y) * 880.0) : vec2(q.x * 880.0, (1.0 - q.y) * 1168.0);
          vec2 k = (photo ? vec2(1168.0, 880.0) : vec2(880.0, 1168.0)) / vec2(2048.0, 1168.0);
          c = textureGrad(uHero, vec2(a.x / 2048.0, 1.0 - a.y / 1168.0), dx * k, dy * k).rgb;
        } else {
          float cell = floor(vIs.w + 0.5);
          vec2 at = vec2(mod(cell, 4.0), floor(cell / 4.0));
          vec2 a = photo ? vec2(q.x, mix(63.0, 449.0, 1.0 - q.y) / 512.0) : vec2(mix(64.0, 448.0, q.x), mix(1.0, 511.0, 1.0 - q.y)) / 512.0;
          vec2 k = (photo ? vec2(512.0, 386.0) : vec2(384.0, 510.0)) / vec2(2048.0, 1536.0);
          a = (at + a) / vec2(4.0, 3.0);
          c = textureGrad(uMap, vec2(a.x, 1.0 - a.y), dx * k, dy * k).rgb;
        }
        return c;
      }
      // how much of the light the other sheets take away here: each one that hangs between this place and the light, as a soft-edged
      // rectangle, softer the further off it is
      float shaded(vec3 p, vec3 v){
        float open = 1.0;
        for (int i = 0; i < ${N}; i++) {
          if (i == vWho) continue;
          vec3 across = uAcross[i].xyz, up = uUp[i].xyz, face = cross(across, up);
          float away = dot(face, uKey);
          if (abs(away) < 0.05) continue;
          float s = dot(uMid[i].xyz - p, face) / away;
          if (s < 0.004 || s > 1.6) continue;
          vec2 half1 = vec2(uAcross[i].w, uUp[i].w);
          vec3 q = p + uKey * s - uMid[i].xyz;
          vec2 d = abs(vec2(dot(q, across), dot(q, up))) - half1;
          float soft = 0.006 + 0.17 * s;
          vec2 k = 1.0 - smoothstep(vec2(-soft), vec2(soft), d);
          // and all round it, where it is close, it keeps the light of the whole room away: a soft dark seam between two sheets that touch, right along the edge the viewer sees
          float side = dot(face, v);
          float s2 = dot(uMid[i].xyz - p, face) / (abs(side) < 0.05 ? 0.05 : side);
          q = p + v * s2 - uMid[i].xyz;
          d = abs(vec2(dot(q, across), dot(q, up))) - half1;
          vec2 c = 1.0 - smoothstep(vec2(-0.015), vec2(0.045 + 0.18 * s), d);
          // (both come and go with the distance, so nothing jumps when one sheet passes another)
          float in1 = uMid[i].w * smoothstep(0.004, 0.05, s) * (1.0 - smoothstep(1.1, 1.6, s));
          open *= (1.0 - in1 * k.x * k.y * 0.72 / (1.0 + 1.1 * s)) * (1.0 - in1 * c.x * c.y * 0.72 / (1.0 + 2.6 * s));
        }
        return open;
      }
      void main(){
        float blur = vIs.y;
        vec2 dx = dFdx(vUv), dy = dFdy(vUv);
        vec2 px = max(abs(dx) + abs(dy), vec2(1e-6)); // one picture pixel, in sheet widths and heights
        vec3 col;
        if (blur < 0.0008) col = sheet(vUv, dx * 0.8, dy * 0.8);
        else {
          // out of focus: the picture is taken a little to every side and from a coarser copy of itself
          float coarse = max(1.0, blur * 0.55 / max(max(px.x, px.y), 1e-6));
          vec2 cx = dx * coarse, cy = dy * coarse;
          col = sheet(vUv, cx, cy) * 2.0;
          for (int i = 0; i < 12; i++) {
            float a = float(i) * 2.399963;
            float rad = blur * sqrt((float(i) + 0.5) / 12.0);
            col += sheet(vUv + vec2(cos(a), sin(a) * 0.75) * rad, cx, cy);
          }
          col /= 14.0;
        }
        // the edge of the sheet: exactly as soft as the print on it, and never harder than a pixel
        vec2 w = max(vec2(blur, blur * 0.75), px * 0.6);
        vec2 in2 = min(vUv, 1.0 - vUv);
        vec2 cover = smoothstep(-w, w, in2);
        float alpha = vIs.x * cover.x * cover.y;
        if (alpha < 0.012) discard;

        vec3 n = normalize(vN);
        // the back of a sheet is blank paper
        bool front = gl_FrontFacing;
        if (!front) { n = -n; col = PAPER * 0.8; }
        // the cut edge of the paper catches the light: most of it above and on the side the light comes from
        vec2 rimW = max(px * 1.15, vec2(blur));
        vec2 near = 1.0 - smoothstep(rimW * 0.6, rimW * 1.5, in2);
        bool photo = vIs.w > 5.5 && vIs.w < 11.5 || vIs.w > 12.5;
        // (a photo has no border: only its upper edge shows, and that no brighter than the print can be)
        float rim = photo ? near.y * (vUv.y > 0.5 ? 0.45 : 0.0) : max(near.y * (vUv.y > 0.5 ? 1.0 : 0.3), near.x * (vUv.x < 0.5 ? 0.8 : 0.45));
        // lit by the studio: one big soft light in front, above and to the left, and a sheen where the bent sheet mirrors it
        vec3 v = normalize(cameraPosition - vW);
        float d = max(dot(n, uKey), 0.0);
        float shade = shaded(vW, v);
        vec3 h = normalize(v + uKey);
        float s1 = max(dot(n, h), 0.0); s1 *= s1; s1 *= s1; s1 *= s1; s1 *= s1; s1 *= s1;
        vec3 lit = col * (0.2 + 0.86 * d * d * d) * uLight.x;
        lit += uLight.y * s1 * (photo ? 0.5 : 0.3);
        lit = mix(lit, PAPER * uLight.x * (0.55 + 0.6 * d), rim * 0.75);
        lit *= vIs.z * (0.16 + 0.84 * shade);
        // the slot's bar of light on a sheet that stands in it
        vec3 ab = uBarB - uBarA;
        vec3 to = uBarA + ab * clamp(dot(vW - uBarA, ab) / max(dot(ab, ab), 1e-6), 0.0, 1.0) - vW;
        float far = dot(to, to);
        // below the bar, down in the slot, it is dark
        float down = smoothstep(0.0, 0.012, to.y) * (1.0 - smoothstep(0.0016, 0.0036, far));
        if (front) lit = (lit + (col * 0.8 + 0.05) * uBar * 0.0006 / (far + 0.0007)) * (1.0 - 0.94 * down * step(1e-5, uBar.g));
        gl_FragColor = capped(vec4(lit, alpha));
      }`,
  }));
  const cards = new THREE.Mesh(cardGeo, cardMat);
  cards.frustumCulled = false;
  cards.renderOrder = 6;
  // the sheets live in world space, not under the turned machine; the floor does not mirror them
  cards.layers.set(layer);
  const root = new THREE.Group();
  root.add(group, cards);

  // where a sheet stands in the slot: its lower edge at the mouth, its face to the front, leaning back with the slot
  group.updateMatrixWorld(true);
  const mouth = plinth.slot.clone().applyMatrix4(group.matrixWorld), outward = plinth.out.clone().transformDirection(group.matrixWorld);
  const face = new THREE.Vector3().crossVectors(plinth.out, new THREE.Vector3(-1, 0, 0)).negate().transformDirection(group.matrixWorld);
  const acrossSlot = new THREE.Vector3(-1, 0, 0).transformDirection(group.matrixWorld);
  const slotQ = new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(acrossSlot, outward, face));
  uniforms.uBarA.value.copy(plinth.bar[0]).applyMatrix4(group.matrixWorld);
  uniforms.uBarB.value.copy(plinth.bar[1]).applyMatrix4(group.matrixWorld);
  const aside = new THREE.Vector3(1, 0, 0);

  const P0 = new THREE.Vector3(), P1 = new THREE.Vector3(), P2 = new THREE.Vector3(), P3 = new THREE.Vector3(), p = new THREE.Vector3();
  const quat = new THREE.Quaternion(), tmpQ = new THREE.Quaternion(), hang = new THREE.Vector3(), eul = new THREE.Euler();
  const X = new THREE.Vector3(), Y = new THREE.Vector3(), Z = new THREE.Vector3();
  const lineY = new Float32Array(NY + 1), lineZ = new Float32Array(NY + 1), lineA = new Float32Array(NY + 1);
  const deep = new Float32Array(N), order = Array.from({ length: N }, (_, i) => i);

  /**
   * One sheet, bent: `at` is the middle of its lower edge, `q` the way it stands there. It curls as a whole (`curl`, 1/m, across a line
   * `slant` from upright), and from `held` metres above its lower edge on it leans over backwards (`lean`, 1/m): what is in the slot is straight, what is out of it is not.
   */
  function bend(i: number, at: THREE.Vector3, q: THREE.Quaternion, w: number, h: number, curl: number, slant: number, lean: number, held: number) {
    X.set(1, 0, 0).applyQuaternion(q); Y.set(0, 1, 0).applyQuaternion(q); Z.set(0, 0, 1).applyQuaternion(q);
    const m = margin[i], step = (h * (1 + 2 * m)) / NY;
    // the line up the middle of the sheet: its heading turns with the lean
    const heading = (s: number) => { const x = Math.max(0, s - held), soft = 0.05; return lean * (x < soft ? (x * x) / (2 * soft) : x - soft / 2); };
    for (let v = 0, y = -m * h, z = 0; v <= NY; v++) {
      const s = -m * h + v * step;
      lineY[v] = y; lineZ[v] = z; lineA[v] = heading(s);
      const a = heading(s + step / 2);
      y += Math.cos(a) * step; z -= Math.sin(a) * step;
    }
    const c = Math.cos(slant), sn = Math.sin(slant), k = Math.abs(curl) < 1e-4 ? 1e-4 : curl, level = (k * w * w) / 24;
    for (let v = 0; v <= NY; v++) {
      const ca = Math.cos(lineA[v]), sa = Math.sin(lineA[v]), ly = (v / NY - 0.5) * h * (1 + 2 * m);
      for (let u = 0; u <= NX; u++) {
        const lx = (u / NX - 0.5) * w * (1 + 2 * m);
        const a = lx * c + ly * sn, b = -lx * sn + ly * c;
        const a2 = Math.sin(k * a) / k, up = (1 - Math.cos(k * a)) / k - level;
        const x = a2 * c - b * sn, dy = a2 * sn + b * c - ly;
        const na = -Math.sin(k * a), nx = na * c, ny = na * sn, nz = Math.cos(k * a);
        // from the sheet's own plane onto the leaning line: ahead along it (ca, -sa), out of it (sa, ca)
        const fy = lineY[v] + dy * ca + up * sa, fz = lineZ[v] - dy * sa + up * ca, my = ny * ca + nz * sa, mz = -ny * sa + nz * ca;
        const o = (i * EACH + v * ROW + u) * 3;
        pos[o] = at.x + X.x * x + Y.x * fy + Z.x * fz; pos[o + 1] = at.y + X.y * x + Y.y * fy + Z.y * fz; pos[o + 2] = at.z + X.z * x + Y.z * fy + Z.z * fz;
        nor[o] = X.x * nx + Y.x * my + Z.x * mz; nor[o + 1] = X.y * nx + Y.y * my + Z.y * mz; nor[o + 2] = X.z * nx + Y.z * my + Z.z * mz;
      }
    }
    // the plain rectangle that throws its shadow
    const point = (u: number, v: number, out: THREE.Vector3) => out.fromArray(pos, (i * EACH + v * ROW + u) * 3);
    point(0, NY / 2, X); point(NX, NY / 2, Y); Z.copy(Y).sub(X);
    uniforms.uAcross.value[i].set(Z.x / (Z.length() || 1), Z.y / (Z.length() || 1), Z.z / (Z.length() || 1), (w / 2) * 0.985);
    point(NX / 2, 0, X); point(NX / 2, NY, Y); Z.copy(Y).sub(X);
    uniforms.uUp.value[i].set(Z.x / (Z.length() || 1), Z.y / (Z.length() || 1), Z.z / (Z.length() || 1), (h / 2) * 0.985);
    X.add(Y).multiplyScalar(0.5);
    return point(NX / 2, NY / 2, Y).add(X).multiplyScalar(0.5);
  }

  function set(t: number, time: number, viewer: Viewer) {
    // ── the case file: it gathers in front of the viewer, then goes down into the slot sheet by sheet
    const coming = clamp01((t - FILE_IN[0]) / (FILE_IN[1] - FILE_IN[0]));
    const here = coming > 0 && t < FILE_OUT[1] + 0.004;
    let feeding = 0;
    X.set(1, 0, 0).applyQuaternion(viewer.quat); Z.set(0, 0, 1).applyQuaternion(viewer.quat);
    uniforms.uKey.value.copy(Z).addScaledVector(viewer.up, 0.42).addScaledVector(X, -0.34).normalize();
    for (let i = 0; i < N; i++) {
      const sh = SHEETS[i], page = isPage(sh.cell);
      // in: the far sheets first, the near ones last, each easing to a stop
      const a = clamp01((coming - (i / (N - 1)) * 0.5) / 0.5);
      const arrive = 1 - (1 - a) * (1 - a) * (1 - a);
      // out: one after another
      const [leaves, lands, gone] = feedAt(sh.go);
      const fly = clamp01((t - leaves) / (lands - leaves)), feed = clamp01((t - lands) / (gone - lands));
      const f = lerp(smooth(fly), fly * fly * (2 - fly), 0.35);
      // where it hangs: it is never quite still
      const drift = time * 0.0011 + seed[i];
      const sway = time ? 1 - smooth(fly * 4) : 0;
      const y = lerp(viewer.middle, sh.y, viewer.squeeze);
      viewer.at(sh.x + Math.sin(drift * 0.7) * 0.003 * sway, y + Math.sin(drift) * 0.005 * sway, sh.depth, hang);
      viewer.at(from[i].x, from[i].y, from[i].z, p);
      p.lerp(hang, arrive);
      quat.copy(viewer.quat).multiply(tmpQ.copy(spin[i]).slerp(rest[i], arrive));
      if (sway) quat.multiply(tmpQ.setFromEuler(eul.set(Math.sin(drift * 0.8) * 0.01 * sway, Math.sin(drift * 0.6 + 1) * 0.016 * sway, 0)));
      const aspect = page ? PAGE_ASPECT : PHOTO_ASPECT, last = page ? TALL.page : TALL.photo;
      const h = lerp(viewer.tall(sh.depth) * sh.h * viewer.squeeze, last, smooth(fly * 1.1)), w = h * aspect;
      // it bends the more the faster it goes, and flattens as the slot takes hold of it
      let curl = sh.bend[0] * (1 + 1.4 * (1 - arrive)) * (0.92 + 0.08 * Math.sin(drift * 1.3) * sway + 0.08), lean = 0, held = 0;
      const seen = a > 0 && feed < 1;
      if (fly > 0) {
        // over to the machine: up a little first, over the slot, then down into it along the way the slot leans. All this is the way of its lower edge
        Y.set(0, 1, 0).applyQuaternion(quat);
        P0.copy(p).addScaledVector(Y, -h / 2);
        P3.copy(mouth).addScaledVector(outward, 0.012);
        P2.copy(mouth).addScaledVector(outward, 0.5);
        P1.copy(P0).lerp(P2, 0.35).addScaledVector(viewer.up, 0.2);
        const g = 1 - f;
        p.copy(P0).multiplyScalar(g * g * g).addScaledVector(P1, 3 * g * g * f).addScaledVector(P2, 3 * g * f * f).addScaledVector(P3, f * f * f);
        quat.slerp(slotQ, smooth(fly * 1.12));
        curl *= 1 - smooth(fly * 1.25);
        const rush = Math.sin(Math.PI * Math.min(1, fly)) ** 2;
        lean = 1.5 * rush + 0.75 * smooth((fly - 0.45) / 0.55);
        if (feed > 0) {
          // the rollers take hold softly, then pull it in at one pace
          const sunk = lerp(feed * feed * (2 - feed), feed, 0.4) * (h * 1.02 + 0.012);
          p.addScaledVector(outward, -sunk);
          held = Math.max(0, sunk - 0.012);
          feeding = Math.max(feeding, Math.min(1, feed * 6, (1 - feed) * 6));
        } else feeding = Math.max(feeding, 0.8 * smooth((fly - 0.7) / 0.3));
        Y.set(0, 1, 0).applyQuaternion(quat);
      } else { Y.set(0, 1, 0).applyQuaternion(quat); p.addScaledVector(Y, -h / 2); }
      const mid = bend(i, p, quat, w, h, curl, sh.bend[1] * RAD, lean, held);
      deep[i] = seen ? viewer.away(mid) : 1e3;
      // the eye follows the file into the machine: what was out of focus comes sharp, what was dim comes into the light
      const follow = smooth(fly * 1.4), there = seen ? Math.min(1, a * 5) : 0;
      uniforms.uIs.value[i].set(there, sh.blur * (1 - follow) * (0.6 + 0.4 * arrive), lerp(sh.dim, 0.96, follow), sh.cell);
      uniforms.uMid.value[i].set(mid.x, mid.y, mid.z, there * arrive * (1 - feed));
    }
    // drawn from the back to the front, so that a soft edge shows what is behind it
    order.sort((a, b) => deep[b] - deep[a]);
    order.forEach((i, k) => { for (let j = 0; j < flatIndex.length; j++) index[k * flatIndex.length + j] = flatIndex[j] + i * EACH; });
    posAttr.needsUpdate = norAttr.needsUpdate = indexAttr.needsUpdate = here;
    cards.visible = here;

    // the machine comes into the light for the Upload stop only; its slot is awake while the file goes in
    const lit = machineLightAt(t);
    group.visible = lit > 0.002;
    const off = ASIDE.far * (1 - seg(t, ...ASIDE.in) + seg(t, ...ASIDE.out));
    group.position.set(...MACHINE).addScaledVector(aside, off);
    const wake = seg(t, 0.15, 0.18) * (1 - seg(t, 0.288, 0.305));
    const shimmer = 0.97 + 0.03 * Math.sin(time * 0.004);
    const awake = wake * (0.55 + 0.45 * feeding) * shimmer;
    plinth.set(lit, awake);
    uniforms.uBar.value.copy(plinth.glow).multiplyScalar(off > 0.001 ? 0 : 1);
  }

  return {
    group: root,
    body: plinth.body,
    set,
    slotWorld(out) { return out.copy(mouth); },
    dispose() { for (const d of disposables) d.dispose(); casefile.dispose(); hero.dispose(); },
  };
}
