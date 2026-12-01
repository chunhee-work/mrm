// A case the worker stopped on (owner 2026-11-30): its line says why in one sentence and has ONE button that leads straight to
// the fix; saving the corrected details runs the case again by itself. Runs against a LOCAL server started WITH a
// MERIMEN_CRED_KEY (the Details save needs it) and a LOCAL database. Nothing here talks to Merimen.
//   DATABASE_URL=postgresql://... E2E_URL=http://localhost:3101 [E2E_SHOTS=dir] node e2e/stops.e2e.mjs
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { mkdirSync } from "node:fs";
const require = createRequire(import.meta.url);
let chromium;
try { ({ chromium } = require("playwright")); } catch { ({ chromium } = createRequire("/opt/node-tools/node_modules/")("playwright")); }
const { Client } = require("pg");

const BASE = process.env.E2E_URL ?? "http://localhost:3101";
const SHOTS = process.env.E2E_SHOTS;
if (!/@(localhost|127\.0\.0\.1)[:/]/.test(process.env.DATABASE_URL ?? "")) throw new Error("DATABASE_URL must be a local database");
if (SHOTS) mkdirSync(SHOTS, { recursive: true });
const stamp = Date.now();
const email = `stop-${stamp}@example.test`, password = "stop-password-123";
const db = new Client({ connectionString: process.env.DATABASE_URL });
await db.connect();

// the dummy token passes only when the server runs Cloudflare's test keys (or no check at all): see DECISIONS "Turnstile"
const origin = { Origin: BASE, "Content-Type": "application/json", "x-captcha-response": "XXXX.DUMMY.TOKEN.XXXX" };
const su = await fetch(`${BASE}/api/auth/sign-up/email`, { method: "POST", headers: origin, body: JSON.stringify({ email, password, name: "Stop Tester" }) });
if (!su.ok) throw new Error(`sign-up ${su.status}`);
await db.query(`UPDATE "user" SET email_verified = true WHERE email = $1`, [email]);
const { rows: [m] } = await db.query(`SELECT m.org_id FROM memberships m JOIN "user" u ON u.id = m.user_id WHERE u.email = $1`, [email]);
const orgId = m.org_id;
await db.query(`INSERT INTO merimen_credentials (org_id, username_hint, wrapped_dek, dek_nonce, username_ct, username_nonce, password_ct, password_nonce, verify_state, blocked, workshop_name, manager_name, adjuster_name, profile_version) VALUES ($1,'qc','x','x','x','x','x','x','ok',false,'Bengkel Fake Satu','VINCENT KANG','Terrence Chia',1)`, [orgId]);
await db.query(`INSERT INTO merimen_workshops (org_id, slot, name) VALUES ($1, 1, 'Bengkel Fake Satu')`, [orgId]);

let n = 0;
async function seed(plate, status, step, message, o = {}) {
  const id = `stop_${++n}_${stamp}`;
  await db.query(`INSERT INTO cases (id, org_id, plate, status, car_model, insurer, photos_done_at, created_at) VALUES ($1,$2,$3,$4,'Perodua Myvi 1.5 AV (FAKE)','Fake Insurance Bhd',${o.done ? "now() - interval '10 minutes'" : "NULL"}, now() - ($5 || ' minutes')::interval)`, [id, orgId, plate, status, String(60 - n)]);
  await db.query(`INSERT INTO case_files (case_id, kind, blob_url, original_name, size) VALUES ($1,'pdf',$2,'claim_bundle_FAKE.pdf',333000)`, [id, `local:${id}/claim.pdf`]);
  if (step) {
    await db.query(`INSERT INTO jobs (case_id, step, state, attempts) VALUES ($1,$2,$3,3)`, [id, step, o.state ?? "failed"]);
    if (message) await db.query(`INSERT INTO case_events (case_id, step, message) VALUES ($1,$2,$3)`, [id, step, message]);
  }
  return id;
}
const C = {
  manager: await seed("STP1001", "phase_a", "phase_a", "Phase A stopped. STP1001: Merimen's list has no Manager with the name saved on the Details page: correct the name there, then run the case again"),
  workshop: await seed("STP1002", "phase_a", "phase_a", "Phase A blocked. workshop not matched: Merimen has no workshop named 'Bengkel Fake Satu'"),
  ours: await seed("STP1003", "phase_a", "phase_a", "Phase A stopped. STP1003: createpar2 crashed: Target closed"),
  check: await seed("STP1004", "phase_a", "phase_a", "Phase A stopped. STP1004 not created again: an earlier submit of this batch did not report its result", { done: true }),
  merimen: await seed("STP1005", "phase_b", "phase_b", "Phase B stopped. Parts and labour could not be ticked (x). Check the Select Parts page in Merimen.", { done: true }),
  hand: await seed("STP1008", "phase_b", "phase_b", "Phase B stopped. STP1008: the photo work in Merimen broke half way: look at the case's photos in Merimen, then press Try again (playbook 06)", { done: true }),
  working: await seed("STP1006", "phase_a", "phase_a", null, { state: "running" }),
};
const jobs = async (id) => (await db.query(`SELECT step, state FROM jobs WHERE case_id = $1 ORDER BY id`, [id])).rows.map((j) => `${j.step}:${j.state}`);

let passed = 0, failed = 0;
async function step(name, fn) {
  try { await fn(); passed++; console.log(`  ok  ${name}`); }
  catch (e) { failed++; console.log(`FAIL  ${name}\n${String(e.stack ?? e).split("\n").slice(0, 6).join("\n")}`); }
}
const browser = await chromium.launch();
let signed = null;
async function ctxFor(view, lang) {
  const ctx = await browser.newContext({ viewport: view, deviceScaleFactor: SHOTS ? 2 : 1, ...(view.width < 500 ? { isMobile: true, hasTouch: true } : {}) });
  await ctx.addCookies([{ name: "lang", value: lang, url: BASE }]);
  if (!signed) { // one sign-in for the whole run (sign-ins are limited per address)
    const si = await ctx.request.post(`${BASE}/api/auth/sign-in/email`, { data: { email, password }, headers: { Origin: BASE, "x-captcha-response": "XXXX.DUMMY.TOKEN.XXXX" } });
    if (!si.ok()) throw new Error(`sign-in ${si.status()}`);
    signed = (await ctx.cookies()).filter((c) => c.name !== "lang");
  } else await ctx.addCookies(signed);
  return ctx;
}
const shot = async (page, name) => { if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: false }); };
const line = (page, id) => page.locator(`li[data-line="${id}"]`);

try {
  const phone = await ctxFor({ width: 390, height: 844 }, "zh");
  const desk = await ctxFor({ width: 1440, height: 900 }, "zh");
  const page = await desk.newPage();
  const errs = [];
  page.on("pageerror", (e) => errs.push(e.message));
  await page.goto(`${BASE}/dashboard`);
  await page.getByTestId("home-list").waitFor();

  await step("every stopped case says so on its line; a working case does not", async () => {
    for (const [k, kind] of [["manager", "names"], ["workshop", "workshop"], ["ours", "ours"], ["merimen", "merimen"]])
      assert.equal(await line(page, C[k]).getByTestId("home-stop").getAttribute("data-stop"), kind, k);
    assert.equal(await line(page, C.working).getByTestId("home-stop").count(), 0);
    // stopped for a check on our side: a sentence, nothing to press
    assert.equal(await line(page, C.check).getByTestId("home-stop").count(), 0);
    assert.match(await line(page, C.check).innerText(), /由我们检查/);
    await shot(page, "stops-desktop");
  });

  await step("a name or workshop stop is a link straight to that box on the Details page; the others are a button on the page", async () => {
    assert.equal(await line(page, C.manager).getByTestId("home-stop").getAttribute("href"), "/details?fix=manager");
    assert.equal(await line(page, C.workshop).getByTestId("home-stop").getAttribute("href"), "/details?fix=workshop");
    assert.equal(await line(page, C.ours).getByTestId("home-stop").evaluate((e) => e.tagName), "BUTTON");
  });

  await step("the opened line says the reason in a full sentence, with the same button", async () => {
    await line(page, C.manager).getByTestId("home-row").click({ position: { x: 6, y: 6 } });
    const card = line(page, C.manager).getByTestId("home-stop-card");
    await card.waitFor();
    assert.match(await card.innerText(), /Manager/);
    assert.equal(await card.getByTestId("home-stop").getAttribute("href"), "/details?fix=manager");
    await shot(page, "stop-open-desktop");
    await line(page, C.manager).getByTestId("case-window-close").click();
  });

  await step("something to mend in Merimen by hand: the line's button only opens it, the worker's sentence is shown, Try again is under it", async () => {
    const btn = line(page, C.hand).getByTestId("home-stop");
    assert.equal(await btn.getAttribute("data-stop"), "hand");
    await btn.click();
    const card = line(page, C.hand).getByTestId("home-stop-card");
    await card.waitFor();
    assert.deepEqual(await jobs(C.hand), ["phase_b:failed"]); // opening is not a retry
    assert.match(await card.getByTestId("home-stop-note").innerText(), /photos in Merimen/);
    await shot(page, "stop-hand-desktop");
    await card.getByTestId("home-stop").click();
    await line(page, C.hand).getByTestId("home-stop-card").waitFor({ state: "detached", timeout: 15000 });
    assert.deepEqual(await jobs(C.hand), ["phase_b:queued"]);
  });

  await step("Try again: the job is queued again, the line stops saying stopped, a second press cannot make a second job", async () => {
    await line(page, C.ours).getByTestId("home-stop").click();
    await line(page, C.ours).getByTestId("home-stop").waitFor({ state: "detached", timeout: 15000 });
    assert.deepEqual(await jobs(C.ours), ["phase_a:queued"]);
    const again = await desk.request.post(`${BASE}/api/cases/${C.ours}/again`, { headers: { Origin: BASE, "x-captcha-response": "XXXX.DUMMY.TOKEN.XXXX" } });
    assert.equal(again.status(), 200);
    assert.deepEqual(await jobs(C.ours), ["phase_a:queued"]);
  });

  await step("Try again is refused for a case of another account, without saying it exists", async () => {
    const r = await desk.request.post(`${BASE}/api/cases/no-such-case/again`, { headers: { Origin: BASE, "x-captcha-response": "XXXX.DUMMY.TOKEN.XXXX" } });
    assert.equal(r.status(), 404);
    const anon = await fetch(`${BASE}/api/cases/${C.merimen}/again`, { method: "POST", headers: origin });
    assert.equal(anon.status, 401);
    // a name stop is not retried by the button's route: the name is corrected first
    const names = await desk.request.post(`${BASE}/api/cases/${C.manager}/again`, { headers: { Origin: BASE, "x-captcha-response": "XXXX.DUMMY.TOKEN.XXXX" } });
    assert.equal(names.status(), 409);
    assert.deepEqual(await jobs(C.manager), ["phase_a:failed"]);
  });

  await step("the button leads to the Details page: the box is marked, has the cursor, and a line says what to do", async () => {
    await line(page, C.manager).getByTestId("home-stop").click();
    await page.waitForURL(/\/details\?fix=manager/);
    await page.getByTestId("pf-fix").waitFor();
    assert.equal(await page.evaluate(() => document.activeElement?.getAttribute("data-testid")), "pf-manager");
    await shot(page, "details-fix-desktop");
  });

  await step("brackets and dots cannot be typed into Manager; saving the corrected name runs the stopped cases again", async () => {
    const box = page.getByTestId("pf-manager");
    await box.fill("");
    await box.pressSequentially("Vincent Kang (HQ).");
    assert.equal(await box.inputValue(), "Vincent Kang HQ");
    await page.getByTestId("pf-person-bad").waitFor();
    await box.fill("Vincent Kang Wei");
    await page.getByTestId("pf-consent").check();
    await page.getByTestId("pf-save").click();
    await page.getByTestId("pf-confirm").click();
    await page.getByTestId("pf-saved").waitFor({ timeout: 15000 });
    assert.match(await page.getByTestId("pf-saved-sub").innerText(), /2/);
    assert.equal(await page.getByTestId("pf-fix").count(), 0);
    await shot(page, "details-saved-desktop");
    assert.deepEqual(await jobs(C.manager), ["phase_a:queued"]);
    assert.deepEqual(await jobs(C.workshop), ["phase_a:queued"]);
    assert.deepEqual(await jobs(C.merimen), ["phase_b:failed"]); // not a name stop: its own button
    assert.deepEqual(await jobs(C.check), ["phase_a:failed"]);
  });

  await step("saving again without changing a name queues nothing more", async () => {
    await page.getByTestId("pf-consent").check();
    await page.getByTestId("pf-save").click();
    await page.getByTestId("pf-confirm").click();
    await page.getByTestId("pf-saved").waitFor({ timeout: 15000 });
    assert.deepEqual(await jobs(C.manager), ["phase_a:queued"]);
  });

  await step("back on the first page the corrected cases no longer say stopped", async () => {
    await page.goto(`${BASE}/dashboard`);
    await page.getByTestId("home-list").waitFor();
    assert.equal(await line(page, C.manager).getByTestId("home-stop").count(), 0);
    assert.equal(await line(page, C.workshop).getByTestId("home-stop").count(), 0);
    assert.equal(await line(page, C.merimen).getByTestId("home-stop").count(), 1);
    await shot(page, "stops-after-desktop");
  });

  await step("phone: the stop button fits the screen, and the Details page marks the box", async () => {
    // a fresh stop for the phone pictures
    await db.query(`UPDATE jobs SET state = 'failed' WHERE case_id = ANY($1)`, [[C.manager, C.workshop, C.ours]]);
    await db.query(`INSERT INTO case_events (case_id, step, message) VALUES ($1,'phase_a',$2)`, [C.manager, "Phase A stopped. STP1001: Merimen's list has no Manager with the name saved on the Details page: correct the name there, then run the case again"]);
    const p = await phone.newPage();
    await p.goto(`${BASE}/dashboard`);
    await p.getByTestId("home-list").waitFor();
    const b = await line(p, C.manager).getByTestId("home-stop").boundingBox();
    assert.ok(b && b.x >= 0 && b.x + b.width <= 390, "the button is inside the screen");
    assert.equal(await p.evaluate(() => document.documentElement.scrollWidth), 390);
    await shot(p, "stops-phone");
    await line(p, C.manager).getByTestId("home-stop").click();
    await p.waitForURL(/\/details\?fix=manager/);
    await p.getByTestId("pf-fix").waitFor();
    await shot(p, "details-fix-phone");
    await p.close();
  });

  await step("the stop sentences exist in English and Bahasa too (no raw key on the page)", async () => {
    for (const lang of ["en", "ms"]) {
      const c = await ctxFor({ width: 1440, height: 900 }, lang);
      const p = await c.newPage();
      await p.goto(`${BASE}/dashboard`);
      await p.getByTestId("home-list").waitFor();
      const text = await p.getByTestId("home-list").innerText();
      assert.doesNotMatch(text, /stop\.[a-z]+/, lang);
      await line(p, C.merimen).getByTestId("home-row").click({ position: { x: 6, y: 6 } });
      assert.doesNotMatch(await line(p, C.merimen).getByTestId("home-stop-card").innerText(), /stop\.[a-z.]+/, lang);
      await c.close();
    }
  });
  await step("a case of the second workshop: the link leads to workshop 2's box, and the cursor is in it", async () => {
    await db.query(`INSERT INTO merimen_workshops (org_id, slot, name) VALUES ($1, 2, 'Bengkel Fake Dua')`, [orgId]);
    const id = await seed("STP1007", "phase_a", "phase_a", "Phase A blocked. workshop not matched: Merimen has no workshop named 'Bengkel Fake Dua'");
    await db.query(`INSERT INTO merimen_case_workshop (case_id, slot, confirmed_at) VALUES ($1, 2, now())`, [id]);
    await page.goto(`${BASE}/dashboard`);
    const a = line(page, id).getByTestId("home-stop");
    assert.equal(await a.getAttribute("href"), "/details?fix=workshop&slot=2");
    await a.click();
    await page.waitForURL(/\/details\?fix=workshop&slot=2$/);
    await page.getByTestId("pf-workshop-2").waitFor();
    await page.waitForFunction(() => document.activeElement?.getAttribute("data-testid") === "pf-workshop-2");
    assert.match(await page.getByTestId("pf-workshop-2").getAttribute("class"), /ring-2/);
    assert.doesNotMatch(await page.getByTestId("pf-workshop").getAttribute("class"), /ring-2/);
  });
  assert.deepEqual(errs, [], "no page errors");
} finally {
  await browser.close();
  await db.query(`DELETE FROM organizations WHERE id = $1`, [orgId]).catch(() => {});
  await db.end();
}
console.log(`${passed} steps passed${failed ? `, ${failed} FAILED` : ""}`);
process.exit(failed ? 1 : 0);
