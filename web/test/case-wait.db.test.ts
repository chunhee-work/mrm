// Needs a LOCAL Postgres with the migrations applied (as CI). Skipped otherwise.
// What a case line says while a queued Merimen step waits: for another case of its plate, for the same car in another firm, for the account's Chrome.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const local = /@(localhost|127\.0\.0\.1)[:/]/.test(process.env.DATABASE_URL ?? "");
const opts = { skip: local ? false : "needs a local Postgres" };
const BUSY = "Waiting: another case of plate WTS1 is being worked on. This case starts by itself once that one is finished";
let seq = 0;

/** one firm with cases of its own; each case: its queued step, its timeline (oldest first), whether 完成 was pressed, its plate when that matters */
async function firm(cases: { step?: string; state?: string; says?: string[]; done?: boolean; plate?: string }[]) {
  const { db, schema } = await import("../src/db");
  const tag = `${Date.now()}_${++seq}`, orgId = `org_cw_${tag}`, ids: string[] = [];
  await db.insert(schema.organizations).values({ id: orgId, name: "T" });
  for (const [i, c] of cases.entries()) {
    const id = `cw_${tag}_${i}`, step = c.step ?? "phase_a";
    ids.push(id);
    await db.insert(schema.cases).values({ id, orgId, plate: c.plate ?? `WTS${tag}${i}`, status: step, photosDoneAt: c.done ? new Date() : null } as never);
    await db.insert(schema.jobs).values({ caseId: id, step, state: c.state ?? "queued" } as never);
    for (const message of c.says ?? []) await db.insert(schema.caseEvents).values({ caseId: id, step, message });
  }
  return { orgId, ids };
}

test("a case that waits for another case of its plate says so, also while the worker sleeps, until something newer stands on its timeline", opts, async () => {
  const { chromeWaitIds } = await import("../src/lib/ext/chrome-wait");
  const { orgId, ids } = await firm([
    { says: ["Details saved", BUSY] },                              // waits now
    { says: [BUSY, "Trying again: the details were corrected"] },   // something newer: not said any more
    { says: [BUSY], state: "running" },                             // it runs
    { says: [BUSY], step: "phase_b" },                              // Phase B before 完成: its own user comes first
    { says: [BUSY], step: "phase_b", done: true },
    { says: [] },
  ]);
  const got = await chromeWaitIds(orgId, ids);
  assert.deepEqual([...got].sort(), [[ids[0], "car"], [ids[4], "car"]].sort());
  assert.equal((await chromeWaitIds("another_org", ids)).size, 0);
  assert.equal((await chromeWaitIds(orgId, [])).size, 0);
});

test("the plate comes before a full Chrome; the other queued cases of the firm say the Chrome", opts, async () => {
  const { db, schema } = await import("../src/db");
  const { chromeWaitIds } = await import("../src/lib/ext/chrome-wait");
  const { orgId, ids } = await firm([{ says: [BUSY] }, {}, { state: "done" }]);
  await db.insert(schema.workerSessions).values({ orgId, status: "waiting_chrome", detail: "chrome_full", lastSeenAt: new Date() } as never);
  assert.deepEqual([...(await chromeWaitIds(orgId, ids))].sort(), [[ids[0], "car"], [ids[1], "full"]].sort());
});

test("the worker's word of two hours ago still counts while that worker is alive, and its heartbeat is asked only when a line depends on it", opts, async () => {
  const { db, schema } = await import("../src/db");
  const { eq } = await import("drizzle-orm");
  const { chromeWaitIds } = await import("../src/lib/ext/chrome-wait");
  const { orgId, ids } = await firm([{}, { state: "done" }]);
  let asked = 0;
  const wait = async (alive: boolean, of = ids) => [...(await chromeWaitIds(orgId, of, async () => { asked++; return alive; }))];
  const row = (status: string, detail: string | null, minutes: number) => ({ status, detail, lastSeenAt: new Date(Date.now() - minutes * 60_000) });
  const set = (r: ReturnType<typeof row>) => db.update(schema.workerSessions).set(r as never).where(eq(schema.workerSessions.orgId, orgId));
  await db.insert(schema.workerSessions).values({ orgId, ...row("waiting_chrome", "chrome_start_failed", 119) } as never);
  assert.deepEqual(await wait(true), [[ids[0], "broken"]]); // a quiet worker looks again only every two hours
  assert.deepEqual(await wait(false), []); // that worker is gone: its old word says nothing
  assert.equal(asked, 2);
  await set(row("waiting_chrome", "login_fails", 1));
  assert.deepEqual(await wait(false), [[ids[0], "broken"]]);
  await set(row("connected", null, 119));
  assert.deepEqual(await wait(true), []);
  assert.deepEqual(await wait(true, [ids[1]]), []); // nothing of it is queued
  assert.equal(asked, 2);
  // the same car in another firm goes first: the same rule
  const plate = `WTC${Date.now() % 1e6}`;
  const other = await firm([{ plate }]);
  await firm([{ plate, state: "running" }]);
  const car = async (alive: boolean) => [...(await chromeWaitIds(other.orgId, other.ids, async () => { asked++; return alive; }))];
  assert.deepEqual(await car(true), []); // no worker ever looked at this firm
  await db.insert(schema.workerSessions).values({ orgId: other.orgId, ...row("connected", null, 119) } as never);
  assert.deepEqual(await car(true), [[other.ids[0], "car"]]);
  assert.deepEqual(await car(false), []);
  assert.equal(asked, 4);
});

test("a firm whose login was never accepted is told that its Chrome does not work, and nothing more once the login is", opts, async () => {
  const { db, schema } = await import("../src/db");
  const { eq } = await import("drizzle-orm");
  const { chromeWaitIds } = await import("../src/lib/ext/chrome-wait");
  const { orgId, ids } = await firm([{ says: [BUSY] }, {}, { state: "done" }, { step: "phase_b" }]);
  const x = "x", audit = (action: string, minutes: number) => ({ orgId, action, at: new Date(Date.now() - minutes * 60_000) });
  const login = (verifyState: string) => db.update(schema.merimenCredentials).set({ verifyState }).where(eq(schema.merimenCredentials.orgId, orgId));
  const wait = async () => [...(await chromeWaitIds(orgId, ids))].sort();
  await db.insert(schema.merimenCredentials).values({ orgId, usernameHint: x, wrappedDek: x, dekNonce: x, usernameCt: x, usernameNonce: x, passwordCt: x, passwordNonce: x, verifyState: "checking" } as never);
  await db.insert(schema.merimenCredAudit).values([audit("save_consent", 12), audit("login_typing", 11), audit("login_released_offline", 11), audit("relogin_put_back", 5), audit("login_typing", 1)]);
  const told = [[ids[0], "car"], [ids[1], "broken"]].sort();
  assert.deepEqual(await wait(), told); // it has no session row at all
  await db.insert(schema.workerSessions).values({ orgId, status: "idle", detail: "gate", lastSeenAt: new Date() } as never);
  await login("queued");
  assert.deepEqual(await wait(), told); // a second Merimen user was saved: the row says nothing of the Chrome
  for (const accepted of ["ok", "bad_credentials", "unknown"]) {
    await login(accepted); // the audit line of an outcome is written after it and can be missing
    assert.deepEqual(await wait(), [[ids[0], "car"]], accepted);
  }
  await login("queued");
  await db.insert(schema.merimenCredAudit).values(audit("save_consent", 0));
  assert.deepEqual(await wait(), [[ids[0], "car"]]); // saved again just now
});

test("the website knows the worker's own words for it", async () => {
  const { PLATE_WAITS } = await import("../src/lib/ext/chrome-wait");
  const { eventTr } = await import("../src/lib/case-text");
  const { DICTS, LANGS } = await import("../src/lib/i18n");
  const loop = readFileSync(new URL("../../worker/autopilot_worker/loop.py", import.meta.url), "utf8");
  const start = PLATE_WAITS.replace(/%$/, "");
  for (const name of ["WAIT_PLATE", "WAIT_PLATE_BUSY"]) assert.ok(new RegExp(`^${name} = \\(?"${start}\\{p\\} `, "m").test(loop), `${name} no longer starts with "${start}"`);
  assert.equal(eventTr(BUSY).key, "list.s.chromeCar"); // the case page says what the case's line says
  for (const lang of LANGS) assert.ok((DICTS[lang] as Record<string, string>)["list.s.chromeCar"], lang);
});
