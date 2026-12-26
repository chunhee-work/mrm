// closetabs.mjs: the window must outlive every script's own tab.   node --test tools/mrm-test/closetabs.test.mjs
// 2026-12-26 WYP5152, twice: the photo step cleaned up beside the Adjuster Report, kept the report's own tab, the report closed it ->
// no tab, no window, Merimen logged out.
import { test, before, after } from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import { homedir } from 'node:os';
import { createRequire } from 'node:module';
import { startFake } from './fake.mjs';
const { chromium } = createRequire(path.join(homedir(), 'mrm-bot', 'package.json'))('playwright-core');
let f, b, ctx;
before(async () => { f = await startFake([{ match: () => true, handle: () => '<p>Claims Home</p>' }]); b = await chromium.connectOverCDP(f.cdp); ctx = b.contexts()[0]; });
after(async () => { await b?.close().catch(() => {}); await f?.close(); });
const urls = () => ctx.pages().map((p) => p.url());
const open = async (n) => { const p = await ctx.newPage(); await p.goto('https://www.merimen.com.my/claims/index.cfm?n=' + n); return p; };

test('a script that closes the tab that was kept does not close the window', async () => {
  const mine = await open(1); await open(2);
  const r = await f.run('closetabs.mjs', []); assert.match(r.out, /kept/, r.err);
  assert.equal(urls().filter((u) => /merimen/.test(u)).length, 1, urls().join());
  await Promise.all(ctx.pages().filter((p) => /merimen/.test(p.url())).map((p) => p.close()));
  assert.equal(ctx.pages().length, 1, 'a blank tab holds the window open');
});

test('run again and again it stays one blank tab and one Merimen tab', async () => {
  for (let i = 0; i < 3; i++) { await open(i); await f.run('closetabs.mjs', []); }
  assert.equal(ctx.pages().length, 2, urls().join());
});
