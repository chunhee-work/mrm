// A small fake Merimen for tests of the tools/mrm-bot scripts.   Run all: node --test --test-concurrency=3 tools/mrm-test/*.test.mjs
// It serves the pages a script opens from a local HTTPS server, in a PRIVATE headless browser (own port, own temporary profile) that
// Playwright opens for the test and closes with its own close(). Nothing here ends a browser process or knows the automation window. Every host name resolves to that local server, so a script under test can reach neither the real Merimen nor
// the automation Chrome. The scripts run unchanged: copied from tools/mrm-bot to a temp folder, with CDP pointing at the private browser.
import assert from 'node:assert/strict';
import https from 'node:https';
import net from 'node:net';
import path from 'node:path';
import { spawn, execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, writeFileSync, cpSync, symlinkSync, rmSync, existsSync } from 'node:fs';
import { tmpdir, homedir } from 'node:os';
import { createRequire } from 'node:module';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const { chromium } = createRequire(path.join(homedir(), 'mrm-bot', 'package.json'))('playwright-core');
export const BOT = path.join(HERE, '..', 'mrm-bot');
const SLEPT = pathToFileURL(path.join(HERE, 'slept.mjs')).href;
const SHELL = path.join(homedir(), 'Library/Caches/ms-playwright/chromium_headless_shell-1148/chrome-mac/headless_shell');
const BROWSER = process.env.FAKE_BROWSER || (existsSync(SHELL) ? SHELL : '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome');

// `r` = what run() gives back. It ended by itself, before its longest time: all waits of the script together are at most `most` seconds
export const soon = (r, most, note = '') => assert.ok(r.slept <= most, `${r.slept} s of waits, at most ${most} s expected (${r.seconds} s on the clock)${note}`);
// no fixed wait is back: no wait longer than half a second, and all waits together at most `most` seconds
export const quick = (r, most, note = '') => { assert.equal(r.fixed, 0, `${r.fixed} s of waits longer than half a second${note}`); soon(r, most, note); };
export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
export const esc = (s) => String(s ?? '').replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;');
export const fuse = (u) => (u.searchParams.get('fuseaction') || '').toLowerCase();
const freePort = () => new Promise((res, rej) => {
  const s = net.createServer(); s.on('error', rej);
  s.listen(0, '127.0.0.1', () => { const { port } = s.address(); s.close(() => res(port)); });
});

// routes: [{ match(url, method), handle({ url, method, body, headers }) -> html | { html, json, status, location, headers } }]
export async function startFake(routes) {
  const dir = mkdtempSync(path.join(tmpdir(), 'mrm-test-'));
  execFileSync('/usr/bin/openssl', ['req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', `${dir}/k.pem`, '-out', `${dir}/c.pem`,
    '-days', '2', '-subj', '/CN=www.merimen.com.my'], { stdio: 'ignore' });
  const log = [];
  const server = https.createServer({ key: readFileSync(`${dir}/k.pem`), cert: readFileSync(`${dir}/c.pem`) }, async (rq, rs) => {
    const url = new URL(rq.url, 'https://www.merimen.com.my');
    const chunks = []; for await (const c of rq) chunks.push(c);
    const body = Buffer.concat(chunks);
    const seen = { t: Date.now(), method: rq.method, url: url.pathname + url.search, bytes: body.length, cut: false };   // cut: the browser went away before its answer
    log.push(seen); rs.on('close', () => { seen.cut = !rs.writableFinished; });
    const route = routes.find((r) => r.match(url, rq.method));
    if (!route) { const icon = url.pathname === '/favicon.ico'; rs.writeHead(icon ? 204 : 404, { 'content-type': 'text/html' }); return rs.end(icon ? undefined : 'fake: no route'); }
    let o;
    try { o = await route.handle({ url, method: rq.method, body, headers: rq.headers }); } catch (e) { rs.writeHead(500); return rs.end(String(e.stack)); }
    if (typeof o === 'string') o = { html: o };
    if (o.location) { rs.writeHead(302, { location: o.location }); return rs.end(); }
    rs.writeHead(o.status || 200, { 'content-type': o.json !== undefined ? 'application/json' : 'text/html; charset=utf-8', 'cache-control': 'no-store', ...(o.headers || {}) });
    rs.end(o.json !== undefined ? JSON.stringify(o.json) : o.html);
  });
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  const web = server.address().port, port = await freePort();
  const browser = await chromium.launch({ executablePath: BROWSER, headless: true, args: [`--remote-debugging-port=${port}`, '--ignore-certificate-errors',
    '--disable-background-timer-throttling', '--disable-renderer-backgrounding', '--disable-backgrounding-occluded-windows',
    `--host-resolver-rules=MAP * 127.0.0.1:${web}`] });
  const cdp = `http://127.0.0.1:${port}`;
  let up = false;
  for (let i = 0; i < 100 && !up; i++) { await sleep(100); up = await fetch(`${cdp}/json/version`).then((r) => r.ok, () => false); }
  // the scripts, unchanged, in <temp home>/mrm-bot: whatever a script writes under ~ lands in the temp folder too
  const bot = path.join(dir, 'mrm-bot');
  cpSync(BOT, bot, { recursive: true, filter: (s) => !/node_modules/.test(s) });
  symlinkSync(path.join(homedir(), 'mrm-bot', 'node_modules'), path.join(bot, 'node_modules'));
  writeFileSync(path.join(bot, 'sess.txt'), 'sid=fake');

  // `seconds` = on the clock, longer on a busy machine. `slept` = what the script chose to wait, `fixed` = its waits longer than half a second
  // (slept.mjs): the speed tests judge by these two. `started` gets the child process: for a test that ends a script with a signal
  let runs = 0;
  const run = (script, args = [], env = {}, started = null) => new Promise((res) => {
    const t0 = Date.now(), sf = path.join(dir, `slept_${++runs}`);
    const p = spawn(process.execPath, ['--import', SLEPT, script, ...args.map(String)], { cwd: bot, env: { ...process.env, HOME: dir, CDP: cdp, SLEPT_FILE: sf, ...env } });
    started?.(p);
    let out = '', err = '';
    p.stdout.on('data', (d) => { out += d; }); p.stderr.on('data', (d) => { err += d; });
    p.on('close', (code) => {
      const line = out.split('\n').filter((x) => x.startsWith('RESULT ')).pop();
      let result = null; try { result = line ? JSON.parse(line.slice(7)) : null; } catch { /* no RESULT line */ }
      const [slept, fixed] = existsSync(sf) ? readFileSync(sf, 'utf8').split(' ').map((x) => x / 1000) : [NaN, NaN];   // NaN (ended by a signal) is under no limit
      res({ code, out, err, result, seconds: (Date.now() - t0) / 1000, slept, fixed });
    });
  });
  const file = (name, data) => { const f = path.join(bot, name); writeFileSync(f, typeof data === 'string' || Buffer.isBuffer(data) ? data : JSON.stringify(data)); return f; };
  const close = async () => {
    await browser.close();
    server.closeAllConnections?.(); server.close();
    for (let i = 0; i < 5; i++) { try { rmSync(dir, { recursive: true, force: true }); break; } catch { await sleep(300); } }
  };
  if (!up) { await close(); throw new Error('the private test browser did not start'); }
  return { cdp, dir, bot, log, run, file, close };
}
