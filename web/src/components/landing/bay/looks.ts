import * as THREE from "three";
import type { Finishes } from "./car-looks";

/**
 * Everything that belongs to the mood of the picture, as numbers, in one place: the studio, its light, the paint, the
 * scan, the amber, the form. The scene (index.ts and its modules) holds the shapes and the story and takes every colour
 * and strength from here, so another look is another entry in LOOKS.
 * Colours written 0x...... are page colours; [r, g, b] is light, in linear numbers.
 */

type V3 = [number, number, number];

/** One sheet of light in the studio, the thing a car's paint mirrors. */
export type SoftBox = {
  at: V3;
  /** the point it faces */
  to: V3;
  /** width and height, in metres */
  size: [number, number];
  light: number;
  /** how much of each half of it is fall-off (across, up): 1 = it is brightest only in its middle */
  soft: [number, number];
  color?: number;
};

export type Look = {
  picture: {
    tone: THREE.ToneMapping;
    exposure: number;
    bloom: { strength: number; radius: number; threshold: number };
    /** "add": light drawn over the picture brightens it (a dark room). "cover": it is painted over it (a white one) */
    blend: "add" | "cover";
  };
  /** the wall behind everything: one colour, and one very wide soft light on it, straight behind the car */
  wall: { color: V3; glow: V3; /** half width and half height, as sines of the angle */ wide: number; high: number; /** how far above the horizon its middle is */ up: number };
  floor: {
    color: V3;
    /** the light that falls on it round the car, and how far that reaches, in metres */
    pool: V3; poolWide: number;
    /** how much of the room it mirrors when you look straight down at it, and along it */
    mirror: [number, number];
    /** the mirror is gone this many metres from the car, and gets this much softer on the way */
    mirrorFades: number; mirrorSoftens: number;
    /** how dark it is right under the car */
    shade: number;
    /** the one line round the turntable, and the same line when the case is done */
    ring: V3; done: V3;
    /** the dotted glow under the car while it is scanned */
    dots: V3;
    /** where the floor has turned into the wall, in metres from the middle: from, to */
    ends: [number, number];
  };
  studio: { boxes: SoftBox[]; dark: V3; light: number; blur: number };
  /** light from all round for what does not shine, and one straight light (`key`): lacquer mirrors that one as a hard white spot */
  lights: { sky: number; ground: number; fill: number; key: number; keyColor: number; keyAt: V3 };
  car: Finishes;
  /** an older car file's photographed inner frame: how much of its own colour it keeps, and how much light it takes */
  frame: { color: V3; light: number };
  backs: number;
  /** how far one sees into the closed car through its windows, 0..1 */
  windows: number;
  scan: {
    color: V3;
    /** the bright line, half its width in metres; the soft light beside it; the fine slices behind it, how far apart and how far they reach */
    line: number; lineWide: number; soft: number; softWide: number; slices: number; slicesEvery: number; slicesReach: number;
    /** the sheet of light in the air, how much brighter it is where it lands on the car, and the line where it lands on the floor beside it */
    sheet: number; sheetColor: V3; lands: number; floor: number;
    /** the light the ball throws on everything round it while it scans; it shows in the glass as a round spot */
    lamp: number;
    /** how much of the studio's light on the car goes while the ball scans, 0..1 */
    dims: number;
  };
  /** the hairline round every panel */
  lines: { width: number; feather: number; color: V3; read: number; apart: number; warm: V3; warmStrength: number };
  /**
   * a damaged part: the colour its surface takes, how matt it is, and a little light of its own so it reads in the dark.
   * It is a metal, so what it mirrors is amber too; `edge` is how much of the white a surface throws back when it is seen
   * at a flat angle: with all of it the bonnet, which is seen like that, went pale as a peach
   */
  amber: { color: V3; roughness: number; metalness: number; coat: number; lift: number; edge: number; share: Record<string, number> };
  ball: { shell: number; roughness: number; coat: number; lift: number; env: number; /** how much of the studio its black glass mirrors */ glass: number; rim: number; halo: number; light: number; lightColor: number };
  /** the small light that takes a part to its row: its glow and tail, and its hot middle */
  carried: { color: V3; core: V3; light: number };
  form: { glass: V3; cover: number; frame: V3; grid: number; bright: number };
  /** the machine that takes the case file; `over`: the one soft light over it; `slot`: its light as it waits, and while the file goes in */
  machine: { shell: number; roughness: number; coat: number; lift: number; env: number; over: number; slot: [number, number]; slotColor: V3 };
  papers: { light: number; sheen: number };
  /** the head lamps when they are on: the colour of their light, and how many times brighter each of their pieces gets */
  lamps: { color: V3; up: Record<string, number> };
  /** the 3D wordmark. `lift` is its own light: only well above 1 it shows as white. While it stands there nothing below `glows` glows, so that the word stays crisp and only the lamps have a glow round them */
  logo: { color: number; roughness: number; coat: number; lift: number; env: number; key: number; glows?: number };
};

const NIGHT: Look = {
  picture: { tone: THREE.ACESFilmicToneMapping, exposure: 1.0, bloom: { strength: 0.28, radius: 0.55, threshold: 1.15 }, blend: "add" },
  wall: { color: [0.0022, 0.0022, 0.0023], glow: [0.05, 0.05, 0.052], wide: 0.4, high: 0.12, up: 0.01 },
  floor: {
    color: [0.003, 0.003, 0.0031], pool: [0.022, 0.022, 0.023], poolWide: 3.8,
    mirror: [0.07, 0.6], mirrorFades: 1.6, mirrorSoftens: 22,
    shade: 0.94,
    ring: [0.075, 0.075, 0.078], done: [0.03, 0.5, 0.17],
    dots: [0.15, 0.18, 0.2],
    ends: [6, 20],
  },
  studio: {
    dark: [0.006, 0.006, 0.0064], light: 1.35, blur: 0.02,
    boxes: [
      { at: [0, 5.2, 1.2], to: [0, 0, 0.6], size: [11, 5], light: 1.5, soft: [0.7, 1] }, // overhead: the slow gradient on bonnet, roof and boot
      { at: [0, 2.7, 8], to: [0, 0.6, 0], size: [18, 2.2], light: 1.6, soft: [0.6, 1] }, // behind: what the flat tops mirror
      { at: [0, 5.2, 8], to: [0, 0.6, 0], size: [16, 4.8], light: 0.32, soft: [0.8, 1] }, // above that: the sheen on the windscreen and on the bonnet's bend
      { at: [0, 3.2, -8], to: [0, 0.6, 0], size: [17, 1.0], light: 2.6, soft: [0.5, 1] }, // the camera's side: the soft light along the shoulder
      { at: [0, 3.2, -7.9], to: [0, 0.6, 0], size: [15, 0.22], light: 7, soft: [0.5, 1] }, // and the crisp line in the middle of it
      { at: [0, 8.5, -7], to: [0, 0.6, 0], size: [16, 6], light: 0.7, soft: [0.8, 1] }, // high on the camera's side: the upper half of the flanks
      { at: [0, 0.95, -8], to: [0, 0.4, 0], size: [15, 2.0], light: 0.85, soft: [0.7, 1] }, // low on the camera's side: doors, sills and wheels
      { at: [0, -0.9, -8], to: [0, 0.4, 0], size: [15, 1.7], light: 0.35, soft: [0.7, 1] }, // what the floor on that side sends back up: sills and turned-under edges are not black holes
      { at: [-9, -0.15, -2.6], to: [0, 0.4, 0], size: [9, 2.6], light: 0.45, soft: [0.8, 1] }, // low toward the tail, level with the hubs: that is where a wheel's flat face looks, and it is what draws the spokes
      { at: [-9, 2.6, -1], to: [0, 0.6, 0], size: [9, 1.3], light: 2.2, soft: [0.6, 1] }, // toward the tail
      { at: [-8, 5.9, -0.8], to: [0, 0.8, 0], size: [8, 4.4], light: 0.9, soft: [0.8, 1] }, // above that: the sheen on the side windows
      { at: [9, 2.4, -1], to: [0, 0.6, 0], size: [8, 2.4], light: 1.5, soft: [0.7, 1] }, // ahead of the nose
      // the car turns, so its sides look at the rest of the room too. Without these seven a door went black for half of the turn
      { at: [9, -0.2, -2.6], to: [0, 0.4, 0], size: [9, 2.6], light: 0.42, soft: [0.8, 1] }, // ahead of the nose, level with the doors
      { at: [9, -2.6, -2], to: [0, 0.4, 0], size: [10, 2.6], light: 0.22, soft: [0.7, 1] }, // and what the floor there sends up
      { at: [-9, -2.6, -2], to: [0, 0.4, 0], size: [10, 2.6], light: 0.15, soft: [0.7, 1] }, // the floor toward the tail: the sill under the doors
      { at: [0, 0.9, 8.5], to: [0, 0.4, 0], size: [14, 2.4], light: 0.35, soft: [0.6, 1] }, // behind, level with the car: its rear corner
      { at: [-6.8, 1.7, 5.7], to: [0, 0.4, 0], size: [8, 2], light: 0.9, soft: [0.8, 1] }, // behind on the tail's side: the far flank while the car is open, and as it closes
      { at: [-6.8, 0.62, 5.7], to: [0, 0.4, 0], size: [9, 0.3], light: 3.4, soft: [0.6, 1] }, // the crisp line in the middle of that
      { at: [-6.8, -1.6, 5.7], to: [0, 0.4, 0], size: [9, 2.4], light: 0.3, soft: [0.8, 1] }, // and the floor under it
    ],
  },
  lights: { sky: 0xffffff, ground: 0x101012, fill: 0.25, key: 0, keyColor: 0xffffff, keyAt: [1.5, 6, -4] },
  car: {
    paint: { rgb: [0.28, 0.285, 0.296], metalness: 0.85, roughness: 0.2, clearcoat: 1, clearcoatRoughness: 0.04 },
    glass: { rgb: [0.004, 0.0045, 0.005], metalness: 0, roughness: 0.06, clearcoat: 0.6, clearcoatRoughness: 0.03, specularIntensity: 1 },
    gloss: { rgb: [0.008, 0.008, 0.0085], metalness: 0, roughness: 0.12, clearcoat: 1, clearcoatRoughness: 0.04 },
    satin: { rgb: [0.018, 0.018, 0.0195], metalness: 0, roughness: 0.5 },
    chrome: { rgb: [0.75, 0.76, 0.78], metalness: 1, roughness: 0.1 },
    darkChrome: { rgb: [0.12, 0.12, 0.126], metalness: 1, roughness: 0.2 },
    alloy: { rgb: [1.35, 1.357, 1.372], metalness: 1, roughness: 0.26, clearcoat: 0.6, clearcoatRoughness: 0.1 },
    darkAlloy: { rgb: [0.36, 0.365, 0.376], metalness: 0.9, roughness: 0.3, clearcoat: 0.5, clearcoatRoughness: 0.12 },
    trim: { rgb: [0.42, 0.424, 0.434], metalness: 1, roughness: 0.32 }, // the same metal away from the wheels: an edge of light, not a white bar
    disc: { rgb: [0.46, 0.462, 0.47], metalness: 1, roughness: 0.3 },
    tyre: { rgb: [0.03, 0.03, 0.031], metalness: 0, roughness: 0.62 },
    mesh: { rgb: [0.012, 0.012, 0.013], metalness: 0.2, roughness: 0.45 },
    drl: { rgb: [0.01, 0.01, 0.011], metalness: 0, roughness: 1, emissive: 0xf2f7ff, emissiveIntensity: 1.5 },
    grilleLed: { rgb: [0.02, 0.02, 0.022], metalness: 0.6, roughness: 0.3, emissive: 0xf2f7ff, emissiveIntensity: 0.12 },
    headGlow: { rgb: [0.03, 0.031, 0.034], metalness: 0.2, roughness: 0.04, clearcoat: 1, clearcoatRoughness: 0.02, emissive: 0xf2f7ff, emissiveIntensity: 0.25 },
    tailGlow: { rgb: [0.02, 0.0008, 0.001], metalness: 0, roughness: 0.3, emissive: 0xff1a12, emissiveIntensity: 1.1 },
    headCover: { rgb: [0.01, 0.011, 0.012], metalness: 0, roughness: 0.05, opacity: 0.14, clearcoat: 1, clearcoatRoughness: 0.02 },
    tailCover: { rgb: [0.05, 0.001, 0.002], metalness: 0, roughness: 0.05, opacity: 0.6, clearcoat: 1, clearcoatRoughness: 0.02, emissive: 0xff1a12, emissiveIntensity: 0.08 },
    clearLens: { rgb: [1, 1, 1], metalness: 0, roughness: 0.04, opacity: 0.08, clearcoat: 1, clearcoatRoughness: 0.02 },
    // under the skin: body-in-white, engine, plastics, hoses, seats, and the inside face of a panel
    steel: { rgb: [0.46, 0.465, 0.478], metalness: 0.8, roughness: 0.35 },
    cast: { rgb: [0.78, 0.785, 0.8], metalness: 1, roughness: 0.3 },
    plastic: { rgb: [0.026, 0.026, 0.0275], metalness: 0, roughness: 0.42 },
    rubber: { rgb: [0.018, 0.018, 0.019], metalness: 0, roughness: 0.68 },
    leather: { rgb: [0.078, 0.078, 0.083], metalness: 0, roughness: 0.46 },
    seat: { rgb: [0.115, 0.116, 0.122], metalness: 0, roughness: 0.85 },
    inner: { rgb: [0.28, 0.284, 0.293], metalness: 0.65, roughness: 0.42 },
  },
  frame: { color: [0.55, 0.56, 0.58], light: 0.8 },
  backs: 0.22,
  windows: 0.8,
  scan: {
    color: [0.86, 0.95, 1.0], line: 2.3, lineWide: 0.0095, soft: 0.34, softWide: 0.05, slices: 0.44, slicesEvery: 0.04, slicesReach: 0.26,
    sheet: 0.18, sheetColor: [0.86, 0.95, 1.0], lands: 1.4, floor: 0.5, lamp: 0, dims: 0.3,
  },
  lines: { width: 1.25, feather: 0.9, color: [0.75, 0.8, 0.84], read: 0.11, apart: 0.11, warm: [1.0, 0.5, 0.06], warmStrength: 0.75 },
  amber: { color: [0.9, 0.36, 0.01], roughness: 0.3, metalness: 0.92, coat: 0.06, lift: 0.05, edge: 0.25, share: { paint: 1, satin: 0.95, gloss: 0.95, mesh: 0.85, chrome: 1, darkChrome: 1, alloy: 1, darkAlloy: 0.9, trim: 1, headCover: 0.35, clearLens: 0, glass: 0, drl: 0, headGlow: 0, grilleLed: 0.6, inner: 0.6, plastic: 0.5, rubber: 0.1, steel: 0.5, cast: 0.5 } },
  ball: { shell: 0xf2f3f5, roughness: 0.46, coat: 0.8, lift: 0.05, env: 2.05, glass: 0.9, rim: 0x9a9ca1, halo: 0, light: 0, lightColor: 0xeaf4ff },
  carried: { color: [1.0, 0.5, 0.06], core: [1.0, 0.68, 0.24], light: 1.5 },
  form: { glass: [0.012, 0.0125, 0.0135], cover: 0.93, frame: [0.3, 0.35, 0.38], grid: 0.02, bright: 1.0 },
  machine: { shell: 0xf2f3f5, roughness: 0.34, coat: 0.5, lift: 0.055, env: 1.25, over: 0.4, slot: [0.5, 1.15], slotColor: [0.96, 0.98, 1.0] },
  papers: { light: 0.86, sheen: 0.12 },
  lamps: { color: [0.94, 0.97, 1.0], up: { drl: 2.2, headGlow: 14, grilleLed: 1.5 } },
  logo: { color: 0xffffff, roughness: 0.42, coat: 0.2, lift: 1.25, env: 0.7, key: 1.0, glows: 2.0 },
};

export const LOOKS = { night: NIGHT };
export type LookName = keyof typeof LOOKS;

export const light = (c: V3, k = 1) => new THREE.Color().setRGB(c[0] * k, c[1] * k, c[2] * k);
