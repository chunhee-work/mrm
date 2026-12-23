/**
 * How sharp the live picture is. It starts with as many pixels as a middling graphics chip draws comfortably. Where the
 * frames come evenly it goes up to the screen's own dots, and comes down again if that costs smoothness. Where they come
 * late it gets lighter, step by step. Measured, not guessed: a browser does not say what its graphics card can do.
 */
export type Quality = {
  /** 2 the screen's own dots, 1 the usual number of dots with smoothly drawn edges (only a phone has that step between),
      0 as it started. False when that would change nothing. */
  sharpen(step: number): boolean;
  /** drop one step of quality; false when there is nothing left to drop */
  degrade(): boolean;
};

/** a frame that took longer than this came late, in ms */
const LATE = 42;
/** so many even frames in a row, each no longer than HITCH and EVEN on average, and there is room for a sharper picture */
const STEADY = 45, HITCH = 28, EVEN = 21;
/** new buffers cost a few frames: those are not counted. Then every WATCH frames are looked at together. */
const SETTLE = 6, WATCH = 30;
/** the sharper picture may cost a fifth of the speed, or anything as long as it stays near 60 frames a second */
const slower = (usual: number) => Math.max(usual * 1.2, 17.5);

/** Tell it about every frame: how long after the one before (0 after a pause), and whether the page is at rest. */
export function pace(q: Quality): (ms: number, still: boolean) => void {
  let step = 0, tried = false;
  let late = 0, count = 0, sum = 0, usual = 0, settle = 0;
  const again = () => { count = 0; sum = 0; };
  /** the highest step from here down that this screen has */
  const take = (from: number) => { for (step = from; step > 0 && !q.sharpen(step); step--); settle = SETTLE; };
  return (ms, still) => {
    if (ms <= 0) return;
    if (step > 0) {
      if (settle > 0) { settle--; return; }
      count++; sum += ms;
      if (count < WATCH) return;
      if (sum / count > slower(usual)) { take(step - 1); if (step === 0) q.sharpen(0); }
      again();
      return;
    }
    late = ms > LATE ? late + 1 : Math.max(0, late - 2);
    if (late > 24) { late = q.degrade() ? 0 : -1e9; tried = true; }
    if (tried) return;
    if (ms > HITCH) { again(); return; }
    count++; sum += ms;
    if (count < STEADY || !still) return;
    usual = sum / count;
    tried = true;
    if (usual <= EVEN) take(2);
    again();
  };
}
