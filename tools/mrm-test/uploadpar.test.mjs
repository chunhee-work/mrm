// uploadpar.mjs against the fake document pages:  node --test tools/mrm-test/uploadpar.test.mjs
// RED today: the timing asserts (fixed waits: 8 s first read of an empty list, 2.5 + 2 + 2.5 + 3 s per file). The others pin what must not change.
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { startFake, soon, sleep } from './fake.mjs';
import { newDocCase, docRoutes } from './docpages.mjs';

const cases = {}; let f, seq = 100;
before(async () => { f = await startFake(docRoutes(cases)); });
after(async () => { await f?.close(); });

// one call = one json for the script: {PLATE: {cid, ext, files: [{path, fdesc}]}}; every plate gets its own case
async function upload(specs, env = {}, started = null) {
  const job = {}, made = {};
  for (const [plate, fdescs, o = {}] of specs) {
    const cid = String(++seq);
    made[plate] = cases[cid] = newDocCase(o);
    job[plate] = { cid, ext: cid, files: fdescs.map((d, i) => ({ path: f.file(`${plate}_${i}.pdf`, '%PDF-1.4 fake'), fdesc: d })) };
  }
  const jf = f.file(`docs_${seq}.json`, job);
  const r = await f.run('uploadpar.mjs', [specs.map((s) => s[0]).join(','), 'sess.txt', jf], env, started);
  const line = (p) => (r.out.split('\n').find((l) => l.startsWith(p + ':')) || '').trim();
  return { ...r, c: made, line, note: `\n${r.out}${r.err}` };
}
const plate = () => 'UP' + String(seq + 1);
const popups = async (cid) => (await fetch(`${f.cdp}/json/list`).then((x) => x.json())).map((t) => t.url).filter((u) => u.includes('dsp_docupload') && u.includes(cid));

describe('uploadpar', { concurrency: 4 }, () => {
  test('one file for a case without documents: confirmed by the row count, no 8 s wait for an empty list', async () => {
    const p = plate(), r = await upload([[p, ['DOC']]]);
    assert.equal(r.line(p), `${p}: uploaded 1/1 docsInList=1`, r.note);
    assert.deepEqual(r.c[p].pdfs.map((x) => [x.desc, x.type]), [['DOC', 'Other']], r.note);
    assert.equal(r.c[p].posts.length, 1, 'sent more than once' + r.note);
    soon(r, 9, r.note);
  });
  // review round 2 (2026-12-22): type and name were filled 2.5 s after the file was chosen, row or no row
  test('the row of the file comes 4 s after it was chosen: the document still goes up with its type and its name', async () => {
    const p = plate(), r = await upload([[p, ['DOC'], { formMs: 4000 }]]);
    assert.equal(r.line(p), `${p}: uploaded 1/1 docsInList=1`, r.note);
    assert.deepEqual(r.c[p].pdfs.map((x) => [x.desc, x.type]), [['DOC', 'Other']], r.note);
    assert.equal(r.c[p].posts.length, 1, r.note);
  });
  test('the Start button of the row never works: nothing is sent, said at once as not confirmed (not after the 90 s of a file on its way)', async () => {
    const p = plate(), r = await upload([[p, ['DOC', 'RC'], { neverReady: [1, 0] }]]);
    assert.equal(r.line(p), `${p}: uploaded 1/2 docsInList=1 UNCONFIRMED DOC`, r.note);
    assert.deepEqual(r.c[p].pdfs.map((x) => x.desc), ['RC'], r.note);
    assert.equal(r.c[p].posts.length, 1, r.note);
    soon(r, 26, r.note);
  });
  test('two files with one name, the first is dropped: the run says which of them it did not see land', async () => {
    const p = plate(), r = await upload([[p, ['DOC', 'DOC'], { dropFiles: new Set([`${p}_0.pdf`]) }]], { UPLOAD_WAIT_S: '5' });
    assert.equal(r.line(p), `${p}: uploaded 1/2 docsInList=1 UNCONFIRMED DOC`, r.note);
    assert.match(r.out, new RegExp(`^${p} NOT CONFIRMED FILES ${p}_0\\.pdf$`, 'm'), r.note);
    assert.deepEqual(r.c[p].posts.map((x) => x.file), [`${p}_0.pdf`, `${p}_1.pdf`], r.note);
  });
  test('two files: each confirmed before the next goes, none sent twice, in order', async () => {
    const p = plate(), r = await upload([[p, ['DOC', 'RC']]]);
    assert.equal(r.line(p), `${p}: uploaded 2/2 docsInList=2`, r.note);
    assert.deepEqual(r.c[p].pdfs.map((x) => x.desc), ['DOC', 'RC'], r.note);
    assert.equal(r.c[p].posts.length, 2, r.note);
    console.log(`# seconds, two files: ${r.seconds.toFixed(1)}`);
  });
  test('a slow upload (lands after 6 s, upload form drawn after 1.5 s): confirmed once it lands, not sent again', async () => {
    const p = plate(), r = await upload([[p, ['DOC'], { landMs: 6000, formMs: 1500 }]]);
    assert.equal(r.line(p), `${p}: uploaded 1/1 docsInList=1`, r.note);
    assert.equal(r.c[p].posts.length, 1, r.note);
    soon(r, 14, r.note);
  });
  test('a file Merimen drops (page says Successful, the list never grows): UNCONFIRMED after the ceiling, never counted', async () => {
    const p = plate(), spec = [p, ['DOC'], { dropFiles: new Set([`${p}_0.pdf`]), pdfs: [{ desc: 'OLD', type: 'Other', file: 'old.pdf', t: 0 }] }];
    const r = await upload([spec], { UPLOAD_WAIT_S: '6' });
    assert.equal(r.line(p), `${p}: uploaded 0/1 docsInList=1 UNCONFIRMED DOC`, r.note);
    assert.equal(r.c[p].pdfs.length, 1, r.note);
    assert.equal(r.c[p].posts.length, 1, 'sent again' + r.note);
    assert.ok(r.seconds >= 5.5, `gave up before the ceiling (UPLOAD_WAIT_S=6): ${r.seconds.toFixed(1)} s` + r.note);
  });
  test('the footer text is there 0.7 s before the rows of the first list: an OLD document never counts as the new one', async () => {
    const p = plate(), spec = [p, ['DOC'], { paintFirst: [[700, 99]], dropFiles: new Set([`${p}_0.pdf`]), pdfs: [{ desc: 'OLD', type: 'Other', file: 'old.pdf', t: 0 }] }];
    const r = await upload([spec], { UPLOAD_WAIT_S: '6' });
    assert.equal(r.line(p), `${p}: uploaded 0/1 docsInList=1 UNCONFIRMED DOC`, r.note);
  });
  test('a header row with the words "Load PDF" is there 0.9 s before the rows of the first list: an OLD document never counts as the new one', async () => {
    const p = plate(), spec = [p, ['DOC'], { header: true, paintFirst: [[900, 99]], dropFiles: new Set([`${p}_0.pdf`]), pdfs: [{ desc: 'OLD', type: 'Other', file: 'old.pdf', t: 0 }] }];
    const r = await upload([spec], { UPLOAD_WAIT_S: '6' });
    assert.equal(r.line(p), `${p}: uploaded 0/1 docsInList=1 UNCONFIRMED DOC`, r.note);
  });
  test('the rows of the first list are drawn in two steps 0.6 s apart: an OLD document never counts as the new one', async () => {
    const p = plate(), old = (d) => ({ desc: d, type: 'Other', file: d + '.pdf', t: 0 }), spec = [p, ['DOC'], { paintFirst: [[0, 1], [600, 99]], dropFiles: new Set([`${p}_0.pdf`]), pdfs: [old('OLD1'), old('OLD2')] }];
    const r = await upload([spec], { UPLOAD_WAIT_S: '6' });
    assert.equal(r.line(p), `${p}: uploaded 0/1 docsInList=2 UNCONFIRMED DOC`, r.note);
  });
  test('the file box is there 1.5 s before the page script: the file is chosen once the script listens, and it lands', async () => {
    const p = plate(), r = await upload([[p, ['DOC'], { scriptMs: 1500 }]], { UPLOAD_WAIT_S: '6' });
    assert.equal(r.line(p), `${p}: uploaded 1/1 docsInList=1`, r.note);
    assert.equal(r.c[p].posts.length, 1, r.note);
  });
  test('the popup never shows a row for the file: Start upload is not pressed, the file is UNCONFIRMED without the long confirm wait', async () => {
    const p = plate(), r = await upload([[p, ['DOC'], { formMs: 60000 }]], { UPLOAD_WAIT_S: '30' });
    assert.equal(r.line(p), `${p}: uploaded 0/1 docsInList=0 UNCONFIRMED DOC`, r.note);
    assert.equal(r.c[p].posts.length, 0, r.note);
    soon(r, 24, r.note);
  });
  test('the same header row and no document yet: one file, confirmed, no long wait', async () => {
    const p = plate(), r = await upload([[p, ['DOC'], { header: true }]]);
    assert.equal(r.line(p), `${p}: uploaded 1/1 docsInList=1`, r.note);
    soon(r, 9, r.note);
  });
  test('first file dropped, second lands: only the second is counted', async () => {
    const p = plate(), r = await upload([[p, ['DOC', 'RC'], { dropFiles: new Set([`${p}_0.pdf`]) }]], { UPLOAD_WAIT_S: '5' });
    assert.equal(r.line(p), `${p}: uploaded 1/2 docsInList=1 UNCONFIRMED DOC`, r.note);
    assert.deepEqual(r.c[p].pdfs.map((x) => x.desc), ['RC'], r.note);
  });
  test('logout when the second upload page opens: the first stays counted, the second is not counted, nothing is sent again', async () => {
    const p = plate(), r = await upload([[p, ['DOC', 'RC'], { logoutAtUpload: 2 }]], { UPLOAD_WAIT_S: '6' });
    assert.equal(r.line(p), `${p}: uploaded 1/2 docsInList=0 UNCONFIRMED RC`, r.note);   // docsInList=0: the list page shows the login; the skipped file is said (user 2026-12-22 / coordinator: never silent)
    assert.deepEqual(r.c[p].pdfs.map((x) => x.desc), ['DOC'], r.note);
    assert.equal(r.c[p].posts.length, 1, r.note);
  });
  test('logout between the files (the list page shows the login, no Upload Documents button): the second file is UNCONFIRMED, not silent, and quick', async () => {
    const p = plate(), r = await upload([[p, ['DOC', 'RC'], { logoutAfterListed: true }]], { UPLOAD_WAIT_S: '6' });
    assert.equal(r.line(p), `${p}: uploaded 1/2 docsInList=0 UNCONFIRMED RC`, r.note);
    assert.equal(r.c[p].posts.length, 1, r.note);
    assert.ok(!/LOGGEDOUT/.test(r.out), 'phase_a would re-run the whole script on LOGGEDOUT' + r.note);
    soon(r, 12, r.note);
  });
  test('the page still reads the file when its row is there: Start upload is pressed only when the file can be sent', async () => {
    const p = plate(), r = await upload([[p, ['DOC'], { readyEach: 1500 }]], { UPLOAD_WAIT_S: '6' });
    assert.equal(r.line(p), `${p}: uploaded 1/1 docsInList=1`, r.note);
    assert.equal(r.c[p].posts.length, 1, r.note);
  });
  test('the upload popup of a confirmed file is closed', async () => {
    const p = plate(), cid = String(seq + 1), r = await upload([[p, ['DOC', 'RC']]]);
    assert.deepEqual(await popups(cid), [], r.note);
  });
  // review 2026-12-23: a popup that is left in the shared Chrome goes on with its file while the next run counts the documents
  test('SIGTERM (the worker ends the run): the upload popup is closed first, the next file is not sent', async () => {
    const p = plate(), cid = String(seq + 1); let child, open = [];
    const under = (async () => {
      for (let i = 0; i < 300 && !cases[cid]?.posts.length; i++) await sleep(100);
      open = await popups(cid); child.kill('SIGTERM');
    })();
    const r = await upload([[p, ['DOC', 'RC'], { landMs: 3000 }]], {}, (x) => { child = x; }); await under;
    assert.equal(open.length, 1, 'the popup was not open when the run was ended' + r.note);
    assert.deepEqual(await popups(cid), [], 'the popup is still open' + r.note);
    assert.equal(r.c[p].posts.length, 1, r.note);
    assert.equal(r.code, 143, r.note);
  });
  test('two cases at once keep their own files and lines', async () => {
    const a = plate(), b = 'UP' + String(seq + 2), r = await upload([[a, ['DOC']], [b, ['DOC', 'RC']]]);
    assert.equal(r.line(a), `${a}: uploaded 1/1 docsInList=1`, r.note);
    assert.equal(r.line(b), `${b}: uploaded 2/2 docsInList=2`, r.note);
    assert.equal(r.c[a].posts.length + r.c[b].posts.length, 3, r.note);
  });
});
