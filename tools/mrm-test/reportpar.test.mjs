// reportpar.mjs (save mode) against the fake Adjuster Report page:  node --test tools/mrm-test/reportpar.test.mjs
// Wanted (speed job 2026-12-22): the first save is not refused for a loss description that was never selected (the list comes late:
// wait for it and check the choice); every pick that depends on another (collision type, loss description, city) waits for its list;
// the save loop, the URL check and the output lines keep their form. phase_a.py parses "<PLATE>: ..." lines and "   [n] ..." lines.
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { startFake, quick } from './fake.mjs';
import { newRepCase, repRoutes } from './reportpage.mjs';

const cases = {}; let f, seq = 300;
before(async () => { f = await startFake(repRoutes(cases)); });
after(async () => { await f?.close(); });

const person = (n) => ({ name: n, nric: '800101015555', idType: 'NRIC', dob: '01/01/1980', gender: 'Male', addr: '1 JALAN TEST', postcode: '40000', phone: '0123456789', state: 'Selangor', city: 'Klang', exp: '10' });
const REP = {
  adjFile: 'EXT/1/TP', inspectAt: 'WORKSHOP A', reserve: '1500', police: 'KL/123/26', policeDate: '01/12/2026', policeTimeBand: '10', policeStation: 'IPD TEST',
  damType: 'Collision', collType: 'Private', lossDescCat: 'Hit from side', impact: 'right-side', accPlace: 'JALAN TEST', TL: 'No', isCompanyInsured: false,
  insured: person('INSURED ONE'), insDriver: person('DRIVER ONE'), claimant: { ...person('CLAIMANT ONE'), isCompany: false }, clmDriver: person('CLMDRV ONE'),
  veh: { body: 'Sedan', odo: '12000', cc: '1500', manYear: '2018', eng: 'ENG123', jpjLogbook: 'LB1', jpjReg: 'REG1', colour: 'White' },
  lossPostcode: '40000', lossState: 'Selangor', lossCity: 'Klang',
};
async function run(o = {}, mode = 'save', rep = REP, env = {}) {
  const id = String(++seq), plate = 'TST' + id;
  cases[id] = newRepCase(o);
  const rf = f.file(`R_${id}.json`, { [plate]: { ...rep, cid: id, extid: '1' } });
  const r = await f.run('reportpar.mjs', [plate, 'sess.txt', rf, ...(mode ? [mode] : [])], env);
  return { ...r, plate, c: cases[id], lines: r.out.split('\n'), note: `\n${r.out}${r.err}\nposts ${JSON.stringify(cases[id].posts.map((p) => ({ ok: p.ok, LD: p.ddlbLossDesc, ICity: p.ddlbICity, ODO: p.sleODO })))}` };
}
// what the accepted save must carry: nothing empty that today's script (with enough waiting) fills
function assertSaved(r) {
  const s = r.c.saved; assert.ok(s, 'no accepted save' + r.note);
  const want = { sleFILENO: REP.adjFile, sleRESERVE: '1500', slePoliceRef: 'KL/123/26', mleINSPECTAT: 'WORKSHOP A', sleInm: 'INSURED ONE', sleIID1: '800101-01-5555', sleODO: '12000', sleENGNO: 'ENG123',
    ddlbMGRNAME: 'VINCENT KANG', ddlbADJNAME: 'Terrence Chia', ddlbFault: 'Third Party', ddlbDAMTYPE: 'Collision', ddlbCollType: 'Private', ddlbLossDesc: 'Hit from side', mleLossDesc: 'Hit from side',
    ddlbLocClaim: 'City Road', ddlbCOLORID: 'White', ddlbIState: 'Selangor', ddlbICity: 'Klang', ddlbDState: 'Selangor', ddlbDCity: 'Klang', ddlbCLMState: 'Selangor', ddlbCLMCity: 'Klang', ddlbCMDState: 'Selangor', ddlbCMDCity: 'Klang', ddlbLossState: 'Selangor', ddlbLOSSCITY: 'Klang',
    sleIPostCode: '40000', sleDPostCode: '40000', sleCLMPostCode: '40000', sleCMDPostCode: '40000', sleAPcode: '40000', sleAccPlace: 'JALAN TEST', rdInsuredGstReg: '0' };
  for (const [k, v] of Object.entries(want)) assert.equal(s[k], v, `${k} posted as "${s[k]}"` + r.note);
}
const OK = (r) => assert.equal(r.lines[0], `${r.plate}: dsp_selection ✅`, r.note);
const OK2 = (r) => assert.ok(r.lines.includes(`${r.plate}: dsp_selection ✅`), r.note);   // after a WAIT TIMEOUT line

describe('reportpar', { concurrency: 8 }, () => {
  test('normal case: one save accepted at once, all values in, lines as today, and it is fast', async () => {
    const r = await run();
    OK(r); assertSaved(r);
    assert.equal(r.c.posts.length, 1, r.note);
    assert.ok(r.lines.includes(`${r.plate}: names mgr=1 adj=1`), r.note);
    console.log(`# reportpar normal case: ${r.seconds.toFixed(1)} s (today 16.7 s of fixed waits)`);
    quick(r, 9, r.note);
  });
  test('the page script ready late (it clears the boxes and fills Manager / Adjuster): nothing typed before it is lost', async () => {
    const r = await run({ init: 2500 });
    OK(r); assertSaved(r); assert.equal(r.c.posts.length, 1, r.note);
    assert.ok(r.lines.includes(`${r.plate}: names mgr=1 adj=1`), r.note);
  });
  test('Manager / Adjuster lists that come after 8 s: waited for, both are the ones asked for', async () => {
    const r = await run({ init: 8000, people: 1 });
    OK(r); assertSaved(r); assert.equal(r.c.posts.length, 1, r.note);
    assert.ok(r.lines.includes(`${r.plate}: names mgr=1 adj=1`), r.note);
  });
  test('lists that never fill: said as not known (?), never as a name the list does not have, and nobody else is picked', async () => {
    const r = await run({ noLists: 1, people: 1 });
    assert.equal(r.lines[0].replace(/^.*WAIT TIMEOUT.*$/, ''), '', r.note);
    assert.ok(r.lines.includes(`${r.plate}: dsp_estmain ⛔`), r.note);
    assert.ok(r.lines.some((l) => l.startsWith(`${r.plate}: names mgr=? adj=?`)), r.note);
    assert.equal(r.c.saves, 0, r.note);
  });
  test('a name the list does not have: said as 0, and the first person of the list is never saved for it', async () => {
    const r = await run({ people: 1 }, 'save', REP, { MGR: 'Nobody Known', MRM_WORKER: '1' });
    assert.ok(r.lines.some((l) => l.startsWith(`${r.plate}: names mgr=0 adj=1`)), r.note);
    assert.ok(r.c.posts.length && r.c.posts.every((p) => p.ddlbMGRNAME === '' && p.ddlbADJNAME === 'Terrence Chia'), r.note + JSON.stringify(r.c.posts.map((p) => p.ddlbMGRNAME)));
    assert.equal(r.c.saves, 0, r.note); assert.ok(!/GUESSED/.test(r.out), r.note);
  });
  test('an error page instead of the form: an ERR line at once, no names line', async () => {
    const r = await run({ broken: 1 });
    assert.ok(r.lines.some((l) => l.startsWith(`${r.plate}: ERR the report page did not load`)), r.note);
    assert.ok(!/names mgr/.test(r.out), r.note); quick(r, 10, r.note);
  });
  test('loss description list that comes late: selected as asked, first save accepted (b19: refused, wrong value filled)', async () => {
    const r = await run({ collLate: 1000, lossLate: 1500 });
    OK(r); assertSaved(r);
    assert.equal(r.c.posts.length, 1, 'the first save was refused or repeated' + r.note);
    assert.ok(!r.lines.some((l) => /^\s+\[\d+\] /.test(l)), 'a refusal round was printed' + r.note);
  });
  test('city lists that come late: every city is the one asked for, never empty or the first of the list', async () => {
    const r = await run({ cityLate: 900 });
    OK(r); assertSaved(r); assert.equal(r.c.posts.length, 1, r.note);
  });
  test('city lists later than the first wait: looked at again right before Save, every city is the one asked for', async () => {
    const r = await run({ cityLate: 5000 });
    OK2(r); assertSaved(r); assert.equal(r.c.posts.length, 1, r.note); assert.ok(!/GUESSED/.test(r.out), r.note);
  });
  test('a report filled before: its old city lists are refilled after the pick, the pick is made again before Save, the postcodes it empties too', async () => {
    const r = await run({ cityLate: 900, keep: 1 });
    OK(r); assertSaved(r); assert.equal(r.c.posts.length, 1, r.note);
  });
  test('a first save that does not stick (a box emptied): saved again, the round is printed as today', async () => {
    const r = await run({ bounce: 1 });
    OK(r); assertSaved(r);
    assert.equal(r.c.posts.length, 2, r.note);
    assert.ok(r.lines.some((l) => /^\s+\[0\] Save failed, a box was emptied\. -> \[\] put back: 1$/.test(l)), r.note);
  });
  // review 2026-12-23: a box that is neither red nor one of the ones above was saved empty (['sleODO', 'sleAccPlace']), or the report was given up ('sleAccPlace' alone)
  test('a refused save that empties any box: put back from the case and saved again, though no red box is left to fill', async () => {
    await Promise.all([['sleIPostCode'], ['ddlbMGRNAME'], ['sleRESERVE', 'ddlbICity'], ['sleAccPlace'], ['sleODO', 'sleAccPlace', 'ddlbLocClaim', 'rdInsuredGstReg'], ['ddlbIState', 'ddlbICity', 'sleIPostCode']].map(async (clear) => {
      const r = await run({ bounce: 1, clear });
      OK2(r); assertSaved(r);
      assert.equal(r.c.posts.length, 2, r.note);
      assert.ok(r.lines.some((l) => /^\s+\[0\] Save failed, a box was emptied\. -> \[\] put back: [1-9]$/.test(l)), r.note); assert.ok(!/GUESSED/.test(r.out), r.note);
    }));
  });
  test('a refused save that leaves nothing to mend: not sent again', async () => {
    const r = await run({ bounce: 99, clear: [] });
    assert.equal(r.lines[0], `${r.plate}: dsp_estmain ⛔`, r.note);
    assert.equal(r.c.posts.length, 1, r.note); assert.equal(r.c.saves, 0, r.note);
  });
  test('a save that never sticks: reported exactly as today (stays on the page, 7 rounds, the warning mark)', async () => {
    const r = await run({ bounce: 99, lat: 50 });
    assert.equal(r.lines[0], `${r.plate}: dsp_estmain ⛔`, r.note);
    assert.equal(r.lines.filter((l) => /^\s+\[\d\] /.test(l)).length, 7, r.note);
    assert.ok(r.lines.some((l) => /^\s+\[6\] /.test(l)), r.note);
    assert.ok(r.lines.some((l) => l.includes('PHONES:')) && r.lines.some((l) => l.includes('VIS:')), r.note);
    assert.equal(r.c.posts.length, 7, r.note); assert.equal(r.c.saves, 0, r.note);
    assert.ok(r.lines.includes(`${r.plate}: names mgr=1 adj=1`), r.note);
  });
  test('a colour nobody could read (owner 2026-12-22): the field stays as it is, everything else is saved, nothing is guessed', async () => {
    for (const colour of ['', 'Silver']) {
      const r = await run({ colour }, 'save', { ...REP, veh: { ...REP.veh, colour: '' } });
      OK(r); assert.equal(r.c.posts.length, 1, r.note);
      assert.equal(r.c.saved.ddlbCOLORID, colour, r.note); assert.equal(r.c.saved.sleODO, '12000', r.note);
      assert.ok(!/GUESSED/.test(r.out), r.note);
    }
  });
  test('dry run (no "save"): filled, nothing posted', async () => {
    const r = await run({}, '');
    assert.ok(r.lines.includes(`${r.plate}: filled (dry)`), r.note);
    assert.equal(r.c.posts.length, 0, r.note);
  });
});
