// chkorder.mjs against the fake photo list:  node --test tools/mrm-test/chkorder.test.mjs
// RED today: the first test (fixed 3 s). The rest pin the output and the rule "a list that is short is never taken before the 3 s ceiling".
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { startFake } from './fake.mjs';
import { newDocCase, docRoutes } from './docpages.mjs';

const cases = {}, PLAN = {}; let f, seq = 800;
before(async () => { f = await startFake(docRoutes(cases)); });
after(async () => { await f?.close(); });

// plan = names the plan holds, merimen = names the list shows (in its order)
function mk(plan, merimen, o = {}) {
  const cid = String(++seq), plate = 'CK' + cid;
  cases[cid] = newDocCase({ photos: merimen.map((d) => ({ desc: d, type: 'x', file: d, t: 0 })), ...o });
  PLAN[plate] = plan.map((n) => ['/x/' + n + '.jpg', 'Photographs of Damaged Parts', n]);
  f.file('photoplan.json', PLAN);
  return { cid, plate, c: cases[cid] };
}
const go = async (k, env = {}) => {
  const r = await f.run('chkorder.mjs', [k.plate, k.cid, k.cid], { SESSF: 'sess.txt', ...env });
  return { ...r, lines: r.out.split('\n').map((l) => l.trim()).filter(Boolean), note: `\n${r.out}${r.err}` };
};

describe('chkorder', { concurrency: 4 }, () => {
  test('the whole plan is there in order: one summary line, and no 3 s wait', async () => {
    const k = mk(['A', 'B', 'C'], ['A', 'B', 'C']), r = await go(k);
    assert.deepEqual(r.lines, [`${k.plate} photos 3 plan 3 mismatch 0`], r.note);
    assert.ok(r.seconds < 2.5, `fixed wait is still there: ${r.seconds.toFixed(1)} s` + r.note);
  });
  test('rows drawn in two steps (2 at 0.3 s, the third at 1.0 s): reads 3, never the half-drawn list', async () => {
    const k = mk(['A', 'B', 'C'], ['A', 'B', 'C'], { paint: [[300, 2], [1000, 3]] }), r = await go(k);
    assert.deepEqual(r.lines, [`${k.plate} photos 3 plan 3 mismatch 0`], r.note);
    assert.ok(r.seconds < 2.9, `${r.seconds.toFixed(1)} s` + r.note);
  });
  test('a really short list: MISSING + counts in the old form, and the 3 s ceiling is kept before a short list is believed', async () => {
    const k = mk(['A', 'B', 'C'], ['A', 'C']), r = await go(k);
    assert.deepEqual(r.lines, [`${k.plate} MISSING 1`, `${k.plate} photos 2 plan 3 mismatch 2 2:B≠C | 3:C≠undefined`], r.note);
    assert.ok(r.seconds >= 2.7, `a short list was taken early: ${r.seconds.toFixed(1)} s` + r.note);
  });
  test('nothing after the count line: mrm.py hands on stdout + stderr and its callers read the last line', async () => {
    for (const merimen of [['A', 'C'], ['A', 'C', 'B'], []]) {
      const k = mk(['A', 'B', 'C'], merimen), r = await go(k);
      assert.match((r.out + r.err).trim().split('\n').pop(), / photos \d+ plan 3 mismatch /, r.note);
    }
  });
  test('an empty list (0 photos): MISSING every position, ceiling kept', async () => {
    const k = mk(['A', 'B', 'C'], []), r = await go(k);
    assert.deepEqual(r.lines, [`${k.plate} MISSING 0,1,2`, `${k.plate} photos 0 plan 3 mismatch 3 1:A≠undefined | 2:B≠undefined | 3:C≠undefined`], r.note);
    assert.ok(r.seconds >= 2.7, `${r.seconds.toFixed(1)} s` + r.note);
  });
  test('right count, wrong order: mismatch lines, no MISSING', async () => {
    const k = mk(['A', 'B', 'C'], ['A', 'C', 'B']), r = await go(k);
    assert.deepEqual(r.lines, [`${k.plate} photos 3 plan 3 mismatch 2 2:B≠C | 3:C≠B`], r.note);
  });
  test('session lapsed: LOGGEDOUT line and no photo count', async () => {
    const k = mk(['A', 'B'], ['A', 'B'], { loggedOut: true }), r = await go(k);
    assert.deepEqual(r.lines, [`${k.plate} LOGGEDOUT: the photo list page shows the Merimen login`], r.note);
    assert.equal(r.code, 0, r.note);
  });
  test('LABELS_OUT gets Merimen\'s real order', async () => {
    const k = mk(['A', 'B', 'C'], ['A', 'C', 'B']), out = path.join(f.bot, `labels_${k.cid}.json`);
    const r = await go(k, { LABELS_OUT: out });
    assert.deepEqual(JSON.parse(readFileSync(out, 'utf8')), ['A', 'C', 'B'], r.note);
  });
});
