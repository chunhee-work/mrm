// The photo names changed after the parts were ticked (2026-12-22): tickall.mjs takes the ticks only the earlier plan had off before it ticks
// (T.OFF), selcheck.mjs says which catalogue values are ticked, gonext.mjs opens the estimate, delrow.mjs takes one row of a name off.
// What Merimen does with the row of a part that was unticked is not known from the live page: both ways are tried (offGone).
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { startFake } from './fake.mjs';
import { newCase, step2Routes } from './step2pages.mjs';

const cases = {}; let f, seq = 7000;
before(async () => { f = await startFake(step2Routes(cases)); });
after(async () => { await f?.close(); });

const CAT = [['10@1', 'Bumper Front', '', 100], ['20@2', 'Headlamp', 'LH', 250], ['30@3', 'Door Front', 'LH', 400], ['30@4', 'Moulding', '', null]];
const LAB = ['Bumper Front', 'Headlamp LH', 'Door Front LH', 'Quarter Panel LH'];
const row = (v, o = {}) => { const [, name, bracket, list] = CAT.find((x) => x[0] === v); return { v, g: +v.split('@')[0], name, bracket, list, price: list || '', qty: '1', cond: 'Dented', cmt: '', manual: false, part: v.split('@')[1], ...o }; };
const line = (r, s) => r.out.split('\n').find((l) => l.startsWith(s))?.slice(s.length);
const sorted = (x) => [...x].sort();
function make(o) {
  const id = String(++seq), c = cases[id] = newCase({ cat: CAT, lab: LAB, ...o });
  const run = (script, ...a) => f.run(script, [id, id, 'sess.txt', ...a]), plan = (T) => f.file(`t_${id}.json`, { CP: [], N: [], R: [], CM: [], ...T });
  return { c, run, tick: (T) => run('tickall.mjs', plan(T)), check: (T) => run('selcheck.mjs', plan(T)) };
}

describe('the plan was made again for new photo names', { concurrency: 8 }, () => {
  test('tickall: the earlier plan\'s ticks come off, the new ones go on, what a person ticked stays, in one Save', async () => {
    const { c, tick } = make({ CP: new Set(['10@1', '20@2', '30@4']), CL: new Set(['Bumper Front', 'Headlamp LH']), CLR: new Set(['Quarter Panel LH']), CM: new Set(['Other items']) });
    const r = await tick({ CP: ['10@1', '30@3'], N: ['Bumper Front', 'Door Front LH'], CM: ['Other items'], OFF: { CP: ['20@2'], N: ['Headlamp LH'], R: ['Quarter Panel LH'], CM: [] } });
    assert.equal(line(r, 'ticked '), '2|1|0|0', r.out + r.err);
    assert.deepEqual(JSON.parse(line(r, 'before ')), { CP: ['10@1', '20@2', '30@4'], N: ['Bumper Front', 'Headlamp LH'], R: ['Quarter Panel LH'], CM: ['Other items'] });
    assert.equal(line(r, 'off '), '1|1|1|0'); assert.ok(line(r, 'at '), r.out);
    assert.deepEqual([sorted(c.CP), sorted(c.CL), sorted(c.CLR), sorted(c.CM), c.saves.sel], [['10@1', '30@3', '30@4'], ['Bumper Front', 'Door Front LH'], [], ['Other items'], 1]);
  });
  test('tickall: only unticks = a Save all the same, and Thatcham\'s Apply & Submit ticks again what a part that stays needs', async () => {
    const { c, tick } = make({ CP: new Set(['10@1', '20@2']), CL: new Set(['Bumper Front', 'Headlamp LH']), needs: { '10@1': [['CL', 'Bumper Front']] } });
    const r = await tick({ CP: ['10@1'], OFF: { CP: ['20@2'], N: ['Bumper Front', 'Headlamp LH'], R: [], CM: [] } });
    assert.equal(line(r, 'off '), '1|2|0|0', r.out + r.err); assert.match(r.out, /^thatcham (?!0)/m);
    assert.deepEqual([sorted(c.CP), sorted(c.CL)], [['10@1'], ['Bumper Front']]);
  });
  test('tickall: what is still ticked after that Save goes in a second one; when nothing of it is ticked any more there is no Save', async () => {
    const { c, tick } = make({ CP: new Set(['10@1', '20@2']), CL: new Set(['Bumper Front', 'Headlamp LH']) }), T = { UN: [], OFF: { CP: ['20@2'], N: ['Headlamp LH'], R: [], CM: [] } };
    let r = await tick(T); assert.deepEqual([line(r, 'ticked '), line(r, 'off '), line(r, 'untick ')], ['0|0|0|0 untick 0', '1|1|0|0', undefined], r.out + r.err);
    assert.deepEqual([sorted(c.CP), sorted(c.CL), c.saves.sel], [['10@1'], ['Bumper Front'], 1]);
    r = await tick(T); assert.deepEqual([line(r, 'off '), line(r, 'untick '), line(r, 'at ')], ['0|0|0|0', 'nothing to save', 'dsp_selection'], r.out + r.err); assert.equal(c.saves.sel, 1);
  });
  test('tickall: a first run says what was ticked before it and takes nothing off', async () => {
    const { c, tick } = make({ CP: new Set(['30@4']) });
    const r = await tick({ CP: ['10@1'], N: ['Bumper Front'] });
    assert.deepEqual([line(r, 'ticked '), JSON.parse(line(r, 'before ')).CP, line(r, 'off ')], ['1|1|0|0', ['30@4'], undefined], r.out + r.err);
    assert.deepEqual(sorted(c.CP), ['10@1', '30@4']);
  });
  test('selcheck: the ticked catalogue values are on the line', async () => {
    const { check } = make({ CP: new Set(['10@1', '30@3']), CL: new Set(['Bumper Front']) });
    const r = await check({ CP: ['10@1', '20@2'], N: ['Bumper Front'] }), o = JSON.parse(r.out.trim().split('\n').pop());
    assert.deepEqual([sorted(o.cp), o.miss, o.gone, o.n], [['10@1', '30@3'], ['CP 20@2'], [], 4], r.out + r.err);
  });
  test('gonext: a row whose N/A price was typed can be gone after a second Save of Select Parts, one more Next brings it back', async () => {
    const { c, run } = make({ CP: new Set(['10@1', '30@4']), rows: [row('10@1'), row('30@4', { price: '55' })], lostNa: 1 }), names = () => c.rows.map((x) => x.name);
    let r = await run('gonext.mjs'); assert.equal(line(r, 'at '), 'dsp_details', r.out + r.err); assert.deepEqual(names(), ['Bumper Front']);
    r = await run('gonext.mjs'); assert.equal(line(r, 'at '), 'dsp_details', r.out + r.err); assert.deepEqual(names(), ['Bumper Front', 'Moulding']);
  });
  for (const offGone of [false, true]) {
    test(`Select Parts, Next, then the row ${offGone ? 'is gone by itself' : 'stays until delrow.mjs takes it off'}`, async () => {
      const { c, tick, run } = make({ CP: new Set(['10@1', '20@2']), rows: [row('10@1', { qty: '2' }), row('20@2')], offGone });
      let r = await tick({ CP: ['10@1', '30@3'], OFF: { CP: ['20@2'], N: [], R: [], CM: [] } }); assert.ok(line(r, 'at '), r.out + r.err);
      r = await run('gonext.mjs'); assert.equal(line(r, 'at '), 'dsp_details', r.out + r.err);
      assert.deepEqual(c.rows.map((x) => x.name), offGone ? ['Bumper Front', 'Door Front'] : ['Bumper Front', 'Headlamp', 'Door Front']);
      if (!offGone) { r = await run('delrow.mjs', '=Headlamp [LH]#1'); assert.match(r.out, /^deleted rows \["2:Headlamp \[LH\]"\]$/m, r.err); }
      assert.deepEqual(c.rows.map((x) => [x.name, x.qty]), [['Bumper Front', '2'], ['Door Front', '1']]);
    });
  }
  test('delrow: "=<name>#<n>" takes the n-th row of exactly that name, the other one stays; no such row = nothing', async () => {
    const man = (name, cmt) => ({ v: null, g: 90, name, bracket: '', list: null, price: '30', qty: '1', cond: 'Broken', cmt, manual: true, part: '' });
    const { c, run } = make({ rows: [row('10@1'), man('Clip', 'LH'), man('Clip', 'RH'), man('Clip Set', '')] });
    let r = await run('delrow.mjs', '=Clip#2');
    assert.equal(JSON.parse(line(r, 'deleted rows ')).length, 1, r.out + r.err); assert.deepEqual(c.rows.map((x) => [x.name, x.cmt]), [['Bumper Front', ''], ['Clip', 'LH'], ['Clip Set', '']]);
    r = await run('delrow.mjs', '=Clip#2');
    assert.equal(line(r, 'deleted rows '), '[]', r.out + r.err); assert.equal(c.rows.length, 3);
  });
});
