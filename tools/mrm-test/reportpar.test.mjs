// reportpar.mjs (save mode) against the fake Adjuster Report page:  node --test tools/mrm-test/reportpar.test.mjs
// Wanted (speed job 2026-12-22): the first save is not refused for a loss description that was never selected (the list comes late:
// wait for it and check the choice); every pick that depends on another (collision type, loss description, city) waits for its list;
// the save loop, the URL check and the output lines keep their form. phase_a.py parses "<PLATE>: ..." lines and "   [n] ..." lines.
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { startFake } from './fake.mjs';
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
async function run(o = {}, mode = 'save', rep = {}) {
  const id = String(++seq), plate = 'TST' + id;
  cases[id] = newRepCase(o);
  const rf = f.file(`R_${id}.json`, { [plate]: { ...REP, ...rep, cid: id, extid: '1' } });
  const r = await f.run('reportpar.mjs', [plate, 'sess.txt', rf, ...(mode ? [mode] : [])]);
  return { ...r, plate, c: cases[id], lines: r.out.split('\n'), note: `\n${r.out}${r.err}\nposts ${JSON.stringify(cases[id].posts.map((p) => ({ ok: p.ok, LD: p.ddlbLossDesc, ICity: p.ddlbICity, ODO: p.sleODO })))}` };
}
// what the accepted save must carry: nothing empty that today's script (with enough waiting) fills
function assertSaved(r) {
  const s = r.c.saved; assert.ok(s, 'no accepted save' + r.note);
  const want = { sleFILENO: REP.adjFile, sleRESERVE: '1500', slePoliceRef: 'KL/123/26', mleINSPECTAT: 'WORKSHOP A', sleInm: 'INSURED ONE', sleIID1: '800101-01-5555', sleODO: '12000', sleENGNO: 'ENG123',
    ddlbMGRNAME: 'VINCENT KANG', ddlbADJNAME: 'Terrence Chia', ddlbFault: 'Third Party', ddlbDAMTYPE: 'Collision', ddlbCollType: 'Private', ddlbLossDesc: 'Hit from side', mleLossDesc: 'Hit from side',
    ddlbLocClaim: 'City Road', ddlbIState: 'Selangor', ddlbICity: 'Klang', ddlbDState: 'Selangor', ddlbDCity: 'Klang', ddlbCLMState: 'Selangor', ddlbCLMCity: 'Klang', ddlbCMDState: 'Selangor', ddlbCMDCity: 'Klang', ddlbLossState: 'Selangor', ddlbLOSSCITY: 'Klang' };
  for (const [k, v] of Object.entries(want)) assert.equal(s[k], v, `${k} posted as "${s[k]}"` + r.note);
}
const OK = (r) => assert.equal(r.lines[0], `${r.plate}: dsp_selection ✅`, r.note);

describe('reportpar', { concurrency: 8 }, () => {
  test('normal case: one save accepted at once, all values in, lines as today, and it is fast', async () => {
    const r = await run();
    OK(r); assertSaved(r);
    assert.equal(r.c.posts.length, 1, r.note);
    assert.ok(r.lines.includes(`${r.plate}: names mgr=1 adj=1`), r.note);
    console.log(`# reportpar normal case: ${r.seconds.toFixed(1)} s (today 16.7 s of fixed waits)`);
    assert.ok(r.seconds < 12, `took ${r.seconds} s` + r.note);
  });
  test('the page script ready late (it clears the boxes and fills Manager / Adjuster): nothing typed before it is lost', async () => {
    const r = await run({ init: 2500 });
    OK(r); assertSaved(r); assert.equal(r.c.posts.length, 1, r.note);
    assert.ok(r.lines.includes(`${r.plate}: names mgr=1 adj=1`), r.note);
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
  test('a report filled before: its old city lists are refilled after the pick, the pick is made again before Save', async () => {
    const r = await run({ cityLate: 900, keep: 1 });
    OK(r); assertSaved(r); assert.equal(r.c.posts.length, 1, r.note);
  });
  test('a first save that does not stick (a box emptied): saved again, the round is printed as today', async () => {
    const r = await run({ bounce: 1 });
    OK(r); assertSaved(r);
    assert.equal(r.c.posts.length, 2, r.note);
    assert.ok(r.lines.some((l) => /^\s+\[0\] Save failed, a box was emptied\. -> \["sleODO"\]$/.test(l)), r.note);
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
  test('the IPD code of the station is picked, never the first of the list; not known: left empty and said', async () => {
    const r = await run({}, 'save', { ipdCode: 'TRG05' });
    OK(r); assert.equal(r.c.saved.slePOLICEDCODE, 'TRG05', r.note);
    assert.ok(!r.lines.some((l) => l.includes('REPORT FIELD GUESSED')), r.note);
    const n = await run();
    OK(n); assert.equal(n.c.saved.slePOLICEDCODE, '', n.note);
    assert.ok(n.lines.some((l) => l.startsWith(`${n.plate} REPORT FIELD GUESSED: slePOLICEDCODE (left empty`)), n.note);
  });
  test('dry run (no "save"): filled, nothing posted', async () => {
    const r = await run({}, '');
    assert.ok(r.lines.includes(`${r.plate}: filled (dry)`), r.note);
    assert.equal(r.c.posts.length, 0, r.note);
  });
  // 2026-12-26: TBR2682 / BPL9459 / CBL3758: Etiqa says "Head to Rear Collision", the pink filler took the first line "Accdt @ Traffic Light Junction"
  for (const [asked, kept] of [['Collision- Head to Rear', 'Head to Rear Collision'], ['Collision- Head to Side', 'Head to Side Collision'], ['Collision- Chain Collision', 'Chain Collision'], ['Collision- Head on collision', 'Head On Collision']])
    test(`Etiqa's own words: "${asked}" -> "${kept}"`, async () => {
      const r = await run({ losses: ['Accdt @ Traffic Light Junction', 'Chain Collision', 'Head On Collision', 'Head to Rear Collision', 'Head to Side Collision'] }, 'save', { lossDescCat: asked });
      OK(r); assert.equal(r.c.saved.ddlbLossDesc, kept, r.note); assert.equal(r.c.saved.mleLossDesc, kept, r.note);
      assert.ok(!r.out.includes('CHECK BY HAND: cause of loss'), r.note);
    });
  test('the usual words still win on the usual list', async () => {
    const r = await run({ losses: ['Collision- Head to Rear (Insured Hit TP)', 'Collision- Head to Rear (TP Hit Insured)', 'Collision- Head to Side'] }, 'save', { lossDescCat: 'Collision- Head to Rear' });
    OK(r); assert.equal(r.c.saved.ddlbLossDesc, 'Collision- Head to Rear (Insured Hit TP)', r.note);
  });
  // TAV9292: a lorry on an insurer without "Commercial Vehicle" was saved as "Private Vehicle"
  test('Commercial Vehicle on a list that only has Lorry -> Lorry', async () => {
    const r = await run({ colls: ['Bus', 'Lorry', 'Private Vehicle'] }, 'save', { collType: 'Commercial Vehicle' });
    OK(r); assert.equal(r.c.saved.ddlbCollType, 'Lorry', r.note);
  });
  test('Commercial Vehicle where the list has it', async () => {
    const r = await run({ colls: ['Commercial Vehicle', 'Lorry', 'Private Vehicle'] }, 'save', { collType: 'Commercial Vehicle' });
    OK(r); assert.equal(r.c.saved.ddlbCollType, 'Commercial Vehicle', r.note);
  });
  test('a collision type the list does not have is said, never silent', async () => {
    const r = await run({ colls: ['Private Vehicle'] }, 'save', { collType: 'Motor Cycle' });
    assert.ok(r.out.includes('CHECK BY HAND: collision type'), r.note);
  });
  // setloss.mjs: only the collision type and the cause of loss of a saved report
  const loss = async (o, coll, want, mode = 'save') => {
    const id = String(++seq); cases[id] = newRepCase({ init: 100, colls: ['Lorry', 'Private Vehicle'], losses: ['Accdt @ Traffic Light Junction', 'Head to Side Collision'], ...o });
    const r = await f.run('setloss.mjs', [id, '1', 'sess.txt', coll, want, ...(mode ? [mode] : [])]); return { ...r, c: cases[id] };
  };
  test('setloss: a loss description the list lacks is never saved', async () => {
    const r = await loss({}, 'Lorry', 'Head to Moon'); assert.equal(r.c.posts.length, 0, r.out + r.err); assert.match(r.out, /RESULT STOP not saved: no such/);
  });
  test('setloss: without "save" nothing is posted', async () => {
    const r = await loss({}, 'Lorry', 'Head to Side Collision', ''); assert.equal(r.c.posts.length, 0); assert.match(r.out, /dry run/);
  });
});
