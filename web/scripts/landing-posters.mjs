#!/usr/bin/env node
/**
 * Renders the landing page's five still frames (public/landing/bay-{0..4}.jpg, and -x -w -l -m -s -q for other shapes of window) from the live 3D scene,
 * each of them a second time as `-hd.webp` for screens with finer dots, and the picture a chat shows with a shared address (src/app/opengraph-image.jpg).
 * They are what the page shows before the 3D has loaded, with reduced motion, or where WebGL is not available.
 * Run it again whenever the scene in src/components/landing/bay changes.
 *
 *   npm run dev            (in another terminal)
 *   node scripts/landing-posters.mjs [http://localhost:3000] [share]      with "share": only the picture for a shared address
 *
 * Needs Playwright (`npm i --no-save playwright`). Frames are widened and saved by the browser itself.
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
// `dots` for each css pixel: of the plain file and of the fine one. The same two numbers stand at Still in journey.tsx.
const desk = { dots: [1, 2], quality: [78, 80], wing: 0.25 };
const phone = { dots: [2, 3], isMobile: true, hasTouch: true, quality: [74, 76], wing: 0.1 };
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
const widened = (png, type, quality, wing, dots) => lab.evaluate(async ([src, type, quality, wing, dots]) => {
  const img = new Image();
  img.src = src;
  await img.decode();
  const { width: w, height: h } = img;
  const side = Math.round(h * wing);
  const edge = 8 * dots;
  const sheet = (width) => Object.assign(document.createElement("canvas"), { width, height: h });
  const out = sheet(w + 2 * side);
  const pen = out.getContext("2d");
  for (const [from, to, near, far] of [[0, 0, side, 0], [w - edge, side + w, side + w, w + 2 * side]]) {
    // the outermost columns made into one first: drawn out one by one their grain would be streaks
    const one = sheet(1);
    const p = one.getContext("2d");
    p.imageSmoothingQuality = "high";
    p.drawImage(img, from, 0, edge, h, 0, 0, 1, h);
    pen.drawImage(one, to, 0, side, h);
    // the light of the room falls off to its sides
    const dusk = pen.createLinearGradient(near, 0, far, 0);
    dusk.addColorStop(0, "rgb(0 0 0 / 0)");
    dusk.addColorStop(1, `rgb(0 0 0 / ${1.6 * wing})`);
    pen.fillStyle = dusk;
    pen.fillRect(to, 0, side, h);
  }
  pen.drawImage(img, side, 0);
  return out.toDataURL(type, quality / 100).split(",")[1];
}, [`data:image/png;base64,${png.toString("base64")}`, type, quality, wing, dots]);

const only = process.argv[3];

for (const { suffix, dots, quality, wing, ...ctxOpts } of only ? [] : SIZES) for (const [k, type, tail] of [[0, "image/jpeg", ".jpg"], [1, "image/webp", "-hd.webp"]]) {
  const context = await browser.newContext({ ...ctxOpts, deviceScaleFactor: dots[k] });
  const page = await context.newPage();
  await page.goto(`${origin}/?still=1`, { waitUntil: "domcontentloaded", timeout: 120000 });
  await page.waitForFunction("window.__bayReady === true", null, { timeout: 180000 });
  // the frame only: no navigation, no words, no buttons. The words are moved out of the picture, not hidden: at the ending the 3D logo
  // and the ball stand where the words keep a place for them, so they leave the picture too (the page draws its own logo over a still)
  await page.addStyleTag({ content: 'canvas{transition:none!important;opacity:1!important} [data-words]{transform:translateX(-400vw)!important} header, a[aria-label*="WhatsApp"], .light-sheet, nextjs-portal{display:none!important}' });
  for (let i = 0; i < STOPS.length; i++) {
    await page.evaluate((t) => new Promise((r) => { window.__setT(t); requestAnimationFrame(() => requestAnimationFrame(r)); }), STOPS[i]);
    await page.waitForTimeout(200);
    const file = `bay-${i}${suffix}${tail}`;
    writeFileSync(join(out, file), await widened(await page.screenshot(), type, quality[k], wing, dots[k]), "base64");
    console.log(file);
  }
  await context.close();
}

// A shared address: the hero as it is, its words a step bigger because a chat shows the picture small, without the things to press.
const card = await (await browser.newContext({ viewport: { width: 1200, height: 630 } })).newPage();
await card.goto(`${origin}/?still=1`, { waitUntil: "domcontentloaded", timeout: 120000 });
await card.waitForFunction("window.__bayReady === true", null, { timeout: 180000 });
await card.addStyleTag({ content: `canvas{transition:none!important;opacity:1!important} header{background:none!important;backdrop-filter:none!important} header::after,header :is(nav,button,a:not([href="/"])),[data-words] a,[data-words]>:last-child,a[aria-label*="WhatsApp"],nextjs-portal{display:none!important}
  header a{transform:scale(1.6);transform-origin:0 0} [data-words]>:first-child{translate:0 14px} .hero-line{font-size:84px!important} .hero-sub{font-size:30px!important;margin-top:16px!important}` });
await card.evaluate(() => new Promise((r) => { window.__setT(0); requestAnimationFrame(() => requestAnimationFrame(r)); }));
await card.waitForTimeout(400);
writeFileSync(join(out, "..", "..", "src", "app", "opengraph-image.jpg"), await card.screenshot({ type: "jpeg", quality: 86 }));
console.log("opengraph-image.jpg");
await browser.close();
