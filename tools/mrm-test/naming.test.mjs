// The naming page's 完成 (tools/naming-desk/template.html): the press that marks a case done also tells Claude at once, through a comment
// (speed job 2026-12-22). The status row is written in every case: the 5-min check reads it when no comment can be sent.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { homedir } from 'node:os';
import path from 'node:path';
import { startFake, sleep } from './fake.mjs';

const { chromium } = createRequire(path.join(homedir(), 'mrm-bot', 'package.json'))('playwright-core');
const TPL = readFileSync(new URL('../naming-desk/template.html', import.meta.url), 'utf8');
const row = (n, name) => ({ n, name, alts: [], img: `${n}.jpg` });
const DATA = { meta: { QCL288: 'TOYOTA YARIS', WYA7008: 'HONDA CITY' }, rows: { QCL288: [row(1, 'Front Bumper')], WYA7008: [row(1, 'Rear Bumper')] } };
const HTML = '<!doctype html><html><head><meta charset="utf-8"></head><body>'
  + TPL.replace('__DATA__', () => JSON.stringify(DATA)).replace('__NAMES__', () => '["Front Bumper","Rear Bumper"]') + '</body></html>';

// what claude.ai gives the page; mode = what canSendToClaude says; "null" = no comments here; "reject" = the send is refused
const fakeClaude = (mode) => {
  const rows = {}, subs = {}, log = window.LOG = { sent: [], set: [] };
  const emit = (c) => (subs[c] || []).forEach((f) => f({ docs: Object.entries(rows[c] || {}).map(([id, v]) => ({ id, data: () => v })) }));
  const db = { collection: (c) => ({
    onSnapshot(f) { (subs[c] = subs[c] || []).push(f); setTimeout(() => emit(c), 0); return () => {}; },
    doc: (id) => ({
      async set(v) { log.set.push([c + '/' + id, v]); (rows[c] = rows[c] || {})[id] = v; emit(c); },
      async delete() { delete (rows[c] || {})[id]; emit(c); } }) }) };
  const comments = mode === 'null' ? null : {
    canSendToClaude: async () => (mode === 'reject' ? 'available' : mode),
    anchorFor: async (el) => ({ on: el.id }),
    async sendToClaude(t) { if (mode === 'reject') throw new Error('rate_limited'); log.sent.push(t); } };
  window.claude = { use: async (n) => ({ db, comments }[n] ?? null) };
};
async function open(mode, fn) {
  const f = await startFake([{ match: (u) => u.pathname === '/', handle: () => HTML }, { match: (u) => u.pathname.startsWith('/pics/'), handle: () => ({ json: {} }) }]);
  try {
    const page = await (await chromium.connectOverCDP(f.cdp)).contexts()[0].newPage(), errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    await page.addInitScript(fakeClaude, mode);
    await page.goto('https://naming.test/');
    await page.waitForFunction(() => !document.querySelector('#doneBtn').disabled); await sleep(200);
    await fn(page);
    assert.deepEqual(errors, []);
  } finally { await f.close(); }
}
const sent = (page) => page.evaluate(() => window.LOG.sent);
const status = (page) => page.evaluate(() => window.LOG.set.filter(([k]) => k.startsWith('status/case_')).map(([k, v]) => [k, v.done]));
const press = async (page) => { await page.click('#doneBtn'); await sleep(300); };

test('the second press on 完成 tells Claude once, with the plate', () => open('available', async (page) => {
  await press(page); assert.deepEqual(await sent(page), []);      // the first press only asks
  await press(page);
  const s = await sent(page);
  assert.equal(s.length, 1); assert.match(s[0].text, /完成 QCL288/); assert.deepEqual(s[0].anchor, { on: 'doneBtn' });
  assert.deepEqual(await status(page), [['status/case_QCL288', true]]);
}));
test('taking 完成 back tells nobody', () => open('available', async (page) => {
  for (let i = 0; i < 4; i++) await press(page);
  assert.equal((await sent(page)).length, 1);
  assert.deepEqual(await status(page), [['status/case_QCL288', true], ['status/case_QCL288', false]]);
}));
test('Enter Enter tells Claude once and goes to the next case', () => open('available', async (page) => {
  await page.keyboard.press('Enter'); await page.keyboard.press('Enter'); await sleep(500);
  const s = await sent(page); assert.equal(s.length, 1); assert.match(s[0].text, /完成 QCL288/);
  assert.match(await page.textContent('#tabs [aria-current="true"]'), /WYA7008/);
}));
for (const mode of ['null', 'no_session', 'reject']) test(`the status row is written when no comment goes out (${mode})`, () => open(mode, async (page) => {
  await press(page); await press(page);
  assert.deepEqual(await sent(page), []); assert.deepEqual(await status(page), [['status/case_QCL288', true]]);
}));
