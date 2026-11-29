// 2026-11-14 stage 0 (user): can a cloud browser (Browserbase) log in to Merimen and run our scripts?
// Key lives in ~/.browserbase.env (BROWSERBASE_API_KEY=..., BROWSERBASE_PROJECT_ID=...), written by the user; never printed.
// node bb.mjs start   -> cloud Chrome (Singapore), opens Merimen login, prints the live-view link (the USER logs in there)
// node bb.mjs ip      -> which IP/country Merimen sees
// node bb.mjs check   -> logged in? saves ~/mrm-bot/session_cloud.txt (not printed)
// node bb.mjs stop    -> release the session
// Our scripts then run unchanged with CDP=$(node bb.mjs cdp)
import { chromium } from '/Users/chunhee/mrm-bot/node_modules/playwright-core/index.mjs';
import { readFileSync, writeFileSync, mkdirSync, chmodSync, existsSync } from 'fs';
const H = process.env.HOME, ST = H + '/mrm-bot/state/cloud', SF = ST + '/session.json';
const env = Object.fromEntries(readFileSync(H + '/.browserbase.env', 'utf8').split('\n').filter(l => l.includes('=')).map(l => { const i = l.indexOf('='); return [l.slice(0, i).trim(), l.slice(i + 1).trim().replace(/^["']|["']$/g, '')]; }));
const KEY = env.BROWSERBASE_API_KEY, PROJ = env.BROWSERBASE_PROJECT_ID;
const api = async (path, opt = {}) => { const r = await fetch('https://api.browserbase.com/v1' + path, { ...opt, headers: { 'X-BB-API-Key': KEY, 'Content-Type': 'application/json' } }); const t = await r.text(); if (!r.ok) throw new Error(r.status + ' ' + t.slice(0, 300)); return t ? JSON.parse(t) : {}; };
const cmd = process.argv[2];
const saved = () => JSON.parse(readFileSync(SF, 'utf8'));
if (cmd === 'start') {
  let s; const base = { ...(PROJ ? { projectId: PROJ } : {}), region: 'ap-southeast-1' };
  try { s = await api('/sessions', { method: 'POST', body: JSON.stringify({ ...base, keepAlive: true, timeout: 3600 }) }); }
  catch (e) { console.log('keepAlive refused (' + e.message.slice(0, 80) + '), trying plain'); s = await api('/sessions', { method: 'POST', body: JSON.stringify(base) }); }
  mkdirSync(ST, { recursive: true }); writeFileSync(SF, JSON.stringify({ id: s.id, connectUrl: s.connectUrl })); chmodSync(SF, 0o600);
  const b = await chromium.connectOverCDP(s.connectUrl); const pg = b.contexts()[0].pages()[0] || await b.contexts()[0].newPage();
  await pg.goto('https://www.merimen.com.my/claims/', { waitUntil: 'domcontentloaded' }).catch(e => console.log('goto:', e.message.slice(0, 100)));
  const d = await api('/sessions/' + s.id + '/debug');
  console.log('SESSION', s.id, 'region', s.region || 'ap-southeast-1');
  console.log('LIVE VIEW (open in your browser, log in to Merimen yourself):\n' + (d.pages?.[0]?.debuggerFullscreenUrl || d.debuggerFullscreenUrl));
  process.exit(0);
}
if (cmd === 'cdp') { console.log(saved().connectUrl); process.exit(0); }
if (cmd === 'ip') {
  const b = await chromium.connectOverCDP(saved().connectUrl); const pg = await b.contexts()[0].newPage();
  await pg.goto('https://ipinfo.io/json'); const j = JSON.parse(await pg.evaluate(() => document.body.innerText));
  console.log('IP country', j.country, j.city, j.org); await pg.close(); process.exit(0);
}
if (cmd === 'check') {
  const b = await chromium.connectOverCDP(saved().connectUrl);
  const pages = b.contexts()[0].pages(); const pg = pages.find(p => /merimen\.com\.my/.test(p.url()) && /CFID=/.test(p.url()));
  if (!pg) { console.log('NOT LOGGED IN yet. Pages:', pages.map(p => new URL(p.url()).host + (p.url().match(/fuseaction=\w+/) || [''])[0]).join(' | ')); process.exit(1); }
  const p = new URL(pg.url()).searchParams;
  const f = H + '/mrm-bot/session_cloud.txt'; writeFileSync(f, 'CFID=' + p.get('CFID') + '&CFTOKEN=' + p.get('CFTOKEN') + '&USID=' + p.get('USID') + '&RID=' + p.get('RID')); chmodSync(f, 0o600);
  const t = (await pg.evaluate(() => document.body.innerText)).replace(/\s+/g, ' ');
  console.log('LOGGED IN, page', (pg.url().match(/fuseaction=\w+/) || ['?'])[0], '| saved session_cloud.txt');
  process.exit(0);
}
if (cmd === 'stop') { const s = saved(); await api('/sessions/' + s.id, { method: 'POST', body: JSON.stringify({ ...(PROJ ? { projectId: PROJ } : {}), status: 'REQUEST_RELEASE' }) }); console.log('released', s.id); process.exit(0); }
console.log('usage: node bb.mjs start|ip|check|cdp|stop');
