// node --test tools/mrm-bot/waitready.test.mjs  (review round 10: the helpers' timing rules, on a fake page; no browser)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import { pollUntil, clickOks, navWatch, navSettled } from './waitready.mjs';

const fakePage = (state = {}) => {
  const p = new EventEmitter();
  p.state = state;
  p.evaluate = async (fn, arg) => fn.call(null, arg);
  p.waitForTimeout = (ms) => new Promise((r) => setTimeout(r, ms));
  p.mainFrame = () => 'main';
  p.off = p.removeListener.bind(p);
  return p;
};

test('pollUntil: a flicker that does not hold through settle is not ready', async () => {
  let n = 0;
  const page = fakePage();
  const ok = await pollUntil(page, () => (++n === 1), { timeout: 400, interval: 20, settle: 50 });
  assert.equal(ok, false);
});

test('pollUntil: a condition that holds returns true before the timeout', async () => {
  const page = fakePage();
  const t0 = Date.now();
  assert.equal(await pollUntil(page, () => true, { timeout: 2000, settle: 30 }), true);
  assert.ok(Date.now() - t0 < 500);
});

test('clickOks: one OK, then waits `gap` for a second that never comes', async () => {
  let shown = 1, clicks = 0;
  globalThis.document = { querySelectorAll: () => (shown ? [{ value: 'OK', offsetParent: {}, click: () => { clicks++; shown = 0; } }] : []) };
  const t0 = Date.now();
  const n = await clickOks(fakePage(), { max: 3, gap: 200 });
  assert.equal(n, 1); assert.equal(clicks, 1);
  assert.ok(Date.now() - t0 >= 190, 'waited the gap for a next dialog');
});

test('clickOks: a second OK drawn after the first closes is clicked too', async () => {
  let shown = 1, clicks = 0;
  globalThis.document = { querySelectorAll: () => (shown ? [{ value: 'OK', offsetParent: {}, click: () => { clicks++; shown = 0; if (clicks === 1) setTimeout(() => { shown = 1; }, 80); } }] : []) };
  assert.equal(await clickOks(fakePage(), { max: 3, gap: 300 }), 2);
  assert.equal(clicks, 2);
});

globalThis.window = {};

test('navSettled: no navigation request within grace = settled', async () => {
  const page = fakePage();
  const w = await navWatch(page);
  assert.equal(await navSettled(page, w, { grace: 100, timeout: 1000, interval: 20 }), true);
  assert.equal(page.listenerCount('request'), 0, 'listeners removed');
});

const navReq = { isNavigationRequest: () => true, frame: () => 'main' };

test('navSettled: a navigation that ends and loads = settled', async () => {
  globalThis.document = { readyState: 'complete' };
  const page = fakePage();
  const w = await navWatch(page);
  page.emit('request', navReq);                 // sent at the click, before Merimen answers
  setTimeout(() => { page.emit('requestfinished', navReq); delete globalThis.window.__mrmOld; }, 150);  // new document
  assert.equal(await navSettled(page, w, { grace: 50, timeout: 2000, interval: 20 }), true);
});

test('navSettled: a navigation that never ends = not settled (caller STOPs)', async () => {
  const page = fakePage();
  const w = await navWatch(page);
  page.emit('request', navReq);
  assert.equal(await navSettled(page, w, { grace: 50, timeout: 300, interval: 20 }), false);
});

test('navWatch: a sub-frame or non-navigation request is ignored', async () => {
  const page = fakePage();
  const w = await navWatch(page);
  page.emit('request', { isNavigationRequest: () => false, frame: () => 'main' });
  page.emit('request', { isNavigationRequest: () => true, frame: () => 'iframe' });
  assert.equal(w.started, false); w.off();
});

test('navSettled: a navigation that ended but left the old document (204, aborted) = not settled', async () => {
  globalThis.document = { readyState: 'complete' };
  const page = fakePage();
  const w = await navWatch(page);
  page.emit('request', navReq);
  page.emit('requestfinished', navReq);         // old document still marked
  assert.equal(await navSettled(page, w, { grace: 50, timeout: 400, interval: 20 }), false);
});

test('navSettled: a failed navigation request = not settled, even when an error page loads', async () => {
  globalThis.document = { readyState: 'complete' };
  const page = fakePage();
  const w = await navWatch(page);
  page.emit('request', navReq);
  page.emit('requestfailed', navReq);
  delete globalThis.window.__mrmOld;           // Chrome's error page is a new document
  assert.equal(await navSettled(page, w, { grace: 50, timeout: 400, interval: 20 }), false);
});

test('navSettled: a redirect (first request ends, second starts) waits for the new document', async () => {
  globalThis.document = { readyState: 'complete' };
  const page = fakePage();
  const w = await navWatch(page);
  const r2 = { isNavigationRequest: () => true, frame: () => 'main' };
  page.emit('request', navReq); page.emit('requestfinished', navReq);
  setTimeout(() => page.emit('request', r2), 50);
  setTimeout(() => { page.emit('requestfinished', r2); delete globalThis.window.__mrmOld; }, 200);
  const t0 = Date.now();
  assert.equal(await navSettled(page, w, { grace: 50, timeout: 2000, interval: 20 }), true);
  assert.ok(Date.now() - t0 >= 190, 'did not settle on the old page');
});
