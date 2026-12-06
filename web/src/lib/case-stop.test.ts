import test from "node:test";
import assert from "node:assert/strict";
import { classifyStop, STOP_LINE, stopHref } from "./case-stop";

// the sentences as the worker writes them (worker/autopilot_worker/mac_phase.py, mac_run.py, loop.py, tools/batch/phase_a.py)
const LINES: [string, string, string | null][] = [
  ["Phase A stopped. NCH5773: Merimen's list has no Manager with the name saved on the Details page: correct the name there, then run the case again", "names", "/details?fix=manager"],
  ["Phase A stopped. NCH5773: Merimen's list has no Adjuster with the name saved on the Details page: correct the name there, then run the case again", "names", "/details?fix=adjuster"],
  ["Phase A stopped. NCH5773: Merimen's list has no Manager or Adjuster with the name saved on the Details page: correct", "names", "/details?fix=manager"],
  ["Phase A stopped. profile_incomplete (manager and adjuster)", "names", "/details?fix=manager"],
  ["Phase A stopped. STOP: workshop not matched -> ['NCH5773 FILL ws=no rep=']", "workshop", "/details?fix=workshop"],
  ["Phase A stopped. workshop_missing (the case's workshop has no name)", "workshop", "/details?fix=workshop"],
  ["Phase A stopped. STOP: NCH5773 not created again: an earlier submit of this batch did not report its result", "check", null],
  ["Phase A stopped. This account has no worker Chrome the batch scripts know (9222-9225)", "check", null], // only we can set that up
  ["Phase A stopped. This account has no worker Chrome yet: on the worker host map its Chrome port to a Merimen account in MRM_PORT_ACCOUNTS (for example 9322:TC0607), or list the org in WORKER_ORG_ACCOUNTS, and restart the worker", "check", null],
  ["Phase A stopped. the rules checkout has local changes, so its commit would not say what ran. Rules: abc1234", "check", null],
  ["Phase B stopped. the rules checkout is not on main (dev), so the owner's rules would not arrive.", "check", null],
  ["Phase B stopped. XX1: Step 2 plan not written (the planning agent is not installed on the worker host)", "check", null],
  ["Phase A stopped. ~/mrm-bot could not be brought to the rules commit. Rules: abc1234 (sync.sh install failed: TimeoutExpired)", "check", null],
  ["Phase B stopped. XX1: Step 2 plan not written (the planning agent ran over its time)", "ours", null],
  ["Phase B stopped. XX1: Step 2 plan not written (the planning agent wrote no final plan)", "ours", null],
  ["Phase A stopped. XX1: Step 2 catalogue not written by phase_a.py (step 12)", "ours", null],
  ["Phase A stopped. XX1: phase_a.py wrote no final photo names (step 9)", "ours", null],
  ["Phase A stopped. STOP: XX1 rates not saved (Part Discount 10 / Special 0 / Labour 30 not read back after two tries)", "merimen", null],
  ["Phase A stopped. The car colour could not be read: the photo reader gave no answer, press Retry", "ours", null],
  ["Phase B stopped. BNN6055: A save on Select Parts was not confirmed, so the estimate was not filled: press Try again without changing anything. Cause: STOP: Next did not reach the estimate page in 30 s (Save & Edit Estimates may not have gone through)", "hand", null],
  ["Phase B stopped. BNN6055: A save on Select Parts was not confirmed twice in a row: in Merimen tick the parts, labour N/R and misc, press Save, each Thatcham Apply & Submit and Next on Select Parts, then on the estimate add the manual rows, conditions, misc, paint, qty and comments by hand, then press Try again (only the final checks run then). Cause: STOP: gonext.mjs failed: Merimen crashed: could not be read", "hand", null],
  ["Phase A stopped. The car colour was not found in the photos: add a clear photo of the whole car, then press Try again", "hand", null],
  // PR 260 (Mac live-test port): finish.py NOT DELETED, both forms, and the hand-tick sentence keep their "by hand" note
  ["Phase B stopped. XX1: Some parts or misc did not stay ticked on Select Parts twice in a row: in Merimen tick the parts, labour N/R and misc, press Save, each Thatcham Apply & Submit and Next on Select Parts, then on the estimate add the manual rows, conditions, misc, paint, qty and comments by hand, then press Try again (only the final checks run then). Cause: STOP: parts not ticked after 2 tries: [\"CM Fogging\"]", "hand", null],
  ["Phase B stopped. XX1: XX1 NOT DELETED, delete by hand: [\"Windscreen Front\"]", "hand", null],
  ["Phase B stopped. XX1: XX1 NOT DELETED, delete by hand: [\"Windscreen Front\", \"(rows unreadable after the delete)\"]", "hand", null],
  ["Phase B stopped. XX1: Some parts or misc did not stay ticked on Select Parts after 2 tries: tick them in Merimen by hand (a misc that is not on Select Parts: add it on the estimate), press Save and each Apply & Submit, then press Try again (the rest of Step 2 runs then). Cause: STOP: parts not ticked after 2 tries: [\"CP 1\"] - tick them in Select Parts by hand (a misc not on Select Parts: add it on the estimate by hand), then Try again", "hand", null],
  ["Phase B stopped. XX1: phase_b.py wrote no final photo names (report/final_XX1.json): Step 2 not started", "ours", null],
  ["Phase B stopped. XX1: Step 2 plan not written (the planning agent ended with code 1: Credit balance is too low)", "check", null],
  ["Phase A stopped. STOP: XX1 not created: another website case already made open case 123 (c2) of this plate, check by hand (playbook 02)", "check", null],
  ["Phase A stopped. STOP: XX1 not created: 2 new open cases of this plate since this batch's submit (1, 2), check by hand (playbook 02)", "check", null],
  ["Phase A stopped. STOP: XX1 no case in the worklist after the submit: Execution context was destroyed (a case may exist: check Merimen by hand, playbook 02)", "check", null],
  ["Phase A stopped. STOP: XX1 not created: Merimen did not accept the form: [\"Branch is required\"]", "merimen", null],
  ["Phase A stopped. XX1: reportpar.mjs in ~/mrm-bot is an old copy (no names line): FORCE=1 bash tools/mrm-bot/sync.sh install", "check", null],
  ["Phase A stopped. STOP: createpar2_sinar.mjs in ~/mrm-bot is an old copy (it writes no create_next mark), nothing was submitted", "check", null],
  ["Phase B stopped. XX1: the Merimen scripts in ~/mrm-bot are old copies (tickall.mjs): the rules refresh installs them on a pull, so check that RULES_DIR is set and sync.sh on the Mac mini, then press 取消完成 and 完成 again (nothing was ticked)", "check", null],
  ["Phase A stopped. STOP: XX1 case 123 was made by this batch but is not in the worklist: set the case's Adjuster in Merimen by hand (correct the name on the Details page too if Merimen does not have it), then press Try again (playbook 02)", "hand", null],
  ["Phase B stopped. XX1: final check: XX1: 1 to check: REMOVE? 'BONNET' no photo any more, still selected", "hand", null],
  ["Phase B stopped. XX1: final check: XX1:   paint hours 0 on BONNET", "hand", null],
  ["Phase B stopped. XX1: photos in Merimen do not match the final names (10 of 12, 2 out of place): press 完成 twice (取消完成, then 完成) and the order is fixed by photo name on its own", "hand", null],
  ["Phase B stopped. XX1: apply_plan.py ended with code 1: check the estimate; the next 完成 ticks the plan again (a part you unticked comes back)", "hand", null],
  ["Phase B stopped. XX1: the Select Parts page did not load, the parts were not ticked (manual rows and details were saved): press 完成 again without changing anything", "hand", null],
  ["Phase B stopped. 4 XX1: new names 3 | NO head-start catalogue", "check", null],
  ["Phase B stopped. XX1: SIDE MIRROR GLASS: no price found. Check and type its price in Merimen, then press 完成 again", "hand", null],
  ["Phase B stopped. XX1: FRONT DOOR LH: the manual row is not on the estimate after apply. Add it in Merimen, then press 完成 again", "hand", null],
  ["Phase B stopped. XX1: door hinge side unclear: hinge.jpg. Write Upper/Lower and the side in its comment in Merimen, then press 完成 again", "hand", null],
  ["Phase B stopped. XX1:   FENDER LINER RH  ADD?", "hand", null],
  ["Phase A stopped. XX1: Adjuster Report fields still pink: A, B", "hand", null],
  ["Phase A stopped. STOP: XX1 not created: another website case (c2) pressed Create for this plate and its result is not known, check Merimen by hand (playbook 02). To create this one, remove create_submitted_XX1 from that batch folder", "check", null],
  ["Phase A stopped. XX1 photos still short: hand fix (playbook 06)", "hand", null],
  ["Phase B: Estimate details saved in 3 min. Not submitted, 2 to fix: paint hours missing; qty of BUMPER", "hand", null],
  ["Phase B stopped. XX1: the photo work in Merimen broke half way: look at the case's photos in Merimen, then press Try again (playbook 06)", "hand", null],
  ["Merimen logged out 3 times in 30 min: Phase A is not tried again by itself.", "login", null],
  ["Worker error", "ours", null],
  ["Stopped after 4 tries", "ours", null],
  ["Phase B stopped. NCH5773: apply_plan.py crashed: IndexError: list index out of range", "ours", null],
  ["Phase A stopped. phase_a.py ended with code 1", "ours", null],
  ["Phase B stopped. NCH5773: photos in Merimen do not match the final names (85 of 78, 33 out of place): fix by hand in Merimen, then press 完成 again", "hand", null],
  ["Phase B stopped. XX1: the photo names changed after the parts were already ticked in Merimen: remove what the old names needed by hand, then press 完成 again (playbook 07)", "hand", null],
  ["Phase A stopped. insurer_lonpac (reuse the spare Lonpac case, do not create a new one)", "check", null],
  ["Phase A stopped. liberty_branch (no branch)", "check", null],
  ["Phase A stopped. XX1: no Merimen model option in the MYVI family, pick it by hand (playbook 12)", "check", null],
  ["Phase B stopped. The case is not in Merimen yet (Phase A did not finish).", "check", null],
  ["Phase A stopped. NCH5773: Adjuster Report not saved (dsp_estmain ⛔)", "merimen", null],
];

test("every worker stop line is one kind, with the page its button leads to", () => {
  for (const [line, kind, href] of LINES) {
    const s = classifyStop(line, "phase_a");
    assert.equal(s.kind, kind, line);
    assert.equal(stopHref(s), href, line);
    assert.match(line, new RegExp(STOP_LINE), line); // the list query finds it
  }
  assert.equal(classifyStop(null, "phase_b").kind, "ours"); // a job that failed without a line
});

test("a stop the user mends on the Details page has no Try again (saving the details runs it again); the others do", () => {
  assert.equal(classifyStop(LINES[0][0], "phase_a").retry, false);
  assert.equal(classifyStop(LINES[4][0], "phase_a").retry, false);
  assert.equal(classifyStop(LINES[6][0], "phase_a").retry, false); // a possible second case: we look first
  assert.equal(classifyStop("Worker error", "phase_b").retry, true);
  assert.equal(classifyStop("Phase B stopped. NCH5773: apply_plan.py crashed: IndexError", "phase_b").retry, true);
});

test("lines that are not a stop are not found by the list query", () => {
  for (const ok of ["Phase A done by the batch scripts. 照片命名台 ready.", "Phase A interrupted (the worker was restarted). It runs again by itself from where it stopped.", "Phase B not continued: 完成 was taken back", "Case created in Merimen"]) assert.doesNotMatch(ok, new RegExp(STOP_LINE));
});

test("a workshop stop leads to the case's own workshop box", () => {
  const s = classifyStop("Phase A stopped. STOP: workshop not matched -> ['X FILL rep=']", "phase_a");
  assert.equal(stopHref({ ...s, slot: 2 }), "/details?fix=workshop&slot=2");
  assert.equal(stopHref(s), "/details?fix=workshop");
});

test("a stop to mend by hand carries the worker's own sentence, without the phase in front", () => {
  const s = classifyStop("Phase B stopped. XX1: photos do not match: fix by hand in Merimen, then press 完成 again", "phase_b");
  assert.equal(s.kind, "hand");
  assert.equal(s.note, "XX1: photos do not match: fix by hand in Merimen, then press 完成 again");
  assert.equal(s.retry, true);
});

// review round 14: every STOP text the Select Parts scripts can print, wrapped in the worker's sentences, is a "hand" stop with
// Try again (never "check" / "ours" because of words inside the quoted cause)
test("every Select Parts STOP text stays a hand stop", async () => {
  const { readFileSync } = await import("node:fs");
  const root = new URL("../../../", import.meta.url);
  const js = ["tools/mrm-bot/gonext.mjs", "tools/mrm-bot/tickall.mjs"].map((f) => readFileSync(new URL(f, root), "utf8")).join("\n");
  const py = readFileSync(new URL("tools/step2/apply_plan.py", root), "utf8");
  const texts = [...js.matchAll(/stop\(\s*([`'])(.*?)\1/g)].map((m) => m[2].split("${")[0].trim())
    .concat([...py.matchAll(/(['"])STOP: (.+?)\1/g)].map((m) => m[2].split("{")[0].trim()).filter((t) => !t.startsWith("CP not")))
    .filter(Boolean);
  assert.ok(texts.length >= 12, `found ${texts.length} STOP texts`);
  for (const t of texts) {
    const cause = `STOP: ${t} Execution context was destroyed, most likely because of a navigation`;
    for (const m of [
      `Phase B stopped. XX1: A save on Select Parts was not confirmed, so the estimate was not filled: press Try again without changing anything. Cause: ${cause}`,
      `Phase B stopped. XX1: A save on Select Parts was not confirmed twice in a row: in Merimen tick the parts, labour N/R and misc, press Save, each Thatcham Apply & Submit and Next on Select Parts, then on the estimate add the manual rows, conditions, misc, paint, qty and comments by hand, then press Try again (only the final checks run then). Cause: ${cause}`,
    ]) {
      const c = classifyStop(m, "phase_b");
      assert.equal(c?.kind, "hand", t);
      assert.equal(c?.retry, true, t);
    }
  }
});
