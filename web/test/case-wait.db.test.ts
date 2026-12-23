// Needs a LOCAL Postgres with the migrations applied (as CI). Skipped otherwise.
// What a case line says while a queued Merimen step waits: for another case of its plate, for the same car in another firm, for the account's Chrome.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const local = /@(localhost|127\.0\.0\.1)[:/]/.test(process.env.DATABASE_URL ?? "");
const opts = { skip: local ? false : "needs a local Postgres" };
const BUSY = "Waiting: another case of plate WTS1 is being worked on. This case starts by itself once that one is finished";
let seq = 0;

/** one firm with cases of its own; each case: its queued step, its timeline (oldest first), whether 完成 was pressed */
async function firm(cases: { step?: string; state?: string; says?: string[]; done?: boolean }[]) {
  const { db, schema } = await import("../src/db");
  const tag = `${Date.now()}_${++seq}`, orgId = `org_cw_${tag}`, ids: string[] = [];
  await db.insert(schema.organizations).values({ id: orgId, name: "T" });
  for (const [i, c] of cases.entries()) {
    const id = `cw_${tag}_${i}`, step = c.step ?? "phase_a";
    ids.push(id);
    await db.insert(schema.cases).values({ id, orgId, plate: `WTS${tag}${i}`, status: step, photosDoneAt: c.done ? new Date() : null } as never);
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
  assert.deepEqual([...got].sort(), [[ids[0], "plate"], [ids[4], "plate"]].sort());
  assert.equal((await chromeWaitIds("another_org", ids)).size, 0);
  assert.equal((await chromeWaitIds(orgId, [])).size, 0);
});

test("the plate comes before a full Chrome; the other queued cases of the firm say the Chrome", opts, async () => {
  const { db, schema } = await import("../src/db");
  const { chromeWaitIds } = await import("../src/lib/ext/chrome-wait");
  const { orgId, ids } = await firm([{ says: [BUSY] }, {}, { state: "done" }]);
  await db.insert(schema.workerSessions).values({ orgId, status: "waiting_chrome", detail: "chrome_full", lastSeenAt: new Date() } as never);
  assert.deepEqual([...(await chromeWaitIds(orgId, ids))].sort(), [[ids[0], "plate"], [ids[1], "full"]].sort());
});

test("the website knows the worker's own words for it", async () => {
  const { PLATE_WAITS } = await import("../src/lib/ext/chrome-wait");
  const { WAIT_SAY } = await import("../src/lib/case-steps");
  const { eventTr } = await import("../src/lib/case-text");
  const { DICTS, LANGS } = await import("../src/lib/i18n");
  const loop = readFileSync(new URL("../../worker/autopilot_worker/loop.py", import.meta.url), "utf8");
  const start = PLATE_WAITS.replace(/%$/, "");
  for (const name of ["WAIT_PLATE", "WAIT_PLATE_BUSY"]) assert.ok(new RegExp(`^${name} = \\(?"${start}\\{p\\} `, "m").test(loop), `${name} no longer starts with "${start}"`);
  assert.equal(eventTr(BUSY).key, "ev.w.samePlate"); // the same line, on the case page
  for (const lang of LANGS) for (const k of [...Object.values(WAIT_SAY), "ev.w.samePlate"]) assert.ok((DICTS[lang] as Record<string, string>)[k], `${lang} ${k}`);
});
