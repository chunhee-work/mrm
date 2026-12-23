import { test } from "node:test";
import assert from "node:assert/strict";
import { flowNow, OPEN_LIMIT, DONE_LINES, NOT_MOVING } from "./flow";
import { merimenDone } from "@/lib/step-tasks";
import { READ_AGAIN } from "@/lib/case-text";
import { jobsOf, pickWorker, ONLINE_SEC, HOST_ROW_DAYS, STATIONS, STATION_INFO } from "./flow-place";

// flowNow asks the database in a fixed order: cases, workers, done count, running jobs per worker, open count, then (if any case is with the worker) its events
type Rows = Record<string, unknown>[];
const fakeDb = (answers: Rows[]) => { let i = 0; const asked: number[] = []; return { asked, execute: async () => { asked.push(i); return { rows: answers[i++] ?? [] }; } }; };
const scope = { includeInternal: true } as Parameters<typeof flowNow>[0];
const noStops = (async () => new Map()) as unknown as Parameters<typeof flowNow>[2];
const nowSec = () => Math.round(Date.now() / 1000);
const kase = (o: Rows[number]) => ({ id: "c1", plate: "WXY 1234", status: "phase_a", car_model: "Myvi", pending_doc: null, error: null, photos_done: false, active_job: "phase_a", idle_min: 2, ...o });

test("two workers reported: the page shows the live one that sends host numbers, and only ITS running jobs", async () => {
  const db = fakeDb([
    [kase({})],
    [{ id: "old-laptop", ago: 3, host: null }, { id: "mac-mini", ago: 8, chrome_ok: true, now: nowSec(), host: { at: nowSec(), cpu: 41, gpu: 7, mem_used_gb: 10, mem_total_gb: 24, slots: 6, cores: 10, chip: "Apple M4" } }],
    [{ n: 4 }],
    [{ worker: "mac-mini", n: 2 }, { worker: "old-laptop", n: 5 }],
    [{ n: 1 }],
    [{ case_id: "c1", message: "Case created in Merimen" }, { case_id: "c1", message: "Adjuster Report saved" }],
  ]);
  const d = await flowNow(scope, db as never, noStops);
  assert.deepEqual({ id: d.worker.id, online: d.worker.online, busy: d.worker.busy, slots: d.worker.slots, cpu: d.worker.cpu, chip: d.worker.chip }, { id: "mac-mini", online: true, busy: 2, slots: 6, cpu: 41, chip: "Apple M4" });
  assert.equal(d.doneToday, 4); assert.equal(d.openTotal, 1);
  assert.deepEqual(d.cases[0].jobsDone.sort(), ["created", "report"]);
  assert.equal(d.cases[0].station, "create"); assert.equal(d.cases[0].state, "run");
});

test("a database without the host_stats column (null), given as text, or holding rubbish: dashes, never a crash", async () => {
  for (const host of [null, "not json", "{\"cpu\": \"high\"}", 7]) {
    const d = await flowNow(scope, fakeDb([[], [{ id: "w", ago: 5, host }], [{ n: 0 }], [], [{ n: 0 }]]) as never, noStops);
    assert.equal(d.worker.online, true); assert.equal(d.worker.cpu, null); assert.equal(d.worker.slots, null); assert.equal(d.worker.busy, 0);
  }
});

test("no worker ever reported, or the last report is old: offline, no load shown, Merimen steps stop", async () => {
  const none = await flowNow(scope, fakeDb([[kase({})], [], [{ n: 0 }], [{ worker: "w", n: 3 }], [{ n: 1 }], []]) as never, noStops);
  assert.deepEqual({ online: none.worker.online, seen: none.worker.seenAgoSec, busy: none.worker.busy }, { online: false, seen: null, busy: 0 });
  const old = await flowNow(scope, fakeDb([[kase({})], [{ id: "w", ago: ONLINE_SEC + 1, host: null }], [{ n: 0 }], [{ worker: "w", n: 3 }], [{ n: 1 }], []]) as never, noStops);
  assert.equal(old.worker.online, false); assert.equal(old.worker.busy, 0);
  assert.deepEqual({ state: old.cases[0].state, why: old.cases[0].why }, { state: "stop", why: "The Mac mini is offline" });
});

test("more open cases than the list holds: the real count is reported, so the page can say N of M", async () => {
  const d = await flowNow(scope, fakeDb([[kase({ status: "uploaded", active_job: null })], [], [{ n: 0 }], [], [{ n: OPEN_LIMIT + 40 }]]) as never, noStops);
  assert.equal(d.openTotal, OPEN_LIMIT + 40); assert.equal(d.cases.length, 1);
});

test("no case is with the worker: the events are not read at all", async () => {
  const db = fakeDb([[kase({ status: "uploaded", active_job: null })], [], [{ n: 0 }], [], [{ n: 1 }]]);
  await flowNow(scope, db as never, noStops);
  assert.equal(db.asked.length, 5);
});

test("pickWorker: the machine that sends host numbers, however fresh another worker is; else the one with the Merimen Chrome; else the newest", () => {
  assert.equal(pickWorker([]), null);
  assert.equal(pickWorker([{ id: "a", ago: null, host: null }]), null);
  assert.equal(pickWorker([{ id: "photo", ago: 2, host: null, chrome: true }, { id: "mac", ago: 600, host: { cpu: 1 }, chrome: true }])?.id, "mac");
  assert.equal(pickWorker([{ id: "a", ago: 400, host: { cpu: 1 } }, { id: "b", ago: 200, host: { cpu: 2 } }])?.id, "b");
  assert.equal(pickWorker([{ id: "photo", ago: 2, host: null, chrome: false }, { id: "mac", ago: 30, host: null, chrome: true }])?.id, "mac");
  assert.equal(pickWorker([{ id: "a", ago: 9, host: null }, { id: "b", ago: 3, host: null }])?.id, "b");
});

test("the Mac mini went quiet while another worker still beats: the page says offline and the Merimen steps stop", async () => {
  const d = await flowNow(scope, fakeDb([
    [kase({})],
    [{ id: "photo-box", ago: 2, chrome_ok: false, now: nowSec(), host: null }, { id: "mac-mini", ago: 700, chrome_ok: true, now: nowSec(), host: { at: nowSec() - 700, cpu: 9, slots: 6 } }],
    [{ n: 0 }], [{ worker: "photo-box", n: 1 }], [{ n: 1 }], [],
  ]) as never, noStops);
  assert.deepEqual({ online: d.worker.online, busy: d.worker.busy, cpu: d.worker.cpu, slots: d.worker.slots }, { online: false, busy: 0, cpu: null, slots: 6 });
  assert.deepEqual({ state: d.cases[0].state, why: d.cases[0].why }, { state: "stop", why: "The Mac mini is offline" });
});

test("host numbers are judged by the database clock, not this server's", async () => {
  const dbNow = 1_000_000; // a database whose clock is far from ours
  const rows = (at: number) => [[], [{ id: "mac", ago: 3, chrome_ok: true, now: dbNow, host: { at, cpu: 33, slots: 2 } }], [{ n: 0 }], [], [{ n: 0 }]];
  assert.equal((await flowNow(scope, fakeDb(rows(dbNow - 20)) as never, noStops)).worker.cpu, 33);
  assert.equal((await flowNow(scope, fakeDb(rows(dbNow - 500)) as never, noStops)).worker.cpu, null);
});

test("every slot taken and the case's job still queued: it waits its turn, never 'no movement'", async () => {
  const mac = { id: "mac", ago: 3, chrome_ok: true, now: nowSec(), host: { at: nowSec(), slots: 2 } };
  const queued = kase({ status: "waiting_user", photos_done: true, active_job: "phase_b", active_state: "queued", idle_min: 55 });
  const fullHouse = await flowNow(scope, fakeDb([[queued], [mac], [{ n: 0 }], [{ worker: "mac", n: 1, jobs: 2 }], [{ n: 1 }], []]) as never, noStops); // 2 jobs of ONE case fill both slots
  assert.deepEqual({ state: fullHouse.cases[0].state, why: fullHouse.cases[0].why, act: fullHouse.cases[0].act }, { state: "run", why: "In the queue for a free Mac mini slot", act: null });
  // a free slot and still nothing for 55 minutes: that IS stuck
  const free = await flowNow(scope, fakeDb([[queued], [mac], [{ n: 0 }], [{ worker: "mac", n: 1 }], [{ n: 1 }], []]) as never, noStops);
  assert.equal(free.cases[0].state, "stop");
});

test("the API answers 404 and reads nothing without the admin session; with it: the data, never cached, test accounts only when asked", async () => {
  const { flowReply } = await import("./flow-route");
  const { demoFlow } = await import("./flow-place");
  const asked: boolean[] = [];
  const load = async (internal: boolean) => { asked.push(internal); return demoFlow(3); };
  const no = await flowReply(new URL("https://x/api/admin/flow?internal=1"), async () => false, load);
  assert.equal(no.status, 404); assert.equal(await no.text(), ""); assert.deepEqual(asked, []);
  const yes = await flowReply(new URL("https://x/api/admin/flow"), async () => true, load);
  assert.equal(yes.status, 200); assert.equal(yes.headers.get("cache-control"), "no-store"); assert.equal((await yes.json()).cases.length, 8);
  await flowReply(new URL("https://x/api/admin/flow?internal=1"), async () => true, load);
  assert.deepEqual(asked, [false, true]);
});

test("a case that stopped at a Merimen step with no job left keeps the ticks of what was already done", async () => {
  const stopped = kase({ status: "waiting_user", active_job: null });
  const stops = (async () => new Map([["c1", { kind: "ours", step: "phase_a", retry: true }]])) as unknown as Parameters<typeof flowNow>[2];
  const d = await flowNow(scope, fakeDb([[stopped], [{ id: "mac", ago: 3, chrome_ok: true, host: null }], [{ n: 0 }], [], [{ n: 1 }], [{ case_id: "c1", message: "Case created in Merimen" }]]) as never, stops);
  assert.deepEqual({ station: d.cases[0].station, state: d.cases[0].state, done: d.cases[0].jobsDone }, { station: "create", state: "stop", done: ["created"] });
});

test("a case that has its Merimen number is created, whatever its lines say: the stop is at the report", async () => {
  const stops = (async () => new Map([["c1", { kind: "ours", step: "phase_a", retry: true }]])) as unknown as Parameters<typeof flowNow>[2];
  const d = await flowNow(scope, fakeDb([[kase({ status: "waiting_user", active_job: null, in_merimen: true })], [{ id: "mac", ago: 3, chrome_ok: true, host: null }], [{ n: 0 }], [], [{ n: 1 }], []]) as never, stops);
  assert.deepEqual(jobsOf(d.cases[0]).slice(0, 2).map((j) => j.mark), ["done", "stop"]);
});

test("Mac mini quiet: a case whose job another ONLINE worker holds keeps moving; its own jobs (lease still fresh) go red", async () => {
  const rows = (by: string, otherAgo: number) => [[kase({ alive_by: by, active_state: "running" })],
    [{ id: "other", ago: otherAgo, chrome_ok: false, host: null }, { id: "mac", ago: 900, chrome_ok: true, host: { slots: 6 } }], [{ n: 0 }], [], [{ n: 1 }], []];
  assert.equal((await flowNow(scope, fakeDb(rows("other", 5)) as never, noStops)).cases[0].state, "run");
  assert.equal((await flowNow(scope, fakeDb(rows("mac", 5)) as never, noStops)).cases[0].why, "The Mac mini is offline");
  assert.equal((await flowNow(scope, fakeDb(rows("other", 500)) as never, noStops)).cases[0].why, "The Mac mini is offline");
});

test("slots not known yet (worker not updated): a queued job behind a running one is a queue, not 'no movement'", async () => {
  const queued = kase({ status: "waiting_user", photos_done: true, active_job: "phase_b", active_state: "queued", idle_min: 55 });
  const mac = { id: "mac", ago: 3, chrome_ok: true, host: null };
  const behind = await flowNow(scope, fakeDb([[queued], [mac], [{ n: 0 }], [{ worker: "mac", n: 1 }], [{ n: 1 }], []]) as never, noStops);
  assert.equal(behind.cases[0].why, "In the queue for a free Mac mini slot");
  const idle = await flowNow(scope, fakeDb([[queued], [mac], [{ n: 0 }], [], [{ n: 1 }], []]) as never, noStops);
  assert.equal(idle.cases[0].state, "stop");
});

test("a machine that sent host numbers but has been gone for over a week no longer holds the page", () => {
  const gone = { id: "old-mac", ago: (HOST_ROW_DAYS + 1) * 86400, host: { cpu: 1 }, chrome: true }, fresh = { id: "new-mac", ago: 4, host: null, chrome: true };
  assert.equal(pickWorker([gone, fresh])?.id, "new-mac");
});

test("the database filter lets through every sentence that ticks a job, for every job the page can tick", () => {
  // the worker's own sentences, as step-tasks.test.ts pins them; if the worker's wording changes, merimenDone and this list change together
  const lines = ["Case created in Merimen (REF 1)", "The case already exists in Merimen", "Adjuster Report saved", "Documents uploaded: 4", "Documents already in Merimen",
    "Photos: upload 12 · relabel 0 · reorder 0", "Parts and labour: 14 parts", "ticked 9 parts", "Estimate details set", "Estimate details saved",
    "Phase A done by the batch scripts. 照片命名台 ready.", "Ready to submit in Merimen by hand (Phase B done by the batch scripts)."];
  const ticked = new Set<string>();
  for (const l of lines) { const jobs = merimenDone(l); assert.ok(jobs.length, l); assert.ok(new RegExp(DONE_LINES).test(l), l); jobs.forEach((j) => ticked.add(j)); }
  for (const id of STATIONS) for (const j of STATION_INFO[id].jobs) if (j.id) assert.ok(ticked.has(j.id), j.id);
});

test("a retry or a failure line is not movement; a line that ticks a job always is", () => {
  const no = new RegExp(NOT_MOVING);
  for (const l of ["Trying again", "Trying again: the details were corrected", "Scan failed", "Worker error", "Phase B stopped. Parts and labour could not be ticked (Error 500)",
    "Phase A interrupted (XX1: createpar2 crashed: boom). It runs again by itself from where it stopped.", READ_AGAIN]) assert.ok(no.test(l), l);
  for (const l of ["Reading documents", "Received 1 file(s)", "Case created in Merimen", "Adjuster Report saved", "Documents uploaded", "Photos: upload 78 of 78", "42 parts ticked", "Estimate details saved", "== 8 DOC upload"]) assert.ok(!no.test(l), l);
});

test("two workshops and none confirmed yet: the case waits for the user at Create case, whatever the Mac mini does; a running job is never asked about", async () => {
  const w = [{ id: "macmini", chrome_ok: true, ago: 5000, now: nowSec(), host: null }];
  const ask = (async (ids: string[]) => new Set(ids)) as unknown as Parameters<typeof flowNow>[3];
  const d = await flowNow(scope, fakeDb([[kase({ active_state: "queued", idle_min: 300 }), kase({ id: "c2", active_state: "running" })], w, [], [], []]) as never, noStops, ask);
  assert.deepEqual([d.cases[0].station, d.cases[0].state, d.cases[0].why, d.cases[0].act], ["create", "wait", "Waiting for the user to confirm the workshop", "user"]);
  assert.equal(d.cases[1].state, "stop"); // the Mac mini is offline: not a workshop question
  const failing = (async () => { throw new Error("no table"); }) as unknown as Parameters<typeof flowNow>[3];
  const e = await flowNow(scope, fakeDb([[kase({ active_state: "queued" })], [{ ...w[0], ago: 3 }], [], [], []]) as never, noStops, failing);
  assert.equal(e.cases[0].state, "run");
});

test("a paused login is not hidden by a queued non-Merimen job", async () => {
  const w = [{ id: "macmini", chrome_ok: true, ago: 3, now: nowSec(), host: { slots: 6, at: nowSec() } }];
  const d = await flowNow(scope, fakeDb([[kase({ status: "waiting_user", active_job: "photo_model", active_state: "queued", paused_job: "phase_b" })], w, [], [], []]) as never, noStops);
  assert.deepEqual([d.cases[0].station, d.cases[0].state, d.cases[0].why], ["parts", "stop", "Paused: the Merimen login does not work"]);
});
