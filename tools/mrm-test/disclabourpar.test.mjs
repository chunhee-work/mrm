// disclabourpar.mjs against the fake details page:  node --test tools/mrm-test/disclabourpar.test.mjs
// Wanted (speed job 2026-12-22): no fixed 3800 / 2800 ms waits; wait until the page has filled its boxes and they stay the same;
// the reload readback stays. Line phase_a.py parses: "<PLATE>: PD=.. SP=.. L=../../../.. | Betterment=<text>" and ": ERR ".
// The "saved again" test asks for NEW behaviour (re-save when the readback differs); drop it if the owner does not want that.
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { startFake } from './fake.mjs';
import { newRateCase, rateRoutes } from './ratepage.mjs';

const cases = {}; let f, seq = 200;
before(async () => { f = await startFake(rateRoutes(cases)); });
after(async () => { await f?.close(); });

async function run(o = {}) {
  const id = String(++seq), plate = 'TST' + id;
  cases[id] = newRateCase(o);
  const rf = f.file(`R_${id}.json`, { [plate]: { cid: id, extid: '1' } });
  const r = await f.run('disclabourpar.mjs', [plate, 'sess.txt', rf]);
  return { ...r, plate, c: cases[id], note: `\n${r.out}${r.err}\nposts ${JSON.stringify(cases[id].posts)}` };
}
const WANT = { PARTDISCPC: '10', SPCDISCPC: '0', LRPRATE: '30', LMTRATE: '30', LPNRATE: '30', LPARATE: '30' };
const EMPTY = Object.fromEntries(Object.keys(WANT).map((k) => [k, '']));
const LINE = (p) => `${p}: PD=10 SP=0 L=30/30/30/30 | Betterment=5.0 yr(s) - 30%`;
// no save may post a box the page's script had not filled yet, or an empty one
const allFull = (r) => { assert.ok(r.c.posts.length >= 1, 'no save' + r.note); for (const p of r.c.posts) assert.deepEqual(p, r.c.price ? { ...WANT, PPT1: r.c.price } : WANT, 'a save posted wrong or empty boxes' + r.note); };

describe('disclabourpar', { concurrency: 8 }, () => {
  test('normal case: one save, the readback line, and it is fast', async () => {
    const r = await run({ fill: 600 });
    assert.equal(r.c.saves, 1, r.note); allFull(r);
    assert.ok(r.out.split('\n').includes(LINE(r.plate)), r.note);
    assert.ok(!r.out.includes('WAIT TIMEOUT'), 'a wait ran to its ceiling in a good save' + r.note);
    console.log(`# disclabourpar normal case: ${r.seconds.toFixed(1)} s`);
    assert.ok(r.seconds < 7, `took ${r.seconds} s` + r.note);
  });
  test('a new case: nothing is stored, the boxes stay empty; no wait runs to its ceiling', async () => {
    const r = await run({ fill: 200, vals: EMPTY });
    assert.equal(r.c.saves, 1, r.note); allFull(r);
    assert.ok(r.out.split('\n').includes(LINE(r.plate)), r.note);
    assert.ok(!r.out.includes('WAIT TIMEOUT'), r.note);   // b20: 3.8 s for the boxes + 4.5 s for an OK, in every case
    console.log(`# disclabourpar new case: ${r.seconds.toFixed(1)} s (11.1 s live in b20)`);
    assert.ok(r.seconds < 7, `took ${r.seconds} s` + r.note);
  });
  test('an OK box on the same page is pressed and the readback goes on at once', async () => {
    const r = await run({ fill: 200, vals: EMPTY, answer: 'ok' });
    assert.equal(r.c.saves, 1, r.note); allFull(r);
    assert.ok(r.out.split('\n').includes(LINE(r.plate)), r.note);
    assert.ok(!r.out.includes('WAIT TIMEOUT'), r.note);
  });
  test('a case with parts: Save posts the whole form, so nothing is typed or saved before the page has filled its boxes', async () => {
    const r = await run({ fill: 3000, price: '980.00' });
    assert.equal(r.c.saves, 1, r.note); allFull(r);
    assert.ok(r.out.split('\n').includes(LINE(r.plate)), r.note);
  });
  test('a page that resets the boxes to EMPTY while the rates are typed: still no empty or wrong save', async () => {
    const r = await run({ fill: 1500, vals: EMPTY });
    allFull(r);
    assert.ok(r.out.split('\n').includes(LINE(r.plate)), r.note);   // the readback waits for the late fill too
  });
  test('the readback waits for the page to fill after the reload (late fill on the second load too)', async () => {
    const r = await run({ fill: 2200 });
    assert.ok(r.out.split('\n').includes(LINE(r.plate)), 'readback read the boxes before the page filled them' + r.note);
  });
  test('a first save that does not stick is saved again', async () => {
    const r = await run({ drop: 1, fill: 600 });
    assert.equal(r.c.saves, 2, r.note); allFull(r);
    assert.ok(r.out.split('\n').includes(LINE(r.plate)), r.note);
  });
  test('a save that never sticks: reported as today (the values Merimen still holds), nothing invented', async () => {
    const r = await run({ drop: 99, fill: 600 });
    allFull(r);
    assert.ok(r.out.split('\n').includes(`${r.plate}: PD=0 SP=0 L=45/45/45/45 | Betterment=5.0 yr(s) - 30%`), r.note);
    assert.ok(r.c.saves <= 2, `saves ${r.c.saves}` + r.note);
  });
});
