// Poll a DOM condition instead of a fixed page.waitForTimeout().
// Ceiling defaults match the fixed wait it replaces, so the worst case
// (condition never becomes true) is no slower than before — only the
// common case (page is ready sooner) gets faster.
export async function pollUntil(page, checkFn, { timeout = 5000, interval = 150, arg } = {}) {
  const start = Date.now();
  while (Date.now() - start < timeout) {
    try {
      const ok = arg !== undefined ? await page.evaluate(checkFn, arg) : await page.evaluate(checkFn);
      if (ok) return true;
    } catch (e) { /* page mid-navigation; keep polling */ }
    await page.waitForTimeout(interval);
  }
  return false;
}
