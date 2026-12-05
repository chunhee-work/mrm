import { test } from "node:test";
import assert from "node:assert/strict";
import { placeCase, countStations, lightOf, demoFlow, fmtIdle, STATIONS, SLOW_MIN, type FlowCaseIn } from "./flow-place";

const base: FlowCaseIn = { status: "uploaded", photosDone: false, pendingDoc: null, error: null, activeJob: null, stop: null, idleMin: 1, workerOnline: true };
const at = (o: Partial<FlowCaseIn>) => placeCase({ ...base, ...o });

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
  assert.equal(at({ status: "phase_b", stop: { kind: "hand", step: "phase_b", note: "Fix the paint line" } }).why, "Fix the paint line");
});

test("a failed read is stuck at the reading station", () => {
  assert.deepEqual(at({ status: "failed", error: "No registration card" }), { station: "read", state: "stop", why: "No registration card" });
  assert.equal(at({ status: "failed" }).why, "The documents could not be read");
});

test("worker offline: only the stations the worker runs stop", () => {
  assert.deepEqual(at({ status: "phase_a", activeJob: "phase_a", workerOnline: false }), { station: "create", state: "stop", why: "The worker is offline" });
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
  const now = 1_800_000_000, raw = { at: now - 10, cpu: 23.5, gpu: 9, mem_used_gb: 10.2, mem_total_gb: 24, cores: 10, chip: " Apple M4 ", slots: 6 };
  assert.deepEqual(hostOf(raw, now), { slots: 6, cpu: 23.5, gpu: 9, memUsedGb: 10.2, memTotalGb: 24, chip: "Apple M4", cores: 10 });
  // a dial that stopped moving is not shown; what the machine is (chip, cores, slots) still is
  assert.deepEqual(hostOf({ ...raw, at: now - HOST_FRESH_SEC - 1 }, now), { slots: 6, cpu: null, gpu: null, memUsedGb: null, memTotalGb: null, chip: "Apple M4", cores: 10 });
  // no GPU reading (Linux), nonsense values, nothing at all
  assert.equal(hostOf({ ...raw, gpu: null }, now).gpu, null);
  assert.equal(hostOf({ ...raw, cpu: 400 }, now).cpu, null);
  assert.equal(hostOf({ ...raw, slots: "6" }, now).slots, null);
  for (const bad of [null, undefined, "x", 3, []]) assert.equal(hostOf(bad, now).cpu, null);
});

test("the demo's Mac mini never has more cases in hand than it has slots", () => {
  for (const tick of [0, 5, 9, 20, 46]) { const w = demoFlow(tick).worker; assert.ok(w.slots !== null && w.busy <= w.slots && w.cpu !== null && w.cpu <= 100); }
});
