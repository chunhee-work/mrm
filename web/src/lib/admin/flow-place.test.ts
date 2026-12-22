import { test } from "node:test";
import assert from "node:assert/strict";
import { placeCase, pickWorker, countStations, lightOf, demoFlow, fmtIdle, jobsOf, STATIONS, STATION_INFO, SLOW_MIN, type FlowCaseIn } from "./flow-place";

const base: FlowCaseIn = { status: "uploaded", photosDone: false, pendingDoc: null, error: null, activeJob: null, stop: null, idleMin: 1, workerOnline: true };
const full = (o: Partial<FlowCaseIn>) => placeCase({ ...base, ...o });
/** where and why (who has to act is tested on its own) */
const at = (o: Partial<FlowCaseIn>) => { const { act: _act, ...rest } = full(o); return rest; };

test("a case travels the line in the order the work really happens", () => {
  assert.deepEqual(at({ status: "uploaded" }), { station: "upload", state: "run", why: null });
  assert.equal(at({ status: "reading" }).station, "read");
  assert.equal(at({ status: "phase_a", activeJob: "phase_a" }).station, "create");
  assert.equal(at({ status: "naming" }).station, "photos");
  assert.equal(at({ status: "phase_b", photosDone: true, activeJob: "phase_b" }).station, "parts");
  assert.equal(at({ status: "checking", photosDone: true }).station, "check");
  assert.deepEqual(at({ status: "done" }), { station: "ready", state: "done", why: null });
});

test("a case the user has not finished naming waits at the photo station, in amber", () => {
  assert.deepEqual(at({ status: "waiting_user" }), { station: "photos", state: "wait", why: "Waiting for the user to press Done" });
  // Done pressed, Phase B not picked up yet: it is next in the queue, so it is working, not waiting
  assert.deepEqual(at({ status: "waiting_user", photosDone: true }), { station: "parts", state: "run", why: null });
});

test("a missing document waits at the reading station and names the document", () => {
  assert.deepEqual(at({ status: "pending_doc", pendingDoc: "police report" }), { station: "read", state: "wait", why: "Missing document: police report" });
  assert.equal(at({ status: "pending_doc" }).why, "Missing document");
});

test("a worker stop stands at the step that broke, with its reason", () => {
  assert.deepEqual(at({ status: "phase_a", stop: { kind: "workshop", step: "phase_a" } }), { station: "create", state: "stop", why: "Workshop not found in Merimen" });
  assert.equal(at({ status: "phase_b", stop: { kind: "names", step: "phase_b" } }).station, "parts");
  assert.equal(at({ status: "checking", stop: { kind: "check", step: "checks" } }).station, "check");
  assert.equal(at({ status: "phase_b", stop: { kind: "ours", step: "phase_b", note: "XX1: finish.py crashed: boom" } }).why, "XX1: finish.py crashed: boom"); // the worker's own words, for us
  assert.equal(at({ status: "phase_b", stop: { kind: "ours", step: "phase_b" } }).why, "Our side broke (worker error)"); // a job that failed without a line
});

test("a failed read is stuck at the reading station", () => {
  assert.deepEqual(at({ status: "failed", error: "No registration card" }), { station: "read", state: "stop", why: "No registration card" });
  assert.equal(at({ status: "failed" }).why, "The documents could not be read");
});

test("worker offline: only the stations the worker runs stop", () => {
  assert.deepEqual(at({ status: "phase_a", activeJob: "phase_a", workerOnline: false }), { station: "create", state: "stop", why: "The Mac mini is offline" });
  assert.equal(at({ status: "reading", workerOnline: false }).state, "run");
  assert.equal(at({ status: "waiting_user", workerOnline: false }).state, "wait");
});

test("no movement for a long time counts as stuck", () => {
  assert.equal(at({ status: "reading", idleMin: SLOW_MIN - 1 }).state, "run");
  assert.deepEqual(at({ status: "reading", idleMin: 95 }), { station: "read", state: "stop", why: "No movement for 2 h" });
  // a user who takes long to name photos is not a fault
  assert.equal(at({ status: "waiting_user", idleMin: 5000 }).state, "wait");
  assert.equal(fmtIdle(0), "1 min"); assert.equal(fmtIdle(45), "45 min"); assert.equal(fmtIdle(3 * 1440), "3 d");
});

test("station counts and lights", () => {
  const counts = countStations([{ station: "parts", state: "run" }, { station: "parts", state: "stop" }, { station: "photos", state: "wait" }, { station: "ready", state: "done" }], 9);
  const by = Object.fromEntries(counts.map((c) => [c.id, c]));
  assert.deepEqual(by.parts, { id: "parts", run: 1, wait: 0, stop: 1, total: 2 });
  assert.equal(by.ready.total, 9);
  assert.equal(lightOf(by.parts), "stop"); assert.equal(lightOf(by.photos), "wait"); assert.equal(lightOf(by.upload), "idle");
  assert.equal(lightOf({ id: "read", run: 1, wait: 1, stop: 0, total: 2 }), "run");
});

test("the demo only uses real stations and keeps one case stuck", () => {
  for (const tick of [0, 9, 40, 200]) {
    const d = demoFlow(tick);
    assert.equal(d.cases.length, 8);
    for (const c of d.cases) assert.ok(STATIONS.includes(c.station));
  }
  assert.ok(demoFlow(200).cases.some((c) => c.state === "stop" && c.why));
});

test("the Mac mini's numbers: read when fresh, blank when stale or wrong", async () => {
  const { hostOf, HOST_FRESH_SEC } = await import("./flow-place");
  const now = 1_800_000_000, raw = { at: now - 10, cpu: 23.5, gpu: 9, mem_used_gb: 10.2, mem_total_gb: 24, disk_used_gb: 148.3, disk_total_gb: 228.3, cores: 10, chip: " Apple M4 ", slots: 6 };
  assert.deepEqual(hostOf(raw, now), { slots: 6, cpu: 23.5, gpu: 9, memUsedGb: 10.2, memTotalGb: 24, diskUsedGb: 148.3, diskTotalGb: 228.3, chip: "Apple M4", cores: 10 });
  // a dial that stopped moving is not shown; what the machine is (chip, cores, slots) still is
  assert.deepEqual(hostOf({ ...raw, at: now - HOST_FRESH_SEC - 1 }, now), { slots: 6, cpu: null, gpu: null, memUsedGb: null, memTotalGb: null, diskUsedGb: null, diskTotalGb: null, chip: "Apple M4", cores: 10 });
  // no GPU reading (Linux), nonsense values, nothing at all
  assert.equal(hostOf({ ...raw, gpu: null }, now).gpu, null);
  assert.equal(hostOf({ ...raw, cpu: 400 }, now).cpu, null);
  assert.equal(hostOf({ ...raw, slots: "6" }, now).slots, null);
  for (const bad of [null, undefined, "x", 3, []]) assert.equal(hostOf(bad, now).cpu, null);
});

test("the demo's Mac mini never has more cases in hand than it has slots", () => {
  for (const tick of [0, 5, 9, 20, 46]) { const w = demoFlow(tick).worker; assert.ok(w.slots !== null && w.busy <= w.slots && w.cpu !== null && w.cpu <= 100); }
});

test("the jobs of a Merimen step are ticked from what the worker reported; other steps are only described", () => {
  const marks = (c: Parameters<typeof jobsOf>[0]) => jobsOf(c).map((j) => j.mark);
  assert.deepEqual(marks({ station: "create", state: "run", jobsDone: ["created", "report"] }), ["done", "done", "now", "todo"]);
  assert.deepEqual(marks({ station: "create", state: "stop", jobsDone: ["created"] }), ["done", "stop", "todo", "todo"]);
  assert.deepEqual(marks({ station: "photos", state: "wait", jobsDone: [] }), ["plain", "plain", "plain"]);
  // every job the page ticks is one the worker's sentences can report (step-tasks.ts)
  const known = ["created", "report", "docsUp", "photosUp", "parts", "estimate"];
  for (const id of STATIONS) for (const j of STATION_INFO[id].jobs) if (j.id) assert.ok(known.includes(j.id), j.id);
});

test("who has to act: the user for what the user can fix, us for the rest, nobody while it moves", () => {
  assert.equal(full({ status: "pending_doc", pendingDoc: "police report" }).act, "user");
  assert.equal(full({ status: "phase_b", photosDone: true, activeJob: "phase_b", stop: { kind: "workshop", step: "phase_b" } }).act, "user");
  assert.equal(full({ status: "phase_b", photosDone: true, activeJob: "phase_b", stop: { kind: "ours", step: "phase_b" } }).act, "us");
  assert.equal(full({ status: "phase_b", photosDone: true, activeJob: "phase_b", workerOnline: false }).act, "us");
  assert.equal(full({ status: "reading" }).act, null);
});

test("read but Phase A not queued yet: the case stands at Create case, and stops there when the Mac mini is offline", () => {
  assert.deepEqual(at({ status: "phase_a" }), { station: "create", state: "run", why: null });
  assert.deepEqual(at({ status: "phase_a", workerOnline: false }), { station: "create", state: "stop", why: "The Mac mini is offline" });
  assert.deepEqual(at({ status: "phase_a", idleMin: SLOW_MIN + 5 }).state, "stop");
});

test("a job parked because the Merimen login is blocked is a stop at its step, for the user to fix, not a moving car", () => {
  assert.deepEqual(full({ status: "waiting_user", photosDone: true, pausedJob: "phase_b" }), { station: "parts", state: "stop", why: "Paused: the Merimen login does not work", act: "user" });
  assert.equal(at({ status: "phase_a", pausedJob: "phase_a" }).station, "create");
  // a newer job is queued or running again: the pause is over
  assert.equal(at({ status: "phase_b", photosDone: true, pausedJob: "phase_b", activeJob: "phase_b" }).state, "run");
});

test("pickWorker: the Mac mini by its id, even when another worker sent host numbers later", () => {
  const host = { at: 1 };
  const rows = [{ id: "photo-box", ago: 2, host }, { id: "macmini", ago: 30, host }];
  assert.equal(pickWorker(rows, "macmini")?.id, "macmini");
  assert.equal(pickWorker(rows, "other")?.id, "photo-box"); // no row of that id: newest host row, as before
  assert.equal(pickWorker([{ id: "macmini", ago: null, host }, { id: "photo-box", ago: 2, host }], "macmini")?.id, "photo-box");
});
