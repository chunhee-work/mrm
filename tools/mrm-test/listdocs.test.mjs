// listdocs_pdf.mjs (how many PDF rows a case has) against the fake document list:  node --test tools/mrm-test/listdocs.test.mjs
// phase_a.py runs it before and after every DOC upload. The old script waited for a "Load PDF / Load JPG" row for up to 30 s, and a case that was
// just created has none: the very first read of every new case cost the whole 30 s. The last printed line must stay a plain number.
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { startFake } from './fake.mjs';
import { newDocCase, docRoutes } from './docpages.mjs';

const cases = {}; let f, seq = 500;
before(async () => { f = await startFake(docRoutes(cases)); });
after(async () => { await f?.close(); });
const pdfs = (n) => Array.from({ length: n }, (_, i) => ({ desc: 'DOC' + i, type: 'Other', file: `d${i}.pdf`, t: 0 }));
async function list(o = {}) {
  const cid = String(++seq); cases[cid] = newDocCase(o);
  const r = await f.run('listdocs_pdf.mjs', [cid, cid], { SESSF: 'sess.txt' });
  return { ...r, last: r.out.trim().split('\n').pop(), note: `\n${r.out}${r.err}(${r.seconds.toFixed(1)} s)` };
}

describe('listdocs_pdf', { concurrency: 3 }, () => {
  test('a new case (empty list): 0, without the 30 s wait for a first row', async () => {
    const r = await list(); assert.equal(r.last, '0', r.note); assert.ok(r.seconds < 6, r.note);
  });
  test('three documents: 3, as soon as the list stands still', async () => {
    const r = await list({ pdfs: pdfs(3) }); assert.equal(r.last, '3', r.note); assert.ok(r.seconds < 3, r.note);
  });
  test('photos are not counted', async () => {
    const r = await list({ pdfs: pdfs(1), photos: [{ desc: 'a', type: 'x', file: 'a.jpg', t: 0 }, { desc: 'b', type: 'x', file: 'b.jpg', t: 0 }] }); assert.equal(r.last, '1', r.note);
  });
  test('the footer text is there 1.5 s before the first row, the rest comes later: every row is counted (a 0 here would send the documents twice)', async () => {
    const r = await list({ pdfs: pdfs(4), paint: [[1500, 2], [1900, 4]] }); assert.equal(r.last, '4', r.note);
  });
  test('a header row with the words "Load PDF" is no document, and does not make the list count as drawn', async () => {
    const r = await list({ header: true, pdfs: pdfs(2), paint: [[1500, 2]] }); assert.equal(r.last, '2', r.note);
    const e = await list({ header: true }); assert.equal(e.last, '0', e.note); assert.ok(e.seconds < 6, e.note);
  });
  test('a page without the footer text and without rows: 0, but only after 5 s of standing still', async () => {
    const r = await list({ nofoot: true }); assert.equal(r.last, '0', r.note); assert.ok(r.seconds >= 5 && r.seconds < 9, r.note);
  });
  test('the login form is not an empty list: LOGGEDOUT (mrm.py waits for the login and reads again), at once', async () => {
    const r = await list({ loggedOut: true }); assert.match(r.last, /LOGGEDOUT/, r.note); assert.ok(r.seconds < 4, r.note);
  });
});
