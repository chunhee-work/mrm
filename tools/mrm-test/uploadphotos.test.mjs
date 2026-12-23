// uploadphotos.mjs against the fake upload + list pages:  node --test tools/mrm-test/uploadphotos.test.mjs
// RED today: the timing asserts (3 s + 3 s + 80 ms per photo + 2 s + 3 s of fixed waiting around a 30-photo window). The others pin what must not change.
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { startFake, quick, soon, sleep } from './fake.mjs';
import { newDocCase, docRoutes } from './docpages.mjs';

const cases = {}, PLAN = {}; let f, seq = 500;
before(async () => { f = await startFake(docRoutes(cases)); });
after(async () => { await f?.close(); });

const TYPE = (i) => (i < 4 ? '4 angles of vehicle photos' : 'Photographs of Damaged Parts');
// a case + its plan [path, type, name] (the script reads photoplan.json in its own folder: every test adds its plate, the file always holds all)
function mk(n, o = {}, badType = -1) {
  const cid = String(++seq), plate = 'PH' + cid;
  cases[cid] = newDocCase(o);
  PLAN[plate] = Array.from({ length: n }, (_, i) => [f.file(`img_${plate}_${i}.jpg`, 'jpeg ' + i), i === badType ? 'No such type' : TYPE(i), `Photo ${i}`]);
  f.file('photoplan.json', PLAN);
  return { cid, plate, c: cases[cid], names: PLAN[plate].map((x) => x[2]) };
}
const go = async (k, from = 0, to = 999, win = '', env = {}, started = null) => {
  const r = await f.run('uploadphotos.mjs', [k.plate, k.cid, k.cid, from, to, ...(win ? [win] : [])], { SESSF: 'sess.txt', ...env }, started);
  return { ...r, note: `\n${r.out}${r.err}` };
};
// the script has ended: how many photos Merimen holds in the end. The one under way when its page was closed may still be stored; if the page were still
// there, it would go on with all the others
const landed = async (k) => { await sleep(1000); const n = k.c.photos.length; await sleep(2000); assert.equal(k.c.photos.length, n, 'photos still land after the script has ended'); return n; };

describe('uploadphotos', { concurrency: 4 }, () => {
  test('one window of 30: all land in plan order, none twice, the list is read', async () => {
    const k = mk(30), r = await go(k);
    assert.ok(r.out.includes(`${k.plate} batch 0 {"rows":30,"bad":[]}`), r.note);
    assert.ok(/^docs now 30$/m.test(r.out), r.note);
    assert.deepEqual(k.c.photos.map((x) => x.desc), k.names, r.note);
    assert.deepEqual(k.c.photos.map((x) => x.type), k.names.map((_, i) => TYPE(i)), r.note);
    assert.equal(k.c.posts.length, 30, r.note);
    quick(r, 7, r.note);
  });
  test('a slow upload (250 ms per photo) with a list that shows them 1.5 s late: waits for the real result, then reads all 30', async () => {
    const k = mk(30, { rowMs: 250, listLag: 1500 }), r = await go(k);
    assert.ok(/^docs now 30$/m.test(r.out), r.note);
    assert.deepEqual(k.c.photos.map((x) => x.desc), k.names, r.note);
    assert.equal(k.c.posts.length, 30, r.note);
    quick(r, 16, r.note);
  });
  test('FROM/TO: only that slice of the plan, printed as batch <FROM>', async () => {
    const k = mk(70), r = await go(k, 30, 60);
    assert.ok(r.out.includes(`${k.plate} batch 30 {"rows":30,"bad":[]}`), r.note);
    assert.deepEqual(k.c.photos.map((x) => x.desc), k.names.slice(30, 60), r.note);
    assert.ok(/^docs now 30$/m.test(r.out), r.note);
  });
  test('a photo that does not arrive: the list says 29, nothing is sent again, no crash', async () => {
    const k = mk(30, { dropFiles: new Set(['img_PH' + (seq + 1) + '_7.jpg']) }), r = await go(k);
    assert.equal(r.code, 0, r.note);
    assert.ok(/^docs now 29$/m.test(r.out), r.note);
    assert.deepEqual(k.c.photos.map((x) => x.desc), k.names.filter((_, i) => i !== 7), r.note);
    assert.equal(k.c.posts.length, 30, r.note);
  });
  test('a photo type the page does not know: ABORT batch, nothing is uploaded', async () => {
    const k = mk(5, {}, 2), r = await go(k);
    assert.ok(r.out.includes('"bad":["type2"]') && r.out.includes('ABORT batch'), r.note);
    assert.equal(k.c.posts.length, 0, r.note);
  });
  test('the footer text is there 0.7 s before the rows of the first list: the photos already there are counted right, the late new ones are waited for', async () => {
    const old = Array.from({ length: 10 }, (_, i) => ({ desc: 'Old ' + i, type: 'x', file: 'o' + i, t: 0 }));
    const k = mk(5, { photos: old, paintFirst: [[700, 99]], listLag: 1500 }), r = await go(k);
    assert.ok(/^docs now 15$/m.test(r.out), r.note);
    assert.equal(k.c.posts.length, 5, r.note);
  });
  // 2026-12-22: photos.py gave every 30 photos an own run of the script (own start, own list read before and after). WIN = the windows inside ONE run.
  test('WIN 30 with 70 photos: three windows one after the other in one run, plan order, the list is read once before and once after', async () => {
    const k = mk(70), r = await go(k, 0, 999, 30);
    for (const x of ['batch 0 {"rows":30,"bad":[]}', 'batch 30 {"rows":30,"bad":[]}', 'batch 60 {"rows":10,"bad":[]}']) assert.ok(r.out.includes(`${k.plate} ${x}`), r.note);
    assert.deepEqual(k.c.photos.map((x) => x.desc), k.names, r.note);
    assert.equal(k.c.posts.length, 70, r.note);
    assert.equal(k.c.reads, 2, `list pages opened: ${k.c.reads}` + r.note);
    assert.ok(/^docs now 70$/m.test(r.out), r.note);
  });
  test('WIN 30, the session lapses in the second window: 40 are in, the third window is not sent, LOGGEDOUT is said', async () => {
    const k = mk(70, { logoutAfterPosts: 40 }), r = await go(k, 0, 999, 30);
    assert.ok(r.out.includes(`${k.plate} LOGGEDOUT`), r.note);
    assert.equal(k.c.photos.length, 40, r.note);
    assert.equal(k.c.posts.length, 60, r.note);
    assert.equal(r.code, 0, r.note);
    assert.match(r.err, /^uploadphotos: \S+ finished in order: 40$/m, r.note);   // the next run goes on after 40 although names repeat
  });
  test('WIN 30, the session lapses between two windows: 30 are in and the run says so', async () => {
    const k = mk(70, { logoutAfterPosts: 30 }), r = await go(k, 0, 999, 30);
    assert.ok(r.out.includes(`${k.plate} LOGGEDOUT`), r.note);
    assert.equal(k.c.photos.length, 30, r.note);
    assert.match(r.err, /^uploadphotos: \S+ finished in order: 30$/m, r.note);
  });
  test('WIN 30, a photo type the page does not know in the second window: the run stops there, nothing is sent behind the gap and "docs now" is not said (website behaviour)', async () => {
    const k = mk(70, {}, 35), r = await go(k, 0, 999, 30);
    assert.ok(r.out.includes('"bad":["type5"]') && r.out.includes('ABORT batch'), r.note);
    assert.match(r.err, /^uploadphotos: \S+ finished in order: 30$/m, r.note);
    assert.ok(!/docs now/.test(r.out), r.note);
    assert.deepEqual(k.c.photos.map((x) => x.desc), k.names.slice(0, 30), r.note);
  });
  test('WIN 30, the upload page of the second window does not load the first time: opened once more (nothing was sent yet), all 70 in plan order', async () => {
    const k = mk(70, { failUpload: [2] }), r = await go(k, 0, 999, 30);
    assert.deepEqual(k.c.photos.map((x) => x.desc), k.names, r.note);
    assert.equal(k.c.posts.length, 70, r.note);
    assert.ok(/^docs now 70$/m.test(r.out), r.note);
  });
  test('WIN 30, the upload page does not load twice: the run ends with an error and without "docs now", the third window is not sent', async () => {
    const k = mk(70, { failUpload: [2, 3] }), r = await go(k, 0, 999, 30);
    assert.notEqual(r.code, 0, r.note);
    assert.match(r.err, /^uploadphotos: \S+ finished in order: 30$/m, r.note);
    assert.ok(!/docs now/.test(r.out), r.note);
    assert.deepEqual(k.c.photos.map((x) => x.desc), k.names.slice(0, 30), r.note);
  });
  test('WIN 30, Merimen stops answering in the second window: the run ends there without "docs now", the third window is not sent behind the gap', async () => {
    const k = mk(70, { stallAfterPosts: 40 }), r = await go(k, 0, 999, 30, { UPLOAD_STALL_S: "3" });
    assert.notEqual(r.code, 0, r.note);
    assert.ok(!/docs now/.test(r.out), r.note);
    assert.equal(k.c.photos.length, 40, r.note);
    assert.equal(k.c.uploads, 2, r.note);
    assert.match(r.err, /^uploadphotos: window 30: 20 of 30 photos .*still waiting/m, r.note);   // photos.py puts its "uploadphotos: " lines in the log
    assert.match(r.err, /^uploadphotos: \S+ finished in order: 40$/m, r.note);   // counted over all windows
  });
  // review 2026-12-22: the server refuses photos while the session is alive (their rows end as an error)
  test('WIN 30, the last 5 photos of the first window are refused: nothing is sent behind them, the run says where it stopped, so photos.py goes on from 25', async () => {
    const plate = 'PH' + (seq + 1), k = mk(70, { refuseFiles: new Set([25, 26, 27, 28, 29].map((i) => `img_${plate}_${i}.jpg`)) }), r = await go(k, 0, 999, 30);
    assert.notEqual(r.code, 0, r.note);
    assert.match(r.out, /^ABORT batch \(upload not finished\)$/m, r.note);
    assert.match(r.err, /^uploadphotos: \S+ finished in order: 25$/m, r.note);
    assert.ok(!/docs now/.test(r.out), r.note);
    assert.deepEqual(k.c.photos.map((x) => x.desc), k.names.slice(0, 25), r.note);
    assert.equal(k.c.uploads, 1, r.note);
  });
  test('WIN 30, one photo in the middle of the first window is refused: the rest goes up, the list is one short and photos.py sends that one again', async () => {
    const plate = 'PH' + (seq + 1), k = mk(45, { refuseFiles: new Set([`img_${plate}_12.jpg`]) }), r = await go(k, 0, 999, 30);
    assert.equal(r.code, 0, r.note);
    assert.ok(/^docs now 44$/m.test(r.out), r.note);
    assert.deepEqual(k.c.photos.map((x) => x.desc), k.names.filter((_, i) => i !== 12), r.note);
    assert.equal(k.c.posts.length, 45, r.note);
  });
  test('one photo sent on its own and refused: the run ends as before (photos.py goes on with the next missing one)', async () => {
    const plate = 'PH' + (seq + 1), k = mk(3, { refuseFiles: new Set([`img_${plate}_1.jpg`]) }), r = await go(k, 1, 2);
    assert.equal(r.code, 0, r.note);
    assert.ok(/^docs now 0$/m.test(r.out) && !/ABORT/.test(r.out), r.note);
  });
  test('the file box is there 1.2 s before the page script: the files are chosen once the script listens, one upload page is enough', async () => {
    const k = mk(6, { scriptMs: 1200 }), r = await go(k, 0, 999, '', { UPLOAD_STALL_S: '4' });
    assert.ok(/^docs now 6$/m.test(r.out), r.note);
    assert.equal(k.c.uploads, 1, 'the page was opened again' + r.note);
    assert.equal(k.c.posts.length, 6, r.note);
  });
  test('the rows are drawn before the page has read every photo (TBD5045: 9 of 30 sent, then 15 min of nothing): waits until every row can be sent', async () => {
    const k = mk(30, { readyEach: 100 }), r = await go(k, 0, 999, '', { UPLOAD_STALL_S: '4' });
    assert.ok(/^docs now 30$/m.test(r.out), r.note);
    assert.deepEqual(k.c.photos.map((x) => x.desc), k.names, r.note);
    assert.equal(k.c.posts.length, 30, r.note);
  });
  test('one Start button never works: nothing of that window is sent, the page is opened once more and all go up in order', async () => {
    const k = mk(6, { neverReady: [1, 3] }), r = await go(k, 0, 999, '', { UPLOAD_STALL_S: '4' });
    assert.ok(/^docs now 6$/m.test(r.out), r.note);
    assert.deepEqual(k.c.photos.map((x) => x.desc), k.names, r.note);
    assert.equal(k.c.uploads, 2, r.note);
  });
  test('one Start button never works on the second page either: the run ends, nothing was sent', async () => {
    const k = mk(6, { neverReady: [0, 3] }), r = await go(k, 0, 999, '', { UPLOAD_STALL_S: '4' });
    assert.notEqual(r.code, 0, r.note); assert.ok(!/docs now/.test(r.out), r.note);
    assert.equal(k.c.posts.length, 0, r.note);
  });
  test('"finished in order" compares whole file names: 11.jpg is not 1.jpg', async () => {
    const k = mk(3, { skipFrom: 1 });
    PLAN[k.plate][0][0] = f.file(`x1${k.plate}.jpg`, 'a'); f.file('photoplan.json', PLAN);
    k.c.finishAs = `1x1${k.plate}.jpg`;
    const r = await go(k, 0, 999, '', { UPLOAD_IDLE_S: '2', UPLOAD_STALL_S: '25' });
    assert.ok(/2 of 3 photos were never sent/.test(r.err), r.note);
    assert.ok(!/finished in order/.test(r.err), r.note);
  });
  test('rows that were never sent and nothing under way: the run ends soon, not after the long wait, without "docs now"', async () => {
    const k = mk(12, { skipFrom: 5 }), r = await go(k, 0, 999, '', { UPLOAD_IDLE_S: '2', UPLOAD_STALL_S: '25' });
    assert.ok(/7 of 12 photos were never sent/.test(r.err), r.note);
    assert.match(r.err, /^uploadphotos: \S+ finished in order: 5$/m, r.note);
    assert.ok(!/docs now/.test(r.out), r.note);
    assert.equal(k.c.posts.length, 5, r.note);
    soon(r, 12, r.note);
  });
  // review 2026-12-23: the upload page is a tab of the shared Chrome. When its script was ended from outside the page went on with its photos, the next run
  // counted too early and sent some of them a second time
  test('MAX_S: at its own time limit the run says how many photos are in, closes its page, and nothing more is sent', async () => {
    const k = mk(45, { rowMs: 250 }), r = await go(k, 0, 999, 30, { MAX_S: '8' });
    assert.equal(r.code, 1, r.note);
    assert.equal(r.out.match(/^ABORT batch/gm)?.length, 1, r.note);
    assert.match(r.out, /^ABORT batch \(time limit reached, page closed\)$/m, r.note);
    assert.ok(!/docs now/.test(r.out), r.note);
    const said = +(r.err.match(/^uploadphotos: \S+ finished in order: (\d+)$/m)?.[1] ?? 0), n = await landed(k);
    assert.ok(n > 0 && n < 45, `${n} photos in Merimen` + r.note);
    assert.ok(said === n || said === n - 1, `${said} said, ${n} in Merimen` + r.note);
    assert.deepEqual(k.c.photos.map((x) => x.desc), k.names.slice(0, n), r.note);
  });
  test('MAX_S while Merimen does not answer: the photos before it are counted over all windows', async () => {
    const k = mk(70, { stallAfterPosts: 40 }), r = await go(k, 0, 999, 30, { MAX_S: '13', UPLOAD_STALL_S: '40' });
    assert.equal(r.code, 1, r.note);
    assert.match(r.out, /^ABORT batch \(time limit reached, page closed\)$/m, r.note);
    assert.match(r.err, /^uploadphotos: \S+ finished in order: 40$/m, r.note);
    assert.equal(await landed(k), 40, r.note);
  });
  test('SIGTERM (the worker ends the run): the upload page is closed first, nothing more is sent', async () => {
    const k = mk(30, { rowMs: 200 }); let p;
    const under = (async () => { for (let i = 0; i < 300 && k.c.photos.length < 3; i++) await sleep(100); p.kill('SIGTERM'); })();
    const r = await go(k, 0, 999, 30, {}, (x) => { p = x; }); await under;
    const n = await landed(k);
    assert.ok(n >= 3 && n < 30, `${n} photos in Merimen` + r.note);
    assert.equal(r.code, 143, r.note);
  });
  test('WIN 30 says how long each window took (photos.py prints it)', async () => {
    const k = mk(45), r = await go(k, 0, 999, 30);
    assert.deepEqual([...r.err.matchAll(/window (\d+): (\d+) photos in [\d.]+ s/g)].map((m) => [m[1], m[2]]), [['0', '30'], ['30', '15']], r.note);
  });
  test('session lapsed before the upload: LOGGEDOUT line, nothing sent; a run that goes on from 30 says that those 30 are in', async () => {
    const k = mk(5, { loggedOut: true }), r = await go(k);
    assert.ok(!/finished in order/.test(r.err), r.note);
    const m = mk(40, { loggedOut: true }), q = await go(m, 30, 40);
    assert.ok(q.out.includes(`${m.plate} LOGGEDOUT`), q.note);
    assert.equal(q.err.match(/^uploadphotos: \S+ finished in order: 30$/gm)?.length, 1, q.note);
    assert.ok(r.out.includes(`${k.plate} LOGGEDOUT: the upload page shows the Merimen login`), r.note);
    assert.equal(k.c.posts.length, 0, r.note);
    assert.equal(r.code, 0, r.note);
  });
  test('session lapses during the upload: the list page says LOGGEDOUT after the upload, 10 photos are in, none is sent again', async () => {
    const k = mk(30, { logoutAfterPosts: 10 }), r = await go(k);
    assert.ok(r.out.includes(`${k.plate} LOGGEDOUT: the photo list shows the Merimen login after the upload`), r.note);
    assert.ok(!/docs now/.test(r.out), r.note);
    assert.equal(k.c.photos.length, 10, r.note);
    assert.equal(k.c.posts.length, 30, r.note);   // the page tried all 30 rows once; the server refused 20
    assert.equal(r.code, 0, r.note);
  });
});
