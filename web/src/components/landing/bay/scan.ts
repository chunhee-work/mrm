import * as THREE from "three";
import type { Part } from "./car";
import type { Look } from "./looks";
import { light } from "./looks";
import { BOT_R } from "./bot";
import { CAPPED } from "./hdr";
import { clamp01, lerp, smooth } from "./math";

/**
 * The light the ball holds over the car: a thin fan. It leaves the whole width of the bar in the ball's visor, gets wider
 * and softer, and lands on the car exactly where the bright line of the scan runs over it (that line is drawn by the car's
 * own surface, see surface.ts), so that ball, fan and line are one thing. What passes the car on the viewer's side lands
 * on the floor, where the line goes on for a step and dies away. It lives in the car's own space.
 *
 * To land there it has to know the car's shape: the outline of the car, cut across at every place along it, is worked out
 * once from the model. From that the scene knows at every moment where each ray of the fan meets the first skin on its way.
 * It ends a hair under it, in fact: the metal itself cuts it off, along the line. So there is no light behind the car, and
 * no edge anywhere else.
 */

/** the outline: cuts across the car from X0 to X1, and in each one so many directions from straight down (0) over the viewer's side to straight up */
const X0 = -2.4, X1 = 2.4, CUTS = 121, TURNS = 96;
/** the height the directions go out from */
const MID = 0.42;
/** the car's last full cut, the same at both ends; a hand further on there is nothing left to land on but the floor */
const END = 2.1;
/** how far past the car's side the light falls on the floor, in metres */
const SPILL = 0.55;
/** the fan: rays across it, points along each; and the pieces of the light on the floor */
const RAYS = 61, STEPS = 44, STRIP = 12;
/** the bar of light in the visor, as the face draws it (bot-face.ts): how far it reaches to each side and how high it is on the ball, in radians; and the ball's lean */
const BAR = { half: 0.55, high: 0.082, out: BOT_R * 1.022, lean: 0.12 };

export type Outline = {
  /** how far the skin is from the middle, at `x` along the car, `turn` radians round (0 down, half a turn up; the two sides are the same) */
  at(x: number, turn: number): number;
};

/** Cuts the shut car across at every place along it and keeps how far out its skin is in every direction. */
export function outlineOf(parts: Pick<Part, "name" | "mesh" | "home">[]): Outline {
  const N = TURNS + 1, step = Math.PI / TURNS, gap = (X1 - X0) / (CUTS - 1);
  let far = new Float32Array(CUTS * N);
  const p = new Float64Array(9);
  for (const part of parts) {
    // the right side is the left one turned over; the mirrors stand off the car, and a line that jumped out to them would break
    if (/R$/.test(part.name) && part.name !== "bumperR" || /^(mirror|brake|under)/.test(part.name)) continue;
    const g = part.mesh.geometry, at = g.getAttribute("position").array, index = g.getIndex()!.array, h = part.home, s = part.mesh.scale;
    for (const run of g.groups) for (let t = run.start; t < run.start + run.count; t += 3) {
      for (let k = 0; k < 3; k++) { const i = index[t + k] * 3; p[k * 3] = at[i] * s.x + h.x; p[k * 3 + 1] = at[i + 1] * s.y + h.y - MID; p[k * 3 + 2] = at[i + 2] * s.z + h.z; }
      const low = Math.min(p[0], p[3], p[6]), high = Math.max(p[0], p[3], p[6]);
      const last = Math.min(CUTS - 1, Math.floor((high - X0) / gap));
      for (let c = Math.max(0, Math.ceil((low - X0) / gap)); c <= last; c++) {
        const x = X0 + c * gap;
        let n = 0, y0 = 0, z0 = 0, y1 = 0, z1 = 0;
        for (let k = 0; k < 3 && n < 2; k++) {
          const a = k * 3, b = ((k + 1) % 3) * 3;
          if ((p[a] <= x) === (p[b] <= x)) continue;
          const f = (x - p[a]) / (p[b] - p[a]), y = p[a + 1] + (p[b + 1] - p[a + 1]) * f, z = p[a + 2] + (p[b + 2] - p[a + 2]) * f;
          if (n++) { y1 = y; z1 = z; } else { y0 = y; z0 = z; }
        }
        if (n < 2) continue;
        // from one end of this piece of the cut to the other, in every direction that is kept
        let a = Math.atan2(-z0, -y0), b = Math.atan2(-z1, -y1);
        if (a - b > Math.PI) b += Math.PI * 2; else if (b - a > Math.PI) a += Math.PI * 2;
        if (a > b) { const w = a; a = b; b = w; }
        const dy = y1 - y0, dz = z1 - z0, across = y0 * dz - z0 * dy;
        for (let j = Math.ceil(a / step); j * step <= b; j++) {
          const ey = -Math.cos(j * step), ez = -Math.sin(j * step), d = ey * dz - ez * dy;
          if (Math.abs(d) < 1e-12) continue;
          const r = across / d;
          const turn = Math.abs(j > TURNS ? j - TURNS * 2 : j);
          if (r > far[c * N + turn]) far[c * N + turn] = r;
        }
      }
    }
  }
  // a gap between two panels is no step in the skin: a direction that falls into one takes the skin beside it
  const filter = (much: number, along: number, best: (a: number, b: number) => number) => {
    const out = new Float32Array(far.length);
    for (let c = 0; c < CUTS; c++) for (let j = 0; j < N; j++) {
      let v = far[c * N + j];
      for (let k = -much; k <= much; k++) {
        const q = along ? Math.max(0, Math.min(CUTS - 1, c + k)) * N + j : c * N + Math.abs(j + k > TURNS ? TURNS * 2 - j - k : j + k);
        v = best(v, far[q]);
      }
      out[c * N + j] = v;
    }
    far = out;
  };
  for (const along of [0, 1]) { filter(along ? 1 : 2, along, Math.max); filter(along ? 1 : 2, along, Math.min); }
  return {
    at(x, turn) {
      const round = Math.abs(turn), c = clamp01((x - X0) / (X1 - X0)) * (CUTS - 1), j = clamp01((round > Math.PI ? 2 * Math.PI - round : round) / Math.PI) * TURNS;
      const c0 = Math.min(CUTS - 2, Math.floor(c)), j0 = Math.min(TURNS - 1, Math.floor(j)), f = c - c0, g = j - j0, o = c0 * N + j0;
      return lerp(lerp(far[o], far[o + 1], g), lerp(far[o + N], far[o + N + 1], g), f);
    },
  };
}

export type Sheet = {
  mesh: THREE.Mesh;
  /**
   * `on` 0..1; `at`: where the light cuts the car, in metres along it; `ball`: the way from the ball's own space into the car's,
   * and `bend`, how much its face is drawn bent (see `Face`); `eye`: the viewer, in the car's space
   */
  set(on: number, at: number, ball: THREE.Matrix4, bend: number, eye: THREE.Vector3): void;
  dispose(): void;
};

/** A place on the bar in the visor, in the ball's own space: `u` -1..1 from the left end to the right one, as the viewer sees them. */
export function onBar(u: number, bend: number, out: THREE.Vector3): THREE.Vector3 {
  const a = u * BAR.half, b = BAR.high - bend * (1 - Math.cos(a));
  const x = Math.sin(a) * Math.cos(b), y = Math.sin(b), c = Math.cos(BAR.lean), s = Math.sin(BAR.lean);
  return out.set(x * c - y * s, x * s + y * c, Math.cos(a) * Math.cos(b)).multiplyScalar(BAR.out);
}

type Spot = { x: number; y: number; z: number };

/** Where the rays of the fan land, from the far side to the near one: height and distance to the side in turn, and each one's place across the fan (0..1). */
export type Landing = {
  spots: Float32Array; across: Float32Array;
  /** the light on the floor beside the car: where it starts and ends, to the side, and where across the fan it starts */
  from: number; to: number; fromAcross: number;
  /** the shortest and the longest way from the bar to where a ray lands */
  nearest: number; farthest: number;
  /** the skin in the cut, all the way round: height, distance to the side, and how far it is out of the viewer's sight, 0..1 */
  skin: Float32Array;
};

const LOOK = 144, RING = 48, FINE = 240;
/** the fan's rays are aimed at this distance: from the bar on they only spread, no two of them ever cross */
const AIM = 1.4;
const py = new Float64Array(LOOK + 1), pz = new Float64Array(LOOK + 1), hid = new Float64Array(LOOK + 1), side = new Float64Array(LOOK + 1);
const hy = new Float64Array(FINE + 1), hz = new Float64Array(FINE + 1), fz = new Float64Array(FINE + 1), run = new Float64Array(FINE + 1);

/** How far from (y, z), in the direction (dy, dz), the cut's skin is. Infinity when the car is missed. */
function meet(y: number, z: number, dy: number, dz: number) {
  let near = Infinity;
  for (let i = 0; i <= LOOK; i++) side[i] = (py[i] - y) * dz - (pz[i] - z) * dy;
  for (let i = 0; i < LOOK; i++) {
    if (side[i] > 0 === side[i + 1] > 0) continue;
    const f = side[i] / (side[i] - side[i + 1]), far = (lerp(py[i], py[i + 1], f) - y) * dy + (lerp(pz[i], pz[i + 1], f) - z) * dz;
    if (far > 0 && far < near) near = far;
  }
  return near;
}

/**
 * The fan in the cut through the car at `at`. `start` tells where on the bar a ray begins (0..1 across the fan); each one lands on the
 * first skin it meets, or past the car on the floor. The fan is as wide as the car: on the far side it goes a little past the last skin
 * it can reach, on the near side a step past the car. Neither end asks what the viewer at `eye` sees of it: the roof comes into sight all
 * at once, and the sheet would jump. Only the glow round the line knows that.
 */
export function fanOf(outline: Outline, at: number, start: (across: number) => Spot, eye: Spot, rays = RAYS): Landing {
  const cut = Math.max(-END, Math.min(END, at)), e = 0.05;
  /** how far the light has run off the end of the car, 0..1: all of it is on the floor then */
  const off = smooth((Math.abs(at) - END - 0.02) / 0.12);
  const Y = (x: number, a: number) => MID - outline.at(x, a) * Math.cos(a), Z = (x: number, a: number) => -outline.at(x, a) * Math.sin(a);
  const { y: my, z: mz } = start(0.5);
  let low = Infinity, high = -Infinity, rim = 0;
  for (let i = 0; i <= LOOK; i++) {
    // round the car from under its far side, over the top, to under its near side
    const a = lerp(-0.97, 0.97, i / LOOK) * Math.PI, turn = a < 0 ? -Math.PI - a : Math.PI - a;
    const y = (py[i] = Y(cut, turn)), z = (pz[i] = Z(cut, turn));
    const ax = 2 * e, ay = Y(cut + e, turn) - Y(cut - e, turn), az = Z(cut + e, turn) - Z(cut - e, turn), by = Y(cut, turn + e) - Y(cut, turn - e), bz = Z(cut, turn + e) - Z(cut, turn - e);
    let nx = ay * bz - az * by, ny = -ax * bz, nz = ax * by;
    const l = Math.max(Math.hypot(nx, ny, nz), 1e-9) * (ny * (y - MID) + nz * z < 0 ? -1 : 1);
    nx /= l; ny /= l; nz /= l;
    const ex = eye.x - cut, ey = eye.y - y, ez = eye.z - z, d = Math.max(Math.hypot(ex, ey, ez), 1e-6);
    let seen = smooth(((nx * ex + ny * ey + nz * ez) / d + 0.02) / 0.16);
    // and nothing of the car stands between it and the viewer
    for (let k = 1; k <= 22 && seen > 0; k++) {
      const m = (k * 0.09) / d, x = cut + ex * m, u = y + ey * m - MID, v = z + ez * m;
      if (x > X1 || x < X0) break;
      seen = Math.min(seen, smooth((Math.hypot(u, v) - outline.at(x, Math.atan2(Math.abs(v), -u)) + 0.05) / 0.06));
    }
    hid[i] = 1 - seen;
    const way = Math.atan2(z - mz, my - y); // seen from the bar: 0 straight down, larger to the far side
    low = Math.min(low, way); high = Math.max(high, way); rim = Math.min(rim, z);
  }
  low = Math.min(low - 0.03, Math.atan2(rim - SPILL - mz, my));

  const far = Math.min(1.25, high + (high - low) * 0.06);

  // every ray from its own place on the bar
  let past = 0, nearest = Infinity, farthest = 0;
  for (let k = 0; k <= FINE; k++) {
    const a = lerp(far, low, k / FINE), o = start(k / FINE);
    let dy = my - Math.cos(a) * AIM - o.y, dz = mz + Math.sin(a) * AIM - o.z;
    const l = Math.max(Math.hypot(dy, dz), 1e-6);
    dy = Math.min(dy / l, -0.2); dz /= l;
    const ground = Math.max(o.y, 0) / -dy, skin = meet(o.y, o.z, dy, dz), r1 = skin < ground ? lerp(skin, ground, off) : ground;
    if (skin < ground) past = k + 1;
    nearest = Math.min(nearest, r1); farthest = Math.max(farthest, r1);
    hy[k] = o.y + dy * r1; hz[k] = o.z + dz * r1; fz[k] = o.z + dz * ground;
  }

  // of these, the ones that are drawn stand where they are needed: half of them evenly across the fan, half evenly along the skin they land on
  const bit = (k: number) => Math.min(0.03, Math.hypot(hy[k] - hy[k - 1], hz[k] - hz[k - 1]));
  let skin = 0;
  for (let k = 1; k <= FINE; k++) skin += bit(k);
  run[0] = 0;
  for (let k = 1; k <= FINE; k++) run[k] = run[k - 1] + 0.5 / FINE + (0.5 * bit(k)) / Math.max(skin, 1e-6);
  const spots = new Float32Array(rays * 2), across = new Float32Array(rays);
  for (let i = 0, k = 0; i < rays; i++) {
    while (k < FINE && run[k] < (run[FINE] * i) / (rays - 1)) k++;
    if (i === rays - 1) k = FINE;
    spots[i * 2] = hy[k]; spots[i * 2 + 1] = hz[k]; across[i] = k / FINE;
  }
  const ring = new Float32Array((RING + 1) * 3);
  for (let i = 0; i <= RING; i++) { const k = (i * LOOK) / RING; ring[i * 3] = py[k]; ring[i * 3 + 1] = pz[k]; ring[i * 3 + 2] = Math.max(hid[k], off); }
  const f = Math.min(FINE - 1e-3, past) * (1 - off), g = Math.floor(f);
  return {
    spots, across, from: lerp(fz[g], fz[g + 1], f - g), to: fz[FINE], fromAcross: f / FINE, nearest, farthest,
    skin: ring,
  };
}

/** How much light there is across the fan: full in the middle, gone at both sides, and softer the further from the bar. */
const ACROSS = "float across1( float u, float soft ) { return smoothstep( 0.0, soft, u ) * ( 1.0 - smoothstep( 1.0 - soft, 1.0, u ) ); }";
const SOFT = 0.44;

export function buildSheet(parts: Part[], look: Look): Sheet {
  const outline = outlineOf(parts);
  const blending = look.picture.blend === "add" ? THREE.AdditiveBlending : THREE.NormalBlending;
  const uOn = { value: 0 }, uColor = { value: light(look.scan.sheetColor) };
  const grid = (across: number, along: number, sizes: Record<string, number>) => {
    const g = new THREE.BufferGeometry(), faces: number[] = [];
    for (const [name, size] of Object.entries(sizes)) g.setAttribute(name, new THREE.BufferAttribute(new Float32Array(across * along * size), size).setUsage(THREE.DynamicDrawUsage));
    for (let i = 0; i + 1 < across; i++) for (let k = 0; k + 1 < along; k++) { const a = i * along + k; faces.push(a, a + 1, a + along, a + along, a + 1, a + along + 1); }
    g.setIndex(faces);
    return g;
  };

  // the fan. `place`: across it 0..1 (far side to near side), and metres from the bar
  const geometry = grid(RAYS, STEPS, { position: 3, place: 2 });
  const material = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, side: THREE.DoubleSide, blending,
    uniforms: { uOn, uColor, uSkin: { value: new Float32Array((RING + 1) * 3) }, uK: { value: look.scan.sheet }, uLand: { value: look.scan.lands }, uBall: { value: new THREE.Vector4(0, 0, 0, BOT_R) } },
    vertexShader: `
      attribute vec2 place; varying vec3 vPlace; varying float vUp; varying vec3 vEye; varying vec3 vBall; uniform vec4 uBall; uniform vec3 uSkin[ ${RING + 1} ];
      void main() {
        // how far it is to the nearest skin the viewer sees; what is out of sight counts as further off
        float near = 9.0;
        for ( int i = 0; i < ${RING}; i ++ ) {
          vec3 a = uSkin[ i ], b = uSkin[ i + 1 ] - a;
          float f = clamp( dot( position.yz - a.xy, b.xy ) / max( dot( b.xy, b.xy ), 1e-6 ), 0.0, 1.0 );
          vec2 d = position.yz - a.xy - b.xy * f;
          near = min( near, dot( d, d ) + 0.3 * ( a.z + b.z * f ) );
        }
        vPlace = vec3( place, sqrt( max( near, 0.0 ) ) ); vUp = position.y;
        vec4 eye = modelViewMatrix * vec4( position, 1.0 );
        vEye = eye.xyz;
        vBall = ( modelViewMatrix * vec4( uBall.xyz, 1.0 ) ).xyz;
        gl_Position = projectionMatrix * eye;
        // where it leaves the bar it counts as in front of the visor, or the round shell would cut it off
        vec4 before = projectionMatrix * vec4( eye.xy, eye.z + 2.0 * uBall.w * ( 1.0 - smoothstep( 0.8, 2.4, place.y / uBall.w ) ), 1.0 );
        gl_Position.z = before.z / max( before.w, 0.05 ) * gl_Position.w;
      }`,
    fragmentShader: `
      uniform vec3 uColor; uniform float uOn; uniform float uK; uniform float uLand; uniform vec4 uBall; varying vec3 vPlace; varying float vUp; varying vec3 vEye; varying vec3 vBall;
      ${ACROSS}
      ${CAPPED}
      void main() {
        float r = max( vPlace.y, 0.0 ), skin = max( vPlace.z, 0.0 );
        // as wide as the bar where it starts, and softer on both sides the further it gets
        float side = across1( clamp( vPlace.x, 0.0, 1.0 ), mix( 0.18, ${SOFT}, smoothstep( 0.0, 0.5, r ) ) );
        // brightest at the bar, thinner on the way as it spreads, and gone before it comes to the floor; round the line on the car it gathers again.
        // Every one of these goes by the place in the room alone: where one ray lands and the next one passes, nothing jumps
        float air = 2.2 * exp( - r / 0.022 ) + 0.75 / ( 1.0 + 1.3 * r ) * smoothstep( 0.28, 1.0, vUp );
        float lands = uLand * ( 0.45 * exp( - skin / 0.2 ) + 0.55 * exp( - skin / 0.06 ) ) * smoothstep( 0.12, 0.5, vUp );
        // the white shell stays clean: of the light in front of the ball only the start shows, on the black glass
        float past = length( cross( vEye / max( length( vEye ), 1e-4 ), vBall ) ) / uBall.w;
        float shell = ( 1.0 - smoothstep( 0.965, 1.0, past ) ) * smoothstep( 0.12, 0.5, r / uBall.w );
        gl_FragColor = capped( vec4( uColor, uK * uOn * side * ( air + lands ) * ( 1.0 - shell ) ) );
      }`,
  });
  const mesh = new THREE.Mesh(geometry, material);
  mesh.renderOrder = 7; // after the ball's face, which it starts on

  // the line on the floor beside the car. `place`: metres ahead of the light, metres from where it starts, and across the fan
  const strip = grid(STRIP, 2, { position: 3, place: 3 });
  const ground = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, side: THREE.DoubleSide, blending,
    uniforms: { uOn, uColor, uFloor: { value: look.scan.floor } },
    vertexShader: "attribute vec3 place; varying vec3 vPlace; void main() { vPlace = place; gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 ); }",
    fragmentShader: `
      uniform vec3 uColor; uniform float uOn; uniform float uFloor; varying vec3 vPlace;
      ${ACROSS}
      ${CAPPED}
      void main() {
        // soft on every side: strongest where the light comes past the car, dying away toward the viewer
        float d = vPlace.x, pool = 0.45 * exp( - d * d / ( 0.03 * 0.03 ) ) + 0.55 * exp( - d * d / ( 0.09 * 0.09 ) );
        gl_FragColor = capped( vec4( uColor, uFloor * uOn * pool * smoothstep( 0.0, 0.2, vPlace.y ) * across1( clamp( vPlace.z, 0.0, 1.0 ), ${SOFT} ) ) );
      }`,
  });
  const foot = new THREE.Mesh(strip, ground);
  foot.renderOrder = 3;
  mesh.add(foot);
  mesh.frustumCulled = foot.frustumCulled = false;
  mesh.visible = false;

  const bar = new THREE.Vector3();
  const at3 = (g: THREE.BufferGeometry, name: string) => g.getAttribute(name) as THREE.BufferAttribute;
  const spots = at3(geometry, "position"), places = at3(geometry, "place"), laid = at3(strip, "position"), marks = at3(strip, "place");
  return {
    mesh,
    set(on, at, ball, bend, eye) {
      mesh.visible = on > 0.003;
      if (!mesh.visible) return;
      uOn.value = on;
      (material.uniforms.uBall.value as THREE.Vector4).set(ball.elements[12], ball.elements[13], ball.elements[14], BOT_R);
      const start = (u: number) => onBar(u * 2 - 1, bend, bar).applyMatrix4(ball);
      const fan = fanOf(outline, at, start, eye);
      material.uniforms.uSkin.value = fan.skin;
      for (let i = 0; i < RAYS; i++) {
        const u = fan.across[i];
        start(u);
        const y = fan.spots[i * 2] - bar.y, z = fan.spots[i * 2 + 1] - bar.z, long = Math.max(Math.hypot(y, z), 1e-3);
        for (let k = 0; k < STEPS; k++) {
          // all rays have their points at the same distances from the bar, each up to where it lands (a hair under the skin): a long
          // one beside a short one makes no crooked cell then, and no hair of light in the air
          const r = Math.min((fan.farthest * k) / (STEPS - 1), long) + (k ? 0.02 : 0), v = r / long, o = i * STEPS + k, py = bar.y + y * v, pz = bar.z + z * v;
          // the bar stands a little askew to the cut. Every ray is in the cut after the same way, long before the first one lands:
          // if each took its own length for it, the sheet would fold, and a fold shows as a bright needle
          const w = r / Math.max(0.75 * fan.nearest, 1e-3), into = w < 0.7 ? w : w < 1.3 ? 1 - (1.3 - w) ** 2 / 1.2 : 1;
          spots.setXYZ(o, lerp(bar.x, at, into), py, pz);
          places.setXY(o, u, Math.hypot(r, (at - bar.x) * into));
        }
      }
      for (let i = 0; i < STRIP; i++) for (const k of [0, 1]) {
        const v = i / (STRIP - 1), z = lerp(fan.from, fan.to, v), x = (k - 0.5) * 0.6, o = i * 2 + k;
        laid.setXYZ(o, at + x, 0.004, z);
        marks.setXYZ(o, x, fan.from - z, lerp(fan.fromAcross, 1, v));
      }
      for (const a of [spots, places, laid, marks]) a.needsUpdate = true;
    },
    dispose() { for (const x of [geometry, material, strip, ground]) x.dispose(); },
  };
}
