import * as THREE from "three";
import type { Look } from "./looks";
import { light } from "./looks";

/**
 * The machine that takes the case file. It is made like the ball and floats like it: a plain white body with a black
 * glass visor in its top, and in the visor a slot of white light. Drawn in code, in metres; its origin is on the floor
 * under its middle, it faces -z.
 */

type Block = {
  /** half its width and depth, and the radius of its corners seen from above */
  w: number; d: number; r: number;
  /** from where to where it reaches in height, over its middle */
  from: number; to: number;
  /** the rounding of its edges, below and above */
  low: number; high: number;
  /** how much its top falls towards the viewer, metres a metre; its underside stays level */
  fall: number;
};

const BODY: Block = { w: 0.42, d: 0.29, r: 0.13, from: 0.585, to: 0.79, low: 0.05, high: 0.05, fall: 0.2 };
const VISOR = { w: 0.29, d: 0.076, up: 0.004 };
const SLOT = { w: 0.215, d: 0.0095 };

export type Plinth = {
  body: THREE.Group;
  /** the middle of the slot's mouth, and how far its top leans to the viewer, in radians */
  slot: THREE.Vector3; lean: number;
  /** `lit`: how much of the room's light it gets, 0..1; `awake`: how bright the slot is, 0 = as it waits, 1 = while the file goes in */
  set(lit: number, awake: number): void;
  dispose(): void;
};

const ROUND = 14; // steps in one corner
const BEND = 8; // steps in one rounded edge

/** A block with round corners and round edges, its normals worked out from the same circles, so it is smooth however large it is drawn. */
function block(b: Block): THREE.BufferGeometry {
  // up the side: the rounding below, then the one above. [which way it faces: out, up; how far in from the outline; its height; is it part of the top]
  const side: { out: number; up: number; inset: number; y: number; top: number }[] = [];
  for (let i = 0; i <= BEND; i++) { const a = (i / BEND - 1) * Math.PI / 2; side.push({ out: Math.cos(a), up: Math.sin(a), inset: b.low * (1 - Math.cos(a)), y: b.from + b.low * (1 + Math.sin(a)), top: 0 }); }
  for (let i = 0; i <= BEND; i++) { const a = (i / BEND) * Math.PI / 2; side.push({ out: Math.cos(a), up: Math.sin(a), inset: b.high * (1 - Math.cos(a)), y: b.to - b.high * (1 - Math.sin(a)), top: 1 }); }
  const pos: number[] = [], nor: number[] = [], index: number[] = [];
  const point = (x: number, y: number, z: number, nx: number, ny: number, nz: number, top: number) => {
    const k = b.fall * top; // the top is pushed up at the back and down at the front, and its light turns with it
    const mz = nz - k * ny, l = Math.hypot(nx, ny, mz);
    pos.push(x, y + k * z, z); nor.push(nx / l, ny / l, mz / l);
  };
  const across = (ROUND + 1) * 4;
  for (const s of side) for (let c = 0; c < 4; c++) for (let i = 0; i <= ROUND; i++) {
    const a = ((c + i / ROUND) * Math.PI) / 2, x = Math.cos(a), z = Math.sin(a);
    const sx = c === 0 || c === 3 ? 1 : -1, sz = c < 2 ? 1 : -1, r = b.r - s.inset;
    point(sx * (b.w - b.r) + r * x, s.y, sz * (b.d - b.r) + r * z, x * s.out, s.up, z * s.out, s.top);
  }
  for (let j = 0; j + 1 < side.length; j++) for (let i = 0; i < across; i++) {
    const p = j * across + i, q = j * across + ((i + 1) % across);
    index.push(p, p + across, q, q, p + across, q + across);
  }
  // the top
  const rim = (side.length - 1) * across, mid = pos.length / 3;
  point(0, b.to, 0, 0, 1, 0, 1);
  for (let i = 0; i < across; i++) index.push(mid, rim + ((i + 1) % across), rim + i);
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("normal", new THREE.Float32BufferAttribute(nor, 3));
  g.setIndex(index);
  return g;
}

export function buildPlinth(look: Look["machine"], env: THREE.Texture): Plinth {
  const body = new THREE.Group();
  const shell = block(BODY);
  const visor = block({ w: VISOR.w, d: VISOR.d, r: VISOR.d, from: BODY.to - 0.02, to: BODY.to + VISOR.up, low: 0.001, high: 0.003, fall: BODY.fall });
  const strip = block({ w: SLOT.w, d: SLOT.d, r: SLOT.d, from: BODY.to - 0.02, to: BODY.to + VISOR.up + 0.0006, low: 0.0001, high: 0.0001, fall: BODY.fall });
  const white = new THREE.MeshPhysicalMaterial({ color: look.shell, metalness: 0, roughness: look.roughness, clearcoat: look.coat, clearcoatRoughness: 0.12, emissive: 0xffffff, envMap: env });
  const glass = new THREE.MeshPhysicalMaterial({ color: 0x030304, metalness: 0, roughness: 0.2, clearcoat: 0.5, clearcoatRoughness: 0.05, envMap: env });
  const glow = new THREE.MeshBasicMaterial();
  const slotColor = light(look.slotColor);
  body.add(new THREE.Mesh(shell, white), new THREE.Mesh(visor, glass), new THREE.Mesh(strip, glow));
  return {
    body,
    slot: new THREE.Vector3(0, BODY.to, 0), lean: Math.atan(BODY.fall),
    set(lit, awake) {
      white.envMapIntensity = lit * look.env;
      white.emissiveIntensity = lit * look.lift;
      glass.envMapIntensity = lit;
      glow.color.copy(slotColor).multiplyScalar(lit * (look.slot[0] + (look.slot[1] - look.slot[0]) * awake));
    },
    dispose() { for (const x of [shell, visor, strip, white, glass, glow]) x.dispose(); },
  };
}
