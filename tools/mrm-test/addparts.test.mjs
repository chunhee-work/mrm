// addparts.mjs: the manual rows of an estimate, and the prices a new row moves. Fake page: step2pages.mjs (a new row takes the price boxes below it along).
import { test, describe } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { startFake } from './fake.mjs';
import { newCase, step2Routes } from './step2pages.mjs';

const EXT = '800001', S = 'sess.txt';
const row = (name, o = {}) => ({ v: `40@${name}`, g: 40, name, bracket: '', list: 100, price: 100, qty: '1', cond: 'Dented', cmt: '', manual: false, part: 'X1', ...o });
const man = (name, g, price) => row(name, { v: null, g, manual: true, part: '', list: null, price });

describe('addparts', { concurrency: 3 }, () => {
// Playbook 08 (WUH1984 + 7 b16 cases): a manual row added in the middle moves the price boxes below it. listprice.mjs puts back only rows with a catalogue
// price; a row without one kept its neighbour's price and a manual row that stood there too (review 2026-12-22).
test('addparts: every row below a new one gets its own price back, with or without a catalogue price', async () => {
  const NA = row('Fender Liner', { list: null, price: '' }), CLIPS = [['10', 'Bumper Clips', '10.00', '15', '']];
  const rows = [row('Bumper Front', { g: 10 }), NA, row('Headlamp', { bracket: 'LH', price: 250, list: 250 }), man('Roof Moulding', 80, '120.00')];
  const O = { moved: { rows }, still: { rows, shift: false }, lost: { rows, dropPrice: 1 },
    copies: { rows: [row('Bumper Front', { g: 10 }), NA, man('Bumper Clips', 80, '80.00')] }, twice: { rows: [NA, man('Bumper Clips', 80, '80.00')], twiceNew: 1 },
    again: { rows: [rows[0], man('Bumper Clips', 10, '10.00'), ...rows.slice(1)] }, blank: { rows } };
  const C = Object.fromEntries(Object.entries(O).map(([k, o]) => [k, newCase({ ...o, rows: o.rows.map((x) => ({ ...x })) })]));
  const plan = { copies: [['80', 'Bumper Clips', '80.00', '1', ''], CLIPS[0]] }; plan.twice = plan.copies;
  let page = 0; Object.defineProperty(C.blank, 'fill', { get: () => (page++ ? 60000 : 400) });   // after the Save the price boxes never fill
  const f = await startFake(step2Routes(C));
  try {
    const R = Object.fromEntries(await Promise.all(Object.keys(O).map(async (k) => [k, await f.run('addparts.mjs', [k, EXT, S, f.file(`man_${k}.json`, JSON.stringify(plan[k] || CLIPS)), 'save'])])));
    const prices = (k) => C[k].rows.map((x) => `${x.name} ${(+x.price).toFixed(2)}`), said = (k) => R[k].out.split('\n').filter((l) => /^(prices put back|PRICE NOT PUT BACK) /.test(l)), note = (k) => `${k}: ${R[k].out}${R[k].err}`;
    const RIGHT = ['Bumper Front 100.00', 'Bumper Clips 10.00', 'Fender Liner 0.00', 'Headlamp 250.00', 'Roof Moulding 120.00'];
    assert.deepEqual(prices('moved'), RIGHT, note('moved')); assert.equal(C.moved.saves.det, 2);
    assert.deepEqual(said('moved'), ['prices put back ["Fender Liner (page 10.00)","Headlamp [LH] 250.00 (page empty)","Roof Moulding 120.00 (page 250)"]'], note('moved'));
    assert.match(R.moved.out, /^added 1 of 1 \(existing 1\)$/m); assert.match(R.moved.out, /^VERIFY 5 rows/m);
    for (const [k, n] of [['still', 1], ['again', 0]]) assert.deepEqual([said(k), prices(k), C[k].saves.det], [[], RIGHT, n], note(k));   // nothing moved: no second Save; the row stands there already: no Save at all
    // a price that is not there after that Save either is named; the row with a catalogue price is listprice.mjs's
    assert.deepEqual(said('lost')[1], 'PRICE NOT PUT BACK ["Fender Liner (page 10.00)","Roof Moulding 120.00 (page 250)"]', note('lost')); assert.equal(C.lost.saves.det, 2);
    // two copies of one name: the new one stands before the old one, each keeps its own price
    assert.deepEqual([said('copies').length, prices('copies')], [1, ['Bumper Front 100.00', 'Bumper Clips 10.00', 'Fender Liner 0.00', 'Bumper Clips 80.00']], note('copies'));
    // the new row came out twice: which of the three must show 80.00 is not known, so nothing is written on a guess and the name is said
    assert.deepEqual([said('twice'), prices('twice')], [['prices put back ["Fender Liner (page 10.00)"]', 'PRICE NOT PUT BACK ["Bumper Clips (page 10.00)"]'],
      ['Bumper Clips 10.00', 'Bumper Clips 10.00', 'Fender Liner 0.00', 'Bumper Clips 0.00']], note('twice'));
    // the price boxes never fill: no second Save on such a page and no VERIFY line, which apply_plan.py says on the case
    assert.equal(C.blank.saves.det, 1, note('blank')); assert.doesNotMatch(R.blank.out, /^VERIFY/m); assert.match(R.blank.err, /the price boxes did not fill/);
  } finally { await f.close(); }
});
// Review 2026-12-23: cut off between its two Saves (logout, Chrome gone, a page that does not come) the script left moved prices, and the next run took
// them for the right ones. What every row must show is kept in moved_<plate>.json until it is done.
test('addparts: a run cut off after its Save is put right by the next one, with nothing added and nothing of a person overwritten', async () => {
  const rows = [row('Bumper Front', { g: 10 }), row('Fender Liner', { list: null, price: '' }), row('Headlamp', { bracket: 'LH', price: 250, list: 250 }), man('Roof Moulding', 80, '120.00')];
  const CLIPS = [['10', 'Bumper Clips', '10.00', '15', '']], K = ['heal', 'save', 'typed', 'other', 'never'];
  const C = Object.fromEntries(K.map((k) => [k, newCase({ rows: rows.map((x) => ({ ...x })) })]));
  for (const k of K) { let page = 0; Object.defineProperty(C[k], 'fill', { get: () => (page++ === 2 ? 60000 : 400) }); }   // the page the script loads after its first Save never fills
  C.never = newCase({ rows: rows.map((x) => ({ ...x })) });
  const f = await startFake(step2Routes(C));
  try {
    const go = (k, mode) => f.run('addparts.mjs', [k, EXT, S, f.file(`man_${k}.json`, JSON.stringify(CLIPS)), mode]), left = (k) => existsSync(`${f.bot}/moved_${k}.json`);
    const prices = (k) => C[k].rows.map((x) => `${x.name} ${(+x.price).toFixed(2)}`), RIGHT = ['Bumper Front 100.00', 'Bumper Clips 10.00', 'Fender Liner 0.00', 'Headlamp 250.00', 'Roof Moulding 120.00'];
    const cut = Object.fromEntries(await Promise.all(K.filter((k) => k !== 'never').map(async (k) => [k, await go(k, 'save')])));
    for (const k in cut) { assert.match(cut[k].out, /^added 1 of 1/m); assert.doesNotMatch(cut[k].out, /^VERIFY/m); assert.deepEqual([C[k].saves.det, left(k), prices(k)[4]], [1, true, 'Roof Moulding 250.00'], cut[k].out + cut[k].err); }
    C.typed.rows[2].price = '45.00'; C.typed.rows[4].price = '99.50';   // a person set the two rows without a catalogue price right in the meantime
    f.file('moved_other.json', JSON.stringify({ cid: 'another case', want: { 'manual roof moulding': ['1.00'] }, seen: [250], old: ['roof moulding'] }));
    const R = Object.fromEntries(await Promise.all(K.map(async (k) => [k, await go(k, k === 'save' || k === 'other' ? 'save' : 'heal')]))), note = (k) => `${k}: ${R[k].out}${R[k].err}${prices(k)}`;
    for (const k of ['heal', 'save']) assert.deepEqual([prices(k), C[k].saves.det, left(k)], [RIGHT, 2, false], note(k));
    assert.match(R.heal.out, /^prices put back .*\nVERIFY 5 rows: $/m, note('heal'));   // no "added" line: apply_plan.py counts those as rows it added
    assert.match(R.save.out, /^prices put back .*\nadded 0 of 1 \(existing 1\)\nVERIFY 5 rows: $/m, note('save'));
    assert.deepEqual([prices('typed'), C.typed.saves.det, left('typed')], [['Bumper Front 100.00', 'Bumper Clips 10.00', 'Fender Liner 45.00', 'Headlamp 250.00', 'Roof Moulding 99.50'], 2, false], note('typed'));
    assert.deepEqual([prices('other')[4], C.other.saves.det, left('other')], ['Roof Moulding 250.00', 1, false], note('other'));   // the file of another case says nothing about this one
    assert.deepEqual([R.never.out.trim(), prices('never').length, C.never.saves.det], ['VERIFY 4 rows:', 4, 0], note('never'));   // nothing to put right
  } finally { await f.close(); }
});
test('addparts: rows of one name side by side keep their places; no new row = nothing is written on another one; an unfilled page is not saved', async () => {
  const CLIPS = [['10', 'Bumper Clips', '10.00', '15', 'LH']];
  const rows = [row('Bumper Front', { g: 10 }), man('Side Moulding', 60, '12.00'), man('Side Moulding', 60, '14.00'), man('Roof Moulding', 80, '120.00')];
  const C = Object.fromEntries([['pair', {}], ['group', { noGroup: ['10'] }], ['clone', { noClone: true }], ['blank', { fill: 60000 }]].map(([k, o]) => [k, newCase({ rows: rows.map((x) => ({ ...x })), ...o })]));
  const f = await startFake(step2Routes(C));
  try {
    const R = Object.fromEntries(await Promise.all(Object.keys(C).map(async (k) => [k, await f.run('addparts.mjs', [k, EXT, S, f.file(`man_${k}.json`, JSON.stringify(CLIPS)), 'save'])])));
    const state = (k) => C[k].rows.map((x) => `${x.name} ${x.qty}x${(+x.price).toFixed(2)}${x.cmt}`), note = (k) => `${k}: ${R[k].out}${R[k].err}`, OLD = ['Bumper Front 1x100.00', 'Side Moulding 1x12.00', 'Side Moulding 1x14.00', 'Roof Moulding 1x120.00'];
    assert.deepEqual([state('pair'), C.pair.saves.det], [[OLD[0], 'Bumper Clips 15x10.00', ...OLD.slice(1)], 2], note('pair'));
    for (const [k, why] of [['group', 'no such group 10'], ['clone', 'the row was not added']]) { assert.deepEqual([state(k), C[k].saves.det], [OLD, 0], note(k)); assert.match(R[k].out, new RegExp(`^Bumper Clips ERR ${why}\nadded 0 of 1 \\(existing 3\\)\nVERIFY 4 rows`, 'm'), note(k)); }
    assert.deepEqual([R.blank.out, R.blank.code, C.blank.saves.det], ['', 1, 0], note('blank')); assert.match(R.blank.err, /the price boxes did not fill: nothing saved/);
  } finally { await f.close(); }
});
});
