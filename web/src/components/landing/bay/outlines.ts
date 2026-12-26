import * as THREE from "three";
import { LineSegments2 } from "three/addons/lines/LineSegments2.js";
import { LineSegmentsGeometry } from "three/addons/lines/LineSegmentsGeometry.js";
import { LineMaterial } from "three/addons/lines/LineMaterial.js";
import { CAPPED } from "./hdr";

/**
 * The outlines of the panels: one hairline round every part, drawn in as the scan passes it and carried along when the
 * part leaves the car. A line comes with the model (a node named "<part>_line"); a model without them gets its lines
 * worked out here once, from the open edges of its panels.
 */

// ── finding the open edge of a panel

const GRID = 1.5e-4; // points closer than this are the same point
const HALF = 16384;
/** a chain of edges shorter than this is a hole for a screw or a slip of the model, not an outline */
export const SHORTEST = 0.25;
/** the same for the lines a model brings: among them is the rim of a slip of trim, which shows as a lone little arc on the door */
const LONE = 0.5;
/** a bend smaller than this, in metres, is not worth a point of its own */
const FLAT = 0.0012;

/**
 * The edges only one triangle has, as pairs of points (x y z x y z ...): the rim of an open panel. `from`/`count` pick a range of the index.
 * `holes` collects the places where the model lost a single triangle or two, as rings of three or four points of the panel.
 */
export function openEdges(position: ArrayLike<number>, index: ArrayLike<number>, from = 0, count = index.length, shortest = SHORTEST, holes?: number[][]): Float32Array {
  const ids = new Map<number, number>();
  const at: number[] = [], first: number[] = [];
  const idOf = (i: number) => {
    const x = position[i * 3], y = position[i * 3 + 1], z = position[i * 3 + 2];
    const key = (Math.round(x / GRID) + HALF) * 0x40000000 + (Math.round(y / GRID) + HALF) * 0x8000 + Math.round(z / GRID) + HALF;
    let id = ids.get(key);
    if (id === undefined) { id = at.length / 3; ids.set(key, id); at.push(x, y, z); first.push(i); }
    return id;
  };
  const uses = new Map<number, number>();
  const BIG = 0x4000000;
  for (let t = from; t + 2 < from + count; t += 3) {
    const a = idOf(index[t]), b = idOf(index[t + 1]), c = idOf(index[t + 2]);
    if (a === b || b === c || c === a) continue;
    for (const [p, q] of [[a, b], [b, c], [c, a]]) { const k = p < q ? p * BIG + q : q * BIG + p; uses.set(k, (uses.get(k) ?? 0) + 1); }
  }
  const next = new Map<number, number[]>();
  for (const [k, n] of uses) {
    if (n !== 1) continue;
    const p = Math.floor(k / BIG), q = k % BIG;
    if (!next.has(p)) next.set(p, []);
    if (!next.has(q)) next.set(q, []);
    next.get(p)!.push(q); next.get(q)!.push(p);
  }
  // walk the edges into chains: first those with ends, then the closed ones
  const chains: number[][] = [];
  const walk = (start: number) => {
    const chain = [start];
    let here = start;
    for (;;) {
      const to = next.get(here)?.pop();
      if (to === undefined) break;
      const back = next.get(to)!;
      back.splice(back.indexOf(here), 1);
      chain.push(to);
      here = to;
      if (next.get(here)!.length > 1) break; // a fork: the rest are chains of their own
    }
    if (chain.length < 2) return;
    let long = 0;
    for (let i = 1; i < chain.length; i++) long += dist(at, chain[i - 1], chain[i]);
    if (holes && chain.length < 6 && chain[0] === chain[chain.length - 1]) holes.push(chain.slice(1).map((v) => first[v]));
    if (long < shortest) return;
    chains.push(chain.flatMap((v) => [at[v * 3], at[v * 3 + 1], at[v * 3 + 2]]));
  };
  for (const [v, to] of next) if (to.length !== 2) while (to.length) walk(v);
  for (const [v, to] of next) while (to.length) walk(v);
  // an older model was cut along its triangles in places, and such an edge is a saw: it is drawn as the line it was meant
  // to be, and left out where the part has a clean edge of its own
  const saw = chains.map(ragged);
  const clean = saw.some((r) => !r);
  const out: number[] = [];
  chains.forEach((c, i) => {
    if (saw[i] && clean) return;
    const p = saw[i] ? calm(c) : c;
    const keep = simplify(p);
    for (let j = 1; j < keep.length; j++) for (const v of [keep[j - 1], keep[j]]) out.push(p[v * 3], p[v * 3 + 1], p[v * 3 + 2]);
  });
  return new Float32Array(out);
}

/** The same chain with a point every `step` metres. */
function paced(p: number[], step: number): number[] {
  const out = [p[0], p[1], p[2]];
  let left = step;
  for (let i = 3; i < p.length; i += 3) {
    let long = dist(p, i / 3 - 1, i / 3), done = 0;
    while (long - done > left) {
      done += left; left = step;
      const u = done / long;
      for (let k = 0; k < 3; k++) out.push(p[i - 3 + k] + (p[i + k] - p[i - 3 + k]) * u);
    }
    left -= long - done;
  }
  out.push(p[p.length - 3], p[p.length - 2], p[p.length - 1]);
  return out;
}

const STEP = 0.008;
/** A saw turns back on itself again and again, tooth by tooth; the edge of a panel has a handful of corners. */
function teeth(chain: number[]): number {
  const p = simplify(chain, 0.004);
  let n = 0;
  for (let i = 2; i < p.length; i++) {
    const a = [0, 1, 2].map((k) => chain[p[i - 1] * 3 + k] - chain[p[i - 2] * 3 + k]), b = [0, 1, 2].map((k) => chain[p[i] * 3 + k] - chain[p[i - 1] * 3 + k]);
    const la = Math.hypot(...a), lb = Math.hypot(...b);
    if (Math.min(la, lb) < 0.08 && a[0] * b[0] + a[1] * b[1] + a[2] * b[2] < 0.3 * la * lb) n++;
  }
  return n;
}
/** the parts of today's car have ten at most, the saws more than twenty */
const ragged = (chain: number[]) => teeth(chain) > 15;

/** The line a saw was meant to be: every point becomes the average of its neighbourhood, a hand's width each way. */
function calm(chain: number[]): number[] {
  const p = paced(chain, STEP), n = p.length / 3, reach = 26, soft = 9;
  const shut = Math.hypot(p[0] - p[(n - 1) * 3], p[1] - p[(n - 1) * 3 + 1], p[2] - p[(n - 1) * 3 + 2]) < 1e-3;
  const m = shut ? n - 1 : n;
  const out: number[] = [];
  for (let i = 0; i < n; i++) {
    let w = 0, x = 0, y = 0, z = 0;
    for (let j = -reach; j <= reach; j++) {
      const q = shut ? (((i + j) % m) + m) % m : Math.max(0, Math.min(n - 1, i + j));
      const k = Math.exp(-(j * j) / (2 * soft * soft));
      w += k; x += p[q * 3] * k; y += p[q * 3 + 1] * k; z += p[q * 3 + 2] * k;
    }
    out.push(x / w, y / w, z / w);
  }
  return out;
}

const dist = (at: ArrayLike<number>, a: number, b: number) => Math.hypot(at[a * 3] - at[b * 3], at[a * 3 + 1] - at[b * 3 + 1], at[a * 3 + 2] - at[b * 3 + 2]);

/** Leaves out every point that lies on the straight line between its neighbours; gives the places of those that stay. */
function simplify(at: number[], flat = FLAT): number[] {
  const n = at.length / 3;
  const keep = new Uint8Array(n);
  keep[0] = keep[n - 1] = 1;
  const stack: [number, number][] = [[0, n - 1]];
  // a closed chain starts and ends at one point: it is split at the point farthest from there
  while (stack.length) {
    const [a, b] = stack.pop()!;
    if (b - a < 2) continue;
    const bx = at[b * 3] - at[a * 3], by = at[b * 3 + 1] - at[a * 3 + 1], bz = at[b * 3 + 2] - at[a * 3 + 2];
    const ll = bx * bx + by * by + bz * bz;
    let worst = 0, where = -1;
    for (let m = a + 1; m < b; m++) {
      const px = at[m * 3] - at[a * 3], py = at[m * 3 + 1] - at[a * 3 + 1], pz = at[m * 3 + 2] - at[a * 3 + 2];
      const u = ll > 1e-12 ? Math.max(0, Math.min(1, (px * bx + py * by + pz * bz) / ll)) : 0;
      const d = Math.hypot(px - bx * u, py - by * u, pz - bz * u);
      if (d > worst) { worst = d; where = m; }
    }
    if (worst > flat) { keep[where] = 1; stack.push([a, where], [where, b]); }
  }
  return Array.from({ length: n }, (_, i) => i).filter((i) => keep[i]);
}

/** Which of the points of a list are the same one: a number for each place, the same for all that lie there. */
function places(edges: Float32Array): number[] {
  const ids = new Map<string, number>();
  return Array.from({ length: edges.length / 3 }, (_, i) => {
    const key = [0, 1, 2].map((k) => Math.round(edges[i * 3 + k] / GRID)).join();
    if (!ids.has(key)) ids.set(key, ids.size);
    return ids.get(key)!;
  });
}

/** Of a model's own lines (pairs of points, like those above) the ones that hang together over at least `shortest` metres. */
export function longLines(edges: Float32Array, shortest = LONE): Float32Array {
  const place = places(edges), to = place.map((_, i) => i);
  const chainOf = (id: number) => { while (to[id] !== id) id = to[id] = to[to[id]]; return id; };
  const n = edges.length / 6, chain = new Int32Array(n), long = new Map<number, number>();
  for (let i = 0; i < n; i++) { chain[i] = place[i * 2]; to[chainOf(chain[i])] = chainOf(place[i * 2 + 1]); }
  for (let i = 0; i < n; i++) { chain[i] = chainOf(chain[i]); long.set(chain[i], (long.get(chain[i]) ?? 0) + dist(edges, i * 2, i * 2 + 1)); }
  return edges.filter((_, i) => long.get(chain[Math.floor(i / 6)])! >= shortest);
}

/** For every piece of line where the line comes from and where it goes on: one point each. At an end or a fork that is the piece's own end. */
export function neighbours(edges: Float32Array): { before: Float32Array; after: Float32Array } {
  const place = places(edges), at = new Map<number, number[]>();
  place.forEach((p, i) => at.set(p, [...(at.get(p) ?? []), i]));
  // the end that lies on the same place as end `i`, and from there to the other end of its piece
  const beyond = (i: number) => {
    const here = at.get(place[i])!;
    const other = here.length === 2 ? here[0] === i ? here[1] : here[0] : i;
    return other === i || place[other ^ 1] === place[i] ? i : other ^ 1;
  };
  const points = (first: number) => new Float32Array(edges.length / 2).map((_, k) => edges[beyond(Math.floor(k / 3) * 2 + first) * 3 + (k % 3)]);
  return { before: points(0), after: points(1) };
}

// ── which piece of a part has the outline worth drawing

const PIECE: [string, string][] = [["lamp", "headCover"], ["tailgate", "paint"], ["tail", "tailCover"], ["glass", "glass"], ["windscreen", "glass"], ["rearGlass", "glass"], ["sill", "satin"]];
const NONE = /^(wheel|brake|under|mirror)/;
export const outlinePiece = (part: string) => (NONE.test(part) ? null : PIECE.find(([p]) => part.startsWith(p))?.[1] ?? "paint");

// ── drawing them

export type LineLook = {
  /** width in css pixels, and how much of each side of it is a soft edge */
  width: number; feather: number;
  color: THREE.Color; warm: THREE.Color;
  add: boolean;
};

const swap = (src: string, from: string, to: string) => {
  if (!src.includes(from)) throw new Error("the line shader has changed: " + from);
  return src.replace(from, to);
};

/**
 * The library's wide line, with this scene's additions: it appears where the scan has been, its sides are soft, its pieces join without a gap,
 * it stands a hair in front of its panel, and its light is capped.
 */
export function lineMaterial(look: LineLook) {
  const m = new LineMaterial({ linewidth: look.width + 1, transparent: true, depthWrite: false, toneMapped: false, blending: look.add ? THREE.AdditiveBlending : THREE.NormalBlending });
  m.side = THREE.DoubleSide; // on a part that is turned over, the line is turned over too
  m.uniforms.uColor = { value: look.color };
  m.uniforms.uWarmColor = { value: look.warm };
  m.uniforms.uWarm = { value: 0 };
  m.uniforms.uSeen = { value: -9 };
  m.uniforms.uSoft = { value: Math.min(1, (look.feather * 2) / (look.width + 1)) };
  let v = m.vertexShader, f = m.fragmentShader;
  v = swap(v, "void main() {", "attribute vec3 aBefore; attribute vec3 aAfter; attribute vec2 aAlong; varying float vAlong;\nvoid main() {\nvAlong = position.y < 0.5 ? aAlong.x : aAlong.y;");
  // the line would sink into the panel it runs along: every point of it is drawn a hair nearer to the viewer
  v = swap(v, "vec4 start = modelViewMatrix * vec4( instanceStart, 1.0 );", "vec4 start = modelViewMatrix * vec4( instanceStart, 1.0 ); start.xyz *= 0.9985;");
  v = swap(v, "vec4 end = modelViewMatrix * vec4( instanceEnd, 1.0 );", "vec4 end = modelViewMatrix * vec4( instanceEnd, 1.0 ); end.xyz *= 0.9985;");
  // a piece of line seen end on has no direction on the screen
  v = swap(v, "dir = normalize( dir );", "dir = dot( dir, dir ) > 1e-14 ? normalize( dir ) : vec2( 1.0, 0.0 );");
  // light is added to the picture, so two pieces that meet must not lie over each other, and a gap on the outer side of a bend shows as a dark dot:
  // both end on the line that halves the bend. A very sharp corner is left square, or its point would stand out far.
  v = swap(v, "vec2 offset = vec2( dir.y, - dir.x );", `vec2 offset = vec2( dir.y, - dir.x );
				vec4 beyond = modelViewMatrix * vec4( position.y < 0.5 ? aBefore : aAfter, 1.0 );
				if ( beyond.z < 0.0 ) {
					beyond.xyz *= 0.9985;
					beyond = projectionMatrix * beyond;
					vec2 turn = position.y < 0.5 ? ndcStart.xy - beyond.xy / beyond.w : beyond.xy / beyond.w - ndcEnd.xy;
					turn.x *= aspect;
					float far = length( turn );
					turn = far > 1e-6 ? turn / far : dir;
					if ( dot( dir, turn ) > -0.3 ) {
						vec2 middle = normalize( dir + turn );
						offset = vec2( middle.y, - middle.x ) / dot( middle, dir );
					}
				}`);
  f = swap(f, "void main() {", `uniform vec3 uColor; uniform vec3 uWarmColor; uniform float uWarm; uniform float uSeen; uniform float uSoft; varying float vAlong;\n${CAPPED}\nvoid main() {`);
  f = swap(f, "vec4 diffuseColor = vec4( diffuse, alpha );", `
			if ( abs( vUv.y ) > 1.0 ) discard;
			alpha *= smoothstep( 0.0, 0.14, uSeen - vAlong );
			alpha *= 1.0 - smoothstep( 1.0 - uSoft, 1.0, abs( vUv.x ) );
			vec4 diffuseColor = vec4( mix( uColor, uWarmColor, uWarm ), alpha );`);
  f = swap(f, "gl_FragColor = vec4( diffuseColor.rgb, alpha );", "gl_FragColor = capped( vec4( diffuseColor.rgb, alpha ) );");
  m.vertexShader = v; m.fragmentShader = f;
  return m;
}

export type Outlined = { mesh: THREE.Mesh; edges: Float32Array; home: THREE.Vector3; name: string; damaged: boolean };
export type Outlines = {
  /** `seen`: how far along the car the light has been. `strength` 0..1 of every line, `warm` 0..1 for a damaged part's own amber */
  set(seen: number, strength: number, warm: (part: string) => number, warmStrength: number): void;
  dispose(): void;
};

/** Hangs every part's outline on the part. They live on a layer of their own, so the floor's mirror does not draw them again. */
export function buildOutlines(parts: Outlined[], look: LineLook, layer: number): Outlines {
  const cool = lineMaterial(look);
  const lines: { line: LineSegments2; material: LineMaterial; part: string | null }[] = [];
  for (const p of parts) {
    if (!p.edges.length) continue;
    const geometry = new LineSegmentsGeometry();
    geometry.setPositions(p.edges);
    const along = new Float32Array(p.edges.length / 3);
    for (let i = 0; i < along.length; i++) along[i] = p.edges[i * 3] + p.home.x;
    geometry.setAttribute("aAlong", new THREE.InstancedBufferAttribute(along, 2));
    const { before, after } = neighbours(p.edges);
    geometry.setAttribute("aBefore", new THREE.InstancedBufferAttribute(before, 3));
    geometry.setAttribute("aAfter", new THREE.InstancedBufferAttribute(after, 3));
    const material = p.damaged ? lineMaterial(look) : cool;
    const line = new LineSegments2(geometry, material);
    line.renderOrder = 4;
    line.layers.set(layer);
    p.mesh.add(line);
    lines.push({ line, material, part: p.damaged ? p.name : null });
  }
  return {
    set(seen, strength, warm, warmStrength) {
      for (const l of lines) {
        const w = l.part ? warm(l.part) : 0;
        const a = strength + (warmStrength - strength) * w;
        l.line.visible = a > 0.004 && seen > -4;
        l.material.uniforms.uSeen.value = seen;
        l.material.uniforms.uWarm.value = w;
        l.material.opacity = a;
      }
    },
    dispose() { cool.dispose(); for (const l of lines) { l.line.geometry.dispose(); l.material.dispose(); } },
  };
}
