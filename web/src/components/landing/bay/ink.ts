import * as THREE from "three";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { Reflector } from "three/addons/objects/Reflector.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/addons/libs/meshopt_decoder.module.js";
import type { Bay } from "./index";
import { BOT_R } from "./bot";
import { buildFaceBot } from "./bot-face";
import { buildCar, soundNormals, type Part } from "./car";
import { darkBacks, type Finishes } from "./car-looks";
import { CAPPED, capSurfaces, guardBloom, guardMirror, guardOutput } from "./hdr";
import { clamp01, lerp, rng, smooth } from "./math";
import { bake, keepReflections } from "./reflections";

/**
 * The picture behind the account pages, and only that: the car in its net of light under the ball, one moment of the
 * scan, held still. The page shows it as its negative, in ink on white, so it has its own light, paint, net and room,
 * and its own car file: the landing page's scene (index.ts) and its car can change without touching it. The page's css
 * knows where the ball sits in this frame (24.4 % / 19.4 %): keep the camera and the ball where they are.
 * The car turns by hand (`setSpin`), the ball drifts a little round it on its own (`setBotDrift`).
 */

/** The car this picture was drawn with. It is older than the one on the landing page, and it stays: the net shows every edge of it. */
const CAR_FILE = "/landing/car-ink.glb";

const TAU = Math.PI * 2;
const RAD = Math.PI / 180;

const PAPER = new THREE.Color(0x07090c); // the dark that turns into the page's white
const ICE = new THREE.Color(0xbfe9ff);
const glow = (c: THREE.Color, k: number) => c.clone().multiplyScalar(k);

const CAMERA = { pos: [0.4, 1.3, -7.9], look: [-0.1, 0.9, 0], fov: 30, shift: [0.1, -0.03] } as const;
const HEADING = 50 * RAD; // how far the turntable stands turned before a hand touches it
const TABLE_R = 2.78;
// the ball's place: on an ellipse round the car, off the nose and high, its light on the damaged corner
const ORBIT_A = 2.75;
const ORBIT_B = 1.6;
const PERCH = 16 * RAD;
const SCAN_FROM = -150 * RAD;
const SWEPT = 526 * RAD; // the light has been all the way round once and on to its place
const UP = new THREE.Vector3(0, 1, 0);

/** This picture's own finishes: a dark paint, so the net of light on it reads as a drawing once it is turned round. */
const INK_FINISHES: Finishes = {
  paint: { rgb: [0.134, 0.129, 0.144], metalness: 0.55, roughness: 0.42, clearcoat: 1, clearcoatRoughness: 0.07 },
  glass: { color: 0x070b10, metalness: 0, roughness: 0.1, clearcoat: 0.4, clearcoatRoughness: 0.05, specularIntensity: 0.6 },
  gloss: { color: 0x08090b, metalness: 0, roughness: 0.25, clearcoat: 0.6, clearcoatRoughness: 0.1 },
  satin: { color: 0x0b0d10, metalness: 0, roughness: 0.62 },
  chrome: { color: 0xc9d2da, metalness: 1, roughness: 0.16 },
  darkChrome: { color: 0x3a4048, metalness: 1, roughness: 0.22 },
  alloy: { color: 0x5d646d, metalness: 1, roughness: 0.28, clearcoat: 0.6, clearcoatRoughness: 0.15 },
  disc: { color: 0x5b6067, metalness: 1, roughness: 0.42 },
  tyre: { color: 0x0a0a0b, metalness: 0, roughness: 0.86 },
  mesh: { color: 0x050607, metalness: 0.2, roughness: 0.5 },
  drl: { color: 0x111316, metalness: 0, roughness: 1, emissive: 0xdff4ff, emissiveIntensity: 4 },
  grilleLed: { color: 0x111316, metalness: 0.6, roughness: 0.3, emissive: 0xdff4ff, emissiveIntensity: 0.9 },
  headGlow: { color: 0x20242a, metalness: 0.5, roughness: 0.3, emissive: 0xdff4ff, emissiveIntensity: 1.6 },
  tailGlow: { color: 0x1a0203, metalness: 0, roughness: 0.3, emissive: 0xff1a12, emissiveIntensity: 2.6 },
  headCover: { color: 0x0c1016, metalness: 0, roughness: 0.06, opacity: 0.3, clearcoat: 1, clearcoatRoughness: 0.03 },
  tailCover: { color: 0x3a0306, metalness: 0, roughness: 0.06, opacity: 0.45, clearcoat: 1, clearcoatRoughness: 0.03, emissive: 0xff1a12, emissiveIntensity: 0.5 },
  clearLens: { color: 0xffffff, metalness: 0, roughness: 0.05, opacity: 0.08, clearcoat: 1, clearcoatRoughness: 0.03 },
};
/** the backs of these are dimmed: a panel's inside should not shine like paint */
const BACKS = ["paint", "glass", "gloss", "satin", "alloy", "darkChrome", "chrome", "mesh"];

/** What the paint mirrors here: three ceiling tubes and soft walls of light. */
function environment(renderer: THREE.WebGLRenderer): THREE.Texture {
  const s = new THREE.Scene();
  s.background = new THREE.Color(0x020304);
  const strip = (w: number, h: number, pos: [number, number, number], rot: [number, number, number], k: number, c = ICE, map: THREE.Texture | null = null) => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: glow(c, k), side: THREE.DoubleSide, map }));
    m.position.set(...pos);
    m.rotation.set(...rot);
    s.add(m);
  };
  // a soft box: its light falls off to its edges, so its reflection in the paint ends in a gradient and not in a cut
  const soft = (() => {
    const c = document.createElement("canvas");
    c.width = 256; c.height = 64;
    const g = c.getContext("2d")!;
    const a = g.createLinearGradient(0, 0, 256, 0);
    a.addColorStop(0, "#000"); a.addColorStop(0.18, "#fff"); a.addColorStop(0.82, "#fff"); a.addColorStop(1, "#000");
    g.fillStyle = a; g.fillRect(0, 0, 256, 64);
    const b = g.createLinearGradient(0, 0, 0, 64);
    b.addColorStop(0, "rgba(0,0,0,1)"); b.addColorStop(0.3, "rgba(0,0,0,0)"); b.addColorStop(0.7, "rgba(0,0,0,0)"); b.addColorStop(1, "rgba(0,0,0,1)");
    g.fillStyle = b; g.fillRect(0, 0, 256, 64);
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace;
    return t;
  })();
  strip(10, 4.2, [0, 4.7, 0], [Math.PI / 2, 0, 0], 1.5, ICE, soft);
  for (const z of [-2.2, 0.2, 2.6]) strip(9, 0.3, [0, 4.2, z], [Math.PI / 2, 0, 0], 2.8);
  strip(14, 2.6, [0, 2.6, -9], [0, 0, 0], 2.3, ICE, soft);
  strip(15, 0.22, [0, 1.25, -6.5], [0, 0, 0], 4.2);
  strip(14, 1.6, [0, 0.35, -7.5], [0.5, 0, 0], 0.6, ICE, soft);
  strip(6, 3.2, [9, 2.5, 0], [0, -Math.PI / 2, 0], 2.3, ICE, soft);
  strip(6, 3.2, [-9, 2.5, 0], [0, Math.PI / 2, 0], 2.3, ICE, soft);
  strip(14, 0.5, [0, 3.0, 8.5], [0, Math.PI, 0], 3.4);
  strip(10, 1.2, [0, 0.7, 9], [0, Math.PI, 0], 0.6, new THREE.Color(0x6f8aa5));
  const tex = bake(renderer, s, 0.03);
  soft.dispose();
  s.traverse((o) => {
    const m = o as THREE.Mesh;
    if (m.isMesh) { m.geometry.dispose(); (m.material as THREE.Material).dispose(); }
  });
  return tex;
}

/** The turntable's drawing: a rim, a degree scale, four index marks and the centre line. */
function turntable(): THREE.CanvasTexture {
  const S = 2048;
  const M = 7; // metres covered
  const c = document.createElement("canvas");
  c.width = c.height = S;
  const g = c.getContext("2d")!;
  const k = S / M;
  const r = rng(7);
  g.clearRect(0, 0, S, S);
  g.translate(S / 2, S / 2);
  const ink = (a: number) => `rgba(160,180,198,${a})`;
  const ring = (rad: number, w: number, a: number) => { g.strokeStyle = ink(a); g.lineWidth = w * k; g.beginPath(); g.arc(0, 0, rad * k, 0, Math.PI * 2); g.stroke(); };
  ring(TABLE_R, 0.03, 0.5);
  ring(TABLE_R - 0.3, 0.008, 0.26);
  ring(TABLE_R + 0.09, 0.006, 0.2);
  for (let d = 0; d < 360; d += 2) {
    const a = (d * Math.PI) / 180;
    const len = d % 30 === 0 ? 0.24 : d % 10 === 0 ? 0.13 : 0.06;
    g.strokeStyle = ink(d % 30 === 0 ? 0.62 : 0.36);
    g.lineWidth = (d % 30 === 0 ? 0.016 : 0.009) * k;
    g.beginPath();
    g.moveTo(Math.cos(a) * (TABLE_R - 0.035) * k, Math.sin(a) * (TABLE_R - 0.035) * k);
    g.lineTo(Math.cos(a) * (TABLE_R - 0.035 - len) * k, Math.sin(a) * (TABLE_R - 0.035 - len) * k);
    g.stroke();
  }
  g.fillStyle = ink(0.6);
  for (let q = 0; q < 4; q++) {
    g.save(); g.rotate((q * Math.PI) / 2);
    g.beginPath(); g.moveTo((TABLE_R - 0.36) * k, 0); g.lineTo((TABLE_R - 0.5) * k, -0.05 * k); g.lineTo((TABLE_R - 0.5) * k, 0.05 * k); g.closePath(); g.fill();
    g.restore();
  }
  g.strokeStyle = ink(0.34);
  g.lineWidth = 0.014 * k;
  g.setLineDash([0.2 * k, 0.15 * k]);
  g.beginPath(); g.moveTo(-(TABLE_R - 0.6) * k, 0); g.lineTo((TABLE_R - 0.6) * k, 0); g.stroke();
  g.setLineDash([]);
  g.setTransform(1, 0, 0, 1, 0, 0);
  // wear: knock small holes out of the paint
  g.globalCompositeOperation = "destination-out";
  for (let i = 0; i < 2200; i++) {
    g.fillStyle = `rgba(0,0,0,${0.25 + r() * 0.6})`;
    const w = 2 + r() * 9;
    g.fillRect(r() * S, r() * S, w, 1 + r() * 4);
  }
  g.globalCompositeOperation = "source-over";
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 8;
  return t;
}

/** The bay this picture stands in: mirror floor, turntable, tubes overhead, ribbed wall, dust. */
function room() {
  const group = new THREE.Group();
  const disposables: { dispose(): void }[] = [];
  const keep = <T extends { dispose(): void }>(x: T) => { disposables.push(x); return x; };
  const flat = (m: THREE.Mesh, y: number, order = 0) => { m.rotation.x = -Math.PI / 2; m.position.y = y; m.renderOrder = order; return m; };

  const reflector = new Reflector(keep(new THREE.PlaneGeometry(60, 60)), { textureWidth: 1024, textureHeight: 1024, clipBias: 0.003, color: 0x6a737d, multisample: 4 });
  flat(reflector, -0.002);
  group.add(reflector);
  const floor = flat(new THREE.Mesh(keep(new THREE.PlaneGeometry(60, 60)), keep(new THREE.MeshStandardMaterial({ color: 0x090b0e, roughness: 0.78, metalness: 0, transparent: true, opacity: 0.8 }))), 0);
  floor.receiveShadow = true;
  group.add(floor);

  const table = new THREE.Group();
  group.add(table);
  table.add(flat(new THREE.Mesh(keep(new THREE.PlaneGeometry(7, 7)), keep(new THREE.MeshBasicMaterial({ map: keep(turntable()), transparent: true, depthWrite: false, opacity: 0.85 }))), 0.003, 1));
  // the fixed pointer the scale turns past
  const pointer = flat(new THREE.Mesh(keep(new THREE.CircleGeometry(0.07, 3)), keep(new THREE.MeshBasicMaterial({ color: glow(ICE, 0.75), transparent: true, opacity: 0.8, depthWrite: false }))), 0.004, 1);
  pointer.rotation.z = Math.PI / 2;
  pointer.position.z = -(TABLE_R + 0.24);
  group.add(pointer);

  const radial = (w: number, h: number, draw: (g: CanvasRenderingContext2D) => void) => {
    const c = document.createElement("canvas");
    c.width = w; c.height = h;
    draw(c.getContext("2d")!);
    return keep(new THREE.CanvasTexture(c));
  };
  // the pool of light the tubes throw on the floor round the car
  const poolTex = radial(256, 256, (g) => {
    const grd = g.createRadialGradient(128, 128, 0, 128, 128, 128);
    grd.addColorStop(0, "rgba(255,255,255,1)"); grd.addColorStop(0.45, "rgba(255,255,255,0.42)"); grd.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = grd; g.fillRect(0, 0, 256, 256);
  });
  const pool = flat(new THREE.Mesh(keep(new THREE.PlaneGeometry(13, 8.5)), keep(new THREE.MeshBasicMaterial({ map: poolTex, color: glow(ICE, 0.085), transparent: true, depthWrite: false, blending: THREE.AdditiveBlending }))), 0.004, 1);
  pool.position.x = 0.2;
  group.add(pool);
  // the contact shadow under the car
  const blobTex = radial(256, 128, (g) => {
    const grd = g.createRadialGradient(128, 64, 4, 128, 64, 126);
    grd.addColorStop(0, "rgba(0,0,0,0.9)"); grd.addColorStop(0.55, "rgba(0,0,0,0.55)"); grd.addColorStop(1, "rgba(0,0,0,0)");
    g.fillStyle = grd; g.save(); g.translate(128, 64); g.scale(1, 0.5); g.translate(-128, -64); g.fillRect(0, -64, 256, 256); g.restore();
  });
  table.add(flat(new THREE.Mesh(keep(new THREE.PlaneGeometry(6.0, 3.0)), keep(new THREE.MeshBasicMaterial({ map: blobTex, transparent: true, depthWrite: false }))), 0.005, 2));

  const tubes = keep(new THREE.MeshBasicMaterial({ color: glow(ICE, 3.2), toneMapped: false }));
  for (const z of [-2.2, 0.2, 2.6]) {
    const tube = new THREE.Mesh(keep(new THREE.BoxGeometry(6.4, 0.05, 0.1)), tubes);
    tube.position.set(-0.2, 3.5, z);
    const housing = new THREE.Mesh(keep(new THREE.BoxGeometry(6.7, 0.07, 0.3)), keep(new THREE.MeshStandardMaterial({ color: 0x0c0f13, roughness: 0.6, metalness: 0.5 })));
    housing.position.set(-0.2, 3.56, z);
    group.add(tube, housing);
  }
  const ribs = new THREE.InstancedMesh(keep(new THREE.BoxGeometry(0.42, 5.2, 0.12)), keep(new THREE.MeshStandardMaterial({ color: 0x10151b, roughness: 0.7, metalness: 0.3 })), 44);
  const mtx = new THREE.Matrix4();
  for (let i = 0; i < 44; i++) { mtx.makeTranslation(-11 + i * 0.5, 2.6, 6.2 + (i % 2) * 0.06); ribs.setMatrixAt(i, mtx); }
  group.add(ribs);

  const N = 170;
  const r = rng(21);
  const dp = new Float32Array(N * 3);
  for (let i = 0; i < N; i++) { dp[i * 3] = (r() - 0.5) * 12; dp[i * 3 + 1] = 0.2 + r() * 3.2; dp[i * 3 + 2] = (r() - 0.5) * 9; }
  const dg = keep(new THREE.BufferGeometry());
  dg.setAttribute("position", new THREE.BufferAttribute(dp, 3));
  const dust = new THREE.Points(dg, keep(new THREE.PointsMaterial({ color: glow(ICE, 1.2), size: 0.009, transparent: true, opacity: 0.32, depthWrite: false, sizeAttenuation: true })));
  group.add(dust);

  return { group, table, dust, reflector, dispose() { for (const d of disposables) d.dispose(); ribs.dispose(); reflector.dispose(); } };
}

/** The net: a line every 10 cm along, across and up the car, finer near the light. No drawn line where the light falls: as a negative that is a hard black stripe. */
function netMaterial(u: { uDir: THREE.IUniform<THREE.Vector2>; uTime: THREE.IUniform<number>; uSpin: THREE.IUniform<number> }) {
  return new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2,
    uniforms: { ...u, uTheta0: { value: SCAN_FROM }, uSwept: { value: SWEPT }, uIce: { value: glow(ICE, 1) } },
    vertexShader: `
      uniform float uSpin;
      varying vec3 vCar; varying vec3 vN; varying vec3 vV;
      void main(){
        vec4 w = modelMatrix * vec4(position, 1.0);
        // a mesh has the odd point with no direction at all: it is given one, or the whole face comes out "not a number"
        vec3 n = mat3(modelMatrix) * normal;
        n = dot(n, n) > 1e-12 ? normalize(n) : vec3(0.0, 1.0, 0.0);
        vV = normalize(cameraPosition - w.xyz);
        // back onto the turntable: the net belongs to the car, not to the room
        float c = cos(uSpin), s = sin(uSpin);
        vCar = vec3(w.x * c - w.z * s, w.y, w.x * s + w.z * c);
        vN = vec3(n.x * c - n.z * s, n.y, n.x * s + n.z * c);
        gl_Position = projectionMatrix * viewMatrix * w;
      }`,
    fragmentShader: `
      uniform vec2 uDir; uniform float uTheta0; uniform float uSwept; uniform float uTime; uniform float uSpin; uniform vec3 uIce;
      varying vec3 vCar; varying vec3 vN; varying vec3 vV;
      float ln(float c, float k){ float d = abs(fract(c - 0.5) - 0.5); return 1.0 - smoothstep(0.0, fwidth(c) * k, d); }
      float hash(vec3 p){ return fract(sin(dot(p, vec3(12.9898, 78.233, 37.719))) * 43758.5453); }
      // a square is written as a square: pow() of a number below zero is not defined, and some graphics cards answer "not a number"
      float sq(float x){ return x * x; }
      ${CAPPED}
      void main(){
        vec3 p = vCar / 0.1;
        // between two points that face opposite ways the direction passes through nothing
        vec3 n = dot(vN, vN) > 1e-10 ? normalize(vN) : vec3(0.0, 1.0, 0.0);
        // a family of lines fades out where the surface lies flat against it
        vec3 keep = smoothstep(0.03, 0.45, 1.0 - n * n);
        vec3 l = vec3(ln(p.x, 1.2), ln(p.y, 1.2), ln(p.z, 1.2)) * keep;
        vec3 m = vec3(ln(p.x, 3.0), ln(p.y, 3.0), ln(p.z, 3.0)) * keep;
        float line = max(l.x, max(l.y, l.z));
        float dotv = max(m.x * m.y, max(m.x * m.z, m.y * m.z));
        float cs = cos(uSpin), sn = sin(uSpin);
        vec3 v = normalize(vV);
        v = vec3(v.x * cs - v.z * sn, v.y, v.x * sn + v.z * cs);
        float fres = sq(max(0.0, 1.0 - abs(dot(n, v))));
        // the light went round the car: how long ago it passed this point's bearing says how strong the net is there
        float th = mod(atan(vCar.z, vCar.x) - uTheta0, 6.2831853);
        float jit = (hash(floor(p)) - 0.5) * 0.5;
        float lead = uSwept - th;
        float seen = smoothstep(0.0, 0.34, lead + jit * 0.4);
        float born = max(smoothstep(0.0, 1.0, th + jit), smoothstep(0.0, 0.34, lead - 6.2831853 + jit * 0.4));
        float since = mod(lead, 6.2831853);
        float read = seen * born * (0.3 + 0.7 * exp(-since / 1.1) * smoothstep(0.0, 0.3, since));
        // the light itself: the upright sheet from the ball to the middle of the car
        float off = dot(vCar.xz, vec2(-uDir.y, uDir.x));
        float facing = step(0.0, dot(vCar.xz, uDir));
        float glowband = exp(-sq(off / 0.14)) * facing;
        vec3 pf = vCar / 0.025;
        vec3 lf = vec3(ln(pf.x, 1.1), ln(pf.y, 1.1), ln(pf.z, 1.1)) * keep;
        float fine = max(lf.x, max(lf.y, lf.z));
        float near = exp(-sq(off / 0.42)) * facing;
        float cell = step(0.9, hash(floor(pf * 0.5) + floor(uTime * 9.0)));
        float spark = step(0.985, hash(floor(vCar / 0.012) + floor(uTime * 14.0)));
        vec3 col = uIce * (line * 0.3 + dotv * 1.4 + fres * 0.22) * read;
        col += uIce * near * (fine * 0.34 + cell * 0.3 + line * 0.3) * 0.5;
        col += uIce * glowband * (0.3 + spark * 2.6) * 0.5;
        // the belly of the car shows in the mirror floor as a field of light that has thinned to nothing before its own edge
        float belly = smoothstep(-0.35, -0.8, n.y);
        float under = 1.0 - smoothstep(0.42, 0.98, length(vec2(vCar.x / 2.05, vCar.z / 0.86)));
        col *= mix(1.0, under * 1.5, belly);
        gl_FragColor = capped(vec4(col, 1.0));
      }`,
  });
}

/** Points spread evenly over the car's skin, in the car's own space: where the motes under the light leave from. */
function skinPoints(parts: Part[], count: number) {
  const tri: number[] = [];
  const cum: number[] = [];
  let total = 0;
  const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3(), ab = new THREE.Vector3(), ac = new THREE.Vector3();
  for (const p of parts) {
    if (/^(wheel|under|mirror)/.test(p.name)) continue;
    const pos = p.mesh.geometry.attributes.position;
    const idx = p.mesh.geometry.index;
    p.mesh.updateWorldMatrix(true, false);
    const n = idx ? idx.count : pos.count;
    const stride = 3 * Math.max(1, Math.floor(n / 3 / 5000)); // a few thousand triangles a part are plenty
    for (let i = 0; i + 2 < n; i += stride) {
      a.fromBufferAttribute(pos, idx ? idx.getX(i) : i).applyMatrix4(p.mesh.matrixWorld);
      b.fromBufferAttribute(pos, idx ? idx.getX(i + 1) : i + 1).applyMatrix4(p.mesh.matrixWorld);
      c.fromBufferAttribute(pos, idx ? idx.getX(i + 2) : i + 2).applyMatrix4(p.mesh.matrixWorld);
      const area = ab.subVectors(b, a).cross(ac.subVectors(c, a)).length() * 0.5;
      if (!(area > 1e-9)) continue;
      total += area;
      cum.push(total);
      tri.push(a.x, a.y, a.z, b.x, b.y, b.z, c.x, c.y, c.z);
    }
  }
  const r = rng(31);
  const P = new Float32Array(count * 3);
  const N = new Float32Array(count * 3);
  const S = new Float32Array(count * 2);
  for (let k = 0; k < count && cum.length; k++) {
    const want = r() * total;
    let lo = 0, hi = cum.length - 1;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (cum[mid] < want) lo = mid + 1; else hi = mid; }
    const o = lo * 9;
    a.set(tri[o], tri[o + 1], tri[o + 2]); b.set(tri[o + 3], tri[o + 4], tri[o + 5]); c.set(tri[o + 6], tri[o + 7], tri[o + 8]);
    let u = r(), v = r();
    if (u + v > 1) { u = 1 - u; v = 1 - v; }
    ab.subVectors(b, a); ac.subVectors(c, a);
    const nx = ab.clone().cross(ac).normalize();
    a.addScaledVector(ab, u).addScaledVector(ac, v);
    // keep the normal that points away from the car's axis
    if (nx.x * a.x * 0.3 + nx.y * (a.y - 0.7) + nx.z * a.z < 0) nx.negate();
    P.set([a.x, a.y, a.z], k * 3);
    N.set([nx.x, nx.y, nx.z], k * 3);
    S.set([r(), r()], k * 2);
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(P, 3));
  geo.setAttribute("aN", new THREE.BufferAttribute(N, 3));
  geo.setAttribute("aSeed", new THREE.BufferAttribute(S, 2));
  return geo;
}

export async function createInkBay(canvas: HTMLCanvasElement): Promise<Bay> {
  const loader = new GLTFLoader();
  loader.setMeshoptDecoder(MeshoptDecoder);
  const carFile = await loader.loadAsync(CAR_FILE);

  capSurfaces();
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: false, alpha: false, powerPreference: "high-performance" });
  let maxRatio = 2;
  renderer.setClearColor(PAPER, 1);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.25;

  const scene = new THREE.Scene();
  scene.background = PAPER.clone();
  scene.fog = new THREE.FogExp2(PAPER.getHex(), 0.07);
  const env = keepReflections(canvas, scene, () => environment(renderer), () => render(lastTime));
  scene.environmentIntensity = 1.6;
  const camera = new THREE.PerspectiveCamera(CAMERA.fov, 1, 0.1, 80);

  scene.add(new THREE.HemisphereLight(0x9fb4c8, 0x0a0c10, 0.4));
  const key = new THREE.DirectionalLight(0xdff3ff, 0.2);
  key.position.set(2.2, 6.5, -3.2);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  key.shadow.camera.left = -4.8; key.shadow.camera.right = 4.8; key.shadow.camera.top = 4.8; key.shadow.camera.bottom = -4.8;
  key.shadow.camera.near = 1; key.shadow.camera.far = 14;
  key.shadow.bias = -0.0004; key.shadow.normalBias = 0.02;
  const rim = new THREE.DirectionalLight(0xbfe9ff, 0.3);
  rim.position.set(-5, 3, 5);
  scene.add(key, rim);

  const uDir = { value: new THREE.Vector2(1, 0) }, uTime = { value: 0 }, uSpin = { value: 0 };
  const net = netMaterial({ uDir, uTime, uSpin });
  const car = buildCar(carFile, { finishes: INK_FINISHES, surface: (m, finish) => { if (BACKS.includes(finish)) darkBacks(m); } });
  for (const p of car.parts) {
    const over = new THREE.Mesh(p.mesh.geometry, net);
    over.renderOrder = 4;
    p.mesh.castShadow = p.mesh.receiveShadow = true;
    p.mesh.add(over);
  }
  if (car.frame) car.frame.visible = false;
  const moteGeo = skinPoints(car.parts, 12000);
  scene.add(car.group);
  const bay = room();
  scene.add(bay.group);
  const bot = buildFaceBot({ ink: true });
  scene.add(bot.group);

  // ── the light from the ball: an upright fan of rays, a soft beam down its middle, and motes that lift off the paint under it
  const fanGeo = new THREE.BufferGeometry();
  fanGeo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(9), 3));
  fanGeo.setAttribute("aB", new THREE.BufferAttribute(new Float32Array([1, 0, 0, 0, 1, 0, 0, 0, 1]), 3));
  const light = { transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending } as const;
  const fanMat = new THREE.ShaderMaterial({
    ...light,
    uniforms: { uColor: { value: glow(ICE, 1) }, uTime, uFace: { value: 1 } },
    vertexShader: "attribute vec3 aB; varying vec3 vB; void main(){ vB = aB; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
    fragmentShader: `
      uniform vec3 uColor; uniform float uTime; uniform float uFace; varying vec3 vB;
      float hash(float n){ return fract(sin(n * 127.1) * 43758.5453); }
      ${CAPPED}
      void main(){
        // rays from the ball: hair-fine threads, a few of them bright, and pulses of light running out along them
        float ray = vB.z / max(1e-4, vB.y + vB.z);
        float along = 1.0 - vB.x;
        float id = floor(ray * 150.0);
        float thread = smoothstep(0.42, 0.5, abs(fract(ray * 150.0) - 0.5) * -1.0 + 0.5) * (0.25 + 0.75 * step(0.72, hash(id)));
        float wide = 0.5 + 0.5 * sin(ray * 46.0 + uTime * 1.3);
        float run = 0.55 + 0.45 * smoothstep(0.6, 1.0, sin(along * 34.0 - uTime * 7.0 + hash(id) * 6.28));
        // no outline anywhere: the light thins out to nothing at both sides and well before its far end
        float edge = smoothstep(0.0, 0.22, ray) * smoothstep(1.0, 0.78, ray) * smoothstep(0.0, 0.42, vB.x);
        // at the very edge of the triangle the rasteriser may hand over a hair less than zero
        float nearBall = pow(max(vB.x, 0.0), 2.2);
        float sheet = 0.035 + 0.05 * wide + thread * run * 0.26;
        gl_FragColor = capped(vec4(uColor * uFace * (sheet * (0.45 + 1.6 * nearBall)) * edge, 1.0));
      }`,
  });
  const fan = new THREE.Mesh(fanGeo, fanMat);
  const beamGeo = new THREE.BufferGeometry();
  beamGeo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(12), 3));
  beamGeo.setAttribute("uv", new THREE.BufferAttribute(new Float32Array([0, 0, 0, 1, 1, 0, 1, 1]), 2));
  beamGeo.setIndex([0, 2, 1, 1, 2, 3]);
  const beamMat = new THREE.ShaderMaterial({
    ...light,
    uniforms: { uColor: { value: glow(ICE, 1) } },
    vertexShader: "varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
    fragmentShader: `
      uniform vec3 uColor; varying vec2 vUv;
      ${CAPPED}
      void main(){
        float ya = (vUv.y - 0.5) / 0.2;
        float fadeOut = smoothstep(1.0, 0.4, vUv.x) * smoothstep(0.0, 0.03, vUv.x);
        gl_FragColor = capped(vec4(uColor * exp(-ya * ya) * 0.16 * fadeOut, 1.0));
      }`,
  });
  const beam = new THREE.Mesh(beamGeo, beamMat);
  fan.frustumCulled = beam.frustumCulled = false;
  fan.renderOrder = beam.renderOrder = 5;
  scene.add(fan, beam);
  // the bright point on the ball's face where the light comes out
  const sparkTex = (() => {
    const c = document.createElement("canvas");
    c.width = c.height = 64;
    const g = c.getContext("2d")!;
    const grd = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    for (const [at, col] of [[0, "rgba(255,255,255,1)"], [0.1, "rgba(255,255,255,0.6)"], [0.35, "rgba(255,255,255,0.1)"], [1, "rgba(255,255,255,0)"]] as [number, string][]) grd.addColorStop(at, col);
    g.fillStyle = grd; g.fillRect(0, 0, 64, 64);
    return new THREE.CanvasTexture(c);
  })();
  const spark = new THREE.Sprite(new THREE.SpriteMaterial({ map: sparkTex, color: glow(ICE, 1), transparent: true, opacity: 0.8, blending: THREE.AdditiveBlending, depthWrite: false, depthTest: false }));
  spark.renderOrder = 7;
  scene.add(spark);
  const moteMat = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    uniforms: { uBall: { value: new THREE.Vector3() }, uDir, uTime, uPx: { value: 1 }, uColor: { value: glow(ICE, 1.5) } },
    vertexShader: `
      attribute vec3 aN; attribute vec2 aSeed;
      uniform vec3 uBall; uniform vec2 uDir; uniform float uTime; uniform float uPx;
      varying float vA;
      void main(){
        // only the paint under the light gives off motes: how near this point's bearing is to the ball's
        float d = abs(mod(atan(position.z, position.x) - atan(uDir.y, uDir.x) + 3.14159265, 6.2831853) - 3.14159265);
        float w = exp(-(d / 0.2) * (d / 0.2)) * step(d, 0.6);
        // each mote lives one short flight, over and over, at its own pace: off the paint, a little way out, then into the eye
        float k = fract(aSeed.x + uTime * (0.16 + 0.2 * aSeed.y));
        float e = k * k * (3.0 - 2.0 * k);
        vec3 p0 = position + aN * 0.012;
        vec3 p1 = position + aN * (0.2 + 0.3 * aSeed.y) + vec3(0.0, 0.1 + 0.2 * aSeed.x, 0.0);
        vec3 p = mix(mix(p0, p1, e), mix(p1, uBall, e), e);
        p += 0.035 * sin(k * 3.14159265) * vec3(sin(k * 9.0 + aSeed.x * 40.0), cos(k * 7.0 + aSeed.y * 30.0), sin(k * 8.0 + aSeed.x * 20.0));
        vec4 mv = modelViewMatrix * vec4(p, 1.0);
        gl_Position = projectionMatrix * mv;
        vA = w * smoothstep(0.0, 0.05, k) * (1.0 - smoothstep(0.82, 1.0, k)) * (0.55 + 0.45 * aSeed.y);
        gl_PointSize = max(1.0, uPx * mix(0.022, 0.009, e) / -mv.z) * step(0.004, vA);
      }`,
    fragmentShader: `
      uniform vec3 uColor; varying float vA;
      ${CAPPED}
      void main(){
        float r = length(gl_PointCoord - 0.5);
        gl_FragColor = capped(vec4(uColor * vA * smoothstep(0.5, 0.08, r), 1.0));
      }`,
  });
  const motes = new THREE.Points(moteGeo, moteMat);
  motes.frustumCulled = false;
  motes.renderOrder = 6;
  car.group.add(motes);

  scene.traverse((o) => { const g = (o as THREE.Mesh).geometry; if (g && g.isBufferGeometry) soundNormals(g); });

  const size = new THREE.Vector2();
  const target = new THREE.WebGLRenderTarget(4, 4, { type: THREE.HalfFloatType, samples: 4 });
  const composer = new EffectComposer(renderer, target);
  composer.addPass(new RenderPass(scene, camera));
  const bloom = new UnrealBloomPass(new THREE.Vector2(256, 256), 0.5, 0.6, 1.0);
  composer.addPass(bloom);
  const output = new OutputPass();
  composer.addPass(output);
  guardBloom(bloom);
  guardOutput(output);
  guardMirror(bay.reflector);

  const va = new THREE.Vector3(), vb = new THREE.Vector3(), vc = new THREE.Vector3(), gaze = new THREE.Vector3();
  const right = new THREE.Vector3(), ball = new THREE.Vector3(), muzzle = new THREE.Vector3(), ndc = new THREE.Vector3();
  const eye = new THREE.Vector3(...CAMERA.pos), look = new THREE.Vector3(...CAMERA.look);
  let W = 1, H = 1;
  let handSpin = 0;
  let drift: number | null = null; // null: the ball goes round with the turntable
  let fresh = true, start = 0, lastTime = 0, breath = 0;

  function pose(time: number) {
    const spin = HEADING + handSpin;
    car.group.rotation.y = bay.table.rotation.y = spin;
    car.group.updateMatrixWorld(true);
    uSpin.value = spin;

    // the ball: its place round the car, high off the nose
    const th = PERCH + (drift ?? 0);
    const c = Math.cos(th), s = Math.sin(th);
    const r = (ORBIT_A * ORBIT_B) / Math.sqrt(ORBIT_B * ORBIT_B * c * c + ORBIT_A * ORBIT_A * s * s);
    ball.set(r * c, 1.28 + 0.47 * s + 0.5, r * s);
    if (drift === null) ball.applyMatrix4(car.group.matrixWorld);
    else ball.applyAxisAngle(UP, HEADING);
    ball.y += Math.sin(time * (TAU / 4200) + 0.6) * 0.055 * (time ? 0.4 + 0.6 * breath : 0);
    bot.group.position.copy(ball);
    // turned from the viewer toward the car, a good half of the way and never past a profile, so its face stays in view
    va.set(0, lerp(0.75, ball.y, 0.35), 0).sub(ball).normalize();
    vb.copy(eye).sub(ball).normalize();
    const between = Math.max(-1, Math.min(1, va.dot(vb)));
    const turn = Math.min(Math.acos(between) * 0.5, 56 * RAD);
    vc.copy(va).addScaledVector(vb, -between);
    if (vc.lengthSq() < 1e-6) vc.copy(right);
    vc.normalize();
    gaze.copy(vb).multiplyScalar(Math.cos(turn)).addScaledVector(vc, Math.sin(turn)).multiplyScalar(2).add(ball);
    bot.group.lookAt(gaze);
    muzzle.subVectors(gaze, ball).normalize().multiplyScalar(BOT_R * 1.05).add(ball);
    muzzle.y += BOT_R * 0.08;
    bot.setFace({ mode: 1, open: 1, phase: (0.45 * 31 + time * 0.0006) % 1 });
    bot.light.color.copy(ICE);
    bot.light.intensity = 8.7;

    // its light
    va.copy(ball);
    car.group.worldToLocal(va);
    uDir.value.set(va.x, va.z).normalize();
    car.group.worldToLocal(moteMat.uniforms.uBall.value.copy(muzzle));
    spark.position.copy(muzzle);
    spark.scale.setScalar(BOT_R * (1.1 + 0.15 * Math.sin(uTime.value * 9)));
    (fanGeo.attributes.position.array as Float32Array).set([muzzle.x, muzzle.y, muzzle.z, 0, 1.55, 0, 0, 0.03, 0]);
    fanGeo.attributes.position.needsUpdate = true;
    // the fan is a flat sheet: seen along its own plane it would be one hard line, so there it fades out
    va.set(-muzzle.z, 0, muzzle.x).normalize();
    vb.subVectors(camera.position, muzzle).normalize();
    fanMat.uniforms.uFace.value = smooth(clamp01((Math.abs(va.dot(vb)) - 0.12) / 0.4));
    va.set(0, 0.8, 0);
    vb.subVectors(va, muzzle);
    vc.subVectors(camera.position, muzzle).cross(vb).normalize();
    (beamGeo.attributes.position.array as Float32Array).set([
      muzzle.x - vc.x * 0.035, muzzle.y - vc.y * 0.035, muzzle.z - vc.z * 0.035,
      muzzle.x + vc.x * 0.035, muzzle.y + vc.y * 0.035, muzzle.z + vc.z * 0.035,
      va.x - vc.x * 0.4, va.y - vc.y * 0.4, va.z - vc.z * 0.4,
      va.x + vc.x * 0.4, va.y + vc.y * 0.4, va.z + vc.z * 0.4,
    ]);
    beamGeo.attributes.position.needsUpdate = true;
  }

  function resize() {
    const w = canvas.clientWidth || 1;
    const h = canvas.clientHeight || 1;
    if (w === W && h === H) return;
    W = w; H = h;
    const ratio = Math.max(1, Math.min(window.devicePixelRatio || 1, maxRatio, Math.sqrt(3.6e6 / (w * h))));
    renderer.setPixelRatio(ratio);
    composer.setPixelRatio(ratio);
    renderer.setSize(w, h, false);
    renderer.getDrawingBufferSize(size);
    composer.setSize(w, h);
    bloom.resolution.set(size.x / 2, size.y / 2);
    moteMat.uniforms.uPx.value = size.y / (2 * Math.tan((32 * RAD) / 2));
  }

  function render(time: number) {
    resize();
    if (time) {
      const dt = lastTime ? Math.max(0, Math.min(100, time - lastTime)) : 16;
      lastTime = time;
      if (fresh) start = time;
      breath += (smooth((time - start - 140) / 650) - breath) * (1 - Math.exp(-dt / 240));
    } else breath = 0;
    fresh = false;
    // a breath of camera drift, never enough to change what the frame says
    camera.position.set(eye.x + (time ? Math.sin(time * 0.00021) * 0.07 : 0), eye.y + (time ? Math.sin(time * 0.00017 + 1.3) * 0.035 : 0), eye.z);
    camera.aspect = W / H;
    camera.lookAt(look);
    camera.setViewOffset(W, H, -CAMERA.shift[0] * W, -CAMERA.shift[1] * H, W, H);
    camera.updateProjectionMatrix();
    camera.updateMatrixWorld(true);
    right.setFromMatrixColumn(camera.matrixWorld, 0);
    uTime.value = time * 0.001;
    pose(time);
    if (time) {
      bay.dust.rotation.y = time * 0.000012;
      bay.dust.position.y = Math.sin(time * 0.00009) * 0.08;
    }
    composer.render();
  }

  resize();
  let steps = 0;
  return {
    // one moment, one picture: the page's progress, its logo and its mouse are the landing page's business
    setProgress() {}, setDock() {}, setPointer() {}, boxes: () => ({ car: [], form: [], ball: [], machine: [] }),
    setSpin(rad) { handSpin = rad; },
    setBotDrift(rad) { drift = rad; },
    botAt() { ndc.setFromMatrixPosition(bot.group.matrixWorld).project(camera); return [ndc.x * 0.5 + 0.5, 0.5 - ndc.y * 0.5]; },
    render,
    resize,
    sharpen: () => false,
    degrade() {
      if (steps >= 2) return false;
      steps++;
      if (steps === 1) maxRatio = 1;
      else { bloom.enabled = false; bay.reflector.visible = false; renderer.shadowMap.enabled = false; }
      W = 0; // force the next resize() to rebuild the buffers
      resize();
      return true;
    },
    dispose() {
      composer.dispose(); bloom.dispose(); bloom.materialHighPassFilter.dispose(); output.dispose(); target.dispose(); env.dispose();
      bay.dispose(); bot.dispose(); car.dispose();
      for (const x of [net, moteGeo, moteMat, fanGeo, fanMat, beamGeo, beamMat, spark.material, sparkTex, key.shadow]) x.dispose();
      renderer.dispose();
    },
  };
}
