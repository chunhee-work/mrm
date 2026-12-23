import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { jobNow, merimenDone, stepTasks } from "./step-tasks";

const flat = (t: ReturnType<typeof stepTasks>) => Object.entries(t).map(([s, l]) => `${s}:${l.map((x) => (x.done ? "+" : "-")).join("")}`).join(" ");

test("reading: only files received", () => assert.equal(flat(stepTasks({ status: "reading" }, null)), "docs:+- photos:--- merimen:------- done:-"));
test("missing document: files received and read", () => assert.equal(flat(stepTasks({ status: "pending_doc", deskTotal: 8, deskConfirm: 3 }, null)), "docs:++ photos:+-- merimen:------- done:-"));
test("photos all named, Done not pressed", () => assert.equal(flat(stepTasks({ status: "waiting_user", deskTotal: 8, deskConfirm: 0 }, null)), "docs:++ photos:++- merimen:------- done:-"));
test("in Merimen: the worker lines tick the Merimen jobs", () => {
  const ev = [{ message: "Case created in Merimen. check by hand: the manager; Adjuster Report saved: check by hand: PIAM IPD code; Documents uploaded: 3" }];
  assert.equal(flat(stepTasks({ status: "phase_a", deskTotal: 8, photosDone: true, inMerimen: true }, ev)), "docs:++ photos:+++ merimen:++++--- done:-");
});
test("finished: everything done", () => assert.equal(flat(stepTasks({ status: "done" }, [])), "docs:++ photos:+++ merimen:+++++++ done:+"));
test("a practice run ticks nothing", () => assert.deepEqual(merimenDone("Phase A dry-run only. Merimen was not changed. Photos, dry run (Merimen not changed): would upload 78 · relabel 0 · reorder 0 Adjuster Report saved"), []));
test("photo and parts lines", () => {
  assert.deepEqual(merimenDone("Phase B: Photos: upload 0 · relabel 4 · reorder 2; Parts and labour: 12 parts; Estimate details set"), ["photosUp", "parts", "estimate"]);
  assert.deepEqual(merimenDone("Phase B stopped. Photos not touched: after the upload Merimen has 85 photos and 33 mismatches (plan 78)"), []);
});
test("the batch scripts' line of a finished phase ticks its jobs; a stop, a put-back and a test run tick nothing", () => {
  const a = "Phase A done by the batch scripts. 照片命名台 ready.", b = "Ready to submit in Merimen by hand (Phase B done by the batch scripts).";
  assert.deepEqual(merimenDone(`${a} 2 to check in Merimen before submitting, one line each.`), ["created", "report", "docsUp", "photosUp"]);
  assert.deepEqual(merimenDone(b), ["photosUp", "parts", "estimate"]);
  for (const m of ["Phase A stopped on our side after 9 tries over about 12 hours. x", "Phase B interrupted (x). It runs again by itself from where it stopped.",
    "Phase A test run (TEST=1): Merimen was not changed.", "Phase B test run (TEST=1): the plan was made, Merimen was not changed."]) assert.deepEqual(merimenDone(m), [], m);
  const c = { status: "phase_b", deskTotal: 8, photosDone: true, inMerimen: true };
  assert.equal(flat(stepTasks(c, [{ message: a }])), "docs:++ photos:+++ merimen:+++++-- done:-", "Phase B is at the parts");
  assert.equal(flat(stepTasks({ ...c, status: "checking" }, [{ message: a }, { message: b }])), "docs:++ photos:+++ merimen:+++++++ done:-");
  const worker = readFileSync(new URL("../../../worker/autopilot_worker/mac_phase.py", import.meta.url), "utf8");
  for (const m of [a, b]) assert.ok(worker.includes(`event="${m}"`), `mac_phase.py says something else now: ${m}`);
});
test("what Phase A had to leave in Merimen gets no tick, and the ring stays with the work that goes on", () => {
  const a = (left: string) => `Phase A done by the batch scripts. 照片命名台 ready. Not complete in Merimen yet: ${left}. 1 to check in Merimen before submitting, one line each.`;
  assert.deepEqual(merimenDone(a("documents")), ["created", "report", "photosUp"]);
  assert.deepEqual(merimenDone(a("documents, photos")), ["created", "report"]);
  assert.deepEqual(merimenDone(a("report, documents, photos")), ["created"]);
  assert.match(readFileSync(new URL("../../../worker/autopilot_worker/mac_phase.py", import.meta.url), "utf8"), /Not complete in Merimen yet: \{', '\.join\(run\.unfinished\)\}\./);
  const c = { status: "phase_b", deskTotal: 8, photosDone: true, inMerimen: true }, b = "Ready to submit in Merimen by hand (Phase B done by the batch scripts).";
  const now = (status: string, ...said: string[]) => jobNow(stepTasks({ ...c, status }, said.map((message) => ({ message }))).merimen, status);
  assert.equal(now("phase_b", a("documents")), "parts");              // the documents are behind, nobody works on them
  assert.equal(now("phase_b", a("documents, photos")), "photosUp");   // Phase B finishes the photos first
  assert.equal(now("phase_b", a("report, documents")), "parts");
  assert.equal(now("checking", a("documents, photos"), b), undefined);
  assert.equal(flat(stepTasks({ ...c, status: "checking" }, [{ message: a("documents, photos") }, { message: b }])), "docs:++ photos:+++ merimen:+++-+++ done:-");
  assert.equal(flat(stepTasks({ ...c, status: "done" }, [{ message: a("documents") }, { message: b }])), "docs:++ photos:+++ merimen:+++++++ done:+", "done is done");
  assert.equal(jobNow(stepTasks({ ...c, status: "phase_a", inMerimen: false }, []).merimen, "phase_a"), "created");
  assert.equal(now("phase_b", "Phase A done by the batch scripts. 照片命名台 ready."), "parts");
  assert.equal(jobNow(stepTasks({ status: "reading" }, null).docs, "reading"), "read");
});
test("a failed read is not read", () => assert.equal(flat(stepTasks({ status: "failed" }, [{ message: "Scan failed" }])), "docs:+- photos:--- merimen:------- done:-"));
test("the workshop waits for Confirm", () => {
  assert.equal(flat(stepTasks({ status: "phase_a", deskTotal: 8, photosDone: true, wsAsk: true }, null)), "docs:++ photos:+++ merimen:------- done:-");
  assert.equal(flat(stepTasks({ status: "phase_a", deskTotal: 8, photosDone: true, wsAsk: false }, null)), "docs:++ photos:+++ merimen:+------ done:-");
});
