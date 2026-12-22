// relabel_ui.mjs and reorder_ui.mjs against the fake Relabel/Reorder popups:  node --test tools/mrm-test/relabel.test.mjs
// The two scripts used to close every other tab of the browser at the end (relabel: pages().slice(1); reorder: all but pages()[0]):
// the tabs of other cases (an applyall that is saving) went with them. Now only the pages of the run itself are closed.
// GUESS about the live page: the photos' Relabel/Reorder link is the LAST one on the list page and opens a popup with ONM<i> + SDO<i> boxes
// (more than 20 rows), a Save button and an OK box after the save (all as the scripts read them). The fake's popup address is made up.
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import { homedir } from 'node:os';
import { createRequire } from 'node:module';
import { startFake } from './fake.mjs';
import { newDocCase, docRoutes } from './docpages.mjs';

const { chromium } = createRequire(path.join(homedir(), 'mrm-bot', 'package.json'))('playwright-core');
const cases = {}; let f, seq = 1200;
before(async () => { f = await startFake(docRoutes(cases)); });
after(async () => { await f?.close(); });

const photos = (n) => Array.from({ length: n }, (_, i) => ({ desc: `Photo ${i}`, type: 'x', file: `p${i}`, t: 0 }));
const mk = (n) => { const cid = String(++seq); cases[cid] = newDocCase({ photos: photos(n), pdfs: photos(3).map((x) => ({ ...x, desc: `Doc ${x.desc}` })) }); return { cid, c: cases[cid] }; };
const DV = (cid) => `https://www.merimen.com.my/claims/index.cfm?fusebox=MTRdoc&fuseaction=dsp_docview&domainid=1&objid=${cid}&extid=${cid}&corole=4&sid=fake`;

// two tabs of "another case" in the same browser: they must still be open when the script has finished
async function bystanders(k) {
  const b = await chromium.connectOverCDP(f.cdp), ctx = b.contexts()[0], ps = [];
  for (let i = 0; i < 2; i++) { const p = await ctx.newPage(); await p.goto(DV(k.cid)); ps.push(p); }
  return { b, ps, alive: () => ps.map((p) => !p.isClosed()) };
}
async function relabel(k, J, mode = 'save') {
  const by = await bystanders(k);
  const r = await f.run('relabel_ui.mjs', [k.cid, k.cid, JSON.stringify(J), mode], { SESSF: 'sess.txt' });
  const alive = by.alive(); await by.b.close();
  return { ...r, alive, lines: r.out.split('\n').map((l) => l.trim()).filter(Boolean), note: `\n${r.out}${r.err}` };
}
async function reorder(k, map, mode = 'save') {
  const mf = f.file(`map_${k.cid}.json`, map), by = await bystanders(k);
  const r = await f.run('reorder_ui.mjs', [k.cid, k.cid, mf, mode], { SESSF: 'sess.txt' });
  const alive = by.alive(); await by.b.close();
  return { ...r, alive, lines: r.out.split('\n').map((l) => l.trim()).filter(Boolean), note: `\n${r.out}${r.err}` };
}

describe('relabel_ui', { concurrency: 3 }, () => {
  test('one name changed and saved: printed lines as before, only that photo renamed, another case\'s tabs survive, no fixed waits', async () => {
    const k = mk(25), r = await relabel(k, { 3: ['Photo 2', 'Front Bumper'] });
    assert.ok(r.lines.includes('set 1 bad []') && r.lines.at(-1) === 'saved', r.note);
    assert.deepEqual(k.c.photos.map((x) => x.desc), Array.from({ length: 25 }, (_, i) => (i === 2 ? 'Front Bumper' : `Photo ${i}`)), r.note);
    assert.equal(k.c.saves, 1, r.note);
    assert.deepEqual(r.alive, [true, true], 'a tab of another case was closed' + r.note);
    assert.ok(r.seconds < 8, `fixed waits are still there: ${r.seconds.toFixed(1)} s` + r.note);
  });
  test('a name that is not what the map says: set 0 bad [...], nothing saved', async () => {
    const k = mk(25), r = await relabel(k, { 3: ['Photo 9', 'Front Bumper'] });
    assert.ok(r.lines.includes('set 0 bad ["3:is Photo 2"]'), r.note);
    assert.ok(!r.lines.includes('saved'), r.note);
    assert.equal(k.c.saves ?? 0, 0, r.note);
    assert.deepEqual(r.alive, [true, true], r.note);
  });
  test('no list with more than 20 photos: "no photo relabel page", nothing saved, tabs survive', async () => {
    const k = mk(5), r = await relabel(k, { 1: ['Photo 0', 'X'] });
    assert.equal(r.lines.at(-1), 'no photo relabel page', r.note);
    assert.equal(k.c.saves ?? 0, 0, r.note);
    assert.deepEqual(r.alive, [true, true], r.note);
  });
});

describe('reorder_ui', { concurrency: 3 }, () => {
  const swap = (n) => Object.fromEntries(Array.from({ length: n }, (_, i) => [String(i + 1), [`Photo ${i}`, i === 0 ? 2 : i === 1 ? 1 : i + 1]]));
  test('photos 1 and 2 swapped and saved: lines as before, order changed, another case\'s tabs survive, no fixed waits', async () => {
    const k = mk(25), r = await reorder(k, swap(25));
    assert.ok(r.lines.includes('rows 25 bad []') && r.lines.at(-1) === 'saved', r.note);
    assert.deepEqual(k.c.photos.slice(0, 3).map((x) => x.desc), ['Photo 1', 'Photo 0', 'Photo 2'], r.note);
    assert.equal(k.c.photos.length, 25, r.note);
    assert.deepEqual(r.alive, [true, true], 'a tab of another case was closed' + r.note);
    assert.ok(r.seconds < 8, `fixed waits are still there: ${r.seconds.toFixed(1)} s` + r.note);
  });
  test('a map that does not fit the page: rows 25 bad [...], nothing saved', async () => {
    const m = swap(25); m['1'][0] = 'Other';
    const k = mk(25), r = await reorder(k, m);
    assert.ok(r.lines.includes('rows 25 bad ["1:is Photo 0"]'), r.note);
    assert.ok(!r.lines.includes('saved'), r.note);
    assert.equal(k.c.saves ?? 0, 0, r.note);
  });
  test('no photo page: "no photo page", exit code 1, tabs survive', async () => {
    const k = mk(5), r = await reorder(k, swap(5));
    assert.equal(r.lines.at(-1), 'no photo page', r.note);
    assert.equal(r.code, 1, r.note);
    assert.deepEqual(r.alive, [true, true], r.note);
  });
});
