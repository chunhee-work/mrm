// The small estimate scripts: rows, cmtread, selstate, emptycond, listprice (read) and setqty, setcmt, setprices, delrow, fillempty,
// listprice (write). They used to sleep 3.5-5 s after a page and 6 s after a Save. Now: read when the price boxes stand still, go on when the
// page after the Save is back. Fake page: step2pages.mjs (the boxes are filled `fill` ms after the page is there).
import test from 'node:test';
import assert from 'node:assert/strict';
import { startFake, fuse, sleep, quick, soon } from './fake.mjs';
import { newCase, step2Routes } from './step2pages.mjs';

const ID = '7000001', EXT = '800001', S = 'sess.txt';
const row = (name, o = {}) => ({ v: `40@${name}`, g: 40, name, bracket: '', list: 100, price: 100, qty: '1', cond: 'Dented', cmt: '', manual: false, part: 'X1', ...o });
async function est(o, fn) {
  const c = newCase({ rows: [row('Bumper Front'), row('Headlamp', { bracket: 'LH', cond: 'Broken', cmt: 'LH', price: 250, list: 250 })], ...o });
  const f = await startFake(step2Routes({ [ID]: c })); try { return await fn(f, c); } finally { await f.close(); }
}
const last = (r) => r.out.trim().split('\n').pop();
const ROWS = [['Bumper Front', '1', '100', 'Dented', 'Bumper Front', 'catalogue', ''], ['Headlamp [LH]', '1', '250', 'Broken', 'Headlamp [LH]', 'catalogue', 'LH']];

// ---- readers ----
test('rows: read as soon as the prices stand still', () => est({}, async (f) => {
  const r = await f.run('rows.mjs', [ID, EXT, S]); assert.deepEqual(JSON.parse(last(r)), ROWS, r.out + r.err); quick(r, 2.6);
}));
test('rows: prices that come late are read, not taken as empty', () => est({ fill: 3000 }, async (f) => {
  const r = await f.run('rows.mjs', [ID, EXT, S]); assert.deepEqual(JSON.parse(last(r)), ROWS, r.out + r.err);
}));
test('rows: an estimate that looks empty is waited for the full 5 s (an empty answer can add parts twice)', () => est({ rows: [] }, async (f) => {
  const r = await f.run('rows.mjs', [ID, EXT, S]); assert.equal(last(r), '[]', r.err); assert.ok(r.seconds > 5, `took ${r.seconds} s`);
}));
test('cmtread: same output, no fixed wait', () => est({}, async (f) => {
  const r = await f.run('cmtread.mjs', [ID, EXT], { SESSF: S }); assert.equal(last(r), '[["Headlamp","LH"]]', r.out + r.err); quick(r, 2.6);
}));
test('selstate: same output, no fixed wait', () => est({ cat: [['40@1', 'Bumper Front', '', 100], ['40@2', 'Headlamp', 'LH', 250]], CP: new Set(['40@2']), lab: ['R/R bumper'], CL: new Set(['R/R bumper']) }, async (f) => {
  const r = await f.run('selstate.mjs', [ID, EXT, S]), o = JSON.parse(last(r));
  assert.deepEqual([o.CP, o.CL, o.CLR, o.CM, o.btns], [['Headlamp [LH] (2)'], ['R/R bumper'], [], [], ['Save', 'Next >>']], r.out + r.err); quick(r, 2.6);
}));
test('emptycond: same output, no fixed wait', () => est({ rows: [row('Bumper Front', { cond: '' }), row('Headlamp')] }, async (f) => {
  f.file('ids.txt', `TST1 ${ID} ${EXT}\nTST2 ${ID} ${EXT}\n`);
  const r = await f.run('emptycond.mjs', ['ids.txt'], { SESSF: S }); assert.equal(r.out.trim(), 'TST1 ["Bumper Front"]\nTST2 ["Bumper Front"]', r.err); quick(r, 4);
}));
test('listprice: nothing to fix, no fixed wait', () => est({}, async (f, c) => {
  const r = await f.run('listprice.mjs', [S, ID, EXT]); assert.equal(last(r), '{"set":0,"after_mismatch":[]}', r.out + r.err); assert.equal(c.saves.det, 0); quick(r, 2.6);
}));
test('listprice: a box that is only not filled yet is not a wrong price', () => est({ fill: 3000 }, async (f, c) => {
  const r = await f.run('listprice.mjs', [S, ID, EXT]); assert.equal(last(r), '{"set":0,"after_mismatch":[]}', r.out + r.err); assert.equal(c.saves.det, 0);
}));

// ---- writers ----
// Playbook 08 (WUH1984 + 7 b16 cases): a manual row added in the middle moves the price boxes below it. listprice.mjs puts back only rows with a catalogue
// price; a row without one kept its neighbour's price and a manual row that stood there too (review 2026-12-22).
test('addparts: every row below a new one gets its own price back, with or without a catalogue price', async () => {
  const man = (name, g, price) => row(name, { v: null, g, manual: true, part: '', list: null, price });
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
    for (const k of ['still', 'again']) assert.deepEqual([said(k), prices(k), C[k].saves.det], [[], RIGHT, 1], note(k));   // nothing moved, or the row stands there already: no second Save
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
test('setqty: saved, no fixed wait', () => est({}, async (f, c) => {
  const r = await f.run('setqty.mjs', [ID, EXT, S, '{"Bumper":2}']); assert.equal(r.out.trim(), 'set Bumper Front=2', r.err); assert.deepEqual(c.rows.map((x) => x.qty), ['2', '1']); quick(r, 7);
}));
test('setqty: a quantity the Save lost is written once more, one that is still not on the page is NOT SET', async () => {   // review 2026-12-22: it printed `set …` before the Save and never looked again
  const go = (dropQty) => est({ dropQty }, async (f, c) => ({ ...await f.run('setqty.mjs', [ID, EXT, S, '{"Bumper":2,"Headlamp":1}']), c }));
  const [once, twice] = await Promise.all([go(1), go(2)]);
  assert.equal(once.out.trim(), 'set Bumper Front=2, Headlamp=1', once.err); assert.deepEqual([once.c.rows[0].qty, once.c.saves.det], ['2', 2]);
  assert.equal(twice.out.trim(), 'set Headlamp=1\nNOT SET Bumper', twice.err); assert.deepEqual([twice.c.rows[0].qty, twice.c.saves.det], ['1', 2]);
});
test('setqty: a row left at 0 stays, of two keys the later one counts, what the page shows already is not saved again', () => est({ rows: [row('Bumper Front', { qty: '0' }), row('Hinge'), row('Hinge'), row('Hinge Cover')] }, async (f, c) => {
  const Q = '{"Bumper Front":2,"Hinge":3,"Hinge#2":4,"Nothing":5}', said = 'set Hinge=3, Hinge=4\nNOT SET Nothing';
  const r = await f.run('setqty.mjs', [ID, EXT, S, Q]); assert.equal(r.out.trim(), said, r.err); assert.deepEqual([c.rows.map((x) => x.qty), c.saves.det], [['0', '3', '4', '1'], 1]);
  const again = await f.run('setqty.mjs', [ID, EXT, S, Q]); assert.equal(again.out.trim(), said, again.err); assert.equal(c.saves.det, 1);
}));
test('setcmt: saved and read back, no fixed wait', () => est({}, async (f, c) => {
  f.file('c.json', { 'Bumper Front': 'Lower', Nothing: 'x' });
  const r = await f.run('setcmt.mjs', [ID, EXT, S, 'c.json']);
  assert.match(r.out, /NOT SET Nothing/); assert.equal(last(r), 'VERIFY Bumper Front -> Lower | Headlamp -> LH', r.out + r.err); assert.equal(c.saves.det, 1); quick(r, 7);
}));
test('setcmt: a save that takes 8 s is waited for before the page is read back', () => est({ latSave: 8000 }, async (f) => {
  f.file('c.json', { 'Bumper Front': 'Lower' });
  const r = await f.run('setcmt.mjs', [ID, EXT, S, 'c.json']); assert.equal(last(r), 'VERIFY Bumper Front -> Lower | Headlamp -> LH', r.out + r.err);
}));
test('setprices: saved and read back, no fixed wait', () => est({ rows: [row('Bumper Front', { list: null, price: '' }), row('Headlamp', { list: null, price: '' }), row('Hood')] }, async (f) => {
  f.file('p.json', { 'Bumper Front': '88.50' });
  const r = await f.run('setprices.mjs', [ID, EXT, S, 'p.json']);
  assert.match(r.out, /prices set 1\nVERIFY Bumper Front x\S* @88\.50\nunpriced: Headlamp\s*$/, r.out + r.err); quick(r, 7);
}));
test('delrow: the row is gone, no fixed wait', () => est({}, async (f, c) => {
  const r = await f.run('delrow.mjs', [ID, EXT, S, 'Headlamp']); assert.match(r.out, /^deleted rows \["2:Headlamp \[LH\]"\]$/m, r.err); assert.deepEqual(c.rows.map((x) => x.name), ['Bumper Front']); quick(r, 5.5);
}));
test('fillempty: filled and read back, no fixed wait', () => est({ rows: [row('Bumper Front', { cond: '' }), row('Headlamp')] }, async (f, c) => {
  const r = await f.run('fillempty.mjs', [ID, EXT, S]); assert.match(r.out, /^filled Bumper Front=\S+/, r.err); assert.equal(last(r), 'empty left 0'); assert.ok(c.rows[0].cond); quick(r, 7);
}));
test('fillempty: nothing empty = no save, no fixed wait', () => est({}, async (f, c) => {
  const r = await f.run('fillempty.mjs', [ID, EXT, S]); assert.equal(last(r), 'empty left 0', r.out + r.err); assert.equal(c.saves.det, 0); quick(r, 4);
}));
test('listprice: a wrong price is put back and read back, no fixed wait', () => est({ rows: [row('Bumper Front', { price: 250 }), row('Headlamp')] }, async (f, c) => {
  const r = await f.run('listprice.mjs', [S, ID, EXT]), o = JSON.parse(last(r)); assert.deepEqual([o.set, o.after_mismatch], [1, []], r.out + r.err); assert.equal(+c.rows[0].price, 100); quick(r, 7);
}));

// review 2026-12-22: the misc prices were written and nobody compared them afterwards
test('estfill: a misc price that is not on the page after the save is said', async () => {
  const go = (o) => est({ paint: 'anything', CM: new Set(['Other items']), ...o }, async (f, c) => { f.file('ext.json', { TST1: { cid: ID, extid: EXT } }); return { ...await f.run('estfill.mjs', ['TST1', S, 'ext.json', 'v']), c }; });
  const [ok, off] = await Promise.all([go({}), go({ dropMisc: 2 })]);   // the paint popup saves once, then the prices are saved
  assert.match(ok.out, /PDC filled=2 empty=0/, ok.err); assert.doesNotMatch(ok.out, /MISC PRICE NOT SET/); assert.deepEqual(ok.c.mrow, { 'Paintwork Materials': '500.00', 'Other items': '35.00' });
  assert.match(off.out, /^TST1 MISC PRICE NOT SET: \["Paintwork Materials 500\.00","Other items 35\.00"\]$/m, off.out + off.err);
});

// ---- the shared Save (waitready.mjs saveDetails), on a page of its own ----
const PROBE = `import { chromium } from 'playwright-core'; import { saveDetails } from './waitready.mjs';
const b=await chromium.connectOverCDP(process.env.CDP);const page=await b.contexts()[0].newPage();await page.goto('https://www.merimen.com.my/claims/index.cfm?fuseaction=probe');
const t=Date.now();const r=await saveDetails(page);console.log(JSON.stringify({r,ms:Date.now()-t,title:await page.title()}));await page.close();await b.close();`;
async function probe(body, after) {
  const seen = []; const at = (fa, h) => ({ match: (u) => fuse(u) === fa, handle: async (q) => { seen.push(fa); return h(q); } });
  const f = await startFake([at('probe', () => `<html><title>old</title><body>${body}</body></html>`), at('back', async () => { await sleep(300); return `<html><title>new</title><body>${after}</body></html>`; }), at('ok', () => '<html><title>ok</title></html>')]);
  try { f.file('probe.mjs', PROBE); const r = await f.run('probe.mjs'); return { ...r, ...JSON.parse(last(r) || '{}'), seen }; } finally { await f.close(); }
}
const GO = '<td onclick="location.href=\'?fuseaction=back\'">Save</td>';
test('save: an OK box on the page that comes back is pressed', async () => {
  const r = await probe(`<table><tr>${GO}</tr></table>`, '<script>setTimeout(function(){document.body.insertAdjacentHTML("beforeend","<input type=button value=OK onclick=\\"fetch(\'?fuseaction=ok\');this.remove()\\">")},900)</script>');
  assert.deepEqual([r.title, r.seen.includes('ok')], ['new', true], JSON.stringify(r)); quick(r, 4);
});
test('save: nothing navigates = the old fixed time, not shorter', async () => {
  const r = await probe('<table><tr><td onclick="1">Save</td></tr></table>', ''); assert.equal(r.title, 'old', JSON.stringify(r)); assert.ok(r.ms >= 6000, `took ${r.ms} ms`); soon(r, 7);
});
