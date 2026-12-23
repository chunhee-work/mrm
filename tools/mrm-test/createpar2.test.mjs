// createpar2_sinar.mjs against the fake create form (createpage.mjs):  node --test tools/mrm-test/createpar2.test.mjs
// Wanted (speed job 2026-12-22): no fixed waits, but the same checks and never a second case. phase_a.py reads: ` FILL ` + ` v=next2 ` + `rep=<id>`
// (dry run), and lines with `=>` carrying `MSG=`, `caseid=`, `extid=`, `DUPCONFIRM`, ` D=[`, `HINT=[`, `: ERR `. The fake counts every POST: `made` = cases created.
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, existsSync } from 'node:fs';
import path from 'node:path';
import { startFake, quick, soon } from './fake.mjs';
import { newForm, createRoutes } from './createpage.mjs';

const forms = {}; let f, seq = 500;
before(async () => { f = await startFake(createRoutes(forms)); });
after(async () => { await f?.close(); });

const caseData = (plate, o = {}) => ({
  insCOID: '10', acc: { date: '01/12/2026', time: '10:30', impact: 'front' },
  client: { isCompany: false, name: 'CLAIMANT ONE', nric: '800101015555', phone: '012-3456789' },
  veh: { chassis: 'CH123456', make: 'PERODUA', modelValue: 'M1' }, workshopKeyword: 'SINAR', workshopMatch: 'SINAR-GEMILANG',
  atfault: { policy: 'POL1', from: '01/01/2026', to: '31/12/2026', ownerNric: '700101015555', ownerName: 'OWNER ONE', plate: 'WAA1111' }, ...o,
});
// plates: one or two; `form` = what the fake page does; mode 'submit' | 'dry' | 'go' (`want(names)` = {PLATE: workshop COID}); `data` may be a function of the plate's index
async function run(form = {}, { plates = 1, mode = 'submit', worker = false, data = {}, want = () => ({}), env = {}, named = worker } = {}) {   // named: BATCH_DIR is given
  const sid = 's' + (++seq), names = Array.from({ length: plates }, (_, i) => 'TST' + seq + String.fromCharCode(65 + i));
  const batch = path.join(f.dir, 'batch_' + seq); mkdirSync(batch);
  const q = forms[sid] = newForm({ ...form });
  q.markAtPost = [];   // was create_next_<PLATE> there when each POST arrived (the mark must come before Next)
  q.onPost = (_q, d) => { q.markAtPost.push(names.map((n) => existsSync(path.join(batch, 'create_next_' + n)))); };
  const sess = f.file(`S_${sid}.txt`, 'sid=' + sid);
  const js = f.file(`C_${sid}.json`, Object.fromEntries(names.map((n, i) => [n, caseData(n, typeof data === 'function' ? data(i) : data)])));
  const r = await f.run('createpar2_sinar.mjs', [names.join(','), sess, js, ...(mode === 'submit' ? ['submit'] : mode === 'go' ? ['go', JSON.stringify(want(names))] : [])], { ...(worker ? { MRM_WORKER: '1' } : {}), ...(named ? { BATCH_DIR: batch } : {}), ...env });
  const lines = r.out.split('\n').filter(Boolean);
  const line = (n) => lines.find((l) => (l.startsWith(n + ':') || l.startsWith(n + ' ')) && !l.includes(': WAIT ceiling '));   // phase_a.py skips those lines too
  return { ...r, q, sid, names, plate: names[0], lines, line, batch, note: `\n${r.out}${r.err}\nposts ${q.posts.length} confirms ${q.confirms.length} made ${q.made.length}` };
}
const one = (r) => { assert.equal(r.q.made.length, 1, 'cases made: ' + r.q.made.length + r.note); assert.equal(r.q.posts.length + r.q.confirms.length, r.q.answer === 'dup' ? 2 : 1, 'POSTs' + r.note); };
// what the accepted create must carry
function sent(r, p = r.q.posts[0]) {
  for (const [k, v] of Object.entries({ sleREGNO: r.plate, ddlbInsurer: '10', ddlbINSCOID: '1002', ddlbCLAIMTYPE: 'TP', ddlbMan: '31', ddlbModel: 'M1', ddlbREPCOID: '29709', sleCHANO: 'CH123456',
    sleCLMID1: '800101-01-5555', sleInm: 'OWNER ONE', sleIID1: '700101-01-5555', sleTPREGNO: 'WAA1111', sleINITIALEST_DD: '2', ddlbPOLCOVER: 'CO', sleACCTIME: '10' }))
    assert.equal(p?.[k], v, `${k} posted as "${p?.[k]}"` + r.note);
}

describe('createpar2', { concurrency: 8 }, () => {
  test('normal case: one case, same result line as today, and it is fast', async () => {
    const r = await run();
    one(r); sent(r);
    assert.match(r.line(r.plate), new RegExp(`^${r.plate}: branch=1 time=1 ws=clicked rep=29709 3ins=SKIP model=1 set=11111 mgr=1 adj=1 => dsp_clmheader caseid=${r.q.made[0]} extid=1$`), r.note);
    assert.equal(r.q.saves.length, 1, 'adjuster saved once' + r.note);
    assert.deepEqual([r.q.saves[0].ddlbMGRNAME, r.q.saves[0].ddlbADJNAME], ['902', '912'], 'the plain names, not the (ALT) ones' + r.note);
    console.log(`# createpar2 normal case: ${r.seconds.toFixed(1)} s (today about 28 s of fixed waits)`);
    quick(r, 12, r.note);
  });
  test('dry run (no submit): FILL line with rep and v=next2, nothing sent, and it is fast', async () => {
    const r = await run({}, { mode: 'dry' });
    assert.equal(r.q.posts.length + r.q.made.length, 0, 'a dry run sent the form' + r.note);
    const l = r.line(r.plate); assert.match(l, new RegExp(`^${r.plate} FILL v=next2 branch=1 time=1 ws=clicked rep=29709 3ins=SKIP model=1 set=11111 \\{`), r.note);
    assert.match(l, /"man":"31","model":"M1"/, r.note);
    quick(r, 10, r.note);
  });
  test('website worker: the create_next mark is there before the first POST; success prints no MSG', async () => {
    const r = await run({}, { worker: true });
    one(r); sent(r);
    assert.deepEqual(r.q.markAtPost[0], [true], 'Next was pressed before the mark was written' + r.note);
    assert.ok(!/MSG=/.test(r.line(r.plate)), r.note);
  });
  test('an Adjuster Merimen does not have (adj=0): the case is made, and its line still says both numbers (its worklist never shows it)', async () => {
    const r = await run({}, { worker: true, env: { ADJ: 'NOBODY OF THIS NAME' } });
    one(r); assert.match(r.line(r.plate), new RegExp(`mgr=1 adj=0 => dsp_clmheader caseid=${r.q.made[0]} extid=1$`), r.note);
    assert.deepEqual([r.q.saves.length, r.q.saves[0].ddlbMGRNAME, r.q.saves[0].ddlbADJNAME], [1, '902', ''], r.note);
  });
  test('Manager / Adjuster lists that come after 12 s are waited for; lists that never come: the case is made and the line says ?, not 0', async () => {
    const [late, never] = await Promise.all([run({ names: 12000 }), run({ names: 600000 })]);
    one(late); assert.match(late.line(late.plate), / mgr=1 adj=1 => dsp_clmheader caseid=\d+ extid=1$/, late.note); assert.equal(late.q.saves[0].ddlbADJNAME, '912', late.note);
    one(never); assert.match(never.line(never.plate), new RegExp(` mgr=\\? adj=\\? => dsp_clmheader caseid=${never.q.made[0]} extid=1$`), never.note);
  });
  test('slow pages (every answer 3 s late): still one correct case', async () => {
    const r = await run({ lat: 3000, init: 2500, branch: 3000, model: 3000, dam: 3000, pop: 3000, search: 3000, wsFill: 3000, next: 3000, names: 3000, save: 3000 });
    one(r); sent(r);
    assert.equal(r.q.posts[0].ddlbDAMTYPE, 'C', 'Damage Type' + r.note);
    assert.match(r.q.posts[0].mleLossDesc, /^COLLISION- HEAD TO ON \(INSURED HIT TP\)$/, r.note);
    assert.match(r.line(r.plate), /mgr=1 adj=1 => dsp_clmheader caseid=\d+ extid=1$/, r.note);
    assert.equal(r.q.saves.length, 1, r.note);
  });
  test('lists that fill late (branch 4 s, damage 4 s, model 4 s): the right choice in each', async () => {
    const r = await run({ branch: 4000, dam: 4000, model: 4000 });
    one(r); sent(r); assert.equal(r.q.posts[0].ddlbDAMTYPE, 'C', r.note);
  });
  test('workshop search and fill late (3.5 s each): the chosen workshop is in the form', async () => {
    const r = await run({ search: 3500, wsFill: 3500, reload: true });
    one(r); sent(r);
    assert.match(r.line(r.plate), /ws=clicked rep=29709 /, r.note);
  });
  test('a branch list that comes a second time after the choice: the branch is still the right one at Next', async () => {
    const r = await run({ twice: 1200 });
    one(r); sent(r);
  });
  test('make list answers late and the first model list is not the last: model is the one asked for', async () => {
    const r = await run({ model: 2500 }, { data: { veh: { chassis: 'CH123456', make: 'PERODUA', modelValue: 'M2' } } });
    one(r); assert.equal(r.q.posts[0].ddlbModel, 'M2', r.note);
  });
  test('Merimen refuses the form: reported as today (MSG, dsp_clmreg, caseid=?), no case, no second POST', async () => {
    const r = await run({ answer: 'msg', msg: 'Policy number is invalid.' }, { worker: true });
    assert.equal(r.q.made.length, 0, r.note); assert.equal(r.q.posts.length, 1, 'the refused form was sent again' + r.note);
    const l = r.line(r.plate); assert.match(l, /MSG=\["Policy number is invalid\."\] => dsp_clmreg caseid=\?$/, r.note);
    assert.ok(!/DUPCONFIRM/.test(l), r.note);
  });
  test('Merimen refuses slowly (6 s): same line, still one POST', async () => {
    const r = await run({ answer: 'msg', next: 6000 }, { worker: true });
    assert.equal(r.q.made.length, 0, r.note); assert.equal(r.q.posts.length, 1, r.note);
    assert.match(r.line(r.plate), /MSG=\["Policy number is invalid\."\] => dsp_clmreg caseid=\?$/, r.note);
  });
  test('an error page (500) is reported with caseid=? and nothing is repeated', async () => {
    const r = await run({ answer: '500' }, { worker: true });
    assert.equal(r.q.posts.length, 1, r.note); assert.match(r.line(r.plate), /=> act_clmreg caseid=\?/, r.note);
  });
  test('duplicate warning page: DUPCONFIRM, Next (Enter Details) pressed once, one case', async () => {
    const r = await run({ answer: 'dup' });
    assert.equal(r.q.posts.length, 1, r.note); assert.equal(r.q.confirms.length, 1, 'the confirmation was not sent exactly once' + r.note); assert.equal(r.q.made.length, 1, r.note);
    assert.match(r.line(r.plate), /DUPCONFIRM.* => dsp_clmheader caseid=\d+ extid=1$/, r.note);
  });
  test('duplicate warning and a slow confirmation (5 s): still one confirmation', async () => {
    const r = await run({ answer: 'dup', confirm: 5000 });
    assert.equal(r.q.confirms.length, 1, r.note); assert.equal(r.q.made.length, 1, r.note);
  });
  test('a box with OK that stays on screen while a slow POST (6 s) runs: the OK is pressed once, one case', async () => {
    const r = await run({ okBefore: 'Policy not found!', okStays: true, next: 6000 });
    one(r); assert.match(r.line(r.plate), /=> dsp_clmheader caseid=\d+ extid=1$/, r.note);
  });
  test('Next is a real button and Merimen answers slowly (6 s): the click is not repeated', async () => {
    const r = await run({ nextTag: 'input', next: 6000 });
    one(r);
  });
  test('Next is a real button and the page hangs 6 s after the click: not pressed again, and the case still gets its Manager / Adjuster', async () => {
    const r = await run({ nextTag: 'input', block: 6000 });
    one(r); assert.match(r.line(r.plate), new RegExp(`mgr=1 adj=1 => dsp_clmheader caseid=${r.q.made[0]} extid=1$`), r.note);
  });
  test('"Contacting ... for policy enquiries" (6 s) then a box with OK: waited out, one case', async () => {
    const r = await run({ enquiry: 6000, okBefore: 'Policy not found!' });
    one(r); assert.match(r.line(r.plate), /=> dsp_clmheader caseid=\d+ extid=1$/, r.note);
  });
  test('an OK page between the POST and the Manager page: OK pressed, one case, case number found', async () => {
    const r = await run({ answer: 'okAfter' });
    one(r); assert.match(r.line(r.plate), new RegExp(`mgr=1 adj=1 => dsp_clmheader caseid=${r.q.made[0]} extid=1$`), r.note);
  });
  test('a page in between that moves on by itself (2.5 s): waited for, Manager / Adjuster saved, case number found', async () => {
    const r = await run({ answer: 'between' });
    one(r); assert.match(r.line(r.plate), new RegExp(`mgr=1 adj=1 => dsp_clmheader caseid=${r.q.made[0]} extid=1$`), r.note);
  });
  test('the case number only in a link of the page: caseid is still read', async () => {
    const r = await run({ idIn: 'body', save: 1500 });
    one(r); assert.match(r.line(r.plate), new RegExp(`caseid=${r.q.made[0]} extid=1$`), r.note);
  });
  test('Manager / Adjuster lists that fill late (3 s): the plain names are saved, once', async () => {
    const r = await run({ names: 3000 });
    one(r); assert.equal(r.q.saves.length, 1, r.note); assert.deepEqual([r.q.saves[0].ddlbMGRNAME, r.q.saves[0].ddlbADJNAME], ['902', '912'], r.note);
  });
  test('two plates at once: both made, each line has its own case number (today\'s behaviour)', async () => {
    const r = await run({}, { plates: 2 });
    assert.equal(r.q.made.length, 2, r.note); assert.equal(r.q.posts.length, 2, r.note);
    const ids = r.names.map((n) => (r.line(n)?.match(/caseid=(\d+) extid=1$/) || [])[1]);
    assert.ok(ids.every(Boolean) && ids[0] !== ids[1], 'case numbers ' + ids + r.note);
    assert.deepEqual(new Set(r.q.posts.map((p) => p.sleREGNO)), new Set(r.names), r.note);
  });

  test('the workshop choice asks the damage list again (1.5 s): Damage Type is still Collision at Next', async () => {
    const r = await run({ dam: 300, damWs: 1500 });
    one(r); sent(r); assert.equal(r.q.posts[0].ddlbDAMTYPE, 'C', 'Damage Type' + r.note);
  });
  test('two messages in a row in the same box (Zurich): both are answered, one case', async () => {
    const r = await run({ okBefore: 'Policy not found!', okThen: 'Vehicle is charged 14 pts' });
    one(r); assert.match(r.line(r.plate), /=> dsp_clmheader caseid=\d+ extid=1$/, r.note);
  });
  test('two messages in one box that never goes away (its OK stays on the screen): both are answered, one case', async () => {
    const r = await run({ okBefore: 'Policy not found!', okThen: 'Vehicle is charged 14 pts', okGap: 0 });
    one(r); assert.match(r.line(r.plate), /=> dsp_clmheader caseid=\d+ extid=1$/, r.note);
  });
  test('the box only says "please wait" after its OK, and the form goes out later: the OK is not pressed again', async () => {
    const r = await run({ okBefore: 'Policy not found!', okBusy: 'Please wait for a moment ...' });
    one(r); assert.match(r.line(r.plate), /=> dsp_clmheader caseid=\d+ extid=1$/, r.note);
  });
  // The workshop Lookup. `rep=` empty in the FILL line = it answered and has no such workshop: only then is the firm's user asked for another
  // name (phase_a.py). A Lookup that did not answer is an ERR line without a FILL line: nobody's name is wrong.
  const dry = (o, more = {}) => run(o, { mode: 'dry', worker: true, ...more });
  test('Lookup: it has no such workshop: FILL with ws=no and an empty rep=, no ERR', async () => {
    const r = await dry({}, { data: { workshopKeyword: 'NOSUCH', workshopMatch: 'NOSUCH' } });
    assert.match(r.line(r.plate), new RegExp(`^${r.plate} FILL v=next2 .*ws_rows=\\[\\] ws=no rep= `), r.note); assert.doesNotMatch(r.out, /: ERR /, r.note);
  });
  for (const [what, o, why] of [
    ['its window never opens', { noPopup: true }, 'its window did not open'],
    ['its window comes later than every wait', { pop: 24000 }, 'its window did not open'],
    ['its Search answers later than every wait', { search: 40000 }, 'still loading'],
    ['its Search gets a server error', { searchBad: '500' }, 'its Search failed'],
    ['its Search brings an error page', { searchBad: 'page', reload: true }, 'its Search failed'],
    ['the row is pressed, the form never gets the workshop', { wsFill: 60000 }, 'its row was pressed, the form got no workshop'],
  ]) test(`Lookup: ${what}: ERR, no FILL line, nothing is sent`, async () => {
    const r = await dry(o);
    assert.equal(r.line(r.plate), `${r.plate}: ERR the workshop Lookup did not answer (${why})`, r.note); assert.doesNotMatch(r.out, / FILL /, r.note); assert.equal(r.q.posts.length, 0, r.note);
    // a window still waiting for its answer holds every script that starts in the same Chrome: it is closed, never left behind
    if (o.pop) assert.ok(f.log.find((l) => l.url.includes('dsp_workshop&sid=' + r.sid)).cut, 'the unanswered window was left open' + r.note);
  });
  for (const [what, o] of [['a window after 9 s and a Search that takes 12 s', { pop: 9000, search: 12000 }], ['a Search that is a new page and takes 22 s', { search: 22000, reload: true }]])
    test(`Lookup: ${what} still give the workshop`, async () => {
      const r = await dry(o); assert.match(r.line(r.plate), / FILL v=next2 .*ws=clicked rep=29709 /, r.note);
    });
  test('Lookup: the first Search fails, the second is answered: that answer counts, a workshop as well as "no such workshop"', async () => {
    const o = { searchBad: '500', bads: 1 };
    let r = await dry(o); assert.match(r.line(r.plate), / FILL v=next2 .*ws_retry=1 ws=clicked rep=29709 /, r.note);
    r = await dry(o, { data: { workshopKeyword: 'NOSUCH', workshopMatch: 'NOSUCH' } }); assert.match(r.line(r.plate), / FILL v=next2 .*ws=no rep= /, r.note);
  });
  test('the login page instead of the form, or in the Lookup window: LOGGEDOUT in the dry run and in the submit run too', async () => {
    for (const [o, mode, want] of [[{ login: true }, 'dry', ': ERR LOGGEDOUT'], [{ popLogin: true }, 'dry', ': ERR LOGGEDOUT'], [{ searchBad: 'login', reload: true }, 'dry', ': ERR LOGGEDOUT'], [{ login: true }, 'submit', ': ERR LOGGEDOUT, Next not pressed']]) {
      const r = await run(o, { mode, worker: true }); assert.equal(r.line(r.plate), r.plate + want, r.note); assert.equal(r.q.posts.length, 0, r.note);
    }
  });
  test('an error page instead of the form: said as that, nothing sent (submit run: it may be sent again at once)', async () => {
    for (const [mode, want] of [['dry', ': ERR the create form did not load'], ['submit', ': ERR the create form did not load, Next not pressed'], ['go', ': NOTSENT the create form did not load']]) {
      const r = await run({ noForm: true }, { mode, worker: mode !== 'go' }); assert.equal(r.line(r.plate), r.plate + want, r.note);
    }
  });
  test('website worker: no page comes back after Next: MSG=[] (not an answer), the hints of the form stand in HINT', async () => {
    const r = await run({ answer: 'none' }, { worker: true });
    assert.equal(r.q.posts.length, 1, r.note); assert.match(r.line(r.plate), /MSG=\[\] => dsp_clmreg caseid=\?/, r.note);
  });

  // ---- "go" (Mac, phase_a.py step 3): one run fills every form, compares every workshop and sends them. A plate ends with `=> …`, `: ERR …`
  // (its form went out) or `: NOTSENT …` (nothing of it was sent, so it may be tried again); `<PLATE> SENDING` stands before its press of Next.
  const res = (r, n) => r.lines.find((l) => l.startsWith(n + ': ') && !l.startsWith(n + ': WAIT ')) || '';
  const all = (id) => (names) => Object.fromEntries(names.map((p) => [p, id]));
  test('go, two plates: filled, checked and sent in one run, each form once', async () => {
    const r = await run({}, { plates: 2, mode: 'go', want: all('29709') });
    assert.equal(r.q.posts.length, 2, r.note); assert.equal(r.q.made.length, 2, r.note); assert.equal(r.q.loads.length, 2, 'the form is opened once per plate' + r.note);
    assert.deepEqual(new Set(r.q.posts.map((p) => p.sleREGNO)), new Set(r.names), r.note);
    for (const n of r.names) {
      assert.match(res(r, n), /=> dsp_clmheader caseid=\d+ extid=1$/, r.note);
      const at = (x) => r.lines.findIndex((l) => l.startsWith(x)); assert.ok(at(n + ' FILL v=next2 ') >= 0 && at(n + ' FILL') < at(n + ' SENDING') && at(n + ' SENDING') < at(n + ': branch='), 'FILL, SENDING, result in this order' + r.note);
    }
  });
  test('go with a batch folder (the Mac): the create_next mark is there before the POST, and only for a plate that is sent', async () => {
    const r = await run({}, { plates: 2, mode: 'go', want: all('29709'), named: true });
    assert.equal(r.q.posts.length, 2, r.note); assert.deepEqual(r.names.map((n) => existsSync(path.join(r.batch, 'create_next_' + n))), [true, true], r.note);
    r.q.posts.forEach((p, i) => assert.ok(r.q.markAtPost[i][r.names.indexOf(p.sleREGNO)], 'Next was pressed before the mark was written' + r.note));
    const no = await run({}, { plates: 2, mode: 'go', named: true, want: (n) => ({ [n[0]]: '29709', [n[1]]: '72619' }) });
    assert.deepEqual(no.names.map((n) => existsSync(path.join(no.batch, 'create_next_' + n))), [false, false], no.note);
  });
  test('go: one plate has another workshop than asked for: nothing is sent for any plate', async () => {
    const r = await run({}, { plates: 2, mode: 'go', want: (n) => ({ [n[0]]: '29709', [n[1]]: '72619' }) });
    assert.equal(r.q.posts.length, 0, r.note);
    for (const n of r.names) assert.match(res(r, n), new RegExp(`: NOTSENT workshop not matched: ${r.names[1]} rep=29709$`), r.note);
  });
  test('go: no workshop chosen at all stops every plate too, asked for or not', async () => {
    const r = await run({}, { plates: 2, mode: 'go', data: (i) => (i ? { workshopKeyword: 'NOSUCH', workshopMatch: 'NOSUCH' } : {}) });
    assert.equal(r.q.posts.length, 0, r.note);
    for (const n of r.names) assert.match(res(r, n), new RegExp(`: NOTSENT workshop not matched: ${r.names[1]} rep=$`), r.note);
  });
  test('go: a plate that cannot be filled is left out, the other one is made', async () => {
    const r = await run({}, { plates: 2, mode: 'go', want: all('29709'), data: (i) => (i ? { acc: null } : {}) });
    assert.equal(r.q.made.length, 1, r.note); assert.match(res(r, r.names[1]), /: NOTSENT /, r.note); assert.match(res(r, r.names[0]), /caseid=\d+ extid=1$/, r.note);
    assert.ok(!r.lines.includes(r.names[1] + ' SENDING'), r.note);
  });
  test('go: a slow plate holds the others before Next (its workshop may still be the wrong one)', async () => {
    const r = await run({ slow: { 32: 2500 } }, { plates: 2, mode: 'go', want: (n) => ({ [n[0]]: '29709', [n[1]]: '72619' }), data: (i) => (i ? { veh: { chassis: 'CH2', make: 'PROTON', modelValue: 'P1' } } : {}) });
    assert.equal(r.q.posts.length, 0, 'the fast plate was sent before the slow one was checked' + r.note);
  });
  test('go: the login page instead of the form: NOTSENT LOGGEDOUT, nothing sent', async () => {
    const r = await run({ login: true }, { mode: 'go' });
    assert.equal(r.q.posts.length, 0, r.note); assert.match(res(r, r.plate), /: NOTSENT LOGGEDOUT$/, r.note); soon(r, 4, r.note);
  });
  // the fixed hints of the form ("must have Handling Insurer indicated") read as Merimen's answer would make phase_a.py send the form again: a second case
  test('go: no page comes back after Next: the form\'s own hints are no refusal (MSG=[]), a case may exist', async () => {
    const r = await run({ answer: 'none' }, { mode: 'go', want: all('29709') });
    assert.equal(r.q.made.length, 1, r.note); assert.equal(r.q.posts.length, 1, r.note);
    assert.match(res(r, r.plate), /MSG=\[\] HINT=\["[^\]]*must have Handling Insurer indicated.* => dsp_clmreg caseid=\?/, r.note);
  });
  test('go: Next did not send the form at all: the hints stay the reason, so it may be sent again', async () => {
    const r = await run({ mute: true }, { mode: 'go', want: all('29709') });
    assert.equal(r.q.posts.length, 0, r.note); assert.match(res(r, r.plate), /MSG=\["[^\]]*must have Handling Insurer indicated.* => dsp_clmreg caseid=\?/, r.note);
  });
  test('go: refused with a page (the form again): the hint on it is the answer, as before', async () => {
    const r = await run({ answer: 'msg', msg: 'Please check the insurer.' }, { mode: 'go', want: all('29709') });
    assert.equal(r.q.made.length, 0, r.note); assert.match(res(r, r.plate), /MSG=\[[^\]]*must have Handling Insurer indicated[^\]]*\] => dsp_clmreg caseid=\?/, r.note);
  });
  test('go: an error after the form went out is an ERR (a case may exist), never NOTSENT', async () => {
    const r = await run({ broken: true }, { mode: 'go', want: all('29709') });
    assert.equal(r.q.posts.length, 1, r.note); assert.ok(r.lines.includes(r.plate + ' SENDING'), r.note); assert.doesNotMatch(r.out, /NOTSENT/, r.note); assert.match(res(r, r.plate), /: ERR /, r.note);
  });
});
