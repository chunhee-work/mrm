import * as THREE from "three";
import { CAPPED } from "./hdr";
import type { Look } from "./looks";
import { light } from "./looks";
import { smooth } from "./math";

/**
 * The machine that takes the case file: a small document scanner made like the ball, white with one piece of black glass.
 * It stands on the floor on a dark foot set back under it; its top slopes to the viewer and a fine seam runs round between
 * top and body. In the top lies the glass, and in the glass is the slot, with rounded lips, walls and a depth of its own. A
 * round bar of light lies just inside the slot's front lip: the sheet slides in behind it and is lit by it. Drawn in code,
 * in metres; its origin is on the floor under its middle, it faces -z.
 */

/** Seen from above: half its width and depth, how far a corner reaches along each side, and how much its sides swell, in radians at a corner. */
type Plan = { w: number; d: number; corner: number; swell: number };
const BODY: Plan = { w: 0.43, d: 0.225, corner: 0.135, swell: 0.045 };
const SLOT: Plan = { w: 0.25, d: 0.022, corner: 0.019, swell: 0 };
/** the black glass round the slot, let into the top with a hair of a gap; it dips to the slot */
const GLASS: Plan = { w: 0.284, d: 0.054, corner: 0.048, swell: 0 };
const INLAY = { gap: 0.0014, dip: 0.004, edge: 0.003, rim: 0.0012, deep: 0.012 };
const FROM = 0.026; // the underside of the body
const TOP = 0.29; // the top, over its middle
/** how much the top falls towards the viewer, metres a metre, and how much it is domed */
const FALL = 0.34;
const DOME = 0.011;
/** the rounding of the edges: the lowest one, the top one, the slot's lips, the two at the seam */
const EDGE = { low: 0.03, high: 0.05, lip: 0.009, seam: 0.0032 };
/** the seam: how far below the top, how wide, how deep */
const SEAM = { below: 0.088, wide: 0.0034, deep: 0.013 };
/** the slot: how far behind the middle it is, how far it leans back, how deep one can look into it */
const MOUTH = { z: 0.035, lean: 0.24, deep: 0.13 };
/** the bar of light: how far below the lips, how far from the front wall, its radius */
const BAR = { below: 0.0072, from: 0.01, r: 0.0052 };
const FOOT = { inset: 0.036, r: 0.09 };

export type Plinth = {
  body: THREE.Group;
  /** what it leaves on the floor: its shadow */
  shadow: THREE.Mesh;
  /** the middle of the slot's mouth, and the way out of it, along which a sheet stands */
  slot: THREE.Vector3; out: THREE.Vector3;
  /** the two ends of the bar of light */
  bar: [THREE.Vector3, THREE.Vector3];
  /** the colour of that light now */
  glow: THREE.Color;
  /** `lit`: how much of the room's light it gets, 0..1; `awake`: how bright the slot is, 0 = as it waits, 1 = while a sheet goes in */
  set(lit: number, awake: number): void;
  dispose(): void;
};

type Point = { x: number; z: number; nx: number; nz: number };
const SIDE = 4, BEND = 18, FRONT = 9; // steps along half a short side, round a corner, along half a long side

/**
 * An outline with corners that begin and end without a break in their bend, as a pebble's or a phone's do: the direction it faces
 * turns slowly at first, fastest in the middle of the corner, and slowly again. Every outline has the same number of points, facing the same ways, so two of them can be joined.
 */
function outline({ w, d, corner, swell }: Plan): Point[] {
  const turn = Math.PI / 2 - 2 * swell;
  // each piece: from which way it faces to which, and how many steps
  const pieces: { at: (k: number) => number; n: number; len: number }[] = [
    { at: (k) => swell * k, n: SIDE, len: 0 },
    { at: (k) => swell + turn * smooth(k), n: BEND, len: 0 },
    { at: (k) => Math.PI / 2 - swell * (1 - k), n: FRONT, len: 0 },
  ];
  const FINE = 24;
  const sum = (p: { at: (k: number) => number }, f: (a: number) => number, a = 0, b = 1) => { let s = 0; for (let i = 0; i < FINE; i++) s += f(p.at(a + ((b - a) * (i + 0.5)) / FINE)); return (s / FINE) * (b - a); };
  const [sa, sb, sc] = pieces.map((p) => sum(p, Math.sin)), [ca, cb, cc] = pieces.map((p) => sum(p, Math.cos));
  pieces[1].len = corner / cb;
  // the two straight pieces are as long as it takes to be w wide and d deep
  const x = w - pieces[1].len * sb, z = d - pieces[1].len * cb, det = sa * cc - sc * ca;
  pieces[0].len = (x * cc - sc * z) / det;
  pieces[2].len = (sa * z - x * ca) / det;
  const quarter: Point[] = [];
  let px = w, pz = 0;
  for (const p of pieces) for (let i = 0; i < p.n; i++) {
    const a = p.at(i / p.n);
    quarter.push({ x: px, z: pz, nx: Math.cos(a), nz: Math.sin(a) });
    px -= p.len * sum(p, Math.sin, i / p.n, (i + 1) / p.n);
    pz += p.len * sum(p, Math.cos, i / p.n, (i + 1) / p.n);
  }
  quarter.push({ x: 0, z: d, nx: 0, nz: 1 });
  const back = [...quarter].reverse(), flip = (l: Point[], sx: number, sz: number) => l.slice(0, -1).map((p) => ({ x: p.x * sx, z: p.z * sz, nx: p.nx * sx, nz: p.nz * sz }));
  return [...flip(quarter, 1, 1), ...flip(back, -1, 1), ...flip(quarter, -1, -1), ...flip(back, 1, -1)];
}

/** A quarter of a rounded edge, bent the same way: which way it faces (0 = straight out, 1/4 turn = up), and how far in and up it has come. */
function edge(r: number, steps: number) {
  const at = (k: number) => (smooth(k) * Math.PI) / 2, FINE = 240, out: { a: number; in: number; up: number }[] = [];
  let i = 0, u = 0;
  const all: [number, number][] = [[0, 0]];
  for (let k = 0; k < FINE; k++) { const a = at((k + 0.5) / FINE); i += Math.sin(a); u += Math.cos(a); all.push([i, u]); }
  for (let s = 0; s <= steps; s++) { const [x, y] = all[Math.round((s / steps) * FINE)]; out.push({ a: at(s / steps), in: (x / i) * r, up: (y / u) * r }); }
  return out;
}

/** The slope and the dome of the top: how much higher a place on it is than its middle, and how steep it is there. */
function rise(x: number, z: number) {
  const u = x / BODY.w, v = z / BODY.d;
  return { y: FALL * z + DOME * (1 - u * u) * (1 - v * v), dx: (-2 * DOME * u * (1 - v * v)) / BODY.w, dz: FALL - (2 * DOME * v * (1 - u * u)) / BODY.d };
}

/** One ring of points: where, which way it faces, how much of the slope it follows (0 = level, 1 = as the top), and how much light gets to it. */
type Ring = { x: number; y: number; z: number; nx: number; ny: number; nz: number; top: number; shade: number }[];

function skin(rings: Ring[], from?: (r: Ring[number]) => [number, number, number]) {
  const pos: number[] = [], nor: number[] = [], shade: number[] = [], raw: number[] = [], index: number[] = [], n = rings[0].length;
  for (const ring of rings) for (const p of ring) {
    const h = rise(p.x, p.z), nx = p.nx - p.top * p.ny * h.dx, nz = p.nz - p.top * p.ny * h.dz, l = Math.hypot(nx, p.ny, nz) || 1;
    pos.push(p.x, p.y + p.top * h.y, p.z); nor.push(nx / l, p.ny / l, nz / l); shade.push(p.shade);
    if (from) raw.push(...from(p));
  }
  for (let j = 0; j + 1 < rings.length; j++) for (let i = 0; i < n; i++) {
    const p = j * n + i, q = j * n + ((i + 1) % n);
    index.push(p, p + n, q, q, p + n, q + n);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("normal", new THREE.Float32BufferAttribute(nor, 3));
  g.setAttribute("aShade", new THREE.Float32BufferAttribute(shade, 1));
  if (from) g.setAttribute("aSlot", new THREE.Float32BufferAttribute(raw, 3));
  g.setIndex(index);
  return g;
}

/** a ring round an outline, `inset` further in, facing `out` away from it and `up` */
const ring = (o: Point[], inset: number, y: number, out: number, up: number, top: number, shade: number): Ring =>
  o.map((p) => ({ x: p.x - p.nx * inset, y, z: p.z - p.nz * inset, nx: p.nx * out, ny: up, nz: p.nz * out, top, shade }));

/** the same ring of the slot, moved to its place: further down it is further forward, because the slot leans back */
const inSlot = (r: Ring): Ring => r.map((p) => ({ ...p, z: p.z + MOUTH.z + Math.min(p.y - TOP, 0) * Math.tan(MOUTH.lean) }));

function shapes() {
  const plan = outline(BODY), mouth = outline(SLOT), glass = outline(GLASS), seam = TOP - SEAM.below, half = SEAM.wide / 2;
  const low = edge(EDGE.low, 8), high = edge(EDGE.high, 14), tiny = edge(EDGE.seam, 4), lip = edge(EDGE.lip, 7), hem = edge(INLAY.edge, 4), thin = edge(INLAY.rim, 3);
  const lower: Ring[] = [ring(plan, EDGE.low + 0.03, FROM, 0, -1, 0, 0.1)];
  for (const e of [...low].reverse()) lower.push(ring(plan, e.in, FROM + EDGE.low - e.up, Math.cos(e.a), -Math.sin(e.a), 0, 0.3 + 0.35 * Math.cos(e.a)));
  for (const y of [0.075, 0.1]) lower.push(ring(plan, 0, y, 1, 0, y === 0.1 ? 0.12 : 0, y === 0.1 ? 0.92 : 0.82));
  for (const e of tiny) lower.push(ring(plan, e.in, seam - half - EDGE.seam + e.up, Math.cos(e.a), Math.sin(e.a), 1, 1 - 0.75 * Math.sin(e.a)));
  const lid: Ring[] = [];
  for (const e of [...tiny].reverse()) lid.push(ring(plan, e.in, seam + half + EDGE.seam - e.up, Math.cos(e.a), -Math.sin(e.a), 1, 1 - 0.85 * Math.sin(e.a)));
  for (const e of high) lid.push(ring(plan, e.in, TOP - EDGE.high + e.up, Math.cos(e.a), Math.sin(e.a), 1, 1));
  const between = (a: Ring, b: Ring, k: number): Ring => a.map((p, i) => ({ ...p, x: p.x + (b[i].x - p.x) * k, y: p.y + (b[i].y - p.y) * k, z: p.z + (b[i].z - p.z) * k, shade: p.shade + (b[i].shade - p.shade) * k }));
  const rim = ring(plan, EDGE.high, TOP, 0, 1, 1, 1), brink = inSlot(ring(glass, -INLAY.edge, TOP, 0, 1, 1, 1));
  for (let k = 1; k < 8; k++) lid.push(between(rim, brink, k / 8));
  // over a small edge down into the gap round the glass
  for (const e of [...hem].reverse()) lid.push(inSlot(ring(glass, -e.in, TOP - INLAY.edge + e.up, -Math.cos(e.a), Math.sin(e.a), 1, 0.15 + 0.85 * Math.sin(e.a))));
  lid.push(inSlot(ring(glass, 0, TOP - INLAY.deep, -1, 0, 1, 0)));
  // the glass: up out of the gap, a dip towards the slot, and over the slot's lip: the way it faces turns from up to the inside of the slot
  const inlay: Ring[] = [inSlot(ring(glass, INLAY.gap, TOP - INLAY.deep, 1, 0, 1, 0))], flush = TOP - 0.0006, brim = TOP - INLAY.dip;
  // (its rim is dark and gets lighter further in: a dark line thinner than a pixel, between the white and a lighter glass, breaks into dashes)
  for (const e of thin) inlay.push(inSlot(ring(glass, INLAY.gap + e.in, flush - INLAY.rim + e.up, Math.cos(e.a), Math.sin(e.a), 1, 0.25)));
  const outer = inSlot(ring(glass, INLAY.gap + INLAY.rim, flush, -0.14, 1, 1, 0.25)), inner = inSlot(ring(mouth, -EDGE.lip, brim, -0.14, 1, 1, 1));
  for (let k = 0; k <= 4; k++) inlay.push(between(outer, inner, 0.04 + 0.92 * (k / 4)));
  for (const e of [...lip].reverse()) inlay.push(inSlot(ring(mouth, -e.in, brim - EDGE.lip + e.up, -Math.cos(e.a), Math.sin(e.a), 1, 0.25 + 0.75 * Math.sin(e.a))));
  const groove: Ring[] = [[EDGE.seam, -half, 0], [SEAM.deep, -half, 1], [SEAM.deep, half, 1], [EDGE.seam, half, 0]].map(([inset, y, out]) => ring(plan, inset, seam + y, out, out ? 0 : 1, 1, 0));
  const inside: Ring[] = [];
  for (let k = 0; k <= 6; k++) inside.push(inSlot(ring(mouth, 0, brim - EDGE.lip - (MOUTH.deep - INLAY.dip - EDGE.lip) * (k / 6), -1, 0, 1, 0)));
  inside.push(inSlot(ring(mouth, SLOT.d * 0.96, TOP - MOUTH.deep, 0, 1, 1, 0)));
  // the bar: a round rod along the slot, that follows the dome
  const rod: Ring[] = [], reach = SLOT.w - 0.008, at = { y: TOP - BAR.below, z: MOUTH.z - SLOT.d + BAR.from };
  for (let i = 0; i <= 36; i++) {
    const k = (i / 36) * 2 - 1, end = Math.sqrt(Math.max(0, 1 - Math.pow(Math.max(0, Math.abs(k) * reach - (reach - BAR.r)) / BAR.r, 2))), r = BAR.r * Math.max(end, 0.02);
    rod.push(Array.from({ length: 14 }, (_, j) => { const a = (j / 14) * Math.PI * 2, c = Math.cos(a), s = Math.sin(a); return { x: k * reach, y: at.y + r * s, z: at.z + r * c, nx: 0, ny: s, nz: c, top: 1, shade: Math.min(1, (1 - Math.abs(k)) * 14) }; }));
  }
  const raw = (p: Ring[number]): [number, number, number] => [p.x, p.y - at.y, p.z - at.z];
  const join = (a: THREE.BufferGeometry, b: THREE.BufferGeometry) => {
    const g = new THREE.BufferGeometry(), n = a.getAttribute("position").count;
    for (const [name, size] of [["position", 3], ["normal", 3], ["aShade", 1]] as const) g.setAttribute(name, new THREE.Float32BufferAttribute([...a.getAttribute(name).array, ...b.getAttribute(name).array], size));
    g.setIndex([...a.getIndex()!.array, ...[...b.getIndex()!.array].map((i) => i + n)]);
    a.dispose(); b.dispose();
    return g;
  };
  const foot = outline({ w: BODY.w - FOOT.inset, d: BODY.d - FOOT.inset, corner: FOOT.r, swell: BODY.swell });
  return {
    shell: join(skin(lower), skin(lid)), inlay: skin(inlay), groove: skin(groove), inside: skin(inside, raw), rod: skin(rod),
    foot: skin([ring(foot, 0, 0, 1, 0, 0, 0.4), ring(foot, 0, FROM + 0.004, 1, 0, 0, 0.1)]),
    bar: at, reach,
  };
}

/** GLSL: how much of the bar's light falls on a place `r` away from its middle line (up, back), facing `n` the same two ways */
const BARLIGHT = `
  float barlight( vec2 r, vec2 n ) {
    float d = max( length( r ), 1e-4 );
    return max( dot( n, - r / d ), 0.0 ) * 0.0095 / ( d + 0.0035 );
  }`;

export function buildPlinth(look: Look["machine"], env: THREE.Texture): Plinth {
  const body = new THREE.Group();
  const s = shapes();
  const uBar = { value: new THREE.Color() }, uAt = { value: new THREE.Vector4(s.bar.y, s.bar.z, s.reach, 0) };
  const white = new THREE.MeshPhysicalMaterial({ color: look.shell, metalness: 0, roughness: look.roughness, clearcoat: look.coat, clearcoatRoughness: 0.3, emissive: 0xffffff, envMap: env });
  const black = new THREE.MeshPhysicalMaterial({ color: 0x050506, metalness: 0, roughness: 0.3, clearcoat: 0.7, clearcoatRoughness: 0.1, emissive: 0x000000, envMap: env });
  /** how bright the one soft light over the machine is */
  const uOver = { value: 0 };
  // what the room's light alone does not do for something so small: the light comes from above, so its sides are darker than its top; one long
  // soft light hangs over it and shows as one soft highlight, broad on the top and bright where the front edge turns; and the slot's own light falls on its lips
  const dress = (m: THREE.MeshPhysicalMaterial, takes: number, shine: number) => {
    m.customProgramCacheKey = () => "bay-machine";
    m.onBeforeCompile = (shader) => {
      Object.assign(shader.uniforms, { uBar, uAt, uOver, uOwn: { value: new THREE.Vector2(takes, shine) } });
      // a pixel that a face covers only in part is asked for in its middle, which may lie outside the face, and there its direction means nothing: a row of white specks along the seam. `centroid` keeps it inside
      const between = "centroid varying float vShade; centroid varying vec3 vAt; centroid varying vec3 vWay; centroid varying vec3 vFacing;\n";
      shader.vertexShader = "attribute float aShade; " + between + shader.vertexShader
        .replace("#include <begin_vertex>", "#include <begin_vertex>\nvShade = aShade; vAt = position; vWay = normal;")
        .replace("#include <normal_vertex>", "#include <normal_vertex>\nvFacing = vNormal;");
      shader.fragmentShader = `uniform vec3 uBar; uniform vec4 uAt; uniform float uOver; uniform vec2 uOwn; ${between} ${BARLIGHT}\n` + shader.fragmentShader
        .replace("#include <normal_pars_fragment>", "#include <normal_pars_fragment>\n#define vNormal vFacing")
        .replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
          totalEmissiveRadiance *= vShade;
          vec2 fromBar = vec2( vAt.y - uAt.x - ${FALL.toFixed(3)} * vAt.z - ${DOME.toFixed(4)} * ( 1.0 - vAt.x * vAt.x * ${(1 / BODY.w ** 2).toFixed(3)} ), vAt.z - uAt.y );
          totalEmissiveRadiance += ( diffuseColor.rgb + uOwn.x ) * uBar * barlight( fromBar, vWay.yz ) * ( 1.0 - smoothstep( uAt.z - 0.01, uAt.z + 0.03, abs( vAt.x ) ) );`)
        .replace("#include <aomap_fragment>", `#include <aomap_fragment>
          vec3 faces = inverseTransformDirection( normal, viewMatrix );
          vec3 mirrors = inverseTransformDirection( reflect( - geometryViewDir, normal ), viewMatrix );
          float above = 0.5 + 0.5 * faces.y;
          reflectedLight.indirectDiffuse *= vShade * mix( 0.62, 1.0, above * above ) * mix( 1.12, 0.8, smoothstep( -0.5, 0.5, vAt.x * 0.55 - vAt.z ) );
          reflectedLight.indirectSpecular *= vShade;
          #ifdef USE_CLEARCOAT
            clearcoatSpecularIndirect *= vShade;
          #endif
          float across = mirrors.z - 0.04;
          float over = ( 0.78 * exp( - across * across / 0.05 ) + 0.22 / ( 1.0 + across * across / 0.12 ) ) * smoothstep( 0.0, 0.35, mirrors.y ) * ( 1.0 - smoothstep( 0.45, 0.98, abs( mirrors.x ) ) );
          reflectedLight.indirectSpecular += vec3( uOver * uOwn.y * vShade * over );`);
    };
  };
  dress(white, 0, 1);
  dress(black, 0.022, 0.14);
  const dark = new THREE.MeshBasicMaterial({ color: 0x000000 });
  const rubber = new THREE.MeshStandardMaterial({ color: 0x050506, roughness: 0.6, metalness: 0, envMap: env });
  const well = new THREE.ShaderMaterial({
    uniforms: { uBar, uAt, uLit: { value: 0 } },
    vertexShader: "attribute vec3 aSlot; varying vec3 vP; varying vec3 vN; void main() { vP = aSlot; vN = normal; gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 ); }",
    fragmentShader: `
      uniform vec3 uBar; uniform vec4 uAt; uniform float uLit; varying vec3 vP; varying vec3 vN;
      ${BARLIGHT} ${CAPPED}
      void main() {
        // grey plastic: the bar lights its upper part, further down it is dark; what little of the room falls in is gone within a finger's depth
        float ends = 1.0 - smoothstep( uAt.z - 0.012, uAt.z + 0.012, abs( vP.x ) );
        vec3 col = vec3( 0.11 ) * uBar * barlight( vP.yz, normalize( vN ).yz ) * ends;
        col += vec3( 0.05 ) * uLit * exp( vP.y / 0.008 );
        gl_FragColor = capped( vec4( col, 1.0 ) );
      }`,
  });
  // the bar is round and glows like a lit tube: brightest where it faces the eye and no brighter than white there, falling off to nothing at its edges and its ends, and it only adds light: so there is no hard rim to break into steps, neither against the dark nor against the sheet behind it
  const tube = new THREE.ShaderMaterial({
    uniforms: { uBar }, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    vertexShader: "attribute float aShade; varying vec3 vN; varying vec3 vV; varying float vEnd; void main() { vec4 v = modelViewMatrix * vec4( position, 1.0 ); vN = normalMatrix * normal; vV = - v.xyz; vEnd = aShade; gl_Position = projectionMatrix * v; }",
    fragmentShader: `
      uniform vec3 uBar; varying vec3 vN; varying vec3 vV; varying float vEnd; ${CAPPED}
      void main() {
        float f = max( dot( normalize( vN ), normalize( vV ) ), 0.0 );
        gl_FragColor = capped( vec4( uBar * f * f * smoothstep( 0.0, 1.0, vEnd ), 1.0 ) );
      }`,
  });
  body.add(new THREE.Mesh(s.shell, white), new THREE.Mesh(s.inlay, black), new THREE.Mesh(s.groove, dark), new THREE.Mesh(s.foot, rubber), new THREE.Mesh(s.inside, well));
  const rod = new THREE.Mesh(s.rod, tube);
  rod.renderOrder = 7; // after the sheets (console.ts), which stand behind it
  body.add(rod);

  // its shadow on the floor: black where the foot stands, soft close to it, and a wide faint one further out
  const SPREAD = 0.55;
  const floor = new THREE.PlaneGeometry((BODY.w + SPREAD) * 2, (BODY.d + SPREAD) * 2);
  floor.rotateX(-Math.PI / 2);
  const shade = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, uniforms: { uLit: { value: 0 } },
    vertexShader: "varying vec2 vP; void main() { vP = position.xz; gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 ); }",
    fragmentShader: `
      uniform float uLit; varying vec2 vP; ${CAPPED}
      void main() {
        vec2 b = abs( vP ) - vec2( ${(BODY.w - 0.12).toFixed(3)}, ${(BODY.d - 0.12).toFixed(3)} );
        float d = max( length( max( b, 0.0 ) ) + min( max( b.x, b.y ), 0.0 ) - 0.1, 0.0 );
        float a = 0.62 * exp( - d * d / 0.0011 ) + 0.38 * exp( - d / 0.13 );
        vec2 e = smoothstep( vec2( 0.0 ), vec2( 0.25 ), vec2( ${(BODY.w + SPREAD).toFixed(3)}, ${(BODY.d + SPREAD).toFixed(3)} ) - abs( vP ) );
        gl_FragColor = capped( vec4( 0.0, 0.0, 0.0, 0.97 * a * e.x * e.y * uLit ) );
      }`,
  });
  const shadow = new THREE.Mesh(floor, shade);
  shadow.position.y = 0.002;
  shadow.renderOrder = -4;

  const slotColor = light(look.slotColor);
  const onTop = (x: number, y: number, z: number) => new THREE.Vector3(x, y + rise(x, z).y, z);
  return {
    body, shadow,
    slot: onTop(0, TOP, MOUTH.z), out: new THREE.Vector3(0, Math.cos(MOUTH.lean), Math.sin(MOUTH.lean)),
    bar: [onTop(-s.reach, s.bar.y, s.bar.z), onTop(s.reach, s.bar.y, s.bar.z)],
    glow: uBar.value,
    set(lit, awake) {
      white.envMapIntensity = lit * look.env;
      white.emissiveIntensity = lit * look.lift;
      black.envMapIntensity = rubber.envMapIntensity = lit;
      uOver.value = lit * look.over;
      well.uniforms.uLit.value = shade.uniforms.uLit.value = lit;
      uBar.value.copy(slotColor).multiplyScalar(lit * (look.slot[0] + (look.slot[1] - look.slot[0]) * awake));
    },
    dispose() { for (const x of [s.shell, s.inlay, s.groove, s.inside, s.rod, s.foot, floor, white, black, dark, rubber, well, tube, shade]) x.dispose(); },
  };
}
