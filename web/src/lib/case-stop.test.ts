import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { classifyStop, joinStops, OUR_STOP, STOP_HEAD, STOP_LINE, stopHref, stopSay } from "./case-stop";
import { DICTS } from "./i18n";

const TRIES = "9 tries over about 12 hours";
// the sentences as the worker writes them (worker/autopilot_worker/mac_phase.py, mac_run.py, loop.py, store.py, tools/batch/phase_a.py)
const NOW: [string, string, string | null][] = [
  // what the firm's user can mend: straight to that box, and saving it runs the case again
  ["Phase A stopped. NCH5773: Merimen's list has no Manager with the name saved on the Details page: correct the name there, then run the case again", "names", "/details?fix=manager"],
  ["Phase A stopped. NCH5773: Merimen's list has no Adjuster with the name saved on the Details page: correct the name there, then run the case again", "names", "/details?fix=adjuster"],
  ["Phase A stopped. NCH5773: Merimen's list has no Manager or Adjuster with the name saved on the Details page: correct", "names", "/details?fix=manager"],
  ["Phase A stopped. profile_incomplete (manager and adjuster)", "names", "/details?fix=manager"],
  ["Phase A stopped. STOP: workshop not matched -> ['NCH5773 FILL ws=no rep=']", "workshop", "/details?fix=workshop"],
  ["Phase A stopped. workshop_missing (the case's workshop has no name)", "workshop", "/details?fix=workshop"],
  // Merimen may hold a case of this car already: never run again blindly
  ["Phase A stopped. STOP: XX1 not created again: an earlier submit of this batch did not report its result and the worklist shows no new case of this plate: a case without an Adjuster may exist (playbook 02)", "check", null],
  ["Phase A stopped. STOP: XX1 no case in the worklist after the submit: Execution context was destroyed (a case may exist, playbook 02)", "check", null],
  ["Phase A stopped. STOP: XX1 not created: another website case already made open case 123 (c2) of this plate (playbook 02)", "check", null],
  ["Phase A stopped. STOP: XX1 not created: another website case (c2) pressed Create for this plate and its result is not known: this one may be the same claim (playbook 02)", "check", null],
  ["Phase A stopped. STOP: XX1 not created: 2 new open cases of this plate since this batch's submit (1, 2) (playbook 02)", "check", null],
  ["Stopped: a step tab reached another Merimen case. A person checks this case and that one in Merimen", "check", null],
  // ours
  [`Phase A stopped on our side after ${TRIES}. STOP: XX1 not created: Merimen did not accept the form: ["Branch is required"]`, "ours", null],
  [`Phase A stopped on our side after ${TRIES}. This account has no worker Chrome yet: on the worker host map its Chrome port to a Merimen account in MRM_PORT_ACCOUNTS (for example 9322:TC0607)`, "ours", null],
  [`Phase A stopped on our side after ${TRIES}. the rules checkout has local changes, so its commit would not say what ran. Rules: abc1234`, "ours", null],
  [`Phase B stopped on our side after ${TRIES}. XX1: Step 2 plan not written (the planning agent ended with code 1: Credit balance is too low)`, "ours", null],
  [`Phase B stopped on our side after ${TRIES}. a script was stopped from outside`, "ours", null],
  ["Phase A stopped on our side. STOP: XX1 not created: the car make ACME is not in Merimen's list of makes", "ours", null],
  ["Phase A stopped on our side. insurer_lonpac (reuse the spare Lonpac case, do not create a new one)", "ours", null],
  ["Phase A stopped. phase_a.py ended with code 1", "ours", null], // a driver that does not know its try (a tool)
  ["Stopped: a step tried to change the logged-in Merimen tab. Nothing was done on it; a person checks this case", "ours", null],
  [`Stopped after ${TRIES}. It will not be tried again by itself.`, "ours", null],
  ["Worker error", "ours", null],
];
// rows written before 2026-12-22, when the worker asked for more: whatever they ask, the user is asked for nothing now
const BEFORE: [string, string, string | null][] = [
  ["Phase A stopped. This account has no worker Chrome the batch scripts know (9222-9225)", "ours", null],
  ["Phase B stopped. XX1: Step 2 plan not written (the planning agent is not installed on the worker host)", "ours", null],
  ["Phase A stopped. STOP: XX1 rates not saved (Part Discount 10 / Special 0 / Labour 30 not read back after two tries)", "ours", null],
  ["Phase A stopped. The car colour was not found in the photos: add a clear photo of the whole car, then press Try again", "ours", null],
  ["Phase A stopped. STOP: XX1 not created: another website case already made open case 123 (c2) of this plate, check by hand (playbook 02)", "check", null],
  ["Phase A stopped. STOP: XX1 no case in the worklist after the submit: Execution context was destroyed (a case may exist: check Merimen by hand, playbook 02)", "check", null],
  ["Phase A stopped. STOP: XX1 case 123 was made by this batch but is not in the worklist: set the case's Adjuster in Merimen by hand (correct the name on the Details page too if Merimen does not have it), then press Try again (playbook 02)", "ours", null],
  ["Phase A stopped. XX1: no Merimen model option in the MYVI family, pick it by hand (playbook 12)", "ours", null],
  ["Phase A stopped. XX1: Adjuster Report fields still pink: A, B", "ours", null],
  ["Phase B stopped. BNN6055: A save on Select Parts was not confirmed, so the estimate was not filled: press Try again without changing anything. Cause: STOP: Next did not reach the estimate page in 30 s", "ours", null],
  ["Phase B stopped. XX1: photos in Merimen do not match the final names (10 of 12, 2 out of place): press 完成 twice (取消完成, then 完成) and the order is fixed by photo name on its own", "ours", null],
  ["Phase B stopped. XX1: SIDE MIRROR GLASS: no price found. Check and type its price in Merimen, then press 完成 again", "ours", null],
  ["Phase B stopped. XX1: door hinge side unclear: hinge.jpg. Write Upper/Lower and the side in its comment in Merimen, then press 完成 again", "ours", null],
  ["Phase B: Estimate details saved in 3 min. Not submitted, 2 to fix: paint hours missing; qty of BUMPER", "ours", null],
  ["Merimen logged out 3 times in 30 min: Phase A is not tried again by itself.", "ours", null],
  ["Stopped after 4 tries", "ours", null],
];

test("every worker stop line is one kind, with the page its button leads to", () => {
  for (const [line, kind, href] of [...NOW, ...BEFORE]) {
    const s = classifyStop(line, "phase_a");
    assert.equal(s.kind, kind, line);
    assert.equal(stopHref(s), href, line);
    assert.match(line, new RegExp(STOP_LINE), line); // the list query finds it
  }
  assert.deepEqual(classifyStop(null, "phase_b"), { kind: "ours", step: "phase_b", retry: true }); // a job that failed without a line
});

test("only a name on the Details page is the user's to mend; Try again is on our stops, never where a second case could be made", () => {
  for (const [line, kind] of [...NOW, ...BEFORE]) {
    const s = classifyStop(line, "phase_b");
    assert.equal(!!s.field, kind === "names" || kind === "workshop", line);
    assert.equal(s.retry, kind === "ours", line);
  }
});

test("our own stop stays ours, whatever its reason quotes", () => {
  for (const why of ["XX1: Merimen's list has no Manager", "Merimen said: workshop not matched", "case 123 was made by this batch, but the worklist does not show it: a case may exist"]) {
    const s = classifyStop(`Phase A stopped on our side after ${TRIES}. ${why}`, "phase_a");
    assert.equal(s.kind, "ours", why);
    assert.equal(s.retry, true, why);
    assert.equal(s.note, why); // the phase and the tries in front are taken off
  }
});

test("the pattern for our own stops is the sentence the worker writes", () => {
  const mac = readFileSync(new URL("../../../worker/autopilot_worker/mac_phase.py", import.meta.url), "utf8");
  assert.ok(mac.includes('f" on our side after {tried(n)}"') && mac.includes('" on our side"'), "mac_phase.py writes other words now: change OUR_STOP with it");
  const store = readFileSync(new URL("../../../worker/autopilot_worker/store.py", import.meta.url), "utf8"), jobs = readFileSync(new URL("../../../worker/autopilot_worker/jobs.py", import.meta.url), "utf8");
  assert.ok(store.includes('f"Stopped after {tried(attempts)}. It will not be tried again by itself."') && jobs.includes('return f"{attempts} tries over about "'), "store.py / jobs.py write other words now: change OUR_STOP with it");
  for (const [line, kind] of NOW) if (new RegExp(OUR_STOP).test(line)) assert.equal(kind, "ours", line);
  assert.ok(NOW.filter(([l]) => new RegExp(OUR_STOP).test(l)).length >= 6);
  for (const old of ["Stopped after 4 tries", "Stopped after 3 tries (it waited 30 s, 2 min and 10 min in between). It will not be tried again by itself."]) assert.doesNotMatch(old, new RegExp(OUR_STOP)); // written for login waits and person stops too
});

test("the worker's own reason comes along for us, without the phase in front", () => {
  assert.equal(classifyStop("Phase A stopped on our side. STOP: XX1 not created: the car make ACME is not in Merimen's list of makes", "phase_a").note, "STOP: XX1 not created: the car make ACME is not in Merimen's list of makes");
  assert.equal(classifyStop("Phase B stopped. XX1: finish.py crashed: boom", "phase_b").note, "XX1: finish.py crashed: boom");
  assert.equal(classifyStop("Phase A stopped. STOP: XX1 not created: 2 new open cases of this plate since this batch's submit (1, 2)", "phase_a").note, "STOP: XX1 not created: 2 new open cases of this plate since this batch's submit (1, 2)");
  assert.equal(classifyStop(NOW[0][0], "phase_a").note, undefined);
});

test("a stop that stands in two rows is one line again (case_lines.event_rows cuts at 400 characters); nothing else is joined", () => {
  const at = new Date("2026-12-23T04:00:00Z"), later = new Date("2026-12-23T04:00:01Z");
  const row = (message: string, o: { at?: Date; step?: string } = {}) => ({ id: 0, at: o.at ?? at, step: o.step ?? "phase_a", message });
  const said = (rows: ReturnType<typeof row>[]) => joinStops(rows).map((r) => r.message);
  const why = "STOP: XX1 not created: workshop not matched: ACME MOTOR SDN BHD";
  assert.deepEqual(said([row("== 1 create"), row("Phase A stopped."), row(why), row("Trying again", { at: later })]), ["== 1 create", `Phase A stopped. ${why}`, "Trying again"]);
  assert.equal(classifyStop(said([row("Phase A stopped."), row(why)])[0], "phase_a").kind, "workshop"); // alone, the first row reads as our side
  assert.deepEqual(said([row(`Phase A stopped on our side after ${TRIES}.`), row("XX1: boom")]), [`Phase A stopped on our side after ${TRIES}. XX1: boom`]);
  for (const kept of [[row("Phase A stopped."), row("Trying again", { at: later })], [row("Phase A stopped."), row("Worker error", { step: "photo_model" })], // another write, another step
    [row(`Phase A stopped. ${why}`), row("NOTE XX1: check")], [row("Phase A done by the batch scripts. x"), row("NOTE XX1: check")], [row("Phase A stopped.")], []]) assert.deepEqual(joinStops(kept), kept);
  for (const [line] of [...NOW, ...BEFORE]) assert.doesNotMatch(line, new RegExp(STOP_HEAD), line); // a whole stop is never taken for the first half of one
});

test("lines that are not a stop are not found by the list query", () => {
  for (const ok of ["Phase A done by the batch scripts. 照片命名台 ready.", "Phase A interrupted (the worker was restarted). It runs again by itself from where it stopped.", "Phase B interrupted (XX1: finish.py crashed: boom). It runs again by itself from where it stopped.", "Phase B not continued: 完成 was taken back", "Case created in Merimen", "NOTE XX1: the car's colour could not be read from the photos: check it in the Adjuster Report before submitting"]) assert.doesNotMatch(ok, new RegExp(STOP_LINE));
});

test("a workshop stop leads to the case's own workshop box", () => {
  const s = classifyStop("Phase A stopped. STOP: workshop not matched -> ['X FILL rep=']", "phase_a");
  assert.equal(stopHref({ ...s, slot: 2 }), "/details?fix=workshop&slot=2");
  assert.equal(stopHref(s), "/details?fix=workshop");
});

test("each stop has its short sentence and its full one in every language", () => {
  const all = [...new Set([...NOW, ...BEFORE].map(([l]) => stopSay(classifyStop(l, "phase_a"))))].sort();
  assert.deepEqual(all, ["stop.adjuster", "stop.check", "stop.manager", "stop.ours", "stop.workshop"]);
  for (const l of ["en", "zh", "ms"] as const) {
    const d = DICTS[l] as Record<string, string>;
    for (const k of all) assert.ok(d[k] && d[`${k}.why`], `${l} ${k}`);
  }
});
