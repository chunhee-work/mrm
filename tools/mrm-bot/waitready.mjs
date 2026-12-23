// Poll a DOM condition instead of a fixed page.waitForTimeout().
// Ceiling defaults match the fixed wait it replaces. Not every caller is
// faster: clickOks (below) can wait up to 5 x gap, and gonext waits up to
// about 2 x 30 s for a slow save (see the wait-polling design, "As built").
//
// `settle`: once the condition is first true, re-check it after this many
// ms and require it still be true (still counted against `timeout`).
// Guards against a condition that reads true for an instant mid-render
// (e.g. a row-count field set before every row is painted) — it must
// hold, not just flicker.
export async function pollUntil(page, checkFn, { timeout = 5000, interval = 150, settle = 300, arg } = {}) {
  const start = Date.now();
  const check = async () => {
    try { return arg !== undefined ? await page.evaluate(checkFn, arg) : await page.evaluate(checkFn); }
    catch (e) { return false; /* page mid-navigation; keep polling */ }
  };
  while (Date.now() - start < timeout) {
    if (await check()) {
      if (settle > 0) {
        await page.waitForTimeout(Math.min(settle, Math.max(0, timeout - (Date.now() - start))));
        if (await check()) return true;
      } else {
        return true;
      }
    }
    await page.waitForTimeout(interval);
  }
  return false;
}

// Poll until the page's URL has changed from `prevUrl` and the document
// has finished loading. Use this after a click/submit that is expected
// to navigate — checking page state alone (e.g. "a button is gone") can
// pass instantly on the page you were already on, before anything has
// actually been submitted.
export async function pollUntilNavigated(page, prevUrl, opts = {}) {
  return pollUntil(page, (u) => location.href !== u && document.readyState === 'complete', { ...opts, arg: prevUrl });
}

// Click the visible OK of each confirm dialog after a Save, up to `max` dialogs. After a click the next dialog may follow
// a moment later: wait for it for up to `gap` ms (the fixed wait this loop used before) instead of stopping as soon as the
// first one is gone — a second OK that came 500 ms later was missed (review 2026-12-05). Returns how many OKs were clicked.
const OK_VISIBLE = () => !![...document.querySelectorAll('input,button')].find(e => /^OK$/.test((e.value || e.innerText || '').trim()) && e.offsetParent !== null);
export async function clickOks(page, { max = 3, gap = 1200 } = {}) {
  for (let i = 0; i < max; i++) {
    const ok = await page.evaluate(() => { const t = [...document.querySelectorAll('input,button')].find(e => /^OK$/.test((e.value || e.innerText || '').trim()) && e.offsetParent !== null); if (t) { t.click(); return true; } return false; }); // an error (page gone mid-save) stops the script, as the old loop did
    if (!ok) return i;
    // an OK still showing after `gap` (a slow close, or a next dialog drawn in its place) is clicked on the next turn, as before
    const gone = await pollUntil(page, () => !([...document.querySelectorAll('input,button')].find(e => /^OK$/.test((e.value || e.innerText || '').trim()) && e.offsetParent !== null)), { timeout: gap, settle: 0 });
    if (!gone) continue;
    // its own `gap` for the next dialog to come, however long the first took to close
    if (i + 1 === max || !(await pollUntil(page, OK_VISIBLE, { timeout: gap, settle: 0 }))) return i + 1;
  }
  return max;
}

// Review rounds 10-11 (2026-12-05): a save whose button hides on click while its form posts leaves the old document "complete"
// with nothing to poll. Watch the main frame's navigation REQUEST (sent at the click, unlike `framenavigated`, which fires only
// when Merimen's answer commits). `await navWatch(page)` BEFORE the click also marks the current document; after the click's own
// check, navSettled() waits up to `grace` for a navigation request to be sent and, when one was, up to `timeout` for it to end
// and a NEW document (without the mark) to load. A failed navigation request (aborted, network error) is not settled.
export async function navWatch(page) {
  const w = { started: false, ended: false, failed: false, req: null };
  const onReq = (r) => { try { if (r.isNavigationRequest() && r.frame() === page.mainFrame()) { w.started = true; w.ended = false; w.failed = false; w.req = r; } } catch (e) { /* a frame gone */ } };
  const onEnd = (r) => { if (r === w.req) w.ended = true; };
  const onFail = (r) => { if (r === w.req) { w.ended = true; w.failed = true; } };
  page.on('request', onReq); page.on('requestfinished', onEnd); page.on('requestfailed', onFail);
  w.off = () => { page.off('request', onReq); page.off('requestfinished', onEnd); page.off('requestfailed', onFail); };
  await page.evaluate(() => { window.__mrmOld = 1; }).catch(() => {});
  return w;
}
export async function navSettled(page, w, { grace = 2000, timeout = 30000, interval = 150 } = {}) {
  const t0 = Date.now();
  while (!w.started && Date.now() - t0 < grace) await page.waitForTimeout(interval);
  if (!w.started) { w.off(); return true; }   // no navigation: the save answered in place (see the design's Risks)
  // a redirect sends a new request (w.req moves on and `ended` resets), and the old document stays until one commits
  const left = () => Math.max(timeout - (Date.now() - t0), 0);
  const ok = await pollUntil(page, () => !window.__mrmOld && document.readyState === 'complete', { timeout: left(), settle: 300, interval });
  w.off();
  return ok && !(w.failed && w.ended);
}

// Close every window `page` opened, also one Merimen has not answered yet: Playwright tells of a window only when its answer begins. Left open in
// the shared Chrome such a window holds every script that starts there: a new connection waits for each page that is still on its way, and gives
// up after 30 s (measured 2026-12-22). Call it before the page itself is closed.
export async function closeWindows(page) {
  try {
    const own = await page.context().newCDPSession(page), all = await page.context().browser().newBrowserCDPSession();
    const { targetInfo } = await own.send('Target.getTargetInfo'), { targetInfos } = await all.send('Target.getTargets');
    for (const t of targetInfos) if (t.openerId === targetInfo.targetId) await all.send('Target.closeTarget', { targetId: t.targetId });
    await all.detach();
  } catch (e) { /* the page or its Chrome is gone */ }
}

// Runs IN the page (page.evaluate(PRESS_AS, n)): presses the first visible Apply & Submit not pressed yet and marks it
// data-mrm-pressed=n. Returns 1 when one was pressed, else 0. Shared by gonext.mjs and tickall.mjs and tested on a fake page
// (review round 18: a page function must use only its argument, never a variable of the script).
export const PRESS_AS = (n) => {
  const t = [...document.querySelectorAll('input,button,a,td,span')].find((e) => /^Apply & Submit$/.test((e.value || e.textContent || '').trim()) && e.offsetParent !== null && !e.hasAttribute('data-mrm-pressed'));
  if (t) { t.setAttribute('data-mrm-pressed', String(n)); t.click(); return 1; }
  return 0;
};

// Read-only scripts (2026-12-22): the page's list is there = the document is complete, at least one `sel`, and their number unchanged for
// `still` ms. An EMPTY list is never believed before `timeout`, the fixed wait this replaces (an empty worklist can lead to a second create).
// Returns the last count.
export async function listReady(page, sel, { timeout = 5000, still = 700, interval = 150 } = {}) {
  const t0 = Date.now(); let n = -1, since = t0;
  while (Date.now() - t0 < timeout) {
    const k = await page.evaluate((s) => (document.readyState === 'complete' ? document.querySelectorAll(s).length : 0), sel).catch(() => 0);
    if (k !== n) { n = k; since = Date.now(); } else if (n > 0 && Date.now() - since >= still) return n;
    await page.waitForTimeout(interval);
  }
  return n;
}

// The estimate page (dsp_details) is filled (2026-12-22; the small scripts slept 3.5-5 s and then read). Filled = the same prices, conditions,
// quantities and comments for `still` ms, at least one price, and no empty price box beside a catalogue price ("98.50 F"): Merimen's own script
// fills the boxes after the rows are there. An estimate that looks empty or has no price at all is believed only after `timeout`, never
// shorter than the wait this replaces (an "empty" answer can add parts twice). While fewer condition boxes are there than PROWCNT says, the rows may
// still be drawn: the page must then hold for `few` ms (playbook 08: "count >= PROWCNT, sleep ~2 s, re-count unchanged"). Returns false when it went
// on at the ceiling.
export async function detailsReady(page, { timeout = 5000, still = 700, few = 2000, interval = 150 } = {}) {
  const t0 = Date.now(); let v = null, since = t0;
  while (Date.now() - t0 < timeout) {
    const r = await page.evaluate(() => {
      if (document.readyState !== 'complete') return null;
      const P = [...document.querySelectorAll('[name^=PPT]')].filter((e) => /^PPT\d+$/.test(e.name));
      if (!P.some((p) => p.value) || P.some((p) => !p.value && p.closest('tr') && [...p.closest('tr').querySelectorAll('td')].some((c) => /^\d[\d,]*\.\d\d\s*F$/.test(c.innerText.trim())))) return null;
      return { v: [...document.querySelectorAll('[name^=PPT],[name^=PDC],[name^=PBT],input.clsCmmt,input.clsDtlQty')].map((e) => e.value).join('|'),
        few: document.querySelectorAll('[name^=PDC]').length < (+(document.querySelector('[name=PROWCNT]') || {}).value || 0) };
    }).catch(() => null);
    if (r === null || r.v !== v) { v = r && r.v; since = Date.now(); } else if (Date.now() - since >= (r.few ? Math.max(few, still) : still)) return true;
    await page.waitForTimeout(interval);
  }
  return false;
}

// True when not one price box of the estimate page shows a value although a row has a catalogue price ("98.50 F"): Merimen's script has not filled them.
export const pricesMissing = (page) => page.evaluate(() => {
  const P = [...document.querySelectorAll('[name^=PPT]')].filter((e) => /^PPT\d+$/.test(e.name));
  return !P.some((p) => p.value) && P.some((p) => p.closest('tr') && [...p.closest('tr').querySelectorAll('td')].some((c) => /^\d[\d,]*\.\d\d\s*F$/.test(c.innerText.trim())));
}).catch(() => false);   // a page that is gone or not there: the caller's own check says so
// For a script that is going to press Save on the estimate page: Save posts the whole form, so a page whose price boxes are still empty would be stored
// without its prices (review 2026-12-23). Called before anything is written or printed: the script ends without its result line and is started again.
export async function readyToSave(page, opts) {
  const ok = await detailsReady(page, opts);
  if (!ok && await pricesMissing(page)) throw new Error('the price boxes did not fill: nothing saved');
  return ok;
}

// The Save of the estimate page, shared by the small writers (2026-12-22; they slept 6 s and then looked for an OK box). Same rule as applyall.mjs:
// an OK box is pressed when it shows (at most 3, never while the form is on its way: a second press posts it twice), done when the page that came
// back has been quiet for `quiet` ms. No new page = the old fixed time (`nonav`) and one line. Returns true when a new page loaded.
// Options for narrpar / disclabourpar: `press` = how to press Save (default: the text "Save"), `okDone` = an OK was pressed, nothing is on its
// way and no other OK came for this many ms: answered on the same page (more than the 1 s between two presses).
export async function saveDetails(page, { quiet = 1500, nonav = 6500, max = 40000, press, okDone = 0 } = {}) {
  await page.evaluate(() => { document.querySelectorAll('img').forEach((im) => { im.style.pointerEvents = 'none'; }); });
  const w = await navWatch(page), t0 = Date.now(); let last = t0, oks = 0, lastOk = 0;
  await (press ? press(page) : page.getByText('Save', { exact: true }).first().click({ force: true })).catch(() => {});
  try {
    while (Date.now() - t0 < max) {
      const s = await page.evaluate(({ sent, ok1 }) => {
        const old = !!window.__mrmOld;
        if (ok1 && !(old && sent)) { const ok = [...document.querySelectorAll('input,button')].find((e) => /^OK$/i.test((e.value || e.innerText || '').trim()) && e.offsetParent !== null); if (ok) { ok.click(); return 'ok'; } }
        return !old && document.readyState === 'complete' ? 'new' : 'old';
      }, { sent: w.started, ok1: oks < 3 && Date.now() - lastOk > 1000 }).catch(() => 'nav');
      if (s === 'ok') { oks++; lastOk = Date.now(); }
      if (s !== 'new') last = Date.now(); else if (Date.now() - last >= quiet) return true;
      if (w.failed && w.ended) { console.log('WAIT save: the request failed'); return false; }
      if (okDone && oks && !w.started && Date.now() - lastOk >= okDone) return true;
      if (!w.started && Date.now() - t0 >= nonav && Date.now() - lastOk > 1200) { console.log(`WAIT save: no new page after ${nonav / 1000} s`); return false; }
      await page.waitForTimeout(150);
    }
    console.log(`WAIT save: ceiling ${max / 1000} s`); return false;
  } finally { w.off(); }
}

// A page that sends files goes on with it when its script is gone: it is a tab of the shared Chrome. The next run would then count too early and send some
// of them a second time. So a script that uploads closes its pages itself before it ends, and what Merimen holds after that is final (review 2026-12-23):
// at its own time limit, and when it is told to end (SIGTERM from the worker: a restart, or a run that is over its time; SIGKILL follows 2 s later).
// `pages` = a Set of the pages it opened.
export const closeAll = (pages, ms) => Promise.race([Promise.all([...pages].map((p) => p.close().catch(() => {}))), new Promise((r) => { setTimeout(r, ms); })]);
export const closeOnTerm = (pages) => { process.on('SIGTERM', () => { closeAll(pages, 1500).then(() => process.exit(143)); }); };
