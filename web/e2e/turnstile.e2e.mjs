// Cloudflare Turnstile in a real browser on a LOCAL copy (plan #222, acceptance test (e)). Cloudflare's published test keys
// decide what the widget does; SCENARIO picks the case, and the server must be started with the keys that case names:
//   pass         site 1x00000000000000000000AA  secret 1x0000000000000000000000000000000AA
//   interactive  site 3x00000000000000000000FF  secret 1x0000000000000000000000000000000AA
//   block        site 2x00000000000000000000AB  secret 1x0000000000000000000000000000000AA
//   spent        site 1x00000000000000000000AA  secret 3x0000000000000000000000000000000AA
//   browserblock site 1x00000000000000000000AA  secret 2x0000000000000000000000000000000AA (challenges.cloudflare.com blocked in the browser)
//   outage       site 1x00000000000000000000AA  secret 1x0000000000000000000000000000000AA + TURNSTILE_VERIFY_URL=http://127.0.0.1:9/ (and blocked in the browser)
//   DATABASE_URL=postgresql://…@localhost/… E2E_URL=http://localhost:3100 SCENARIO=pass SHOTS=/tmp/ts node e2e/turnstile.e2e.mjs
import { createRequire } from "node:module";
import { mkdirSync } from "node:fs";
import assert from "node:assert/strict";

const require = createRequire(import.meta.url);
let chromium;
try { ({ chromium } = require("playwright")); } catch { ({ chromium } = createRequire("/opt/node-tools/node_modules/")("playwright")); }
const { Client } = require("pg");
const BASE = process.env.E2E_URL ?? "http://localhost:3100";
const SCENARIO = process.env.SCENARIO ?? "pass";
const SHOTS = process.env.SHOTS ?? "";
if (SHOTS) mkdirSync(SHOTS, { recursive: true });
if (!/@(localhost|127\.0\.0\.1)[:/]/.test(process.env.DATABASE_URL ?? "")) throw new Error("DATABASE_URL must be a local database");
const db = new Client({ connectionString: process.env.DATABASE_URL });
await db.connect();
const stamp = Date.now();
const PW = "turnstile-pass-123";
const TEXT = {
  en: { failed: "Security check did not finish", down: "Security check could not load. Please try again in a minute.", blocked: "nothing blocks challenges.cloudflare.com", sent: /check your email|Check your email|inbox/i, bad: /wrong|incorrect/i },
  zh: { failed: "安全检查没有完成", down: "安全检查加载不了，请过一分钟再试", blocked: "challenges.cloudflare.com", sent: /邮/, bad: /错误|不对/ },
  ms: { failed: "Semakan keselamatan tidak selesai", down: "Semakan keselamatan tidak dapat dimuatkan. Sila cuba lagi sebentar lagi.", blocked: "challenges.cloudflare.com", sent: /e-mel|emel/i, bad: /salah/i },
};
const SIZES = { desktop: { viewport: { width: 1440, height: 900 } }, phone: { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true } };

const browser = await chromium.launch();
let ok = 0;
const ONLY = process.env.ONLY ? new RegExp(process.env.ONLY) : null;
async function step(name, fn, { size = "desktop", lang = "en", block = false } = {}) {
  if (ONLY && !ONLY.test(name)) return;
  await db.query(`delete from verification where identifier like 'rl:%'`); // each case starts with fresh rate limits (local database only)
  const ctx = await browser.newContext({ ...SIZES[size] });
  await ctx.addCookies([{ name: "lang", value: lang, url: BASE }]);
  if (block) await ctx.route(/challenges\.cloudflare\.com/, (r) => r.abort());
  const page = await ctx.newPage();
  const errs = [];
  page.on("pageerror", (e) => errs.push(e.message.slice(0, 160)));
  page.on("console", (m) => {
    const t = m.text();
    if (m.type() === "error" && /Content Security Policy|Refused to/i.test(t)) errs.push(`CSP: ${t.slice(0, 160)}`);
  });
  try {
    await fn(page, ctx, TEXT[lang]);
    assert.deepEqual(errs, [], "no page errors and no CSP refusals");
    ok++; console.log(`ok   ${name}`);
  } catch (e) {
    console.log(`FAIL ${name}: ${(e.message ?? e).toString().slice(0, 400)}`);
    process.exitCode = 1;
  } finally { await ctx.close(); }
}
const shot = (page, n) => (SHOTS ? page.screenshot({ path: `${SHOTS}/${SCENARIO}-${n}.png`, fullPage: false }) : null);
// the widget's iframe sits in a closed shadow root, so count the page's frames instead of iframe elements
const widgetFrames = (page) => page.frames().filter((f) => /challenges\.cloudflare\.com\/cdn-cgi\/challenge-platform\//.test(f.url())).length;
const widgets = async (page) => {
  for (let i = 0; i < 30 && widgetFrames(page) === 0; i++) await page.waitForTimeout(500);
  await page.waitForTimeout(500);
  return widgetFrames(page);
};
async function fillSignup(page, email) {
  await page.fill("#email", email); await page.fill("#password", PW); await page.fill("#confirm", PW); await page.check("#agree", { force: true });
}
async function verifiedUser() {
  const email = `ts-${SCENARIO}-${stamp}-${Math.random().toString(36).slice(2, 7)}@example.test`;
  const r = await fetch(`${BASE}/api/auth/sign-up/email`, { method: "POST", headers: { "content-type": "application/json", origin: BASE, "x-captcha-response": "XXXX.DUMMY.TOKEN.XXXX" }, body: JSON.stringify({ name: "T", email, password: PW }) });
  if (!r.ok && SCENARIO !== "spent" && SCENARIO !== "browserblock") throw new Error(`seed sign-up ${r.status}`);
  if (!r.ok) {
    // the always-fail secret refuses the seed too: make the row straight in the local database through a passing route is not possible, so skip
    return null;
  }
  await db.query(`update "user" set email_verified = true where email = $1`, [email]);
  return email;
}

if (SCENARIO === "pass") {
  for (const size of ["desktop", "phone"]) for (const lang of ["en", "zh", "ms"]) {
    await step(`${size} ${lang}: sign-up goes through with the widget`, async (page, _c, T) => {
      await page.goto(`${BASE}/signup`, { waitUntil: "load" });
      assert.equal(await widgets(page), 1, "one widget");
      await shot(page, `${size}-${lang}-signup`);
      await fillSignup(page, `ts-pass-${size}-${lang}-${stamp}@example.test`);
      await page.click("button[type=submit]");
      await page.waitForSelector("text=" + (lang === "en" ? "Check your email" : lang === "zh" ? "邮" : "e-mel"), { timeout: 20000 }).catch(() => {});
      assert.ok(T.sent.test(await page.innerText("main")), "the 'check your email' screen");
    }, { size, lang });
    await step(`${size} ${lang}: log-in with a wrong password reaches the password check`, async (page, _c, T) => {
      await page.goto(`${BASE}/login`, { waitUntil: "load" });
      assert.equal(await widgets(page), 1);
      await shot(page, `${size}-${lang}-login`);
      await page.fill("#email", `nobody-${stamp}@example.test`); await page.fill("#password", "wrong-password-1");
      await page.click("button[type=submit]");
      await page.waitForTimeout(2500);
      const t = await page.innerText("main");
      assert.ok(T.bad.test(t) && !t.includes(T.failed), t.slice(0, 200));
    }, { size, lang });
    await step(`${size} ${lang}: forgot-password sends`, async (page, _c, T) => {
      await page.goto(`${BASE}/forgot-password`, { waitUntil: "load" });
      assert.equal(await widgets(page), 1);
      await shot(page, `${size}-${lang}-forgot`);
      await page.fill("#email", `nobody-${stamp}@example.test`);
      await page.click("button[type=submit]");
      await page.waitForTimeout(2500);
      const t = await page.innerText("main");
      assert.ok(T.sent.test(t), t.slice(0, 200));
    }, { size, lang });
  }
  await step("a real account signs in; moving between the three pages leaves one widget each time", async (page) => {
    const email = await verifiedUser();
    for (const p of ["/login", "/signup", "/forgot-password", "/login"]) {
      await page.goto(`${BASE}${p}`, { waitUntil: "load" });
      assert.equal(await widgets(page), 1, p);
    }
    // in-app navigation too (client side), not only full loads
    await page.click("a[href='/signup']"); await page.waitForURL("**/signup"); await page.waitForTimeout(1500);
    assert.equal(await widgets(page), 1, "after client navigation to /signup");
    await page.click("a[href='/login']"); await page.waitForURL("**/login"); await page.waitForTimeout(1500);
    assert.equal(await widgets(page), 1, "after client navigation back to /login");
    assert.equal(await page.locator("script[src*='challenges.cloudflare.com']").count(), 1, "one script tag");
    await page.fill("#email", email); await page.fill("#password", PW);
    await page.click("button[type=submit]");
    await page.waitForURL("**/dashboard", { timeout: 20000 });
  });
}

if (SCENARIO === "interactive") {
  for (const size of ["desktop", "phone"]) await step(`${size}: the checkbox shows, the press waits past 8 s for the person, then goes through`, async (page) => {
    const logs = [];
    page.on("console", (m) => logs.push(m.text()));
    await page.goto(`${BASE}/forgot-password`, { waitUntil: "load" });
    await page.fill("#email", `nobody-${stamp}@example.test`);
    await page.click("button[type=submit]");
    await page.waitForTimeout(10000); // longer than the 8 s token wait
    await shot(page, `${size}-checkbox`);
    assert.ok(!(await page.innerText("main")).includes("did not finish"), "not cut off while the checkbox shows");
    // the widget sits in a closed shadow root: press the checkbox by its place on the screen (left part of the widget's frame)
    const frame = page.frames().find((f) => /challenge-platform/.test(f.url()));
    assert.ok(frame, "the widget's frame");
    const box = await (await frame.frameElement()).boundingBox();
    assert.ok(box && box.width > 100 && box.height > 30, `a visible checkbox: ${JSON.stringify(box)}`);
    await page.mouse.click(box.x + 30, box.y + box.height / 2);
    await page.waitForTimeout(4000);
    await shot(page, `${size}-after-click`);
    assert.ok(/check your email|inbox/i.test(await page.innerText("main")));
  }, { size });
}

if (SCENARIO === "block") {
  await step("always-block key: the form says the check did not pass and stays usable", async (page, _c, T) => {
    await page.goto(`${BASE}/signup`, { waitUntil: "load" });
    await fillSignup(page, `ts-block-${stamp}@example.test`);
    await page.click("button[type=submit]");
    await page.waitForTimeout(10000);
    const t = await page.innerText("main");
    await shot(page, "signup");
    assert.ok(t.includes(T.failed), `a failed challenge asks for a retry, not 'could not load': ${t.slice(0, 300)}`);
    assert.equal(await page.locator("button[type=submit]").isEnabled(), true);
  });
}

if (SCENARIO === "spent") {
  await step("a token the server finds already used: the page asks to try again", async (page, _c, T) => {
    await page.goto(`${BASE}/signup`, { waitUntil: "load" });
    await fillSignup(page, `ts-spent-${stamp}@example.test`);
    await page.click("button[type=submit]");
    await page.waitForSelector(`text=${T.failed}`, { timeout: 15000 });
    await shot(page, "signup");
  });
}

if (SCENARIO === "browserblock") {
  await step("retry after a blocked script: the next press loads the widget again without a page reload", async (page, ctx, T) => {
    await ctx.route(/challenges\.cloudflare\.com/, (r) => r.abort());
    await page.goto(`${BASE}/forgot-password`, { waitUntil: "load" });
    await page.fill("#email", `nobody-${stamp}@example.test`);
    await page.click("button[type=submit]");
    await page.waitForSelector(`text=${T.blocked}`, { timeout: 15000 });
    await ctx.unroute(/challenges\.cloudflare\.com/);
    await page.click("button[type=submit]");
    await page.waitForSelector(`text=${T.failed}`, { timeout: 20000 }); // a real token this time; this case's secret refuses it
    assert.equal(await widgets(page), 1, "the widget is back");
  });
  for (const p of ["/signup", "/forgot-password"]) await step(`browser cannot reach Cloudflare: ${p} names the blocked host`, async (page, _c, T) => {
    await page.goto(`${BASE}${p}`, { waitUntil: "load" });
    if (p === "/signup") await fillSignup(page, `ts-bb-${stamp}@example.test`); else await page.fill("#email", `nobody-${stamp}@example.test`);
    await page.click("button[type=submit]");
    await page.waitForSelector(`text=${T.blocked}`, { timeout: 15000 });
    await shot(page, p.slice(1));
  }, { block: true });
  await step("a script request that never answers: the press ends within 12 s and names the blocked host", async (page, ctx, T) => {
    await ctx.route(/challenges\.cloudflare\.com/, () => {}); // held open: neither loads nor fails
    await page.goto(`${BASE}/forgot-password`, { waitUntil: "load" });
    await page.fill("#email", `nobody-${stamp}@example.test`);
    const t0 = Date.now();
    await page.click("button[type=submit]");
    await page.waitForSelector(`text=${T.blocked}`, { timeout: 20000 });
    assert.ok(Date.now() - t0 < 12000, `took ${Date.now() - t0} ms`);
  });
  await step("browser cannot reach Cloudflare but Cloudflare is up: log-in names the blocked host", async (page, _c, T) => {
    await page.goto(`${BASE}/login`, { waitUntil: "load" });
    await page.fill("#email", `nobody-${stamp}@example.test`); await page.fill("#password", "wrong-password-1");
    await page.click("button[type=submit]");
    await page.waitForSelector(`text=${T.blocked}`, { timeout: 20000 });
    await shot(page, "login");
  }, { block: true });
}

if (SCENARIO === "outage") {
  // sign-up is closed during an outage (by design), so use an account an earlier "pass" run made (same password)
  const { rows } = await db.query(`select email from "user" where email like 'ts-pass-%@example.test' and email_verified order by created_at desc limit 1`);
  if (!rows.length) throw new Error("run SCENARIO=pass first: the outage case signs in with an account it made");
  const email = rows[0].email;
  await step("full outage: log-in still signs in", async (page) => {
    await page.goto(`${BASE}/login`, { waitUntil: "load" });
    await page.fill("#email", email); await page.fill("#password", PW);
    await page.click("button[type=submit]");
    await page.waitForURL("**/dashboard", { timeout: 30000 });
  }, { block: true });
  for (const p of ["/signup", "/forgot-password"]) await step(`full outage: ${p} says the check could not load (the server says Cloudflare is down)`, async (page, _c, T) => {
    await page.goto(`${BASE}${p}`, { waitUntil: "load" });
    if (p === "/signup") await fillSignup(page, `ts-out-${stamp}@example.test`); else await page.fill("#email", `nobody-${stamp}@example.test`);
    await page.click("button[type=submit]");
    await page.waitForSelector(`text=${T.down}`, { timeout: 20000 });
  }, { block: true });
}

await browser.close();
await db.end();
console.log(`${ok} ok (${SCENARIO})`);
