import test from "node:test";
import assert from "node:assert/strict";
import { fallbackOf, modelState, namingOwner, photoWorkerOn, STUCK_MS } from "./worker";

test("PHOTO_WORKER switch", () => {
  assert.equal(photoWorkerOn({}), false);
  assert.equal(photoWorkerOn({ PHOTO_WORKER: "on" }), true);
});

test("fallback setting: anything but ask is off", () => {
  assert.equal(fallbackOf("ask"), "ask");
  assert.equal(fallbackOf("off"), "off");
  assert.equal(fallbackOf(null), "off");
  assert.equal(fallbackOf("claude"), "off");
});

test("model state for a case", () => {
  const hb = 10_000;
  assert.equal(modelState({ waiting: 0, job: null, heartbeatAgeMs: null, reading: false }), "idle");
  assert.equal(modelState({ waiting: 3, job: null, heartbeatAgeMs: hb, reading: true }), "naming"); // the read queues it at its end
  assert.equal(modelState({ waiting: 3, job: null, heartbeatAgeMs: hb, reading: false }), "unavailable");
  assert.equal(modelState({ waiting: 3, job: { state: "done", ageMs: 0 }, heartbeatAgeMs: hb, reading: true }), "naming"); // read again
  assert.equal(modelState({ waiting: 3, job: { state: "queued", ageMs: 1000 }, heartbeatAgeMs: hb, reading: false }), "naming");
  assert.equal(modelState({ waiting: 3, job: { state: "running", ageMs: STUCK_MS * 3 }, heartbeatAgeMs: hb, reading: false }), "naming"); // a long case on a live worker
  assert.equal(modelState({ waiting: 3, job: { state: "queued", ageMs: STUCK_MS }, heartbeatAgeMs: STUCK_MS, reading: false }), "unavailable");
  assert.equal(modelState({ waiting: 3, job: { state: "queued", ageMs: STUCK_MS }, heartbeatAgeMs: null, reading: false }), "unavailable");
  assert.equal(modelState({ waiting: 3, job: { state: "queued", ageMs: 1000 }, heartbeatAgeMs: STUCK_MS - 1, reading: false }), "naming"); // a short worker restart is no failure
  assert.equal(modelState({ waiting: 3, job: { state: "queued", ageMs: 0 }, heartbeatAgeMs: STUCK_MS * 12, reading: false }), "unavailable"); // a Retry on a long-dead worker
  assert.equal(modelState({ waiting: 3, job: { state: "queued", ageMs: STUCK_MS * 3 }, heartbeatAgeMs: hb, reading: false }), "naming"); // behind other cases on a live worker
  for (const state of ["failed", "cancelled", "done", "paused"]) assert.equal(modelState({ waiting: 1, job: { state, ageMs: 0 }, heartbeatAgeMs: hb, reading: false }), "unavailable");
});

test("Claude names photos only when asked, allowed and the model is not available", () => {
  assert.equal(namingOwner({ photoWorker: false, fallback: "off", state: "idle", askedClaude: false }), "claude"); // the switch is off
  // owner 2026-12-01: a missing heartbeat, a failed job: still never Claude by itself
  for (const state of ["naming", "unavailable", "idle"] as const) {
    assert.equal(namingOwner({ photoWorker: true, fallback: "off", state, askedClaude: false }), "worker");
    assert.equal(namingOwner({ photoWorker: true, fallback: "ask", state, askedClaude: false }), "worker");
    assert.equal(namingOwner({ photoWorker: true, fallback: "off", state, askedClaude: true }), "worker");
  }
  assert.equal(namingOwner({ photoWorker: true, fallback: "ask", state: "naming", askedClaude: true }), "worker");
  assert.equal(namingOwner({ photoWorker: true, fallback: "ask", state: "unavailable", askedClaude: true }), "claude");
  // after the model's photos are done, the photos Claude failed on still get Claude's second try
  assert.equal(namingOwner({ photoWorker: true, fallback: "ask", state: "idle", askedClaude: true }), "claude");
});
