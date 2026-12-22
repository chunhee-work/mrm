// Needs a LOCAL Postgres with the migrations applied (as CI). Skipped otherwise.
// A case the worker stopped on: which cases count as stopped, and what "Try again" / a Details save write.
import test from "node:test";
import assert from "node:assert/strict";

const local = /@(localhost|127\.0\.0\.1)[:/]/.test(process.env.DATABASE_URL ?? "");
const opts = { skip: local ? false : "needs a local Postgres" };

async function kit() {
  const { db, schema } = await import("../src/db");
  const { eq, sql } = await import("drizzle-orm");
  const m = await import("../src/lib/case-stop-server");
  return { db, schema, eq, sql, m };
}
let seq = 0;
const NAMES = "Phase A stopped. XX1: Merimen's list has no Manager with the name saved on the Details page: correct the name there, then run the case again";
/** one case with a finished job and (optionally) the line the worker wrote when it stopped */
async function mk(o: { status?: string; step?: string; state?: string; message?: string | null; done?: boolean; org?: { orgId: string; userId: string } } = {}) {
  const { db, schema } = await kit();
  const tag = `${Date.now()}_${++seq}`;
  const orgId = o.org?.orgId ?? `org_cs_${tag}`, userId = o.org?.userId ?? `u_cs_${tag}`, id = `cs_${tag}`;
  if (!o.org) {
    await db.insert(schema.organizations).values({ id: orgId, name: "T" });
    await db.insert(schema.user).values({ id: userId, name: "T", email: `${userId}@x.invalid`, emailVerified: true } as never);
  }
  await db.insert(schema.cases).values({ id, orgId, plate: "XX1", status: o.status ?? "phase_a", photosDoneAt: o.done ? new Date(Date.now() - 60_000) : null } as never);
  const step = o.step ?? "phase_a";
  await db.insert(schema.jobs).values({ caseId: id, step, state: o.state ?? "failed" } as never);
  if (o.message !== null) await db.insert(schema.caseEvents).values({ caseId: id, step, message: o.message ?? NAMES });
  return { id, orgId, userId };
}
const jobsOf = async (id: string) => {
  const { db, schema, eq } = await kit();
  return (await db.select().from(schema.jobs).where(eq(schema.jobs.caseId, id))).sort((a, b) => a.id - b.id);
};

test("a failed Phase A with nothing queued is a stop, with its kind and the box to correct", opts, async () => {
  const { m } = await kit();
  const c = await mk();
  const s = (await m.stopsOf([c.id])).get(c.id);
  assert.deepEqual(s, { kind: "names", step: "phase_a", field: "manager", retry: false });
});

test("not a stop: still running, queued again, done, a missing document, a photos-only Phase A stop", opts, async () => {
  const { m, db, schema, eq } = await kit();
  const running = await mk({ state: "running" });
  const done = await mk({ state: "done" });
  const again = await mk();
  await db.insert(schema.jobs).values({ caseId: again.id, step: "phase_a", state: "queued" } as never);
  const doc = await mk({ status: "pending_doc" });
  const photos = await mk();
  await db.update(schema.cases).set({ error: "photos: 2 not uploaded" }).where(eq(schema.cases.id, photos.id));
  const stops = await m.stopsOf([running.id, done.id, again.id, doc.id, photos.id]);
  assert.equal(stops.size, 0);
});

test("a Phase B stop counts only until Done is pressed again", opts, async () => {
  const { m, db, schema, eq } = await kit();
  const c = await mk({ status: "phase_b", step: "phase_b", done: true, message: "Phase B stopped. XX1: finish crashed: boom" });
  assert.equal((await m.stopsOf([c.id])).get(c.id)?.kind, "ours");
  await db.update(schema.cases).set({ photosDoneAt: new Date(Date.now() + 60_000) }).where(eq(schema.cases.id, c.id));
  assert.equal((await m.stopsOf([c.id])).size, 0); // the worker queues a new Phase B for the new press by itself
});

test("Try again: the stopped job goes back to the queue once, however many presses", opts, async () => {
  const { m } = await kit();
  const c = await mk({ message: "Phase A stopped. XX1: createpar2 crashed: boom" });
  const [a, b] = await Promise.all([m.retryStopped(c.id, c.orgId, c.userId), m.retryStopped(c.id, c.orgId, c.userId)]);
  assert.deepEqual([a, b].sort(), ["not_stopped", "queued"]);
  const jobs = await jobsOf(c.id);
  assert.deepEqual(jobs.map((j) => `${j.step}:${j.state}`), ["phase_a:queued"]);
  assert.equal((await m.stopsOf([c.id])).size, 0);
});

test("Try again is refused for another organisation, for a name stop, and after 4 tries in an hour", opts, async () => {
  const { m, db, schema, eq } = await kit();
  const c = await mk({ message: "Phase A stopped. XX1: createpar2 crashed: boom" });
  const other = await mk();
  assert.equal(await m.retryStopped(c.id, other.orgId, other.userId), "not_stopped"); // nothing is written for a case of someone else
  assert.equal((await jobsOf(c.id)).length, 1);
  assert.equal(await m.retryStopped(other.id, other.orgId, other.userId), "no_retry"); // a wrong name is corrected on the Details page first
  for (let i = 0; i < 4; i++) {
    assert.equal(await m.retryStopped(c.id, c.orgId, c.userId), "queued");
    await db.update(schema.jobs).set({ state: "failed" }).where(eq(schema.jobs.caseId, c.id));
  }
  assert.equal(await m.retryStopped(c.id, c.orgId, c.userId), "too_many");
});

test("a Details save runs the name and workshop stops of that organisation again, and nothing else", opts, async () => {
  const { m, db, schema } = await kit();
  const a = await mk();
  const org = { orgId: a.orgId, userId: a.userId };
  const ws = await mk({ org, message: "Phase A blocked. workshop not matched: no workshop named 'X' in Merimen" });
  const crash = await mk({ org, message: "Phase A stopped. XX1: createpar2 crashed: boom" });
  const elsewhere = await mk();
  await db.insert(schema.merimenCaseWorkshop).values({ caseId: ws.id, slot: 1, lockedAt: new Date(), lockedName: "X" } as never);
  assert.deepEqual(await m.retryAfterDetails(a.orgId, a.userId), { ran: 2, held: 0 });
  assert.equal((await jobsOf(a.id)).at(-1)?.state, "queued");
  assert.equal((await jobsOf(ws.id)).at(-1)?.state, "queued");
  assert.equal((await jobsOf(crash.id)).length, 1);
  assert.equal((await jobsOf(elsewhere.id)).length, 1);
  // the workshop's name is read again by the new run, and the case is not held back for a Confirm
  const { eq } = await kit();
  const [w] = await db.select().from(schema.merimenCaseWorkshop).where(eq(schema.merimenCaseWorkshop.caseId, ws.id));
  assert.equal(w.lockedAt, null); assert.equal(w.lockedName, null); assert.ok(w.confirmedAt);
});

test("Try again after Done was pressed on a stopped Phase A: the case goes back to where the worker takes Phase A jobs", opts, async () => {
  const { m, db, schema, eq } = await kit();
  const c = await mk({ status: "phase_b", done: true, message: "Phase A stopped. XX1: createpar2 crashed: boom" });
  // Done was pressed AFTER the stop: Phase A is the newest job, so it is still the stop
  assert.equal(await m.retryStopped(c.id, c.orgId, c.userId), "queued");
  const [row] = await db.select().from(schema.cases).where(eq(schema.cases.id, c.id));
  assert.equal(row.status, "phase_a");
});

test("not a stop: a Phase A that stopped for a document which was read again since (the worker queues the next Phase A itself)", opts, async () => {
  const { m, db, schema } = await kit();
  const c = await mk({ message: "XX1 pending Police Report" });
  assert.equal((await m.stopsOf([c.id])).get(c.id)?.kind, "ours"); // before the document: nothing else moves it
  await new Promise((r) => setTimeout(r, 20));
  await db.insert(schema.jobs).values({ caseId: c.id, step: "intake", state: "done" } as never);
  assert.equal((await m.stopsOf([c.id])).has(c.id), false);
  assert.equal(await m.retryStopped(c.id, c.orgId, c.userId), "not_stopped");
});

test("Try again on a stopped Phase B: the case shows as working again, and a new stop does not carry the old reason", opts, async () => {
  const { m, db, schema, eq } = await kit();
  const c = await mk({ status: "waiting_user", step: "phase_b", done: true, message: "Phase B stopped. XX1: Merimen's list has no Adjuster with the name saved on the Details page" });
  assert.equal((await m.stopsOf([c.id])).get(c.id)?.kind, "names");
  assert.equal(await m.retryStopped(c.id, c.orgId, c.userId, ["names", "workshop"]), "queued");
  const [row] = await db.select().from(schema.cases).where(eq(schema.cases.id, c.id));
  assert.equal(row.status, "phase_b");
  // the new run fails without a line of its own: the reason is not the one from before the retry
  await db.update(schema.jobs).set({ state: "failed" } as never).where(eq(schema.jobs.caseId, c.id));
  await db.update(schema.cases).set({ status: "waiting_user" } as never).where(eq(schema.cases.id, c.id));
  assert.equal((await m.stopsOf([c.id])).get(c.id)?.kind, "ours");
});

test("a Details save runs a name stop again even when no name changed, and finds it among many open cases", opts, async () => {
  const { m } = await kit();
  const c = await mk();
  for (let i = 0; i < 3; i++) await mk({ state: "running", message: null, org: c });
  assert.deepEqual(await m.retryAfterDetails(c.orgId, c.userId), { ran: 1, held: 0 });
  assert.deepEqual(await m.retryAfterDetails(c.orgId, c.userId), { ran: 0, held: 0 });
});

test("trying again by itself: a step that failed on our side a few times and waits for its next try", opts, async () => {
  const { m, db, schema, eq } = await kit();
  const at = async (o: Parameters<typeof mk>[0], attempts: number, inMs: number) => {
    const c = await mk({ state: "queued", message: "Phase A interrupted (x). It runs again by itself from where it stopped.", ...o });
    await db.update(schema.jobs).set({ attempts, notBefore: new Date(Date.now() + inMs) } as never).where(eq(schema.jobs.caseId, c.id));
    return c.id;
  };
  const HOUR = 3_600_000;
  const a = await at({}, 3, HOUR), b = await at({ status: "phase_b", step: "phase_b", done: true }, 8, HOUR);
  const no = {
    "the first waits are short": await at({}, 2, HOUR),
    "its wait is over: the worker takes it now": await at({}, 5, -60_000),
    "it runs": await at({ state: "running" }, 5, HOUR),
    "it was given up": await at({ state: "failed" }, 9, HOUR),
    "a Phase B before Done waits for its user": await at({ status: "phase_b", step: "phase_b" }, 5, HOUR),
    "another step": await at({ step: "photo_model" }, 5, HOUR),
  };
  const deleted = await at({}, 5, HOUR);
  await db.update(schema.cases).set({ deletedAt: new Date() }).where(eq(schema.cases.id, deleted));
  assert.deepEqual([...await m.tryingAgain([a, b, deleted, ...Object.values(no)])].sort(), [a, b].sort(), JSON.stringify(no));
  assert.equal((await m.stopsOf([a, b])).size, 0); // not a stop: nothing to press
  assert.equal((await m.tryingAgain([])).size, 0);
});

test("a reason too long for one line is read from the next line; a Details save says how many cases wait for the hourly limit", opts, async () => {
  const { m, db, schema, eq } = await kit();
  // the worker cuts an event over 400 letters at a full stop: "Phase A stopped." and the reason on the line after it
  const c = await mk({ message: "Phase A stopped." });
  await db.insert(schema.caseEvents).values({ caseId: c.id, step: "phase_a", message: "STOP: workshop not matched -> ['XX1 FILL ws=no rep=']" });
  const s = (await m.stopsOf([c.id])).get(c.id);
  assert.equal(s?.kind, "workshop");
  for (let i = 0; i < 4; i++) {
    assert.deepEqual(await m.retryAfterDetails(c.orgId, c.userId), { ran: 1, held: 0 });
    await db.update(schema.jobs).set({ state: "failed" } as never).where(eq(schema.jobs.caseId, c.id));
    await db.insert(schema.caseEvents).values({ caseId: c.id, step: "phase_a", message: NAMES });
  }
  assert.deepEqual(await m.retryAfterDetails(c.orgId, c.userId), { ran: 0, held: 1 });
});

test("Try again on a Phase A that stopped after Done was pressed during it: the case shows as working again", opts, async () => {
  const { m, db, schema, eq } = await kit();
  const c = await mk({ status: "waiting_user", done: true, message: "Phase A stopped. XX1: createpar2 crashed: boom" });
  assert.equal(await m.retryStopped(c.id, c.orgId, c.userId), "queued");
  assert.equal((await db.select().from(schema.cases).where(eq(schema.cases.id, c.id)))[0].status, "phase_a");
  const d = await mk({ status: "waiting_user", message: "Phase A stopped. XX1: createpar2 crashed: boom" }); // Done not pressed yet
  assert.equal(await m.retryStopped(d.id, d.orgId, d.userId), "queued");
  assert.equal((await db.select().from(schema.cases).where(eq(schema.cases.id, d.id)))[0].status, "phase_a"); // as on its first run
  const ev = await db.select().from(schema.caseEvents).where(eq(schema.caseEvents.caseId, d.id));
  assert.equal(ev.filter((e) => e.message === "Trying again").length, 1);
});
