# Replace fixed Merimen-script waits with ready-polling

## Intent / why
Owner's real per-case speed target is **3.5 minutes end-to-end** (see
`memory/` thread notes). A fresh-case Mac run measured ~5m22s even before
counting case creation/photo upload. A read-only script audit found the
Merimen-driving Playwright scripts (`tools/mrm-bot/*.mjs`) use fixed
`page.waitForTimeout(N)` delays after every navigation/click, picked
conservatively for a slow ColdFusion-era site. Across the hottest-path
scripts these add up to ~3 minutes of blind waiting per case, much of it
longer than the page actually needs. Replacing fixed waits with "proceed
once the page is actually ready" polling is the single biggest lever
toward the 3.5-min target that doesn't touch Merimen's actual workflow.

## Goals
- Cut wall-clock time spent in `page.waitForTimeout()` in the hottest
  scripts, without changing what each script does to Merimen.
- Keep every existing retry-until-dialog-gone loop (the `for(...) { ...
  OK button ...; waitForTimeout }` pattern already in several scripts) —
  only shorten the waits around it, don't restructure it.
- Land as a small, reviewable PR per script group, testable one at a time
  on the Mac against the real sandbox case (e169a2b4 / Merimen 21499064).

## Non-goals / anti-goals
- Not touching `labourfill.mjs`'s `/tmp/lf_parts.json` handling, `naming.py`'s
  `photoplan.json` writer or `apply_plan.py`'s `_merge_ext` (the `extmap_b4.json` writer). (`apply_plan.py` was first a non-goal too; see "Goal change" below: the
  review made it necessary to change its gonext handling.)
- Not a rewrite of the Playwright driving framework, not adding a new
  wait library/dependency.
- Not changing `WORKER_SLOTS` or any concurrency behavior.
- Not risking the owner's live fresh-case speed test: changes are developed
  and tested against the sandbox case only; the sandbox job (see "Sandbox runbook") is queued right after the restart;
  real jobs already queued run on the new code as the safer default (round 11); a failure on its checks triggers the
  rollback; then the owner/RC re-measures a real case.

## Constraints
- No staging Merimen account, no test env — only the real sandbox case
  (TEST_CIDS={"21499064"}) and real production Merimen, on the Mac mini, reachable only via the RC session. The
  owner's Chrome is on 9222; the worker may use its own Chrome port (`MRM_PORT_ACCOUNTS` → `MRM_CDP` in worker/autopilot_worker/mac_run.py; the
  session file `<file>_<port>.txt`, e.g. `session_base_9322.txt`, in tools/batch/mrm.py).
- Can't add network-idle waits broadly: the site's AJAX/postback keeps
  background polling alive indefinitely on some pages, so "networkidle"
  would make things slower, not faster, on those.

## Approach (single sensible way)
Add one small shared helper module `tools/mrm-bot/waitready.mjs` exporting
a `pollUntil(page, checkFn, {timeout, interval})` that polls a
`page.evaluate` condition (e.g. "dropdown has >1 option", "OK/Save button
is gone", "target input's value is non-empty") every ~150-300ms up to a
generous timeout, falling back to the old fixed wait's duration as the
timeout ceiling (worst case no slower than today; the review later broke this for saves, see "As built"). Replace fixed
waits with a call to this helper **only where a concrete, checkable DOM
condition exists** (post-navigation selects populating, a confirm-dialog
button appearing/disappearing, a save round-trip finishing). Where no
such condition exists (e.g. an arbitrary settle wait with no loud DOM
signal), leave the fixed wait as-is rather than guessing.

First batch (highest measured impact, no file overlap with the other
thread): `gonext.mjs`, `estfill.mjs`, `disclabourpar.mjs`, `addparts.mjs`. (The review later added `tickall.mjs` and
the `apply_plan.py` gates; see "As built".)
Later batches cover `dedup.mjs`, `delrow.mjs`, `delrow_price.mjs`,
`fillempty.mjs`, `editpol.mjs`, `createpar2_sinar.mjs`, `dumpmodels_sinar.mjs` if the first batch's
real-case measurement shows it's worth continuing.

## What's left to the builder (me)
Closed for the first batch: "As built" below settles its conditions and ceilings. Each later batch needs its own plan
(conditions, ceilings, tests) before work starts.

- Exact DOM conditions per script/step.
- Per-wait timeout ceilings (= today's fixed wait at first; saves on dsp_selection were later given 30 s, see "As built").
- Order of landing each batch as its own PR, tested on the sandbox case
  before merge.

## As built (PR #244, #250; review changes in PR #251, 2026-12-05)

- **Helper** (`tools/mrm-bot/waitready.mjs`): `pollUntil(page, check, {timeout, interval 150, settle 300, arg})` (the condition
  must still hold `settle` ms later, or at the ceiling if that comes first), `pollUntilNavigated(page, prevUrl)` (URL changed and the document loaded; exported but not used yet: gonext and tickall
  write their own URL-change conditions; a later batch should use navWatch / navSettled for saves, since this one has no
  old-document mark) and
  `PRESS_AS` (the in-page press of the first visible unpressed Apply & Submit, marked `data-mrm-pressed`; used by
  gonext and tickall), `clickOks(page, {max, gap})`, which replaces the OK loop after a Save: it clicks a visible OK, waits for it to close, then waits
  up to `gap` (the old fixed wait) for a next dialog, and clicks an OK that is still showing again.
- **Kept fixed waits** (RC evidence, 2026-12-02): every load of `dsp_details` before fields are read, typed or saved
  (estfill 4000 / 3500 ms, addparts 4500 ms, disclabourpar 3800 / 2800 ms): the fields exist before the page's own script has
  filled them, so "element present" is not "ready" on that page.
- **Ceilings = the old fixed waits**, counted from the action: post-Save OK 5000 (estfill), 4500 (disclabourpar), 6000
  (addparts); `gonext.mjs` keeps the old 4000 ms after Next and 6000 ms after each Apply & Submit, from the click, as the window
  for a late-drawn Apply & Submit (with at least 1.5 s after the page arrived). The saves themselves (Next, each Apply & Submit)
  can wait much longer: see the STOP causes below. A post-Save poll that runs out prints `WAIT TIMEOUT … checked on the reload below`; the
  reload's read-back line (VERIFY in estfill / addparts, PD / SP / L in disclabourpar) shows what Merimen kept.
- **Rates check**: phase_a.py step 6 needs, for every plate of the step, a read-back line with PD 10 / SP 0 / L 30×4
  (playbook 05); a plate that differs or printed no line (the script crashed) is set once more; still not right stops the case
  on the website worker with "rates not saved" (the case popup offers Try again), and prints a ⚠️ line on the owner's own runs.
  `WAIT TIMEOUT` lines of the step are printed.
- **dsp_selection**: "Next" there is "Save & Edit Estimates" (a save), so `gonext.mjs` keeps the original fixed 5 s wait before
  it; no RC shows that page is ready when its cells exist.
- Merimen's Thatcham "Apply & Submit" on Select Parts saves the parts selection. It is not a claim submission to the insurer
  (that stays a person's step in Merimen).
- `gonext.mjs` ends every failure in one `STOP:` line, else it prints `at <fuseaction>` (if closing its tab or the CDP connection
  then throws, a STOP follows the `at` line and the plan is applied again: fail-safe). The STOP causes:
  1. no Next button on Select Parts;
  2. Next that neither left the page nor drew a NEW Apply & Submit within 30 s (a slow save is waited for; an Apply & Submit
     already visible before the click is marked and does not count);
  3. an Apply & Submit whose save did not finish within 30 s. It is never pressed again while its save runs: the pressed button
     is marked, and its save counts as finished when that button is gone or hidden on a loaded page, or a new page has loaded.
     Any other Apply & Submit, such as the next Thatcham dialog, is the next press. A dialog that hides on click while
     its form posts leaves the old page "complete" with nothing to poll, so the helper `navWatch` listens, from BEFORE the click,
     for a navigation request of the main frame (sent at the click; Playwright's `framenavigated` fires only when Merimen's
     answer commits), and marks the current document. `navSettled` then waits up to 2 s for such a request to be sent and, when
     one was, until 30 s after its own start for a NEW document (without the mark) to load; a navigation that never brings a new document (204,
     aborted) or whose request failed is not settled. So a press can take up to about 30 s + 30 s in all, plus the networkidle cap and the late-dialog window;
  4. ending on dsp_selection, on an `act_` page or on a page with no fuseaction;
  5. Apply & Submit still showing after the presses (the message gives the real count, at most 3);
  6. any error of its own after it connected.
- An error before gonext connects (session file, CDP) prints no STOP and no `at` line. `apply_plan.py` treats a STOP, or no
  `at` line at all (node crashed), as "not confirmed": it writes nothing more on the plate and leaves it out of finish.py. It
  checks tickall's output the same way before it runs gonext.
- The worker treats every `<PLATE> STOP:` line of apply_plan.py except "CP not in catalogue" this way (that one is older
  than this design: the plate is not in `NO_NEXT` and finish.py still runs on it) (a worker test reads each STOP
  text of gonext.mjs, tickall.mjs and apply_plan.py, and a web test runs each through the popup's classifier: always `hand`; finish.py and manual_prices.py print `HINGE STOP` / `PRICE STOP`, never this form). It
  shows "A save on Select Parts was not confirmed, so the estimate was not filled: press Try again without changing anything.
  Cause: <the STOP line>" (Try again on the popup puts the same Phase B job back in the queue, `case-stop-server.retryStopped`, at most 4 times
  per case per hour, `AGAIN_PER_HOUR`; 完成 alone would queue nothing while `photos_done_at` is set) (the fix first and the cause last, so the 400-character cap of a stop can only cut the cause) and writes no done mark, so the
  next run (Try again) applies the plan again. If the SAME names are "not confirmed" on the next run too (`plan_notconfirmed_<P>.txt`, removed by
  any later apply run that ends without a "not confirmed" STOP, including a crash or a logout), the case is not confirmed again for the same names (the cause may differ): the worker says "A save on Select Parts was not confirmed twice in a row: in Merimen tick the parts,
  labour N/R and misc, press Save, each Thatcham Apply & Submit and Next on Select Parts, then on the estimate add the manual rows, conditions, misc, paint, qty
  and comments by hand, then press Try again (only the final checks run then). Cause: <the STOP line>" and writes
  the done mark and removes `plan_notconfirmed_<P>.txt` (a later forced re-apply starts again at the first sentence), so a press is never a loop of re-applies. The popup shows it as a `hand` stop. (A tickall STOP before its
  `ticked` line also uses up the one "page did not load" retry of these names; fail-safe.) Re-applying is safe for ticks (tickall only clicks a checkbox
  that is not ticked). For manual rows addparts skips a row whose `PDS<i>` input holds the same description; whether a
  SAVED manual row still has that input is not known (rows.mjs says Merimen draws a saved manual row like a catalogue row),
  so a re-apply may add a manual row again. That is addparts behaviour older than #251 (this batch only changed its
  post-Save OK wait); the sandbox run records it (runbook step 10) and it is not a failure of this batch; pressing Save, Save & Edit Estimates and Apply & Submit again on a
  case whose Thatcham parts were already applied is checked on the sandbox run (Test plan), since Apply & Submit adds Thatcham
  items back (playbook 07). The save may still have landed after a time-out; that is why the sentence says "not confirmed".
- `tickall.mjs` (runs right before gonext) ends every failure after it connects in one `STOP:` line, like gonext, else its last
  line is `at <fuseaction>`. No Save button is a STOP. After it, `apply_plan.py` reads the page back with `selstate.mjs` (unchanged by #251; its `btns` output is older, from #191) on a
  fresh tab: a kind of box (CP, CL, CLR, CM) that tickall found or ticked but that has no ticked box now means that Save did not
  land (a Thatcham dialog drawn after tickall's last scan, or a Save cut off when its tab closed; no RC log records how late a
  dialog can come); a read-back that prints nothing readable, or a page with no Next / Save button (not loaded, logged out), is its
  own STOP ("selstate.mjs gave no result or Select Parts did not load"), and is a STOP before gonext. Limit: a kind that
  already had a ticked box before this Save (a re-apply, a REVISE run) passes even if the Save did not land; the per-box check
  would need selstate to print box values. Its Apply & Submit loop after Save marks the pressed button, waits up to 30 s for it, and uses the
  same `navWatch` / `navSettled` step; a time-out is a STOP. `apply_plan.py` turns a tickall STOP, or no `at` line, into a
  `<PLATE> STOP:` (plate in `NO_NEXT`, gonext not run, finish.py skipped), because the read-back below cannot see a Thatcham apply that did not land, nor a kind that already had ticks. It scans for Apply & Submit about 3.5 s after Save and again after its 8 s wait, pressing each one it finds
  (at most 3 in all); an Apply & Submit still showing after that is a STOP (as gonext's cause 5). The page its Save
  ends on is printed (`at …`, `at undefined` on a page with no fuseaction) but not checked: no RC log records it; the
  selstate read-back follows. Kept as they
  were in tickall: the 5 s wait after loading dsp_selection, the 3.5 s wait after Save, the rest of 6 s from each Apply &
  Submit click, its own OK loop (1200 ms per OK, not `clickOks`) and the 8 s wait after the first scan (a Save still in flight
  must land before the second scan, the checks and the tab close; no RC shows when a Save on dsp_selection has landed). tickall has no networkidle wait.
- disclabourpar polls the Labour tab's `LRPRATE` up to 1500 ms (the old fixed wait); the step 6 read-back catches a rate that was
  not kept. Setting the same rates twice is harmless, which is why step 6 may run this writing script a second time (not a
  precedent for create or upload scripts).
- Capped `networkidle` waits (1.5–2 s) follow the Saves in estfill, addparts and disclabourpar, each Apply & Submit in gonext,
  and gonext's end: Merimen keeps polling, so on such pages they run to
  the cap. They cost speed, not safety: the worst case per save is slower than before: up to `gap` for each OK to close plus `gap` for a next one (3 OKs:
  about 6 s at gap 1200 instead of 3.6 s, 5 s at gap 1000 instead of 3.0 s), then up to 1.5–2 s of networkidle. Speed measurements per script are still to be recorded.
- **Goal change (apply_plan.py)**: the non-goal said not to touch `apply_plan.py`. The review found that after a gonext STOP it
  still wrote on the plate (round 4 Blocker), so its gonext handling (`NO_NEXT`, finish.py skip) was changed. The other thread's
  edit of that file (`_merge_ext`, 2026-12-02) is in a different function; merge with main before landing.
- **Goal change (speed)**: the Intent called these waits the biggest lever toward 3.5 min. As built, this batch is mainly a
  correctness change (every failure is a STOP, saves are never pressed twice): dsp_details loads, the wait before Next, tickall's
  waits and the late-dialog windows keep their old length, and clickOks / networkidle add some time. Expected saving is near zero
  (about 1–2 s per Save when the first OK comes early), each Apply & Submit answered in place waits navSettled's 2 s grace, and the selstate read-back (round 11) adds about 6–8 s per case
  (node start, CDP, dsp_selection load, its fixed 5 s): this batch is likely slower per case. The later batches must show a measured gain before they go ahead.
- **Sandbox gate**: #244 / #250 are on main; no record here shows whether their sandbox run had a Thatcham dialog. The review's
  changes (rounds 6–32, every code change of the review: all of them: scripts, mac_run, mrm.py, add_missing, playbook 07, tests) are in PR #251, so reverting it removes them together. They are not behind an env switch: switched off, the worker would run the old code, which
  presses a slow Apply & Submit twice and passes a crash silently, so the new code is the safer default. The gate is the
  worker's restart on the Mac mini: the sandbox job is queued right after it; real jobs already queued may run first, on the new code (runbook step 5). How the code reaches the worker (when to pull: `mac_phase._HostLock`; what a pull does: `rules.refresh`; review rounds
  23, 27, 28): before a Phase A / B job, when no other case's script is running on the host or this process has not tried a
  pull for 2 h (`PULL_DUE`), the worker pulls its rules checkout (RULES_DIR, which must be on main) and runs `FORCE=1 bash
  tools/mrm-bot/sync.sh install`; otherwise the job keeps the commit already checked out and its line says "Rules: <sha> (not
  pulled: another case's script was running)". The first job after a worker start always pulls (the last-try time starts at
  0). On a pulled job its Python (apply_plan.py) and the shared `~/mrm-bot` node scripts come from the same commit. On a "not
  pulled" job `~/mrm-bot` is not checked against the checkout: it holds what the last pull, or the owner's own `sync.sh
  install`, left (the old-copy check below catches only copies without `PRESS_AS`). On a pull, a sync.sh that fails or skips a script stops the job (`rules_missing`, a `check` stop). The refresh
  only covers `tools/` and `~/mrm-bot`, and only when RULES_DIR is set and the pull works (an unset RULES_DIR or a failed pull
  keeps the old commit and only notes it). #251 reaches production by three paths (review round 24): the rules refresh
  (`tools/`, `~/mrm-bot`); the worker's own code (`worker/autopilot_worker/mac_run.py`: the "not confirmed" handling, the hand
  stop, the old-copy check), loaded once from the worker's install when the process starts; and the website deploy of main
  (`web/src/lib/case-stop.ts`, the popup kinds). The order, and the rollback, are the "Sandbox runbook" below (all of
  rounds 6–32 are in #251, so a revert removes them together). The owner's own
  runs use the same `~/mrm-bot` (the worker's refresh updates it) with the owner's own checkout: the owner pulls main after the
  merge. Until then the owner's old Python reads the new scripts' output as before (it ignores `STOP:` lines it does not know,
  the old behaviour, no worse). `FORCE=1` (keeping the replaced file as `<f>.bak` until the next forced replace) replaces any live file in `~/mrm-bot` that differs, as every worker refresh already
  does (rules.py: the rules repo is the one source), so a hand fix in `~/mrm-bot` must be collected into the repo first. A second
  guard (review rounds 22-23): `tools/batch/mrm.py old_select_parts_copies()` names waitready / tickall / gonext copies in
  `~/mrm-bot` without `PRESS_AS`. The worker checks the same list before apply_plan.py (`mac_run.old_select_parts_copies`, a second copy of the list
  because mac_run cannot import mrm.py, which takes a pid lock; `worker/tests/test_mrm_old_copies.py` checks the two match; a `check` stop
  that tells the operator to check that RULES_DIR is set and sync.sh on the Mac mini, then press 取消完成 and 完成 again: a `check` stop has no Try again, and 完成 alone queues nothing while `photos_done_at` is set); apply_plan.py and add_missing.py check it
  before anything is ticked on the owner's runs and print `OLD COPIES:` with the fix (`sync.sh diff`, then `FORCE=1 … install`)
  and exit 3.
- **Goal change (tickall presses a late dialog)**: Goals said not to change what a script does in Merimen. Round 17 made
  tickall press a Thatcham Apply & Submit drawn after its first scan, which the old code left unpressed (playbook 07: nothing is
  saved until it is pressed).
- **Callers**: playbook 07 tells a session that runs tickall / gonext by hand the same rule: a `STOP:` line or no `at` line
  means the save was not confirmed, so nothing more runs on that case; run apply_plan.py again, then by hand plus finish.py.
  `apply_plan.py` (the worker and the owner's runs) and `add_missing.py` (owner's runs) read the STOP / `at`
  contract of tickall and gonext; add_missing prints the STOP with its fix, which names every step it then skips on that plate (the ticks, Save and each Apply &
  Submit, Next, the manual rows, the prices and the empty PDC fill), and writes nothing more there. add_missing has no
  selstate read-back: it only adds CP to cases whose CP is already ticked, so the read-back would pass anyway (see "Limit"). The
  older Python port `worker/autopilot_worker/merimen_step2.py` (not the Mac-script path, which the owner requires) does not run
  these scripts.
- **Goal change (OK loops)**: lines 18-20 said to keep the OK loops as they were; `clickOks` replaced them after each Save in estfill, addparts and disclabourpar after a second OK was missed
  (tickall's OK loop and addparts' per-row OK loop stay as they were)
  (#250). The first OK appears only once Merimen answered the Save; the reload's read-back line (VERIFY in estfill / addparts, PD / SP / L in disclabourpar) shows what was kept.
- **Risks**: `PRESS_AS` matches `input,button,a,td,span` by text, so on a page that wraps the button
  (`<td><a>Apply & Submit</a></td>`) it could click the cell, not the link; this is the old matcher, kept as it was, and the
  sandbox run checks it (`thatcham <n>` then the parts saved). Without it every such case ends as a 30 s STOP, never a silent pass.
  tickall's Save may reload the page while one of its unguarded checks runs ("Execution context was
  destroyed"): a `tickall.mjs failed` STOP and a re-apply (fail-safe, but it spends the one re-apply); gonext's end-page check
  is a deny list (dsp_selection, `act_`, no fuseaction) because no RC log records the names of Merimen's error and login
  pages, and after a Select Parts STOP no script follows for that plate, so a logout there shows as "not confirmed" (the
  next run (Try again) starts with the login check, which re-queues; the mark is cleared only when apply_plan.py runs again, so a logout
  that stops phase_b.py first leaves it, and a real STOP on the next run is then the hand stop one press early: fail-safe); an `act_` page that redirects by script
  after Next can also make gonext's next check throw (a `gonext.mjs failed` STOP, fail-safe); a Thatcham dialog drawn after tickall's second scan is caught only by the read-back (if that kind had no ticks
  before) or not at all; a very slow Merimen save over 30 s gives a STOP (pressing Try again recovers; twice → by hand); an Apply & Submit answered by an
  `act_` page that redirects by script can make the next check throw, which is a "gonext.mjs failed" STOP and a re-apply
  (fail-safe); a save that hides
  its dialog and posts by XHR or into an iframe reads as "no navigation" after 2 s and is taken as answered in place, as the old
  fixed 6 s wait did (the late-dialog window still runs); if Merimen reuses the SAME
  Apply & Submit element for the next Thatcham dialog without hiding it, the press waits 30 s and STOPs (fail-safe, to be checked
  on the sandbox case); a page that reads ready before its script filled it (kept fixed waits on dsp_details and before Next on
  dsp_selection), a pressed Apply & Submit that is hidden and then shown again for the next dialog (the loop stops with
  "still showing after 1 press", fail-safe), a missed dialog (clickOks waits the old gap for a next one), a save cut short by the next goto (VERIFY line,
  rates read-back). Alternatives not taken: waiting on Merimen's own JS objects (not stable across pages), waiting on each save's own
  response (`waitForResponse`: Merimen's save URLs are not recorded per script; only the main-frame navigation request is used,
  where a dialog posts and hides), shorter fixed waits
  (same race, smaller).
- Not migrated yet (later batch): dedup, delrow, fillempty, delrow_price, editpol, createpar2_sinar, dumpmodels_sinar (fixed
  waits; dumpmodels_sinar's model-list merge is under a flock since #250).
- **Files changed** (as built): `tools/mrm-bot/waitready.mjs` (new), `gonext.mjs`, `tickall.mjs`, `estfill.mjs`,
  `disclabourpar.mjs`, `addparts.mjs`; `tools/step2/apply_plan.py` (tickall gate, selstate read-back, gonext gate; on the owner's own runs each of these STOPs
  prints its fix: run apply_plan.py again for the plate, and if it stops again do Select Parts and the estimate by hand, then run finish.py for the plate); `tools/batch/phase_a.py` (step 6 rates
  check); `worker/autopilot_worker/mac_run.py` (the "not confirmed" stop); `web/src/lib/case-stop.ts` (stop popup kinds);
  `tools/step2/add_missing.py` (STOP contract, old-copy check); `tools/batch/mrm.py` (`old_select_parts_copies`, `OLD_COPIES_FIX`); tests `tools/mrm-bot/waitready.test.mjs` (new), `worker/tests/test_mac_run.py`, `worker/tests/test_mrm_old_copies.py` (new), `web/src/lib/case-stop.test.ts`;
  `.github/workflows/ci.yml` (runs waitready.test.mjs); `worker/autopilot_worker/rules.py` (docstring only, round 28); `playbook/07-select-parts-and-labour.md` (the STOP / `at` rule for a
  hand run of tickall / gonext, review round 21) and its copies from `scripts/sync-playbook.mjs`: `worker/autopilot_worker/playbook/07-select-parts-and-labour.md`,
  `worker/autopilot_worker/playbook/manifest.json`, `web/src/lib/playbook/generated.ts` (CI checks they match).
- **Speed note**: around a Save, `clickOks` waits the full `gap` after the last OK, even when no further OK comes (the usual
  case), so these changes give no
  speed gain there; they are for correctness. The capped `networkidle` waits are in practice fixed 1.5–2 s waits on pages that
  keep polling, and return at once on a page that already went idle: they never track a save and are not a safety step (no
  RC evidence that they catch the price lookup).
- **Test plan**:
  - `node --test tools/mrm-bot/waitready.test.mjs` (in CI): pollUntil settle and timeout, clickOks with one OK (waits `gap`)
    and two OKs, navWatch / navSettled with no navigation, a navigation that ends and loads a new document, one that never ends, one
    that ends on the old document, a failed one, a redirect, and requests that are not the main frame's navigation; and `PRESS_AS` run from its source text alone in a separate
  context (as page.evaluate sends it) on a fake page. These test
    the helpers only; gonext's and tickall's own conditions (the `data-mrm-old` / `data-mrm-pressed` marks, the done check, the
    press count) run only against Merimen, on the sandbox run.
  - `worker/tests/test_mac_run.py`: every STOP text of gonext.mjs, tickall.mjs and apply_plan.py gives the "press Try again"
    stop with no done mark; a re-apply runs apply_plan.py again; the second "not confirmed" for the same names is a hand
    stop with the done mark and removes the mark; a run in between without that STOP (a crash) removes the mark; old
    copies in `~/mrm-bot` stop before apply_plan.py runs (round 22). `worker/tests/test_mrm_old_copies.py`: `mrm.old_select_parts_copies`
    names an old copy, its file list equals mac_run's, and apply_plan.py prints `OLD COPIES:` and exits 3 before anything is ticked.
  - `web/src/lib/case-stop.test.ts`: the "not confirmed" sentence is `hand`, "rates not saved" is `merimen` (Try again).
  - Sandbox run: see "Sandbox runbook". A slow save and a hidden-on-click dialog cannot be forced there; only the helpers'
    fake-page tests cover their timing.
- **Sandbox runbook** (Merimen 21499064, website case `SELECT id FROM cases WHERE merimen_caseid = '21499064' AND deleted_at IS NULL` = <ID>, its
  plate <P>, batch folder `<WORKER_BATCH_ROOT>/<ID>/`, `WORKER_BATCH_ROOT` defaulting to `~/mrm-bot/worker_batches`; review
  rounds 24-29). Every step runs through the Mac mini thread; a production write is done only with the owner's OK.
  1. Stop the worker process (after its running cases end) before step 2: a live old process would pull the new scripts
     under its old mac_run.
  2. Merge #251 and confirm the Vercel production deploy of that commit.
  3. Update the worker's install (the checkout the Mac mini thread runs the worker from) to main. Settings: RULES_DIR set,
     `WORKER_MAC_SCRIPTS=on` (else Phase B does not run the Mac scripts at all), `MERIMEN_DRYRUN` not `on`,
     `MERIMEN_CREATE_ONLY_CASE` unset or <ID> (else the job runs as TEST).
  4. Prepare the case for a first apply: in Merimen 21499064 untick every part, labour N/R and misc box on Select Parts and
     Save (a Thatcham item that Apply & Submit adds back stays ticked; that is fine), and set the estimate's Thatcham and
     manual rows to qty 0 (in `~/mrm-bot`, in the worker's window: `CDP=http://127.0.0.1:<worker port> node delrow.mjs <cid> <ext>
     <file>_<port>.txt "<desc|desc…>"`, i.e. the mrm.py `ACCOUNTS` file name without `.txt` plus `_<port>.txt`, e.g. `session_base_9322.txt`), or the account's own file on 9222 if the worker uses the owner's window; the exact
     descriptions from index 4 (the full name) of each row in `~/mrm-bot/state/rows_<P>_now.json`, and delrow's printed
     `deleted rows` list must name every row given; first run `MRM_ACCOUNT=<acc> MRM_CDP=http://127.0.0.1:<port> python3
     $RULES_DIR/tools/batch/mrm.py` so the session file holds the window's newest login; Merimen keeps a qty-0 row). Whether the first apply re-adds
     these manual rows depends on the open question above (a saved row's `PDS<i>` input); either way is recorded, not
     judged; in the
     batch folder delete `plan_done_<P>.txt`, `plan_applied_<P>.txt`, `plan_made_<P>.txt`, `plan_unloaded_<P>.txt` and
     `final_plan_<P>.json` (they outlive the purge, `KEEP_AFTER_DONE`) and
     `plan_notconfirmed_<P>.txt` if there; re-open the case: wait until it is `done` (its checks job has run; a re-open
     before that leaves a checks job no Mac worker claims), or until it is stopped with no checks job queued, running,
     paused or done (`photos/server.ts` `CHECKS_QUEUED`; with one, run the checks-job UPDATE below first) (a finish.py, PRICE or HINGE stop leaves it at `waiting_user` and never `done`: then press 取消完成 then 完成, no
     UPDATE needed); for a `done` case `UPDATE jobs SET state = 'cancelled' WHERE case_id = '<ID>'
     AND step = 'checks' AND state IN ('queued','running','paused','done')` (the website locks 完成, 取消完成 and photo
     names while such a job exists, `photos/server.ts locked`; `cancelled` is a state it writes itself) and `UPDATE cases SET
     status = 'waiting_user' WHERE id = '<ID>'` (a `done` or `checking` case takes no Phase B, jobs.py). "Re-open" below means
     these two UPDATEs, after the case is `done`.
  5. Count real jobs: `SELECT count(*) FROM jobs WHERE state IN ('queued','running','paused') AND step IN
     ('phase_a','phase_b') AND case_id NOT IN (SELECT id FROM cases WHERE merimen_caseid = '21499064')`. A `running` row left
     by the stop is queued again once its lease runs out (failed after 3 attempts), a `paused` one after a good login. The
     count only informs: start either way; real jobs run on the new code, taken as the safer default as with the env switch
     in round 11 (Phase A's step 6 rates check fails safe with Try again; the owner's own runs share `~/mrm-bot` from the
     first job's refresh on). A step-11 failure on a real job in this window counts as a failure too: rollback.
  6. Start the worker; on the website press 取消完成 then 完成 on the case (`photos_done_at` stays set from the earlier run,
     and only a 完成 newer than the last Phase B queues one). The planner makes a new plan from the photo names.
  7. The run counts only if: the install's `git rev-parse --short=12 HEAD` and the job's `Rules: <sha>` are the same commit,
     the merge commit or a later one (`git merge-base --is-ancestor <merge> HEAD`), with no "RULES_DIR not set" and no "pull
     failed" note (if the two differ, update the install to the same commit and restart); the timeline shows apply_plan.py
     ran (its `<P> tick ['ticked …']` line; the timeline keeps only 36 lines, so if it is not there read the `ticked` line in
     `~/mrm-bot/s2/apply_<P>.log`, which the purge does not touch). No `Rules:` line or no tick line, or "TEST: the plan is not applied", means fix
     step 3's settings and restart; "only the final checks run again" means step 4 was missed.
  8. Inconclusive, not a failure: the plan has no part that draws a Thatcham dialog (no `thatcham 1` in apply_<P>.log (tickall) and none in gonext_<P>.log, with no STOP) or misses
     a kind (in `~/mrm-bot/s2/apply_<P>.json`, what tickall really got after apply_plan.py's pair rule, side guard and
     labour table: `CP`, `N` (= CL), `R` (= CLR) or `CM` empty). Then prepare again (step 4) with a photo named for a part that draws one on
     this model (playbook 07 names Quarter Panel Outer on PROTON SAGA / PERODUA MYVI, which adds Door Rear) and a misc item,
     and rerun; no rollback. After 2 inconclusive runs in a row the owner decides (a ticked Thatcham item may keep the dialog
     from showing). Pass: `at …` in `~/mrm-bot/s2/apply_<P>.log`, `at dsp_details` in `~/mrm-bot/s2/gonext_<P>.log`, and an
     Apply & Submit press in each log (`thatcham 1` from tickall, and a `thatcham <n>` line per press from
     gonext); both scripts must press: a press in only one log is inconclusive too (each script's own press code, its done check and
     its count, runs only against Merimen; the fake-page tests cover only the shared helpers), and after 2 such runs in a
     row the owner decides whether the other script's press path is an accepted risk; `~/mrm-bot/state/sel_<P>_mine.json` has CP, CL, CLR and CM all
     non-empty, with no "did not keep the ticks" line in the case log; in `~/mrm-bot/state/rows_<P>_now.json` every CP
     part in `~/mrm-bot/s2/apply_<P>.json` (not final_plan_<P>.json: a part the side guard removed is not expected; its catalogue label from `~/mrm-bot/s2/cat_<P>.json` with the leading `NN [..] ` and trailing `(part no)` stripped, as apply_plan.py `nm` does, compared with index 4) has qty above 0, except a part that step 4 left ticked (a
     Thatcham item): it is checked by its Select Parts tick, like the Thatcham items. Thatcham items are checked by the `thatcham
     <n>` lines and by Merimen's Select Parts, not by qty: finish.py sets a Door Rear with no photo and the plan's "delete"
     rows to qty 0 after every apply (its `<P>: door with no photo deleted (Thatcham)` timeline line; the batch logs are
     purged once the case is done) and then rewrites rows_<P>_now.json; those rows are exempt. Count rows only from a non-empty rows_<P>_now.json written by a
     run with a `FULL CHECK <P>: ran` line (an empty `[]` means rows.mjs read nothing: run the final checks again first).
     Record the number of Door Rear rows (index 4, 0-based, the 5th value: the full name, matching `^Door Rear (LH|RH)\b`) and of manual rows, any
     qty, in `~/mrm-bot/state/rows_<P>_now.json` now (state/ is not purged; Merimen keeps qty-0 rows), for step 10.
  9. Second 完成: re-open (step 4), press 取消完成 then 完成: the timeline says "only the final checks run again" and
     no row is added and no qty raised on the estimate (finish.py's own fixes may run).
  10. Forced re-apply: re-open (step 4), delete only `plan_done_<P>.txt` (the same plan is applied again), press
     取消完成 then 完成: apply_plan.py runs, gonext_<P>.log has a fresh `at` line, and no Thatcham item or part row has
     a doubled qty or a second row with qty above 0 (a second manual row is recorded for the open addparts question, not a
     failure of this batch). finish.py zeroes a doubled Door Rear too, so count Door Rear
     rows, any qty, in `~/mrm-bot/state/rows_<P>_now.json`: more than step 8's recorded number counts as a doubled row (the
     batch logs are purged once the case is done, and finish.py prints only part of delrow's list).
  11. Pass on 8-10: take real cases. A failure is: a `<P> STOP:` line from apply_plan.py (tickall, the
     read-back, gonext; not "CP not in catalogue", a planner stop older than this design), either "not confirmed" sentence, a `crashed:` stop, a Traceback or
     "apply_plan.py ended with code" from apply_plan.py, a "Phase B interrupted (… crashed …)" timeline line, a doubled
     Thatcham or part row, or a kind or CP part of `~/mrm-bot/s2/apply_<P>.json` not saved (`CP`→CP, `N`→CL, `R`→CLR, `CM`→CM in sel_<P>_mine.json). A non-failure stop that comes back when the same step is
     run again goes to the owner. Any other stop
     (a finish.py final check, PRICE or HINGE stop, "did not fully land") is fixed as its own sentence says (where it says
     "完成 again", press Try again, or 取消完成 then 完成; Try again allows 4 presses per case per hour, then use 取消完成 then 完成) and the step run again, with no rollback; so is an inconclusive run. On a failure: rollback.
     After a rollback the worker runs #244 / #250 again, the code that was in production before this review, with its known
     limits (a slow Apply & Submit pressed twice, a crash passed silently; finish.py's checks still run): an accepted risk
     until a fixed PR passes this runbook, since holding Phase B would stop every user's case. Rollback in the same order: stop the worker first (a running #251 worker
     would read the reverted copies as old copies and stop every case with a wrong fix); merge the revert of #251 on main and
     confirm the Vercel deploy; update the worker's install to the revert and restart, and check the next job's `Rules:`
     line as in step 7 (its refresh brings `tools/` and `~/mrm-bot` back together); the owner pulls main before the next own
     run and until then does not follow an `OLD COPIES:` fix (that would put the reverted scripts back). No hand install or
     `.bak` copy is needed.
- **Flow of one case (Select Parts)**: tickall (tick → Save → each Apply & Submit) → apply_plan: tickall STOP / no `at` →
  STOP → selstate read-back → gonext (Next → each Apply & Submit → final checks) → apply_plan: gonext STOP / no `at` → STOP →
  estimate steps → finish.py. A `<PLATE> STOP:` gives the worker's "not confirmed (<STOP>) … press Try again" the first time and
  the hand stop (Select Parts and every estimate step by hand) the second time for the same names. The plan the user then
  types by hand is the worker's Step 2 plan for the case (`final_plan_<P>.json` on the Mac mini); showing it in the popup is a
  later UI change, not part of this batch.
