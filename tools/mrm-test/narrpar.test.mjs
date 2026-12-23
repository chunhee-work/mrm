// narrpar.mjs against the fake Narratives tab:  node --test tools/mrm-test/narrpar.test.mjs
// Wanted (speed job 2026-12-22): ONE save in the normal case, a second only when the reload check fails; waits for what the page
// draws late; the Betterment STOP and the final reload check stay. Lines phase_a.py parses: "<PLATE> VERIFY: ...", "<PLATE>: STOP ...", ": ERR ".
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { startFake, quick } from './fake.mjs';
import { newNarrCase, narrRoutes, SLOTS, PRESET } from './narrpage.mjs';

const cases = {}; let f, seq = 100;
before(async () => { f = await startFake(narrRoutes(cases)); });
after(async () => { await f?.close(); });

const D = { impact: 'rear', afplate: 'WXY1234', police: 'KL/123/26', betterment: '5 yr(s) - 30%' };
const TEXT = { // what narrs() in narrpar.mjs writes for D (copied by hand from that function)
  500: 'The accident occurred due to the subject vehicle was said to have knocked by a third party m/car reg. no. WXY1234 on the rear portion.',
  510: 'Our visual inspection of the subject vehicle upon sighting the police report No: KL/123/26 revealed that the damage noted is consistent with the reported accident.',
  520: 'We have recommended the parts pricing based on franchise parts prices where in a discount of 10% have been applied.',
  530: 'This report is strictly on a Without Prejudice basis.',
  540: 'In view that the age of the subject vehicle is 5 years, we have applied 30% betterment on all franchise parts recommended.',
};
async function run(o = {}, d = {}) {
  const id = String(++seq), plate = 'TST' + id;
  cases[id] = newNarrCase(o);
  const rf = f.file(`R_${id}.json`, { [plate]: { cid: id, extid: '1', ...D, ...d } });
  const r = await f.run('narrpar.mjs', [plate, 'sess.txt', rf]);
  return { ...r, plate, c: cases[id], note: `\n${r.out}${r.err}\nposts ${JSON.stringify(cases[id].posts)}` };
}
// a save may never post an empty or half-filled form: every slot in the case's narratives, exact text, ticked
const wantSlots = (tl) => SLOTS.filter((s) => s < 550 || tl);
function assertFull(r, tl = false) {
  assert.ok(r.c.posts.length >= 1, 'no save' + r.note);
  for (const p of r.c.posts) {
    for (const s of wantSlots(tl).filter((s) => s < 550)) {
      assert.equal(p.para[s], TEXT[s], `slot ${s} posted empty or wrong` + r.note);
      assert.ok(p.checked.includes(String(s)), `slot ${s} not ticked in a save` + r.note);
    }
    assert.equal(p.title[530], 'WITHOUT PREJUDICE', r.note);
    assert.deepEqual(p.who, ['900', '901'], 'the report went out without its Manager and Adjuster' + r.note);
    for (const s of [500, 510, 520, 540]) assert.equal(p.title[s], PRESET[s], `the preset title of ${s} was changed` + r.note);
    if (tl) { assert.ok(p.para[550].includes('TOTAL LOSS'), r.note); assert.equal(p.title[550], 'TOTAL LOSS', r.note); }
  }
}
const ALLOK = '500:✓T 510:✓T 520:✓T 530:✓T 540:✓T';

describe('narrpar', { concurrency: 8 }, () => {
  test('normal case: exactly one save, the reload check is the VERIFY line, and it is fast', async () => {
    const r = await run();
    assert.equal(r.c.saves, 1, 'the same text is saved twice today' + r.note);
    assertFull(r);
    assert.ok(r.out.split('\n').includes(`${r.plate} VERIFY: ${ALLOK}`), r.note);
    assert.ok(r.c.loads >= 2, 'the final check must reload the page' + r.note);
    assert.ok(!r.out.includes('WAIT TIMEOUT'), 'a wait ran to its ceiling in a good save' + r.note);   // b20: two of them in every case
    console.log(`# narrpar normal case: ${r.seconds.toFixed(1)} s (13.4 s live in b20)`);
    quick(r, 12, r.note);
  });
  test('a slow answer to Save is waited for: the reload never cuts it off, so there is no second save', async () => {
    const r = await run({ lat: 8000 });
    assert.equal(r.c.saves, 1, r.note); assertFull(r);
    assert.ok(r.out.split('\n').includes(`${r.plate} VERIFY: ${ALLOK}`), r.note);
    assert.ok(!r.out.includes('WAIT TIMEOUT'), r.note);
  });
  test('an OK box on the same page is pressed and the check goes on at once', async () => {
    const r = await run({ answer: 'ok' });
    assert.equal(r.c.saves, 1, r.note); assertFull(r);
    assert.ok(r.out.split('\n').includes(`${r.plate} VERIFY: ${ALLOK}`), r.note);
    assert.ok(!r.out.includes('WAIT TIMEOUT'), r.note);
  });
  test('nothing shows after Save: one WAIT TIMEOUT line, and the reload check still gives the answer', async () => {
    const r = await run({ answer: 'none' });
    assert.equal(r.c.saves, 1, r.note); assertFull(r);
    assert.ok(r.out.includes(`${r.plate}: WAIT TIMEOUT no answer to Save in time`), r.note);
    assert.ok(r.out.split('\n').includes(`${r.plate} VERIFY: ${ALLOK}`), r.note);
  });
  test('a paragraph the page draws late is never skipped: no save posts a missing or empty slot', async () => {
    const r = await run({ tabInit: 1800, gap: 500 });   // tab dead for 1.8 s, last slot drawn at 1.8 + 3.0 s
    assertFull(r);
    assert.equal(r.c.saves, 1, r.note);
    assert.ok(r.out.includes(`${r.plate} VERIFY: ${ALLOK}`), r.note);
  });
  test('a first save that does not stick is saved again, and the answer is the second check', async () => {
    const r = await run({ drop: 1 });
    assert.equal(r.c.saves, 2, r.note);
    assertFull(r);
    assert.ok(r.out.includes(`${r.plate} VERIFY: ${ALLOK}`), r.note);
  });
  const OTHER = Object.fromEntries([500, 510, 520, 530, 540].map((s) => [s, `Text ${s} of an earlier run, about another car.`]));
  test('other texts of an earlier run are there and the first save does not stick: not taken for ours, saved again', async () => {
    const r = await run({ stored: { ...OTHER }, checked: new Set(['500', '510', '520', '530', '540']), titles: { 530: 'WITHOUT PREJUDICE' }, drop: 1 });
    assert.equal(r.c.saves, 2, r.note); assertFull(r);
    for (const s of [500, 510, 520, 530, 540]) assert.equal(r.c.stored[s], TEXT[s], r.note);
    assert.ok(r.out.split('\n').includes(`${r.plate} VERIFY: ${ALLOK}`), r.note);
  });
  test('the texts of an earlier run are drawn after their boxes and the first save does not stick: still not taken for ours', async () => {
    const o = { stored: { ...OTHER }, checked: new Set(['500', '510', '520', '530', '540']), titles: { 530: 'WITHOUT PREJUDICE' }, drop: 1 };
    const [soonEnough, tooLate] = await Promise.all([run({ ...o, late: 700 }), run({ ...o, late: 1900 })]);
    for (const r of [soonEnough, tooLate]) {
      assert.equal(r.c.saves, 2, r.note); assertFull(r);
      assert.ok(r.out.split('\n').includes(`${r.plate} VERIFY: ${ALLOK}`), r.note);
    }
  });
  test('the texts never land and other texts stand there: the VERIFY line says so', async () => {
    const r = await run({ stored: { ...OTHER }, checked: new Set(['500', '510', '520', '530', '540']), titles: { 530: 'MARKET VALUE' }, drop: 99 });
    assert.ok(r.out.split('\n').includes(`${r.plate} VERIFY: 500:✓0 510:✓0 520:✓0 530:✓0 540:✓0`), r.note);
  });
  test('a save that keeps the ticks and loses the texts: the template text ("xxx") is not ours, saved again', async () => {
    const r = await run({ tickOnly: 1 });
    assert.equal(r.c.saves, 2, r.note); assertFull(r);
    assert.ok(r.out.split('\n').includes(`${r.plate} VERIFY: ${ALLOK}`), r.note);
  });
  test('Merimen stores the texts in capitals: new since the save, so it counts as saved, once, and the line says it', async () => {
    const r = await run({ upper: true });
    assert.equal(r.c.saves, 1, r.note);
    assert.ok(r.out.split('\n').includes(`${r.plate} VERIFY: ${ALLOK} (reads back changed: 500, 510, 520, 530, 540)`), r.note);
  });
  // review 2026-12-23: step 7 can run again for another reason (REDO=5,6,7), and what stood there "before" was then our own text in capitals
  test('texts Merimen stored in capitals in an earlier run are ours: one save, no "not confirmed"', async () => {
    const r = await run({ stored: Object.fromEntries(Object.entries(TEXT).map(([k, v]) => [k, v.toUpperCase()])), checked: new Set(['500', '510', '520', '530', '540']), titles: { 530: 'WITHOUT PREJUDICE' }, upper: true });
    assert.equal(r.c.saves, 1, r.note); assertFull(r);
    assert.ok(r.out.split('\n').includes(`${r.plate} VERIFY: ${ALLOK} (reads back changed: 500, 510, 520, 530, 540)`), r.note);
  });
  test('the Manager and Adjuster lists come after the narrative boxes: the save waits for them', async () => {
    const r = await run({ people: 5000 });
    assert.equal(r.c.saves, 1, r.note); assertFull(r);
    assert.ok(r.out.split('\n').includes(`${r.plate} VERIFY: ${ALLOK}`), r.note);
  });
  test('the lists never come: nothing is saved over the report, and the line says so', async () => {
    const r = await run({ people: null });
    assert.equal(r.c.saves, 0, r.note);
    assert.ok(r.out.split('\n').includes(`${r.plate}: ERR the report form did not load (not saved)`), r.note);
  });
  test('the title of the Without Prejudice slot never lands: said in the VERIFY line, no stop', async () => {
    const r = await run({ stored: { ...TEXT }, checked: new Set(['500', '510', '520', '530', '540']), titles: { 530: 'MARKET VALUE' }, drop: 99 });
    assert.equal(r.c.saves, 2, r.note); assert.ok(r.out.split('\n').includes(`${r.plate} VERIFY: ${ALLOK} (not our title: 530)`), r.note);
  });
  test('the title of the Without Prejudice slot did not land: saved again', async () => {
    const r = await run({ stored: { ...TEXT }, checked: new Set(['500', '510', '520', '530', '540']), titles: { 530: 'MARKET VALUE' }, drop: 1 });
    assert.equal(r.c.saves, 2, r.note); assert.equal(r.c.titles[530], 'WITHOUT PREJUDICE', r.note);
  });
  test('a save that never sticks: reported as today (VERIFY with the empty marks), no endless retry', async () => {
    const r = await run({ drop: 99 });
    assert.ok(r.c.saves >= 2 && r.c.saves <= 2, `saves ${r.c.saves}` + r.note);   // today: always two
    assert.ok(r.out.split('\n').includes(`${r.plate} VERIFY: 500:✗0 510:✗0 520:✗0 530:✗0 540:✗0`), r.note);
  });
  test('Betterment not read from Merimen: STOP line, nothing opened or saved', async () => {
    const r = await run({}, { betterment: '' });
    assert.ok(r.out.split('\n').includes(`${r.plate}: STOP no betterment read from Merimen (narratives not saved)`), r.note);
    assert.equal(r.c.saves, 0, r.note); assert.equal(r.c.loads, 0, r.note);
    const r2 = await run({}, { betterment: '? yr(s)' });
    assert.ok(r2.out.includes(': STOP no betterment'), r2.note); assert.equal(r2.c.saves, 0, r2.note);
  });
  test('total loss adds slot 550 with its title, in one save', async () => {
    const r = await run({}, { TL: 'Yes' });
    assert.equal(r.c.saves, 1, r.note);
    assertFull(r, true);
    assert.ok(r.out.includes(`${r.plate} VERIFY: ${ALLOK} 550:✓T`), r.note);
  });
});
