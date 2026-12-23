#!/usr/bin/env node
/**
 * Renders the landing page's five still frames (public/landing/bay-{0..4}.jpg, and -x -w -l -m -s -q for other shapes of window) from the live 3D scene.
 * They are what the page shows before the 3D has loaded, with reduced motion, or where WebGL is not available.
 * Run it again whenever the scene in src/components/landing/bay changes.
 *
 *   npm run dev            (in another terminal)
 *   node scripts/landing-posters.mjs [http://localhost:3000]
 *
 * Needs Playwright (`npm i --no-save playwright`). Frames are widened and saved as JPEG by the browser itself.
 */
import { createRequire } from "node:module";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const { chromium } = createRequire(import.meta.url)("playwright");
const origin = (process.argv[2] ?? "http://localhost:3000").replace(/\/+$/, "");
const out = join(dirname(fileURLToPath(import.meta.url)), "..", "public", "landing");
mkdirSync(out, { recursive: true });

const STOPS = [0, 0.2, 0.45, 0.7, 1];
// A window is often a little wider than the picture that suits it best. So the room goes on past both sides of every picture: its last
// columns, drawn out over `wing` times its height. `.poster` in globals.css counts with the same two wings.
const desk = { deviceScaleFactor: 1, quality: 78, wing: 0.25 };
const phone = { deviceScaleFactor: 2, isMobile: true, hasTouch: true, quality: 74, wing: 0.1 };
// the shapes of window; which window shows which picture stands in journey.tsx (SHAPES)
const SIZES = [
  { suffix: "", viewport: { width: 1600, height: 900 }, ...desk },
  { suffix: "-x", viewport: { width: 1746, height: 900 }, ...desk },
  { suffix: "-w", viewport: { width: 1890, height: 900 }, ...desk },
  { suffix: "-l", viewport: { width: 750, height: 331 }, ...phone, wing: 0.25 },
  { suffix: "-m", viewport: { width: 390, height: 844 }, ...phone },
  { suffix: "-s", viewport: { width: 390, height: 664 }, ...phone },
  { suffix: "-q", viewport: { width: 462, height: 660 }, ...phone },
];
// software WebGL, so this also runs on a machine with no GPU
const browser = await chromium.launch({ args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
const lab = await (await browser.newContext()).newPage();
const widened = (png, quality, wing) => lab.evaluate(async ([src, quality, wing]) => {
  const img = new Image();
  img.src = src;
  await img.decode();
  const { width: w, height: h } = img;
  const side = Math.round(h * wing);
  const sheet = (width) => Object.assign(document.createElement("canvas"), { width, height: h });
  const out = sheet(w + 2 * side);
  const pen = out.getContext("2d");
  for (const [from, to, near, far] of [[0, 0, side, 0], [w - 8, side + w, side + w, w + 2 * side]]) {
    // eight columns made into one first: drawn out one by one their grain would be streaks
    const one = sheet(1);
    const p = one.getContext("2d");
    p.imageSmoothingQuality = "high";
    p.drawImage(img, from, 0, 8, h, 0, 0, 1, h);
    pen.drawImage(one, to, 0, side, h);
    // the light of the room falls off to its sides
    const dusk = pen.createLinearGradient(near, 0, far, 0);
    dusk.addColorStop(0, "rgb(0 0 0 / 0)");
    dusk.addColorStop(1, `rgb(0 0 0 / ${1.6 * wing})`);
    pen.fillStyle = dusk;
    pen.fillRect(to, 0, side, h);
  }
  pen.drawImage(img, side, 0);
  return out.toDataURL("image/jpeg", quality / 100).split(",")[1];
}, [`data:image/png;base64,${png.toString("base64")}`, quality, wing]);

for (const { suffix, quality, wing, ...ctxOpts } of SIZES) {
  const page = await (await browser.newContext(ctxOpts)).newPage();
  await page.goto(`${origin}/?still=1`, { waitUntil: "domcontentloaded", timeout: 120000 });
  await page.waitForFunction("window.__bayReady === true", null, { timeout: 180000 });
  // the frame only: no navigation, no words, no buttons. The words are moved out of the picture, not hidden: at the ending the 3D logo
  // and the ball stand where the words keep a place for them, so they leave the picture too (the page draws its own logo over a still)
  await page.addStyleTag({ content: 'canvas{transition:none!important;opacity:1!important} [data-words]{transform:translateX(-400vw)!important} header, a[aria-label*="WhatsApp"], .light-sheet, nextjs-portal{display:none!important}' });
  for (let i = 0; i < STOPS.length; i++) {
    await page.evaluate((t) => new Promise((r) => { window.__setT(t); requestAnimationFrame(() => requestAnimationFrame(r)); }), STOPS[i]);
    await page.waitForTimeout(200);
    writeFileSync(join(out, `bay-${i}${suffix}.jpg`), await widened(await page.screenshot(), quality, wing), "base64");
    console.log(`bay-${i}${suffix}.jpg`);
  }
}
await browser.close();
