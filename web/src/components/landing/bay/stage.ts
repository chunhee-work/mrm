import { clamp01, lerp, pulse, seg, smooth } from "./math";

/**
 * Where everything is at every moment, as plain numbers: the cameras, the turntable, the pass of the scan, the order in
 * which the car comes apart. No graphics in here, so it can be checked by a test: the picture is a pure function of `t`.
 */

export type V3 = [number, number, number];
/** A place in the picture, in fractions of its width and height from the top left. */
export type Frame = [number, number, number, number];
export type Shot = {
  /** round the room from the car's nose at rest, in degrees; the viewer always stands on the car's left */
  az: number;
  el: number;
  dist: number;
  look: V3;
  fov: number;
  /** where the picture's centre sits in the frame, in fractions of it (+x right, +y down) */
  shift: [number, number];
};

export const STOPS = [0, 0.2, 0.45, 0.7, 1] as const;

/** where the machine stands: ahead of the car's nose, on the viewer's side, and so far from the car that at Upload the words have the dark between them */
export const MACHINE: V3 = [3.22, 0, -1.45];
const AT_MACHINE: V3 = [MACHINE[0], 0.5, MACHINE[2]];

// The camera hardly moves: it stands in front of the turntable, and the car does the turning, so the light on the car
// comes from the same side at every stop. For Upload it looks away from the car, to the machine. The ending is seen low and
// from further off, through a longer lens: the tyres stand on the floor under the bumper, and the whole ring is in the picture.
const WIDE: Shot[] = [
  { az: 78, el: 5.5, dist: 7.1, look: [0, 0.6, 0], fov: 26, shift: [0.042, 0.124] },
  { az: 98, el: 9.2, dist: 6.2, look: AT_MACHINE, fov: 22.3, shift: [-0.03, 0.155] },
  { az: 84, el: 8.5, dist: 6.7, look: [0, 0.6, 0], fov: 28, shift: [0.174, 0.098] },
  { az: 86, el: 14, dist: 9.7, look: [0, 0.6, 0], fov: 26, shift: [-0.11, 0.158] },
  { az: 90, el: 1.2, dist: 9.2, look: [0, 0.6, 0], fov: 20, shift: [0, 0.204] },
];
const TALL: Shot[] = [
  { az: 66, el: 9, dist: 11.1, look: [0, 0.6, 0], fov: 40, shift: [0.046, 0.125] },
  { az: 118, el: 11, dist: 5.4, look: AT_MACHINE, fov: 42, shift: [-0.02, 0.21] },
  { az: 78, el: 12, dist: 11.2, look: [0, 0.6, 0], fov: 40, shift: [0.042, 0.13] },
  { az: 80, el: 20, dist: 14.6, look: [0, 0.6, 0], fov: 40, shift: [0.024, -0.045] },
  { az: 90, el: 1.8, dist: 11, look: [0, 0.6, 0], fov: 25.6, shift: [0, 0.215] },
];
export const shots = (narrow: boolean) => (narrow ? TALL : WIDE);

/** The shape of picture each set of cameras is made for. A narrower window sees the same width of the room, a wider one the same height. */
const SHAPE = { wide: 16 / 9, tall: 390 / 844 };
/** how much smaller everything shows in a window that is narrower than that shape, measured by its height */
export const squeezeFor = (aspect: number, narrow: boolean) => Math.min(1, aspect / (narrow ? SHAPE.tall : SHAPE.wide));
export function fieldFor(fov: number, aspect: number, narrow: boolean) {
  return (Math.atan(Math.tan((fov * Math.PI) / 360) / squeezeFor(aspect, narrow)) * 360) / Math.PI;
}

/**
 * The ball and the claim form have their places in the frame, not in the room. A window narrower than its picture shows that whole
 * picture, smaller, round the same middle: what stands at a height of the frame keeps its place in the picture. Otherwise it would
 * hang far over the car on an upright tablet, close under the words.
 */
export const levelAt = (y: number, middle: number, squeeze: number) => middle + (y - middle) * squeeze;
/**
 * In a wider window those two keep their distance from the window's edge instead, so a still picture made in another shape of window has them at another
 * place. Where a still picture `shape` wide (by its height, without the drawn-out sides) shows across the window what the live scene has at `x`.
 */
export const acrossStill = (x: number, middle: number, shape: number, aspect: number, narrow: boolean) => middle + ((x - middle) * shape) / Math.max(aspect, narrow ? SHAPE.tall : SHAPE.wide);

export type View = { pos: V3; look: V3; fov: number; shift: [number, number] };

export function viewOf(s: Shot): View {
  const a = (s.az * Math.PI) / 180, e = (s.el * Math.PI) / 180;
  return {
    pos: [s.look[0] + s.dist * Math.cos(e) * Math.cos(a), s.look[1] + s.dist * Math.sin(e), s.look[2] - s.dist * Math.cos(e) * Math.sin(a)],
    look: s.look, fov: s.fov, shift: s.shift,
  };
}

/**
 * When the camera sets off from a stop, and when it is at the next. In front of the form it stands still, from the moment the
 * form rises until the claim is signed; then it is at the ending before the lamps come on. A phone sees little of the room beside the machine, so there it leaves the machine
 * later: the last sheet is in before the machine is out of the picture.
 */
const LEGS = { wide: [[0, 0.2], [0.222, 0.35], [0.45, 0.635], [0.785, 0.955]], tall: [[0, 0.2], [0.262, 0.364], [0.45, 0.635], [0.785, 0.955]] };

/** how far the camera is on its last way, from the form to the ending */
export const closingAt = (t: number) => seg(t, LEGS.wide[3][0], LEGS.wide[3][1]);
/** at the ending: how far over the picture's centre the roof is, and how far under it the near edge of the ring, in heights of the picture; and the air between the words and the roof */
const ROOF = 0.18, NEAR = 0.268, AIR = 0.045;
/**
 * In a low window the last words take more of the height. There the car stands further off, its foot where it was, so that the
 * roof stays clear of them. `words`: where they end, from the top of the picture; `middle`: where the picture's centre sits.
 * Gives how large everything then shows (1: nothing in the way) and how much lower the centre goes.
 */
export function clearOf(words: number, middle: number, squeeze: number) {
  const near = NEAR * squeeze;
  const size = Math.max(0.5, Math.min(1, (middle + near - words - AIR) / (ROOF * squeeze + near)));
  return { size, lower: near * (1 - size) };
}

/** The camera at `t`: it rests at every stop and glides between two of them without a corner. */
export function viewAt(t: number, narrow: boolean): View {
  const keys = shots(narrow);
  let i = 0;
  const legs = narrow ? LEGS.tall : LEGS.wide;
  while (i < 3 && t > legs[i + 1][0]) i++;
  const f = smooth(clamp01((t - legs[i][0]) / (legs[i][1] - legs[i][0])));
  const a = keys[i], b = keys[i + 1];
  const mix = (x: number, y: number) => lerp(x, y, f);
  // on a phone the car in pieces is wider than the frame while it turns its side to you, so the viewer steps back for it and
  // keeps the middle of the pieces in the middle; and the car stays low until the form comes up for the lower half, and up there until the form has gone again
  const back = narrow ? 1 + 0.25 * pulse(t, 0.47, 0.53, 0.6, 0.65) + 0.05 * pulse(t, 0.79, 0.825, 0.85, 0.905) : 1;
  const aside = narrow ? 0.025 * pulse(t, 0.5, 0.54, 0.6, 0.65) : 0;
  const rise = narrow && i === 2 ? seg(t, 0.585, 0.65) : narrow && i === 3 ? seg(t, 0.862, 0.95) : f;
  return viewOf({
    az: mix(a.az, b.az), el: mix(a.el, b.el), dist: mix(a.dist, b.dist) * back, fov: mix(a.fov, b.fov),
    look: [mix(a.look[0], b.look[0]), mix(a.look[1], b.look[1]), mix(a.look[2], b.look[2])],
    shift: [mix(a.shift[0], b.shift[0]) - aside, lerp(a.shift[1], b.shift[1], rise)],
  });
}

/** how much of the last quarter turn is the slow one while the form is filled in, in degrees */
const DRIFT = 11;
/**
 * The turntable's heading in degrees: a little with every stretch, once all the way round while the car comes apart, and on, very
 * slowly, for as long as the form is filled in; then nose to the viewer. The slow turn has begun before the full one ends and goes
 * on until the last one has begun, so between them it never stands.
 */
export const headingAt = (t: number) => 30 + 4 * seg(t, 0.02, 0.2) + 8 * seg(t, 0.2, 0.45) + 360 * seg(t, 0.468, 0.64) + DRIFT * glide(clamp01((t - 0.6) / 0.24)) + (48 - DRIFT) * seg(t, 0.798, 0.945);

// ── the scan: one pass, from the tail to the nose
export const SCAN_FROM = -2.4;
/** where the light comes to rest: on the damaged front left corner */
export const SCAN_REST = 1.8;
const SCAN_OFF = 2.3;
/** where the ball is along the car, in metres; the sheet of light hangs straight down from it */
export const scanAt = (t: number) => lerp(SCAN_FROM, SCAN_REST, glide(clamp01((t - 0.318) / 0.127)));
/** at the end the ball stays and only its light goes on, off the nose: how far ahead of the ball it is then */
export const scanAhead = (t: number) => (SCAN_OFF - SCAN_REST) * seg(t, 0.452, 0.478);
/** how far its light is up */
export const scanLight = (t: number) => seg(t, 0.303, 0.326) * (1 - seg(t, 0.457, 0.477));
/** the scan is over: from here on the ball is on its way to the form */
export const SCANNED = 0.477;
/** an even pace that sets off and arrives softly */
function glide(x: number) {
  const k = 0.16;
  const v = 1 / (1 - k);
  if (x < k) return (v * x * x) / (2 * k);
  if (x > 1 - k) return 1 - (v * (1 - x) * (1 - x)) / (2 * k);
  return v * (x - k / 2);
}

// ── the claim form: it stands beside the car while its five rows are typed one after another
export const ROWS = 5;
// a row's own times: its light sets out from the part, lands and the row is typed, the row is ticked. One light in the air at a time,
// and none at the Autopilot stop, where the page comes to rest: two rows are ticked there and the third is being typed
const FLIES = 0.019, TYPES = 0.019, TICKS = 0.009;
const setsOut = (row: number) => 0.621 + row * 0.027;
/** the light that carries a part to its row: 0 at the part, 1 as it lands, just before the row starts to write */
export const carriedAt = (t: number, row: number) => clamp01((t - setsOut(row)) / FLIES);
export const typedAt = (t: number, row: number) => seg(t, setsOut(row) + FLIES, setsOut(row) + FLIES + TYPES);
const doneAt = (row: number) => setsOut(row) + FLIES + TYPES;
export const tickedAt = (t: number, row: number) => seg(t, doneAt(row), doneAt(row) + TICKS);
/** the last tick is made */
export const KEYED = doneAt(ROWS - 1) + TICKS;
/** the claim is signed and every row turns green; it stands there complete until the car is whole again, and leaves as the logo comes */
export const signedAt = (t: number) => seg(t, KEYED + 0.002, KEYED + 0.022);
export const formUpAt = (t: number) => seg(t, 0.612, 0.64); // not before the car's tail has turned out of its place
export const formGoneAt = (t: number) => seg(t, 0.862, 0.9);

// ── the mark: the five damaged parts turn amber one after another, and give it up as the car closes again
export const amberAt = (t: number, i: number) => seg(t, 0.468 + i * 0.0085, 0.488 + i * 0.0085) * (1 - seg(t, 0.822, 0.87));
/** a part's answer to its tick: once the row is ticked it is settled (0..1), and with the tick itself its outline lights up once */
export const settledAt = (t: number, i: number) => seg(t, doneAt(i), doneAt(i) + TICKS + 0.012);
export const flashAt = (t: number, i: number) => pulse(t, doneAt(i), doneAt(i) + TICKS, doneAt(i) + TICKS + 0.003, doneAt(i) + TICKS + 0.024);

// ── apart, front first, and together again, back first: every part is home before the lamps come on
/** How far out a part is, 0..1. `wait`: it only sets off when its neighbours have gone that share of their way, and is home again before them. */
export function apartAt(t: number, lag: number, wait = 0) {
  const out = clamp01((t - 0.5 - lag * 0.034) / 0.086);
  const home = clamp01((t - 0.8 - (1 - lag) * 0.026) / 0.06);
  const gone = ease(out) * (1 - ease(home));
  return wait ? clamp01((gone - wait) / (1 - wait)) ** 1.25 : gone;
}
const ease = (x: number) => x * x * x * (x * (x * 6 - 15) + 10);

// ── the ending: the logo stands up as the form leaves, the ring closes in green, the lamps come on
export const wordAt = (t: number) => seg(t, 0.85, 0.918);
export const ringAt = (t: number) => seg(t, 0.885, 0.965);
export const lampsAt = (t: number) => seg(t, 0.9, 0.975);

/** The light on the car and on the machine: at Upload the machine has it, everywhere else the car. */
export const carLightAt = (t: number) => 1 - 0.74 * seg(t, 0.05, 0.16) * (1 - seg(t, 0.262, 0.35));
export const machineLightAt = (t: number) => seg(t, 0.03, 0.13) * (1 - seg(t, 0.306, 0.33));
