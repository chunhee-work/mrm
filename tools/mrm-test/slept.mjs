// Loaded before a script under test (fake.mjs, node --import): which waits the script itself chose.
// The speed tests ask "is a fixed wait back?". The clock cannot answer that on a busy machine: on 2026-12-22 six of them failed because other
// tests ran beside them, with nothing wrong in the scripts. Every wait of a script ends in one setTimeout of this process. Counted are the ones
// that ran to their end (a timeout that was cleared is no wait), waits at the same time once. Written to SLEPT_FILE when the script ends, in ms:
// all waits, and the long ones alone. A script that looks at the page again and again waits 50 to 400 ms between two looks, and Playwright itself
// up to 500 ms: how often depends on the machine. A wait longer than that is one that somebody wrote in, and its sum is the same everywhere.
import { writeFileSync } from 'node:fs';
import { promisify } from 'node:util';

const LONG = 500, real = globalThis.setTimeout, waits = [];
globalThis.setTimeout = Object.assign((fn, ms, ...args) => {
  const from = performance.now(), wait = Number(ms) || 0;
  return real((...a) => { waits.push([from, from + wait, wait]); return fn(...a); }, ms, ...args);
}, { [promisify.custom]: real[promisify.custom] });

const total = (list) => {
  let sum = 0, end = 0;
  for (const [from, to] of list.sort((a, b) => a[0] - b[0])) { sum += Math.max(0, to - Math.max(from, end)); end = Math.max(end, to); }
  return Math.round(sum);
};
process.on('exit', () => {
  try { writeFileSync(process.env.SLEPT_FILE, `${total([...waits])} ${total(waits.filter((w) => w[2] > LONG))}`); } catch { /* started by hand */ }
});
