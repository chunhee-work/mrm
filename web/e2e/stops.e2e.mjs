// A case the worker stopped on (owner 2026-11-30): when the user can mend it, its line says why in one sentence and has ONE button that
// leads straight to the fix; saving the corrected details runs the case again by itself. Any other stop is ours: a calm sentence that asks
// for nothing (owner 2026-12-22). A finished case says Done and nothing else (owner 2026-12-23). Runs against a LOCAL server started WITH a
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
    // the worker writes the mark of a pressed Create right before the stop, in the same run
    if (o.pressed) await db.query(`INSERT INTO case_events (case_id, step, message) VALUES ($1,'create_submitted','Create pressed in Merimen')`, [id]);
    await db.query(`INSERT INTO jobs (case_id, step, state, attempts, not_before) VALUES ($1,$2,$3,$4, now() + ($5 || ' minutes')::interval)`, [id, step, o.state ?? "failed", o.tries ?? 3, String(o.wait ?? 0)]);
    if (message) await db.query(`INSERT INTO case_events (case_id, step, message) VALUES ($1,$2,$3)`, [id, step, message]);
  }
  return id;
}
const C = {
  manager: await seed("STP1001", "phase_a", "phase_a", "Phase A stopped. STP1001: Merimen's list has no Manager with the name saved on the Details page: correct the name there, then run the case again"),
  workshop: await seed("STP1002", "phase_a", "phase_a", "Phase A blocked. workshop not matched: Merimen has no workshop named 'Bengkel Fake Satu'"),
  ours: await seed("STP1003", "phase_a", "phase_a", "Phase A stopped. STP1003: createpar2 crashed: Target closed"),
  check: await seed("STP1004", "phase_a", "phase_a", "Phase A stopped. STP1004 not created again: an earlier submit of this batch did not report its result", { done: true, pressed: true }),
  merimen: await seed("STP1005", "phase_b", "phase_b", "Phase B stopped. Parts and labour could not be ticked (x). Check the Select Parts page in Merimen.", { done: true }),
  late: await seed("STP1008", "phase_b", "phase_b", "Phase B stopped on our side after 9 tries over about 12 hours. STP1008: phase_b.py ended with code 1", { done: true }),
  working: await seed("STP1006", "phase_a", "phase_a", null, { state: "running" }),
  again: await seed("STP1011", "phase_b", "phase_b", "Phase B interrupted (something broke on our side). It runs again by itself.", { done: true, state: "queued", tries: 4, wait: 9 }),
};
await db.query(`INSERT INTO case_photos (case_id, position, orig_n, src_name, blob_path, thumb_path, name_state, model_name, confidence, content_hash, how) VALUES ($1,0,1,'IMG_1.jpg','x','x','named','Bonnet',0.97,'h','model')`, [C.again]);
// a finished case whose last run left notes for us, beside one without any (each run is one write, so its rows share their time)
C.notes = await seed("STP1009", "done");
C.clean = await seed("STP1010", "done");
await db.query(`UPDATE cases SET done_at = now() WHERE id = ANY($1)`, [[C.notes, C.clean]]);
const READY = "Ready to submit in Merimen by hand (Phase B done by the batch scripts).";
for (const [id, ago, rows] of [
  [C.notes, 30, ["Guessed: colour White (from the photo, Jev 83% sure)", "Guessed: claimant city Kajang (from the postcode)", "Phase A done by the batch scripts. 照片命名台 ready."]],
  [C.notes, 10, ["Step 2 plan to check: price Grille Clips 3 rows", 'NOTE STP1009 AUTO MANUAL ROWS (not kept on / not on Select Parts): ["CP 10@2"] -> ["Door Striker"]', "NOTE STP1009: final check: NO PRICE Bonnet, Fender LH", `${READY} 2 to check in Merimen before submitting, one line each.`]],
  [C.clean, 10, [READY]],
]) await db.query(`INSERT INTO case_events (case_id, step, message, at) SELECT $1, 'phase_b', m, now() - ($3 || ' minutes')::interval FROM unnest($2::text[]) WITH ORDINALITY u(m, n) ORDER BY n`, [id, rows, String(ago)]);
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
const whole = async (el) => assert.equal(await el.evaluate((b) => [...b.querySelectorAll("*")].some((e) => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).textOverflow === "ellipsis")), false, "the button's words are cut off");
const line = (page, id) => page.locator(`li[data-line="${id}"]`);

try {
  const phone = await ctxFor({ width: 390, height: 844 }, "zh");
  const desk = await ctxFor({ width: 1440, height: 900 }, "zh");
  const page = await desk.newPage();
  const errs = [];
  page.on("pageerror", (e) => errs.push(e.message));
  await page.goto(`${BASE}/dashboard`);
  await page.getByTestId("home-list").waitFor();

  await step("a stop the user can mend is a button on its line; any other stop is a calm sentence with nothing to press", async () => {
    for (const [k, kind] of [["manager", "names"], ["workshop", "workshop"]])
      assert.equal(await line(page, C[k]).getByTestId("home-stop").getAttribute("data-stop"), kind, k);
    for (const [k, say] of [["merimen", /我们这边停下了/], ["late", /我们这边停下了/], ["check", /由我们检查/]]) {
      assert.equal(await line(page, C[k]).getByTestId("home-stop").count(), 0, k);
      assert.match(await line(page, C[k]).innerText(), say, k);
    }
    assert.equal(await line(page, C.working).getByTestId("home-stop").count(), 0);
    for (const k of ["manager", "workshop"]) await whole(line(page, C[k]).getByTestId("home-stop"));
    await shot(page, "stops-desktop");
  });

  await step("a stop on our side while the user still has photos to do: their own button stays", async () => {
    assert.equal(await line(page, C.ours).getByTestId("home-stop").count(), 0);
    assert.equal(await line(page, C.ours).getByTestId("home-act").count(), 1);
  });

  await step("a case our side tries again by itself is being worked on and asks for nothing; its steps stay under the headings of the list", async () => {
    const again = line(page, C.again);
    assert.match(await again.innerText(), /处理中/);
    assert.doesNotMatch(await again.innerText(), /停下/);
    assert.equal(await again.getByTestId("home-stop").count() + await again.getByTestId("home-act").count(), 0);
    const left = async (id) => (await line(page, id).getByTestId("dot-docs").boundingBox()).x;
    assert.equal(await left(C.again), await left(C.late));
  });

  await step("a queued case that waits says the same on its own page as on the list, and no ring turns there", async () => {
    const p = await desk.newPage();
    const own = async () => {
      await p.goto(`${BASE}/cases/${C.again}`);
      const box = p.getByTestId("case-next");
      await box.waitFor();
      return [await box.innerText(), await box.locator(".case-spin").count()];
    };
    const [runs, ring] = await own();
    assert.match(runs, /正在录入配件和工时/);
    assert.equal(ring, 1);
    for (const [detail, words] of [["chrome_full", "排队中"], ["chrome_start_failed", "等待中：我们正在修工作电脑"]]) {
      await db.query(`INSERT INTO worker_sessions (org_id, status, detail, last_seen_at) VALUES ($1,'waiting_chrome',$2,now()) ON CONFLICT (org_id) DO UPDATE SET detail = EXCLUDED.detail, last_seen_at = now()`, [orgId, detail]);
      const [says, turning] = await own();
      assert.ok(says.startsWith(words), says);
      assert.match(says, /下一步：录入配件和工时/);
      assert.equal(turning, 0, words);
      await shot(p, `case-waits-${detail}-desktop`);
      await p.goto(`${BASE}/dashboard`);
      await p.getByTestId("home-list").waitFor();
      assert.ok((await line(p, C.again).innerText()).includes(words), words);
    }
    await db.query(`DELETE FROM worker_sessions WHERE org_id = $1`, [orgId]);
    await p.close();
  });

  await step("a name or workshop stop is a link straight to that box on the Details page", async () => {
    assert.equal(await line(page, C.manager).getByTestId("home-stop").getAttribute("href"), "/details?fix=manager");
    assert.equal(await line(page, C.workshop).getByTestId("home-stop").getAttribute("href"), "/details?fix=workshop");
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

  await step("a stop on our side, opened: it asks for nothing, Try again is only in here, and opening is not a retry", async () => {
    await line(page, C.late).getByTestId("home-row").click({ position: { x: 6, y: 6 } });
    const card = line(page, C.late).getByTestId("home-stop-card");
    await card.waitFor();
    assert.deepEqual(await jobs(C.late), ["phase_b:failed"]);
    assert.match(await card.innerText(), /没有任何东西提交给保险公司/);
    assert.doesNotMatch(await card.innerText(), /phase_b\.py/); // the worker's own words are for us
    await shot(page, "stop-ours-desktop");
    await card.getByTestId("home-stop").click();
    await line(page, C.late).getByTestId("home-stop-card").waitFor({ state: "detached", timeout: 15000 });
    assert.deepEqual(await jobs(C.late), ["phase_b:queued"]);
  });

  await step("Try again: the job is queued again, the line stops saying stopped, a second press cannot make a second job", async () => {
    await page.goto(`${BASE}/dashboard?open=${C.ours}`);
    await line(page, C.ours).getByTestId("home-stop-card").getByTestId("home-stop").click();
    await line(page, C.ours).getByTestId("home-stop-card").waitFor({ state: "detached", timeout: 15000 });
    assert.deepEqual(await jobs(C.ours), ["phase_a:queued"]);
    const again = await desk.request.post(`${BASE}/api/cases/${C.ours}/again`, { headers: { Origin: BASE } });
    assert.equal(again.status(), 200);
    assert.deepEqual(await jobs(C.ours), ["phase_a:queued"]);
    await page.goto(`${BASE}/dashboard`); // the opened case window lies over the other lines
    await page.getByTestId("home-list").waitFor();
  });

  await step("Try again is refused for a case of another account, without saying it exists", async () => {
    const r = await desk.request.post(`${BASE}/api/cases/no-such-case/again`, { headers: { Origin: BASE } });
    assert.equal(r.status(), 404);
    const anon = await fetch(`${BASE}/api/cases/${C.merimen}/again`, { method: "POST", headers: origin });
    assert.equal(anon.status, 401);
    // a name stop is not retried by the button's route: the name is corrected first
    const names = await desk.request.post(`${BASE}/api/cases/${C.manager}/again`, { headers: { Origin: BASE } });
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
    assert.match(await line(page, C.merimen).innerText(), /我们这边停下了/); // not a name stop: it stays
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
      await whole(line(p, C.manager).getByTestId("home-stop"));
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

  await step("Closed cases: a finished case says Done, whatever the worker noted for us", async () => {
    for (const [ctx, name] of [[desk, "desktop"], [phone, "phone"]]) {
      const p = await ctx.newPage();
      await p.goto(`${BASE}/dashboard?view=closed`);
      const row = (plate) => p.getByTestId("case-table").locator("li", { hasText: plate });
      await row("STP1009").waitFor();
      const said = async (plate) => (await row(plate).innerText()).replace(plate, "").replace(/\d{1,2}:\d{2}/g, ""); // the two arrived a minute apart
      assert.match(await said("STP1009"), /已完成/);
      assert.equal(await said("STP1009"), await said("STP1010"));
      assert.equal(await p.evaluate(() => document.documentElement.scrollWidth), name === "phone" ? 390 : 1440);
      await shot(p, `closed-list-${name}`);
      await p.close();
    }
  });

  await step("the page of a finished case shows none of the worker's notes", async () => {
    for (const [ctx, name] of [[desk, "desktop"], [phone, "phone"]]) {
      const p = await ctx.newPage();
      const said = async (id, plate) => { // the page's own part, without the plate and the times
        await p.goto(`${BASE}/cases/${id}?view=closed`);
        await p.getByTestId("closed-note").waitFor();
        return (await p.locator("main").innerText()).replaceAll(plate, "").replace(/\d{1,2}:\d{2}/g, "");
      };
      const noted = await said(C.notes, "STP1009");
      await shot(p, `closed-case-${name}`);
      assert.doesNotMatch(noted, /NOTE|Door Striker|Guessed|Grille Clips/);
      assert.equal(noted, await said(C.clean, "STP1010"));
      assert.equal(await p.evaluate(() => document.documentElement.scrollWidth), name === "phone" ? 390 : 1440);
      await p.close();
    }
  });
  assert.deepEqual(errs, [], "no page errors");
} finally {
  await browser.close();
  await db.query(`DELETE FROM organizations WHERE id = $1`, [orgId]).catch(() => {});
  await db.end();
}
console.log(`${passed} steps passed${failed ? `, ${failed} FAILED` : ""}`);
process.exit(failed ? 1 : 0);
