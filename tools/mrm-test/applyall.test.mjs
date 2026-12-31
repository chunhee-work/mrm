// applyall.mjs against the fake Step 2 pages:  node --test tools/mrm-test/applyall.test.mjs
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { startFake } from './fake.mjs';
import { newCase, step2Routes } from './step2pages.mjs';

const cases = {}; let f, seq = 9000;
before(async () => { f = await startFake(step2Routes(cases)); });
after(async () => { await f?.close(); });

const CAT = [['10@11', 'Bumper Front Cover', '', '444.00'], ['10@12', 'Badge Bumper Front', 'Logo TOYOTA', '28.90'], ['20@21', 'Bonnet Lock', '', '172.80'],
  ['50@51', 'Door Rear Hinge', 'LH Upper', '96.30'], ['70@71', 'Bumper Rear Cover', '', '1510.00'], ['70@72', 'Bumper Rear Sensor', '', '215.00'], ['75@75', 'Tailgate Hinge LH', '', '66.10']];
const LAB = ['Bonnet', 'Bumper Front', 'Bodyside Section Front RH', 'Chassis Member Front LH Front Section'];
const ALL = CAT.map((c) => c[0]);
const CLIPS = [['10', 'Bumper Clips', '10.00', '15', 'Front Bumper'], ['70', 'Bumper Clips', '10.00', '15', 'Rear Bumper']];

async function apply(plan, o = {}, id = String(++seq)) {
  cases[id] = cases[id] || newCase({ cat: CAT, lab: LAB, newRow: process.env.NEWROW || 'locked', ...o });
  const pf = f.file(`apply_${id}.json`, { CP: ALL, N: [], R: [], CM: [], ...plan });
  const r = await f.run('applyall.mjs', [id, id, 'sess.txt', pf, 'TST' + id]);
  return { ...r, id, c: cases[id], note: `\nwhy ${JSON.stringify(r.result?.why)}\n${r.out}${r.err}` };
}
const row = (c, name, k = 0) => c.rows.filter((r) => r.name === name)[k] || {};

describe('applyall', { concurrency: 8 }, () => {
  test('new manual rows get condition, qty and comment, in two details saves', async () => {
    const r = await apply({ N: ['Bonnet'], CM: ['Other items'], manual: [CLIPS[0], ['75', 'Boot Floor', '1067.00', '1', '']] });
    assert.equal(r.result?.ok, true, r.note);
    const clips = row(r.c, 'Bumper Clips');
    assert.deepEqual([clips.qty, clips.price, clips.cmt], ['15', '10.00', 'Front Bumper'], r.note);
    assert.ok(clips.cond && row(r.c, 'Boot Floor').cond, 'a manual row has no condition' + r.note);
    assert.equal(r.c.saves.sel, 1, r.note); assert.equal(r.c.saves.det, 2, r.note);
    console.log(`# seconds of script waiting, standard case: ${r.seconds.toFixed(1)}`);
  });
  test('a shared door hinge written [Upr. RHF/RHR & Lwr. LHF/LHR] gets Upper / Lower from its bracket (CED1828 Axia)', async () => {
    const H = [['140@1', 'Door Hinge', 'Upr. RHF/RHR & Lwr. LHF/LHR', '16.40'], ['140@2', 'Door Hinge', 'Upr. LHF/LHR & Lwr. RHF/RHR', '16.40']];
    const r = await apply({ CP: H.map((c) => c[0]), cmt: { 'Door Hinge': 'Front RH' } }, { cat: H });
    assert.equal(r.result?.ok, true, r.note);
    assert.deepEqual([row(r.c, 'Door Hinge', 0).cmt, row(r.c, 'Door Hinge', 1).cmt], ['Upper RH', 'Lower RH'], r.note);
  });
  // 2026-12-31 (b23 VLE8399 Alphard): a car without a parts catalogue shows only the labour labels; every part is a manual row
  for (const noMan of [false, true]) test(`a car without a parts catalogue is filled from manual rows (paint row ${noMan ? 'missing' : 'shown'})`, async () => {
    const manual = [CLIPS[1], ['70', 'Rear Bumper', '1510.00', '1', ''], ['75', 'Boot Floor', '1067.00', '1', '']];
    const r = await apply({ CP: [], N: ['Bumper Front'], R: ['Bonnet'], CM: ['Other items'], manual, qty: {}, cmt: {} }, { cat: [], noMan });
    assert.equal(r.result?.ok, true, r.note);
    assert.deepEqual(r.c.rows.map((x) => [x.name, x.price, x.qty]).sort(), [['Boot Floor', '1067.00', '1'], ['Bumper Clips', '10.00', '15'], ['Rear Bumper', '1510.00', '1']], r.note);
    assert.ok(r.c.rows.every((x) => x.cond), 'a row has no condition' + r.note); assert.equal(row(r.c, 'Bumper Clips').cmt, 'Rear Bumper', r.note);
    assert.deepEqual([[...r.c.CL], [...r.c.CLR], [...r.c.CM], r.c.paint], [['Bumper Front'], ['Bonnet'], ['Other items'], 'anything'], r.note);
    assert.ok(r.seconds < 30, `took ${r.seconds} s` + r.note);
  });
  test('a plan with catalogue parts still stops when the page shows none, and so does a page without anything', async () => {
    const a = await apply({ N: ['Bonnet'] }, { cat: [] }); assert.equal(a.result?.ok, false, a.note); assert.equal(a.c.saves.sel, 0, a.note);
    const b = await apply({ CP: [], N: ['Bonnet'] }, { cat: [], lab: [], misc: [] }); assert.equal(b.result?.ok, false, b.note); assert.equal(b.c.saves.sel, 0, b.note);
  });
  test('two copies of one name keep their own comments', async () => {
    const r = await apply({ manual: CLIPS });
    assert.equal(r.result?.ok, true, r.note);
    assert.deepEqual([row(r.c, 'Bumper Clips', 0).cmt, row(r.c, 'Bumper Clips', 1).cmt], ['Front Bumper', 'Rear Bumper'], r.note);
  });
  test('a label already ticked in the other N/R column costs no second selection save', async () => {
    const r = await apply({ R: ['Bodyside Section Front RH'] }, { CL: new Set(['Bodyside Section Front RH']) });
    assert.equal(r.result?.ok, true, r.note);
    assert.equal(r.c.saves.sel, 1, r.note);
    assert.deepEqual(r.result.keptOther, ['R Bodyside Section Front RH']);
    assert.deepEqual([[...r.c.CL], [...r.c.CLR]], [['Bodyside Section Front RH'], []]);
  });
  test('qty keys "Name#n" count the rows of that name', async () => {
    const r = await apply({ manual: CLIPS, qty: { 'Bumper Clips#1': '15', 'Bumper Clips#2': '12', 'Bumper Rear Sensor': 2 } });
    assert.equal(r.result?.ok, true, r.note);
    assert.deepEqual([row(r.c, 'Bumper Clips', 0).qty, row(r.c, 'Bumper Clips', 1).qty, row(r.c, 'Bumper Rear Sensor').qty], ['15', '12', '2'], r.note);
  });
  test('a qty that never sticks is reported, "Name#n" too', async () => {
    const r = await apply({ manual: CLIPS, qty: { 'Bumper Clips#2': '12', 'Bumper Rear Sensor': 2 } }, { dropQty: 99 });
    assert.equal(r.result?.ok, false, r.note);
    assert.ok(r.result.why.includes('qty not saved: Bumper Clips#2'), r.note);
    assert.ok(r.result.why.includes('qty not saved: Bumper Rear Sensor'), r.note);
  });
  test('a qty or comment for a part that is not on the page is reported, without failing the case', async () => {
    const r = await apply({ qty: { 'Tailgate Hinge RH': 2 }, cmt: { 'Tailgate Hinge RH': 'Rear LH & Rear RH' } });
    assert.equal(r.result?.ok, true, r.note);
    assert.deepEqual(r.result.noRow, ['qty Tailgate Hinge RH', 'cmt Tailgate Hinge RH'], r.note);
  });
  test('catalogue prices moved by a new manual row are put back', async () => {
    const r = await apply({ manual: CLIPS });
    assert.deepEqual(r.c.rows.filter((x) => x.list && Number(x.price) !== Number(x.list)), [], r.note);
    assert.deepEqual(r.c.rows.filter((x) => x.manual).map((x) => x.price), ['10.00', '10.00'], r.note);
  });
  test('RESULT.rows is what rows.mjs reads (7 fields, after the last save)', async () => {
    const r = await apply({ manual: [CLIPS[0]], cmt: { 'Badge Bumper Front': '(TOYOTA)' } });
    const badge = r.result.rows.find((x) => x[0].startsWith('Badge')), clips = r.result.rows.find((x) => x[0] === 'Bumper Clips');
    assert.deepEqual(badge, ['Badge Bumper Front [Logo TOYOTA]', '1', '28.90', row(r.c, 'Badge Bumper Front').cond, 'Badge Bumper Front [Logo TOYOTA]', 'catalogue', '(TOYOTA)'], r.note);
    assert.deepEqual(clips, ['Bumper Clips', '15', '10.00', row(r.c, 'Bumper Clips').cond, 'Bumper Clips', 'manual', 'Front Bumper'], r.note);
    assert.ok(clips[3], 'the condition set in the last save is missing' + r.note);
  });
  test('a Select Parts page that comes without its boxes is opened once more', async () => {   // WYP5152 2027-01-01: one bad load sent the case to the slow old chain
    const r = await apply({}, { blankSel: 1 }); assert.equal(r.result?.ok, true, r.note); assert.match(r.out, /opened once more/);
  });
  test('a second run adds nothing twice and needs one details save', async () => {
    const r1 = await apply({ manual: CLIPS }), r2 = await apply({ manual: CLIPS }, {}, r1.id);
    assert.equal(r2.result?.ok, true, r2.note);
    assert.equal(r2.c.rows.filter((x) => x.name === 'Bumper Clips').length, 2, r2.note);
    assert.equal(r2.c.saves.det - 2, 1, r2.note);
  });
  test('a manual copy takes the price of the catalogue row whose bracket names its place', async () => {   // WYP5152 test 2026-12-26: Upper RH got the price of Lower RH
    const H = [['40@1', 'Door Front Hinge', 'RH Lower,LH Upper', '166.80'], ['40@2', 'Door Front Hinge', 'LH Lower,RH Upper', '152.30'], ['50@3', 'Door Regulator Motor', 'LHF & RHR same', '109.90'], ['50@4', 'Door Regulator Motor', 'RHF & LHR same', '120.00']];
    const r = await apply({ CP: H.map((c) => c[0]), manual: [['100', 'Door Front Hinge', '25.20', '1', 'Upper RH'], ['100', 'Door Front Hinge', '25.20', '1', 'Lower RH'], ['100', 'Door Regulator Motor', '0', '1', 'Front RH']] }, { cat: H });
    const got = r.c.rows.filter((x) => x.man || x.manual || /RH$/.test(x.cmt || '')).map((x) => [x.cmt, String(x.price)]);
    for (const w of [['Upper RH', '152.30'], ['Lower RH', '166.80'], ['Front RH', '120.00']]) assert.ok(got.some((g) => g[0] === w[0] && g[1] === w[1]), JSON.stringify(got));
  });
  test('only the missing copy of a name is added', async () => {
    const r1 = await apply({ manual: [CLIPS[0]] }), r2 = await apply({ manual: CLIPS }, {}, r1.id);
    assert.equal(r2.result?.ok, true, r2.note);
    assert.deepEqual(r2.c.rows.filter((x) => x.name === 'Bumper Clips').map((x) => [x.g, x.cmt]), [[10, 'Front Bumper'], [70, 'Rear Bumper']], r2.note);
  });
  test('price boxes that fill late are waited for, never saved empty', async () => {
    const r = await apply({ manual: CLIPS }, { fill: 2500 });
    assert.deepEqual(r.c.posted.flatMap((d) => d.rows.filter((x) => !x.isNew && !x.price)), [], 'a details save posted an empty price' + r.note);
    assert.equal(r.result?.ok, true, r.note);
  });
  test('a comment that did not stick is set again in one repair save', async () => {
    const r = await apply({ manual: CLIPS, cmt: { 'Bumper Rear Sensor': 'Rear LH & Rear RH' } }, { dropCmt: 2 });
    assert.equal(r.result?.ok, true, r.note);
    assert.deepEqual([row(r.c, 'Bumper Clips', 1).cmt, row(r.c, 'Bumper Rear Sensor').cmt], ['Rear Bumper', 'Rear LH & Rear RH'], r.note);
    assert.equal(r.c.saves.det, 3, r.note);
  });
  // website (owner 2026-12-06): no stop and no old chain, apply_plan.py makes it a manual row from cpStill
  test('a part that never sticks is reported in cpStill, the case goes on', async () => {
    const r = await apply({}, { reject: [['CP', '20@21']] });
    assert.equal(r.result?.ok, true, r.note);
    assert.deepEqual(r.result.cpStill, ['CP 20@21'], r.note);
  });
  test('a part that a labour click takes off is ticked again before the save, not with a second save', async () => {   // Door Mirror: WSD6576, TBR2682
    const r = await apply({ N: ['Bonnet'] }, { drops: ['Bonnet', '20@21'] });
    assert.equal(r.result?.ok, true, r.note); assert.ok(r.c.CP.has('20@21'), r.note); assert.ok(r.c.CL.has('Bonnet'), r.note); assert.equal(r.c.saves.sel, 1, r.note);
  });
  test('the slow second selection save ticks only what is missing', async () => {
    const r = await apply({ R: ['Bodyside Section Front RH'] }, { CL: new Set(['Bodyside Section Front RH']), reject: [['CP', '20@21']] });
    const again = r.c.forms.filter((x) => x.act === 'save')[1];
    assert.ok(again, 'no second save' + r.note);
    assert.deepEqual(again.CLR, [], 'the kept label was clicked again' + r.note);
  });
  test('the paint popup is saved and its misc row priced; a popup that did not stick is retried', async () => {
    const [a, b2] = await Promise.all([apply({}), apply({}, { dropPaint: 1 })]);
    for (const r of [a, b2]) { assert.equal(r.result?.ok, true, r.note); assert.equal(r.c.paint, 'anything', r.note); assert.equal(r.c.mrow['Paintwork Materials'], '500.00', r.note); }
  });
  // 2026-12-22: after the popup's Submit the script always waited 3.5 s, whatever the page did
  test('the paint popup: on to the next step about a second after the row reads "anything"', async () => {
    const r = await apply({});
    assert.equal(r.result?.ok, true, r.note); assert.equal(r.c.paint, 'anything', r.note);
    assert.ok(r.c.popGap !== null, 'the page did not measure the popup' + r.note);
    assert.ok(r.c.popGap < 2500, `${r.c.popGap} ms between Submit and the next step` + r.note);
  });
  test('the paint popup: a late confirm box, a slow retrieval or a new page is waited for, no manual row is lost', async () => {
    const all = await Promise.all([apply({}, { popOk: 2000 }), apply({}, { popGet: 2500 }), apply({}, { popOk: 1200, popGet: 1800 }), apply({}, { popNav: 1500 })]);
    for (const r of all) { assert.equal(r.result?.ok, true, r.note); assert.equal(r.c.paint, 'anything', r.note); assert.equal(r.c.saves.det, 1, 'a repair save was needed' + r.note);
      assert.equal(r.c.mrow['Paintwork Materials'], '500.00', r.note); }
  });
  // 2026-12-22 (TBD5045): the row never read "anything" (no #pwm_man0) and the 3 manual rows added on that page were not saved -> old chain, 130 s
  test('manual rows are saved when the page never shows the paint row', async () => {
    const r = await apply({ manual: CLIPS }, { noMan: true });
    assert.equal(r.result?.ok, true, r.note); assert.equal(r.c.paint, 'anything', r.note);
    assert.equal(r.c.rows.filter((x) => x.name === 'Bumper Clips').length, 2, r.note);
    assert.equal(r.c.mrow['Paintwork Materials'], '500.00', r.note);
  });
  // 2027-01-01: on every new case the rows added after the paint popup were lost, waited 5 s for and added again (11 s a case)
  test('a new case: nothing is typed on the page of the paint popup, nothing is lost or added twice', async () => {
    const r = await apply({ N: ['Bonnet'], manual: CLIPS });
    assert.equal(r.result?.ok, true, r.note); assert.equal(r.c.paint, 'anything', r.note);
    assert.ok(!/once more|repair/.test(r.out), r.note);
    assert.equal(r.c.saves.det, 2, r.note);
    assert.deepEqual(r.c.rows.filter((x) => x.name === 'Bumper Clips').map((x) => [x.cmt, x.qty, !!x.cond]), [['Front Bumper', '15', true], ['Rear Bumper', '15', true]], r.note);
    assert.equal(r.c.mrow['Paintwork Materials'], '500.00', r.note);
  });
  test('manual rows lost in their save are added once more, only the lost ones', async () => {
    const r = await apply({ manual: CLIPS }, { dropNew: 1 });
    assert.equal(r.result?.ok, true, r.note);
    assert.deepEqual(r.c.rows.filter((x) => x.name === 'Bumper Clips').map((x) => x.cmt), ['Front Bumper', 'Rear Bumper'], r.note);
  });
  test('manual rows that never save are reported after one repeat', async () => {
    const r = await apply({ manual: [CLIPS[0]] }, { dropNew: 9 });
    assert.equal(r.result?.ok, false, r.note);
    assert.ok(r.result.why.includes('manual row not saved: Bumper Clips'), r.note);
    assert.equal(r.c.dropNew, 7, 'not exactly one repeat' + r.note);
  });
  test('manual rows whose save is answered late are waited for, never added a second time', async () => {
    const r = await apply({ manual: CLIPS }, { slowNew: 10000 });
    assert.equal(r.c.rows.filter((x) => x.name === 'Bumper Clips').length, 2, r.note);
    assert.equal(r.result?.ok, true, r.note);
  });
  test('manual rows the first page after the save does not show yet are read once more, not added a second time', async () => {
    const r = await apply({ manual: CLIPS }, { staleNew: 2 });
    assert.equal(r.c.rows.filter((x) => x.name === 'Bumper Clips').length, 2, r.note);
    assert.equal(r.result?.ok, true, r.note);
  });
  test('a planned name with a double or trailing space is the same row, not a lost one', async () => {
    const r = await apply({ manual: [['75', 'Boot  Floor ', '1067.00', '1', '']] });
    assert.equal(r.c.rows.filter((x) => /Boot\s+Floor/.test(x.name)).length, 1, r.note);
    assert.equal(r.result?.ok, true, r.note);
  });
  test('a manual row that is there twice is reported', async () => {
    const r = await apply({ manual: [CLIPS[0]] }, { twiceNew: 1 });
    assert.equal(r.result?.ok, false, r.note);
    assert.ok(r.result.why.includes('manual row there twice: Bumper Clips'), r.note);
  });
  // website: hinge comments are written as given (finish.py's hinge rule is the only one that decides Upper/Lower)
  test('rows to delete go, a hinge comment is written as the plan has it', async () => {
    const r = await apply({ delete: ['Bonnet Lock'], cmt: { 'Door Rear Hinge': 'Lower LH' } }, { cat: CAT.map((c) => (c[1] === 'Door Rear Hinge' ? [c[0], c[1], 'Rear LH Upper', c[3]] : c)) });
    assert.equal(r.result?.ok, true, r.note);
    assert.deepEqual(row(r.c, 'Bonnet Lock'), {}, r.note);
    assert.equal(row(r.c, 'Door Rear Hinge').cmt, 'Lower LH', r.note);
  });
});
