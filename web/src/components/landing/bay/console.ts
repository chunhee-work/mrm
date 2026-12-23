import * as THREE from "three";
import type { GLTF } from "three/addons/loaders/GLTFLoader.js";
import { CAPPED } from "./hdr";
import type { Look } from "./looks";
import { clamp01, lerp, rng, seg, smooth } from "./math";
import { machineLightAt } from "./stage";

/**
 * The machine that reads the case file (a scanned plinth with a slot in its top), and the file itself: a few sheets one
 * over another in front of the viewer, the pages an adjuster knows (ownership certificate, insurance schedule, police
 * report, sketch plan, search result) and the damage photos. At the Upload stop the first of them are already on their
 * way into the slot; scroll on and the rest follow, one after another.
 */

const RAD = Math.PI / 180;
/** where it stands: ahead of the car's nose, on the viewer's side, so the car is never behind it */
const PLACE: [number, number, number] = [2.92, 0, -2.64];
const TURN = -0.5;
// where the slot sits on the plinth's sloped top, local to the machine
const SLOT = new THREE.Vector3(-0.01, 0.923, -0.008);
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
 *   go      its turn to fly into the machine, 0 first
 */
type Sheet = { cell: number; x: number; y: number; h: number; depth: number; turn: [number, number, number]; blur: number; dim: number; go: number; shadow?: boolean };
const SHEETS_WIDE: Sheet[] = [
  { cell: 3, x: 0.084, y: 0.36, h: 0.2, depth: 4.3, turn: [-3, 26, 4], blur: 0.02, dim: 0.4, go: 4 },
  { cell: 9, x: 0.106, y: 0.74, h: 0.1, depth: 4.0, turn: [6, 20, -6], blur: 0.02, dim: 0.44, go: 3 },
  { cell: 8, x: 0.352, y: 0.3, h: 0.1, depth: 3.7, turn: [-6, -10, -5], blur: 0.01, dim: 0.62, go: 0 },
  { cell: 1, x: 0.132, y: 0.52, h: 0.34, depth: 3.3, turn: [-3, 16, -3], blur: 0.008, dim: 0.62, go: 5 },
  { cell: 5, x: 0.3, y: 0.47, h: 0.31, depth: 2.9, turn: [-4, 13, 3], blur: 0.003, dim: 0.78, go: 2, shadow: true },
  { cell: 7, x: 0.334, y: 0.6, h: 0.13, depth: 2.6, turn: [-3, 10, -3], blur: 0, dim: 0.9, go: 1, shadow: true },
  { cell: HERO_PAGE, x: 0.215, y: 0.49, h: 0.36, depth: 2.3, turn: [-3, 11, -1.2], blur: 0, dim: 1, go: 6, shadow: true },
  { cell: HERO_PHOTO, x: 0.262, y: 0.655, h: 0.16, depth: 2.0, turn: [-2, 9, 1.6], blur: 0, dim: 1, go: 7, shadow: true },
];
// a phone's frame is tall: the words are above, the machine below, the file between them
const SHEETS_NARROW: Sheet[] = [
  { cell: 3, x: 0.14, y: 0.4, h: 0.14, depth: 4.3, turn: [-3, 26, 4], blur: 0.02, dim: 0.4, go: 4 },
  { cell: 9, x: 0.16, y: 0.655, h: 0.06, depth: 4.0, turn: [6, 20, -6], blur: 0.02, dim: 0.44, go: 3 },
  { cell: 8, x: 0.83, y: 0.36, h: 0.062, depth: 3.7, turn: [-6, -10, -5], blur: 0.01, dim: 0.62, go: 0 },
  { cell: 1, x: 0.24, y: 0.5, h: 0.24, depth: 3.3, turn: [-3, 14, -3], blur: 0.008, dim: 0.62, go: 5 },
  { cell: 5, x: 0.66, y: 0.46, h: 0.21, depth: 2.9, turn: [-4, 11, 3], blur: 0.003, dim: 0.78, go: 2, shadow: true },
  { cell: 7, x: 0.76, y: 0.55, h: 0.085, depth: 2.6, turn: [-3, 9, -3], blur: 0, dim: 0.9, go: 1, shadow: true },
  { cell: HERO_PAGE, x: 0.43, y: 0.47, h: 0.25, depth: 2.3, turn: [-3, 9, -1.2], blur: 0, dim: 1, go: 6, shadow: true },
  { cell: HERO_PHOTO, x: 0.58, y: 0.58, h: 0.105, depth: 2.0, turn: [-2, 7, 1.6], blur: 0, dim: 1, go: 7, shadow: true },
];
const PAGE_ASPECT = 880 / 1168;
const PHOTO_ASPECT = 1168 / 880;
const isPage = (cell: number) => cell < DOCS || cell === HERO_PAGE;
// the file gathers on the way to the Upload stop and goes into the machine from there on
const FILE_IN: [number, number] = [0.05, 0.172];
const FILE_OUT: [number, number] = [0.176, 0.304];

/** What the scene tells the machine about the viewer each frame, so the file can hang in front of them. */
export type Viewer = {
  /** the point `depth` metres in front of the viewer that shows at (fx, fy) of the frame */
  at(fx: number, fy: number, depth: number, out: THREE.Vector3): THREE.Vector3;
  /** how tall the frame is at that depth, in metres */
  tall(depth: number): number;
  quat: THREE.Quaternion;
  up: THREE.Vector3;
};

export type Console = {
  group: THREE.Group;
  /** the plinth alone, for measuring where it shows */
  body: THREE.Object3D;
  set(t: number, time: number, viewer: Viewer): void;
  /** world position of the slot the case file drops into */
  slotWorld(out: THREE.Vector3): THREE.Vector3;
  dispose(): void;
};

export function buildConsole(narrow: boolean, gltf: GLTF, casefile: THREE.Texture, hero: THREE.Texture, look: Look, env: THREE.Texture, layer: number): Console {
  const group = new THREE.Group();
  group.position.set(...PLACE);
  group.rotation.y = TURN;
  const disposables: { dispose(): void }[] = [];
  const keep = <T extends { dispose(): void }>(x: T) => { disposables.push(x); return x; };

  // ── body: the scanned plinth; its slot and edge lines are in its own light map
  const skins: THREE.MeshStandardMaterial[] = [];
  gltf.scene.traverse((o) => {
    const m = o as THREE.Mesh;
    if (!m.isMesh) return;
    const skin = m.material as THREE.MeshStandardMaterial;
    skin.envMap = env;
    skin.emissive.setScalar(1);
    skins.push(skin);
    keep(m.geometry);
    for (const t of [skin.map, skin.normalMap, skin.roughnessMap, skin.metalnessMap, skin.emissiveMap]) if (t) keep(t);
    keep(skin);
  });
  group.add(gltf.scene);

  // ── the case file: pages and photos, instanced; each card is a piece of one of the two pictures
  for (const tex of [casefile, hero]) { tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 4; }
  const SHEETS = narrow ? SHEETS_NARROW : SHEETS_WIDE;
  const N_CARDS = SHEETS.length;
  const quat = new THREE.Quaternion();
  const cardGeo = keep(new THREE.PlaneGeometry(1, 1, 8, 1));
  const cell = new Float32Array(N_CARDS), seed = new Float32Array(N_CARDS), fade = new Float32Array(N_CARDS), flat = new Float32Array(N_CARDS);
  const soft = new Float32Array(N_CARDS * 2); // blur, dim
  const r = rng(11);
  const spin: THREE.Quaternion[] = [], rest: THREE.Quaternion[] = [], from: THREE.Vector3[] = [];
  for (let i = 0; i < N_CARDS; i++) {
    const sh = SHEETS[i];
    cell[i] = sh.cell;
    seed[i] = r() * 10;
    spin.push(new THREE.Quaternion().setFromEuler(new THREE.Euler((r() - 0.5) * 0.9, (r() - 0.5) * 1.3, (r() - 0.5) * 0.8)));
    rest.push(new THREE.Quaternion().setFromEuler(new THREE.Euler(sh.turn[0] * RAD, sh.turn[1] * RAD, sh.turn[2] * RAD, "YXZ")));
    // where it comes from: out of the frame, below and to the side, and nearer than where it will hang
    from.push(new THREE.Vector3(sh.x + (r() - 0.62) * 0.5, 1.2 + sh.h * 0.6 + r() * 0.4, sh.depth * (0.6 + r() * 0.2)));
  }
  cardGeo.setAttribute("aCell", new THREE.InstancedBufferAttribute(cell, 1));
  cardGeo.setAttribute("aSeed", new THREE.InstancedBufferAttribute(seed, 1));
  const moving = (a: Float32Array, n: number) => new THREE.InstancedBufferAttribute(a, n).setUsage(THREE.DynamicDrawUsage) as THREE.InstancedBufferAttribute;
  const fadeAttr = moving(fade, 1), flatAttr = moving(flat, 1), softAttr = moving(soft, 2);
  cardGeo.setAttribute("aFade", fadeAttr);
  cardGeo.setAttribute("aFlat", flatAttr);
  cardGeo.setAttribute("aSoft", softAttr);
  const cardMat = keep(new THREE.ShaderMaterial({
    side: THREE.DoubleSide,
    transparent: true,
    uniforms: { uMap: { value: casefile }, uHero: { value: hero }, uLight: { value: new THREE.Vector2(look.papers.light, look.papers.sheen) } },
    vertexShader: `
      attribute float aCell; attribute float aSeed; attribute float aFade; attribute float aFlat; attribute vec2 aSoft;
      varying vec2 vUv; varying float vCell; varying float vSeed; varying float vFade; varying vec2 vSoft; varying vec3 vN; varying vec3 vV;
      void main(){
        vUv = uv; vCell = aCell; vSeed = aSeed; vFade = aFade; vSoft = aSoft;
        // paper in the air is never flat: a soft curl across the sheet, gone by the time it stands in the slot
        float curl = (0.07 + 0.05 * sin(aSeed * 3.7)) * (1.0 - aFlat);
        float x = position.x;
        vec3 p = vec3(position.xy, curl * (x * x * 4.0 - 0.33) + 0.02 * (1.0 - aFlat) * sin(aSeed * 5.0 + position.y * 3.0));
        vec3 n = normalize(vec3(-curl * 8.0 * x, 0.0, 1.0));
        mat4 m = modelMatrix * instanceMatrix;
        vec4 w = m * vec4(p, 1.0);
        vN = normalize(mat3(m) * n);
        vV = normalize(cameraPosition - w.xyz);
        gl_Position = projectionMatrix * viewMatrix * w;
      }`,
    fragmentShader: `
      uniform sampler2D uMap; uniform sampler2D uHero; uniform vec2 uLight;
      varying vec2 vUv; varying float vCell; varying float vSeed; varying float vFade; varying vec2 vSoft; varying vec3 vN; varying vec3 vV;
      const vec3 PAPER = vec3(0.94, 0.94, 0.95);
      ${CAPPED}
      // the sheet's own picture at uv: a page fills its sheet, and so does a photo (no white border round the print).
      // dx, dy say how coarse a copy of the picture to read; they are worked out once, outside any branch.
      vec3 sheet(vec2 uv, vec2 dx, vec2 dy){
        uv = clamp(uv, 0.0, 1.0);
        bool heroCell = vCell > 11.5;
        bool photo = heroCell ? vCell > 12.5 : vCell > 5.5;
        vec2 q = photo ? clamp(uv, 0.004, 0.996) : uv;
        vec3 c;
        if (heroCell) {
          vec2 a = photo ? vec2(880.0 + q.x * 1168.0, (1.0 - q.y) * 880.0) : vec2(q.x * 880.0, (1.0 - q.y) * 1168.0);
          vec2 k = (photo ? vec2(1168.0, 880.0) : vec2(880.0, 1168.0)) / vec2(2048.0, 1168.0);
          c = textureGrad(uHero, vec2(a.x / 2048.0, 1.0 - a.y / 1168.0), dx * k, dy * k).rgb;
        } else {
          // a whole number that has come through the rasteriser is only nearly whole
          float cell = floor(vCell + 0.5);
          vec2 at = vec2(mod(cell, 4.0), floor(cell / 4.0));
          vec2 a = photo ? vec2(q.x, mix(63.0, 449.0, 1.0 - q.y) / 512.0) : vec2(mix(64.0, 448.0, q.x), mix(1.0, 511.0, 1.0 - q.y)) / 512.0;
          vec2 k = (photo ? vec2(512.0, 386.0) : vec2(384.0, 510.0)) / vec2(2048.0, 1536.0);
          a = (at + a) / vec2(4.0, 3.0);
          c = textureGrad(uMap, vec2(a.x, 1.0 - a.y), dx * k, dy * k).rgb;
        }
        return c;
      }
      void main(){
        float blur = vSoft.x;
        vec2 dx = dFdx(vUv), dy = dFdy(vUv);
        vec3 col;
        if (blur < 0.0015) col = sheet(vUv, dx, dy);
        else {
          // out of focus: the picture is taken a little to every side and from a coarser copy of itself
          float coarse = max(1.0, blur * 240.0);
          dx *= coarse; dy *= coarse;
          col = sheet(vUv, dx, dy) * 2.0;
          for (int i = 0; i < 8; i++) {
            float a = float(i) * 0.7853982 + vSeed;
            float rad = blur * (i - (i / 2) * 2 == 0 ? 1.0 : 0.55);
            col += sheet(vUv + vec2(cos(a), sin(a) * 0.75) * rad, dx, dy);
          }
          col /= 10.0;
        }
        vec3 n = normalize(vN);
        // the back of a sheet is blank paper
        if (!gl_FrontFacing) { n = -n; col = PAPER * 0.82; }
        vec3 v = normalize(vV);
        // lit by the studio: the big soft light overhead, and a sheen when a sheet turns through it
        float top = 0.5 + 0.5 * n.y;
        float face = abs(dot(n, v));
        vec3 h = normalize(v + vec3(-0.27, 0.9, -0.18));
        float sheen = max(dot(n, h), 0.0);
        sheen *= sheen; sheen *= sheen; sheen *= sheen; sheen *= sheen;
        vec3 lit = (col * (0.24 + 0.5 * top + 0.26 * face) * uLight.x + uLight.y * sheen) * vSoft.y;
        // a sheet out of focus has no hard edge either
        vec2 e = min(vUv, 1.0 - vUv);
        float w = max(blur * 1.6, 0.0012);
        float edge = smoothstep(0.0, w, e.x) * smoothstep(0.0, w * 0.75, e.y);
        float alpha = vFade * edge;
        if (alpha < 0.012) discard;
        gl_FragColor = capped(vec4(lit, alpha));
      }`,
  }));
  const cards = new THREE.InstancedMesh(cardGeo, cardMat, N_CARDS);
  cards.frustumCulled = false;
  cards.renderOrder = 6;
  // the near sheets throw a soft shadow on whatever hangs behind them
  const shadowed = SHEETS.filter((sh) => sh.shadow).length;
  const shadeGeo = keep(new THREE.PlaneGeometry(1, 1));
  const shadeFade = new Float32Array(shadowed);
  const shadeAttr = moving(shadeFade, 1);
  shadeGeo.setAttribute("aFade", shadeAttr);
  const shadeMat = keep(new THREE.ShaderMaterial({
    transparent: true, depthWrite: false,
    vertexShader: "attribute float aFade; varying vec2 vUv; varying float vFade; void main(){ vUv = uv; vFade = aFade; gl_Position = projectionMatrix * modelViewMatrix * instanceMatrix * vec4(position, 1.0); }",
    fragmentShader: `
      varying vec2 vUv; varying float vFade;
      ${CAPPED}
      void main(){
        vec2 e = min(vUv, 1.0 - vUv);
        float a = smoothstep(0.0, 0.2, e.x) * smoothstep(0.0, 0.2, e.y);
        gl_FragColor = capped(vec4(0.0, 0.0, 0.0, a * a * vFade));
      }`,
  }));
  const shades = new THREE.InstancedMesh(shadeGeo, shadeMat, shadowed);
  shades.frustumCulled = false;
  shades.renderOrder = 5;
  // the sheets live in world space, not under the turned machine; the floor does not mirror them
  shades.layers.set(layer); cards.layers.set(layer);
  const root = new THREE.Group();
  root.add(group, shades, cards);

  const P1 = new THREE.Vector3(), P2 = new THREE.Vector3(), P3 = new THREE.Vector3(), p = new THREE.Vector3(), q3 = new THREE.Vector3();
  const endQ = new THREE.Quaternion(), tmpQ = new THREE.Quaternion(), slotQ = new THREE.Quaternion().setFromEuler(new THREE.Euler(-0.3, Math.PI, 0));
  const m4 = new THREE.Matrix4(), sc = new THREE.Vector3(), hang = new THREE.Vector3(), eul = new THREE.Euler();
  group.updateMatrixWorld(true);

  function set(t: number, time: number, viewer: Viewer) {
    // ── the case file: it gathers in front of the viewer, then goes down into the slot sheet by sheet
    P3.set(SLOT.x, SLOT.y + 0.03, SLOT.z).applyMatrix4(group.matrixWorld);
    P2.set(0, 1.95, -0.1).applyMatrix4(group.matrixWorld);
    // a sheet stands upright in the slot, tilted back with the slope
    group.getWorldQuaternion(endQ).multiply(slotQ);
    const coming = clamp01((t - FILE_IN[0]) / (FILE_IN[1] - FILE_IN[0]));
    const going = clamp01((t - FILE_OUT[0]) / (FILE_OUT[1] - FILE_OUT[0]));
    let s = 0;
    for (let i = 0; i < N_CARDS; i++) {
      const sh = SHEETS[i];
      // in: the far sheets first, the near ones last, each easing to a stop
      const a = clamp01((coming - (i / (N_CARDS - 1)) * 0.5) / 0.5);
      const arrive = 1 - (1 - a) * (1 - a) * (1 - a);
      // out: one after another
      const q = clamp01((going - (sh.go / (N_CARDS - 1)) * 0.62) / 0.38);
      const u = lerp(smooth(q), q, 0.35);
      // where it hangs: it is never quite still
      const drift = time * 0.0011 + seed[i];
      const sway = time ? 1 : 0;
      viewer.at(sh.x + Math.sin(drift * 0.7) * 0.003 * sway, sh.y + Math.sin(drift) * 0.005 * sway, sh.depth, hang);
      viewer.at(from[i].x, from[i].y, from[i].z, p);
      p.lerp(hang, arrive);
      quat.copy(viewer.quat).multiply(tmpQ.copy(spin[i]).slerp(rest[i], arrive));
      if (sway) quat.multiply(tmpQ.setFromEuler(eul.set(Math.sin(drift * 0.8) * 0.01, Math.sin(drift * 0.6 + 1) * 0.016, 0)));
      const tall = viewer.tall(sh.depth) * sh.h;
      const page = isPage(sh.cell);
      sc.set(tall * (page ? PAGE_ASPECT : PHOTO_ASPECT), tall, 1);
      let sink = 1;
      if (u > 0) {
        // over to the machine: up a little first, over the slot, then in
        const iu = 1 - u;
        P1.copy(p).lerp(P2, 0.45).addScaledVector(viewer.up, 0.3);
        p.multiplyScalar(iu * iu * iu).addScaledVector(P1, 3 * iu * iu * u).addScaledVector(P2, 3 * iu * u * u).addScaledVector(P3, u * u * u);
        quat.slerp(endQ, smooth(u * 1.2));
        sink = 1 - seg(u, 0.93, 1);
        const k = smooth(Math.min(1, u * 1.4));
        sc.set(lerp(sc.x, page ? 0.32 : 0.4, k), lerp(sc.y, page ? 0.425 : 0.302, k) * lerp(0.25, 1, sink), 1);
      }
      m4.compose(p, quat, sc);
      cards.setMatrixAt(i, m4);
      const shown = a <= 0 || q >= 1 ? 0 : Math.min(1, a * 5) * sink;
      fade[i] = shown;
      // big and near, a sheet is almost flat; in flight it curls; in the slot it is flat again
      flat[i] = Math.max(0.86 * arrive * (1 - smooth(u * 3)), smooth(u * 1.2));
      // the eye follows the file into the machine: what was out of focus comes sharp, what was dim comes into the light
      const follow = smooth(u * 1.6);
      soft[i * 2] = sh.blur * (1 - follow) * (0.6 + 0.4 * arrive);
      soft[i * 2 + 1] = lerp(sh.dim, 1, follow);
      if (sh.shadow) {
        // its shadow: a little behind it, a little lower, wider than the sheet
        hang.copy(p).addScaledVector(viewer.up, -sc.y * 0.05).addScaledVector(q3.set(0, 0, -1).applyQuaternion(viewer.quat), 0.03);
        m4.compose(hang, quat, q3.set(sc.x * 1.22, sc.y * 1.2, 1));
        shades.setMatrixAt(s, m4);
        shadeFade[s] = shown * arrive * (1 - smooth(u * 2.5)) * 0.62;
        s++;
      }
    }
    cards.instanceMatrix.needsUpdate = shades.instanceMatrix.needsUpdate = true;
    fadeAttr.needsUpdate = flatAttr.needsUpdate = softAttr.needsUpdate = shadeAttr.needsUpdate = true;
    cards.visible = shades.visible = coming > 0 && going < 1;

    // the machine comes into the light for the Upload stop only; its slot is awake while the file goes in
    const lit = machineLightAt(t);
    group.visible = lit > 0.002;
    const feeding = seg(t, FILE_OUT[0], FILE_OUT[0] + 0.03) * (1 - seg(t, FILE_OUT[1] - 0.005, FILE_OUT[1] + 0.025));
    const shimmer = 0.9 + 0.1 * Math.sin(time * 0.006);
    for (const skin of skins) {
      skin.envMapIntensity = lit * look.machine.env;
      skin.emissiveIntensity = lit * look.machine.light * (1 + feeding * look.machine.slot * shimmer);
    }
  }

  return {
    group: root,
    body: gltf.scene,
    set,
    slotWorld(out) { return out.copy(SLOT).applyMatrix4(group.matrixWorld); },
    dispose() { for (const d of disposables) d.dispose(); casefile.dispose(); hero.dispose(); cards.dispose(); shades.dispose(); },
  };
}
