// Poll a DOM condition instead of a fixed page.waitForTimeout().
// Ceiling defaults match the fixed wait it replaces, so the worst case
// (condition never becomes true) is no slower than before — only the
// common case (page is ready sooner) gets faster.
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
