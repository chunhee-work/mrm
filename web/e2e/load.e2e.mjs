// Many users at the same moment (owner 2026-11-30: "50 user using our website the same time, will it crash"). LOCAL server and
// LOCAL database only: N accounts sign in together, open every page together, and press the buttons that write together.
// What is checked: no server error, nobody sees another account's case, and every press that writes lands exactly once.
//   DATABASE_URL=postgresql://... PHOTO_STORE_DIR=dir E2E_URL=http://localhost:3100 [LOAD_USERS=50] node e2e/load.e2e.mjs
// Uploading new files is not part of it (the file store is not there locally). The worker's queue has its own run
// (worker/tests, and the claim statement with 50 users on a real Postgres).
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";
const require = createRequire(import.meta.url);
const { Client } = require("pg");

const BASE = process.env.E2E_URL ?? "http://localhost:3100";
const N = Number(process.env.LOAD_USERS ?? 50);
const STORE = process.env.PHOTO_STORE_DIR;
if (!STORE || !/@(localhost|127\.0\.0\.1)[:/]/.test(process.env.DATABASE_URL ?? "")) throw new Error("set PHOTO_STORE_DIR and a LOCAL DATABASE_URL");
mkdirSync(STORE, { recursive: true });
const JPEG = Buffer.from("/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////wgALCAABAAEBAREA/8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPxA=", "base64");
const stamp = Date.now();
const password = "load-password-123";
const db = new Client({ connectionString: process.env.DATABASE_URL });
await db.connect();
const ip = (i) => `10.77.${Math.floor(i / 250)}.${(i % 250) + 1}`; // each user from an address of their own
const users = Array.from({ length: N }, (_, i) => ({ i, email: `load-${stamp}-${i}@example.test`, cookie: "", orgId: "", cases: {} }));
const head = (u, extra = {}) => ({ Origin: BASE, "x-forwarded-for": ip(u.i), ...(u.cookie ? { Cookie: u.cookie } : {}), ...extra });
const json = { "Content-Type": "application/json", "x-captcha-response": "XXXX.DUMMY.TOKEN.XXXX" }; // passes under Cloudflare's test keys or no check

const times = {}; // label -> ms of every request
const bad = []; // anything that must not happen
async function call(label, u, url, init = {}) {
  const t0 = performance.now();
  let res;
  try { res = await fetch(BASE + url, { redirect: "manual", ...init, headers: head(u, init.headers) }); }
  catch (e) { bad.push(`${label}: user ${u.i} got no answer (${e.message})`); return null; }
  const body = await res.text();
  (times[label] ??= []).push(performance.now() - t0);
  if (res.status >= 500) bad.push(`${label}: user ${u.i} got ${res.status} on ${url}`);
  return { status: res.status, body, headers: res.headers };
}
const together = (fn) => Promise.all(users.map(fn));
const pct = (a, p) => { const s = [...a].sort((x, y) => x - y); return Math.round(s[Math.min(s.length - 1, Math.floor(s.length * p))]); };
const count = (xs) => xs.reduce((m, x) => ((m[x] = (m[x] ?? 0) + 1), m), {});

let passed = 0, failed = 0;
async function step(name, fn) {
  try { const out = await fn(); passed++; console.log(`  ok  ${name}${out ? `  [${out}]` : ""}`); }
  catch (e) { failed++; console.log(`FAIL  ${name}\n${String(e.stack ?? e).split("\n").slice(0, 5).join("\n")}`); }
}

try {
  await step(`${N} people sign up within the same seconds, each from their own address`, async () => {
    const r = await together((u) => call("sign-up", u, "/api/auth/sign-up/email", { method: "POST", headers: json, body: JSON.stringify({ email: u.email, password, name: `Load ${u.i}` }) }));
    assert.deepEqual(count(r.map((x) => x?.status)), { 200: N });
  });
  await db.query(`UPDATE "user" SET email_verified = true WHERE email LIKE $1`, [`load-${stamp}-%`]);
  for (const u of users) {
    const { rows: [m] } = await db.query(`SELECT m.org_id FROM memberships m JOIN "user" x ON x.id = m.user_id WHERE x.email = $1`, [u.email]);
    u.orgId = m.org_id;
    await db.query(`INSERT INTO credits_ledger (org_id, delta, reason) VALUES ($1, 5, $2)`, [u.orgId, `load-grant-${stamp}`]);
    await db.query(`INSERT INTO merimen_credentials (org_id, username_hint, wrapped_dek, dek_nonce, username_ct, username_nonce, password_ct, password_nonce, verify_state, blocked, workshop_name, manager_name, adjuster_name, profile_version) VALUES ($1,'qc','x','x','x','x','x','x','ok',false,'Load Workshop','Load Manager','Load Adjuster',1)`, [u.orgId]);
    const mk = async (key, status, o = {}) => {
      const id = `load_${key}_${u.i}_${stamp}`;
      await db.query(`INSERT INTO cases (id, org_id, plate, status, car_model, insurer, total_rm) VALUES ($1,$2,$3,$4,'Perodua Myvi 1.5 AV (FAKE)','Fake Insurance Bhd',$5)`, [id, u.orgId, `LD${String(u.i).padStart(2, "0")}${key[0].toUpperCase()}`, status, o.total ?? null]);
      await db.query(`INSERT INTO case_files (case_id, kind, blob_url, original_name, size) VALUES ($1,'pdf',$2,'claim_bundle_FAKE.pdf',333000)`, [id, `local:${id}/claim.pdf`]);
      for (let k = 1; k <= (o.photos ?? 0); k++) {
        const blob = `${u.orgId}/${id}/photos/h${k}-f.jpg`;
        writeFileSync(path.join(STORE, blob.replace(/[\\/]/g, "__")), JPEG);
        await db.query(`INSERT INTO case_photos (case_id, position, orig_n, src_name, blob_path, thumb_path, name_state, model_name, confidence, content_hash, how) VALUES ($1,$2,$3,$4,$5,$5,'named','Front Bumper',0.97,$6,'model')`, [id, k - 1, k, `IMG_${k}.jpg`, blob, `${id}-${k}`]);
      }
      if (o.stop) {
        await db.query(`INSERT INTO jobs (case_id, step, state, attempts) VALUES ($1,'phase_a','failed',3)`, [id]);
        await db.query(`INSERT INTO case_events (case_id, step, message) VALUES ($1,'phase_a','Phase A stopped. X: createpar2 crashed: Target closed')`, [id]);
      }
      return id;
    };
    u.cases = { photos: await mk("photos", "waiting_user", { photos: 3 }), stop: await mk("stop", "phase_a", { stop: true }), done: await mk("done", "done", { total: "4321.50" }) };
  }

  await step(`${N} people sign in at the same moment, each from their own address: all get in`, async () => {
    const r = await together((u) => call("sign-in", u, "/api/auth/sign-in/email", { method: "POST", headers: json, body: JSON.stringify({ email: u.email, password }) }));
    assert.deepEqual(count(r.map((x) => x?.status)), { 200: N });
    r.forEach((x, i) => { users[i].cookie = x.headers.getSetCookie().map((c) => c.split(";")[0]).join("; "); });
  });

  await step("the same people from ONE address (one office): how many get in on the first try", async () => {
    const one = { ...users[0], cookie: "" };
    const r = await Promise.all(users.map((u) => call("sign-in (one office)", { ...one, cookie: "" }, "/api/auth/sign-in/email", { method: "POST", headers: json, body: JSON.stringify({ email: u.email, password }) })));
    const c = count(r.map((x) => x?.status));
    assert.ok(!Object.keys(c).some((s) => Number(s) >= 500), JSON.stringify(c));
    return `in at once: ${c[200] ?? 0}, asked to wait a few seconds: ${c[429] ?? 0}`;
  });

  const PAGES = ["/dashboard", "/dashboard?view=closed", "/details", "/billing", "/settings", "/connection"];
  for (let round = 1; round <= 3; round++) {
    await step(`round ${round}: all ${N} open every page at the same moment (${PAGES.length} pages each)`, async () => {
      const r = (await together((u) => Promise.all(PAGES.map((p) => call("page", u, p))))).flat();
      assert.deepEqual(count(r.map((x) => x?.status)), { 200: N * PAGES.length });
      // each sees their own plate and never somebody else's
      users.forEach((u, i) => { const home = r[i * PAGES.length].body; assert.ok(home.includes(`LD${String(u.i).padStart(2, "0")}P`), `user ${u.i} sees their case`); assert.ok(!home.includes(`LD${String((u.i + 1) % N).padStart(2, "0")}P`), `user ${u.i} does not see another user's case`); });
    });
  }

  await step(`all ${N} ask for their case's details, photos and the side bar at the same moment`, async () => {
    const r = (await together((u) => Promise.all([call("api read", u, `/api/cases/${u.cases.photos}/brief`), call("api read", u, `/api/cases/${u.cases.photos}/photos`), call("api read", u, "/api/side"), call("api read", u, "/api/ext/worker/credentials")]))).flat();
    assert.deepEqual(count(r.map((x) => x?.status)), { 200: N * 4 });
  });

  await step("nobody can read or change a case of another account, also under load", async () => {
    const r = (await together((u) => { const other = users[(u.i + 1) % N]; return Promise.all([
      call("other's case", u, `/api/cases/${other.cases.photos}/brief`), call("other's case", u, `/api/cases/${other.cases.photos}/photos`),
      call("other's case", u, `/api/cases/${other.cases.stop}/again`, { method: "POST" }),
      call("other's case", u, `/api/cases/${other.cases.photos}/photos/done`, { method: "PUT", headers: json, body: JSON.stringify({ done: true }) })]); })).flat();
    assert.deepEqual(count(r.map((x) => x?.status)), { 404: N * 4 });
    const { rows: [x] } = await db.query(`SELECT count(*)::int AS n FROM jobs j JOIN cases c ON c.id = j.case_id WHERE c.id LIKE $1 AND j.state = 'queued'`, [`load_stop_%_${stamp}`]);
    assert.equal(x.n, 0);
  });

  await step(`all ${N} press 完成 (Done) at the same moment, each twice: every case is marked once`, async () => {
    const r = (await together((u) => Promise.all([1, 2].map(() => call("press Done", u, `/api/cases/${u.cases.photos}/photos/done`, { method: "PUT", headers: json, body: JSON.stringify({ done: true }) }))))).flat();
    assert.ok(r.every((x) => x && x.status < 500 && x.status !== 404), JSON.stringify(count(r.map((x) => x?.status))));
    const { rows: [x] } = await db.query(`SELECT count(*)::int AS n FROM cases WHERE id LIKE $1 AND photos_done_at IS NOT NULL`, [`load_photos_%_${stamp}`]);
    assert.equal(x.n, N);
    return JSON.stringify(count(r.map((x) => x?.status)));
  });

  await step(`all ${N} press Try again on their stopped case at the same moment, each three times: each case is queued once`, async () => {
    const r = (await together((u) => Promise.all([1, 2, 3].map(() => call("press Try again", u, `/api/cases/${u.cases.stop}/again`, { method: "POST" }))))).flat();
    assert.deepEqual(count(r.map((x) => x?.status)), { 200: N * 3 });
    const { rows } = await db.query(`SELECT c.id, count(*) FILTER (WHERE j.state = 'queued')::int AS q FROM cases c JOIN jobs j ON j.case_id = c.id WHERE c.id LIKE $1 GROUP BY c.id`, [`load_stop_%_${stamp}`]);
    assert.equal(rows.length, N);
    assert.deepEqual(count(rows.map((x) => x.q)), { 1: N });
  });

  await step(`all ${N} start a payment at the same moment`, async () => {
    const r = await together((u) => call("start payment", u, "/api/payments/checkout", { method: "POST", headers: json, body: JSON.stringify({ pack: "p10", packId: "p10", id: "p10" }) }));
    assert.ok(r.every((x) => x && x.status < 500), JSON.stringify(count(r.map((x) => x?.status))));
    return JSON.stringify(count(r.map((x) => x?.status)));
  });

  await step("a visitor who is not signed in, 200 times at once: public pages answer, private ones send to the login page", async () => {
    const anon = { i: 9999, cookie: "" };
    const r = await Promise.all(Array.from({ length: 200 }, (_, k) => call("visitor", { ...anon, i: 5000 + k }, ["/", "/login", "/faq", "/dashboard"][k % 4])));
    const c = count(r.map((x) => x?.status));
    assert.ok(!Object.keys(c).some((s) => Number(s) >= 500), JSON.stringify(c));
    return JSON.stringify(c);
  });

  assert.deepEqual(bad, [], "no server errors and no lost requests");
} finally {
  await db.query(`DELETE FROM organizations WHERE id = ANY($1)`, [users.map((u) => u.orgId).filter(Boolean)]).catch(() => {});
  await db.query(`DELETE FROM "user" WHERE email LIKE $1`, [`load-${stamp}-%`]).catch(() => {});
  await db.end();
}
console.log("\n  time per request (ms)            n     middle    95%     slowest");
for (const [k, a] of Object.entries(times)) console.log(`  ${k.padEnd(28)} ${String(a.length).padStart(5)} ${String(pct(a, 0.5)).padStart(9)} ${String(pct(a, 0.95)).padStart(7)} ${String(Math.round(Math.max(...a))).padStart(10)}`);
if (bad.length) console.log("\n" + bad.slice(0, 20).join("\n"));
console.log(`\n${passed} steps passed${failed ? `, ${failed} FAILED` : ""}`);
process.exit(failed || bad.length ? 1 : 0);
