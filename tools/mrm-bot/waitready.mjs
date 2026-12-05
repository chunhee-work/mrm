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

// Runs IN the page (page.evaluate(PRESS_AS, n)): presses the first visible Apply & Submit not pressed yet and marks it
// data-mrm-pressed=n. Returns 1 when one was pressed, else 0. Shared by gonext.mjs and tickall.mjs and tested on a fake page
// (review round 18: a page function must use only its argument, never a variable of the script).
export const PRESS_AS = (n) => {
  const t = [...document.querySelectorAll('input,button,a,td,span')].find((e) => /^Apply & Submit$/.test((e.value || e.textContent || '').trim()) && e.offsetParent !== null && !e.hasAttribute('data-mrm-pressed'));
  if (t) { t.setAttribute('data-mrm-pressed', String(n)); t.click(); return 1; }
  return 0;
};
