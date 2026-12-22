// The small read-only scripts: selcat2 (catalogue), wl (worklist), rows / cmtread / selstate / listprice (what the estimate holds now).
// They used to sleep 4.5-5 s after every page. Now they read as soon as the page has what they read, and still wait the old time when it
// does not come. Guess about the live pages: rows / boxes may be written by the page's own script a moment after the page is there, in steps.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { startFake, fuse, sleep, quick, soon } from './fake.mjs';
import { newCase, step2Routes } from './step2pages.mjs';

const S = 'sess.txt';
const page = (body, js = '') => `<html><body>${body}<script>${js}</script></body></html>`;
async function serve(routes, fn) { const f = await startFake(routes); try { return await fn(f); } finally { await f.close(); } }
// `steps`: [[ms after the page is there, how many rows / boxes to add], ...]
const later = (steps, one, box) => `var n=0;${steps.map(([ms, k]) => `setTimeout(function(){for(var i=0;i<${k};i++){n++;document.getElementById('${box}').insertAdjacentHTML('beforeend',(${one})(n));}},${ms});`).join('')}`;

// ---- worklist ----
const ROW = `function(n){return '<tr><td>*TST'+n+'</td><td><a href="https://www.merimen.com.my/claims/index.cfm?fusebox=MTRroot&fuseaction=dsp_clmheader&caseid=700000'+n+'&extid=80000'+n+'">open</a></td></tr>';}`;
const worklist = (steps, more = '', js = '') => [{ match: (u) => fuse(u) === 'dsp_maindtl', handle: async () => { await sleep(80); return page(more + '<table><tbody id=t></tbody></table>', js + later(steps, ROW, 't')); } }];
const wl = (steps, more, js) => serve(worklist(steps, more, js), (f) => f.run('wl.mjs', [], { SESSF: S }));
const lines = (r) => r.out.trim().split('\n').filter(Boolean);

test('worklist: read as soon as its rows stand still', async () => {
  const r = await wl([[0, 3]]);
  assert.deepEqual(lines(r), ['TST1 7000001 800001', 'TST2 7000002 800002', 'TST3 7000003 800003'], r.out + r.err);
  quick(r, 2.5);
});
test('worklist: rows that come in two steps are all read', async () => {
  const r = await wl([[300, 2], [1100, 3]]);
  assert.equal(lines(r).length, 5, r.out + r.err);
});
test('worklist: a list that looks empty is waited for the full 5 s (an empty answer can make a second case)', async () => {
  const r = await wl([[4000, 1]]);
  assert.deepEqual(lines(r), ['TST1 7000001 800001'], r.out + r.err);
});
test('worklist: an empty list ends after the old 5 s with no line', async () => {
  const r = await wl([]);
  assert.equal(r.out.trim(), '', r.err); assert.equal(r.code, 0, r.err);
  assert.ok(r.seconds > 5, `took ${r.seconds} s`); soon(r, 7);
  assert.ok(r.slept >= 4.5, `${r.slept} s: the waits of a script are not counted, so no speed test can fail`);
});

test('worklist: a firm with no open case: EMPTY, but only from the worklist page itself with an empty list in it', async () => {
  const T = '<h3>Pending for Survey Report</h3>', C = 'var c={G:function(){}};';
  const [none, undrawn, late] = await Promise.all([wl([], T, C), wl([], T, C + 'c.G(7000001,"*TST1","x");'), wl([[4000, 1]], T, C)]);
  assert.deepEqual(lines(none), ['EMPTY: the worklist page shows no case'], none.err); assert.equal(none.code, 0, none.err);
  assert.deepEqual(lines(undrawn), [], 'the list has a case that was not drawn');
  assert.deepEqual(lines(late), ['TST1 7000001 800001'], late.out + late.err);
});

// ---- catalogue ----
const BOX = `function(n){return '<span><input type=checkbox name=CP value="40@'+n+'"'+(n===2?' checked':'')+'> Part '+n+' (x)</span><br>';}`;
const catalogue = (steps) => [{ match: (u) => fuse(u) === 'dsp_selection', handle: async () => { await sleep(80); return page('<div>Vehicle Model: TEST CAR 1.5</div><div id=t></div><div><input type=checkbox name=CL value=1> R/R bumper<br><input type=checkbox name=CM value=1> Other items<br></div>', later(steps, BOX, 't')); } }];
const cat = (steps) => serve(catalogue(steps), async (f) => { const r = await f.run('selcat2.mjs', ['7000001', '800001', S, 'cat.json']); return { ...r, cat: JSON.parse(readFileSync(path.join(f.bot, 'cat.json'), 'utf8')) }; });

test('catalogue: read as soon as the part boxes stand still, same file and same line as before', async () => {
  const r = await cat([[0, 4]]);
  assert.equal(r.out.trim(), '4 1 TEST CAR 1.5 1 already', r.out + r.err);
  assert.deepEqual(r.cat.cat.map((c) => [c[0], c[2]]), [['40@1', false], ['40@2', true], ['40@3', false], ['40@4', false]]);
  assert.deepEqual([r.cat.labs, r.cat.misc, r.cat.veh], [[['R/R bumper', false]], ['Other items'], 'TEST CAR 1.5']);
  quick(r, 2.5);
});
test('catalogue: boxes that come in two steps are all read', async () => {
  const r = await cat([[300, 4], [900, 3]]);
  assert.equal(r.cat.cat.length, 7, r.out + r.err);
});
test('catalogue: a page with no part boxes still gets the old 5 s', async () => {
  const r = await cat([[4000, 2]]);
  assert.equal(r.cat.cat.length, 2, r.out + r.err);
});

test('the counter behind the speed tests: a wait over half a second is a fixed one, two at once count once, a cleared one does not count', async () => {
  const r = await serve([], (f) => {
    f.file('waits.mjs', 'const w = (ms) => new Promise((r) => setTimeout(r, ms)); await w(100); await Promise.all([w(700), w(650)]); clearTimeout(setTimeout(() => {}, 9000));');
    return f.run('waits.mjs');
  });
  assert.equal(r.code, 0, r.err); assert.equal(r.fixed, 0.7); assert.ok(r.slept >= 0.8 && r.slept < 0.85, String(r.slept));
  assert.throws(() => quick(r, 5), /longer than half a second/); assert.throws(() => soon(r, 0.5), /of waits/);
});
