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
export const MACHINE: V3 = [3.7, 0, -2.2];
const AT_MACHINE: V3 = [MACHINE[0] + 0.03, 0.86, MACHINE[2] - 0.06];

// The camera hardly moves: it stands in front of the turntable, and the car does the turning, so the light on the car
// comes from the same side at every stop. For Upload it looks away from the car, to the machine.
const WIDE: Shot[] = [
  { az: 78, el: 5.5, dist: 7.1, look: [0, 0.6, 0], fov: 26, shift: [0.042, 0.124] },
  { az: 102, el: 7.5, dist: 4.9, look: AT_MACHINE, fov: 30, shift: [-0.03, 0.06] },
  { az: 84, el: 8.5, dist: 6.7, look: [0, 0.6, 0], fov: 28, shift: [0.174, 0.098] },
  { az: 86, el: 14, dist: 9.7, look: [0, 0.6, 0], fov: 26, shift: [-0.11, 0.158] },
  { az: 90, el: 2, dist: 6.85, look: [0, 0.6, 0], fov: 28, shift: [0, 0.223] },
];
const TALL: Shot[] = [
  { az: 66, el: 9, dist: 11.1, look: [0, 0.6, 0], fov: 40, shift: [0.046, 0.125] },
  { az: 111, el: 11, dist: 6.4, look: AT_MACHINE, fov: 42, shift: [0, 0.2] },
  { az: 78, el: 12, dist: 11.2, look: [0, 0.6, 0], fov: 40, shift: [0.042, 0.13] },
  { az: 80, el: 20, dist: 14.6, look: [0, 0.6, 0], fov: 40, shift: [0.024, -0.045] },
  { az: 90, el: 4, dist: 7.6, look: [0, 0.6, 0], fov: 40, shift: [0, 0.225] },
];
export const shots = (narrow: boolean) => (narrow ? TALL : WIDE);

/** The shape of picture each set of cameras is made for. A narrower window sees the same width of the room, a wider one the same height. */
const SHAPE = { wide: 16 / 9, tall: 390 / 844 };
/** how much smaller everything shows in a window that is narrower than that shape, measured by its height */
export const squeezeFor = (aspect: number, narrow: boolean) => Math.min(1, aspect / (narrow ? SHAPE.tall : SHAPE.wide));
export function fieldFor(fov: number, aspect: number, narrow: boolean) {
  return (Math.atan(Math.tan((fov * Math.PI) / 360) / squeezeFor(aspect, narrow)) * 360) / Math.PI;
}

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
 * form rises until the last row is ticked. A phone sees little of the room beside the machine, so there it leaves the machine
 * later: the last sheet is in before the machine is out of the picture.
 */
const LEGS = { wide: [[0, 0.2], [0.222, 0.35], [0.45, 0.635], [0.818, 1]], tall: [[0, 0.2], [0.24, 0.36], [0.45, 0.635], [0.818, 1]] };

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
  // keeps the middle of the pieces in the middle; and the car stays low until the form comes up for the lower half
  const back = narrow ? 1 + 0.25 * pulse(t, 0.47, 0.53, 0.6, 0.65) + 0.05 * pulse(t, 0.82, 0.855, 0.875, 0.93) : 1;
  const aside = narrow ? 0.025 * pulse(t, 0.5, 0.54, 0.6, 0.65) : 0;
  const rise = narrow && i === 2 ? seg(t, 0.585, 0.65) : f;
  return viewOf({
    az: mix(a.az, b.az), el: mix(a.el, b.el), dist: mix(a.dist, b.dist) * back, fov: mix(a.fov, b.fov),
    look: [mix(a.look[0], b.look[0]), mix(a.look[1], b.look[1]), mix(a.look[2], b.look[2])],
    shift: [mix(a.shift[0], b.shift[0]) - aside, lerp(a.shift[1], b.shift[1], rise)],
  });
}

/** The turntable's heading in degrees: a little with every stretch, once all the way round while the car comes apart, then nose to the viewer. */
export const headingAt = (t: number) => 30 + 4 * seg(t, 0.02, 0.2) + 8 * seg(t, 0.2, 0.45) + 360 * seg(t, 0.468, 0.64) + 48 * seg(t, 0.84, 0.975);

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

// ── the mark: the five damaged parts turn amber one after another, and give it up as the car closes again
export const amberAt = (t: number, i: number) => seg(t, 0.468 + i * 0.0085, 0.488 + i * 0.0085) * (1 - seg(t, 0.85, 0.9));

// ── apart, front first, and together again, back first: the last panels are home before the lamps come on
export function apartAt(t: number, lag: number) {
  const out = clamp01((t - 0.5 - lag * 0.034) / 0.086);
  const home = clamp01((t - 0.828 - (1 - lag) * 0.028) / 0.062);
  return ease(out) * (1 - ease(home));
}
const ease = (x: number) => x * x * x * (x * (x * 6 - 15) + 10);

// ── the claim form: five rows, typed one after another
export const ROWS = 5;
export const typedAt = (t: number, row: number) => seg(t, 0.655 + row * 0.031, 0.685 + row * 0.031);
export const tickedAt = (t: number, row: number) => seg(t, 0.688 + row * 0.031, 0.7 + row * 0.031);
/** the light that carries a part to its row: 0 at the part, 1 as it lands, just before the row starts to write */
export const carriedAt = (t: number, row: number) => clamp01((t - (0.627 + row * 0.031)) / 0.03);

/** The light on the car and on the machine: at Upload the machine has it, everywhere else the car. */
export const carLightAt = (t: number) => 1 - 0.86 * seg(t, 0.05, 0.16) * (1 - seg(t, 0.262, 0.35));
export const machineLightAt = (t: number) => seg(t, 0.03, 0.13) * (1 - seg(t, 0.306, 0.33));
