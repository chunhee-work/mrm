# Port the Mac live-test fixes into the website worker (PR 260, rev 7, 2026-12-06)

Revisions:
- rev 2 took in `egm-260/zoom_out_report.md`;
- rev 3 took in `comprehension_report.md`;
- rev 4 took in `critic_report.md`;
- rev 5 took in `intermediate_zoom_out_report.md`;
- rev 6 took in `implementation_readiness_report.md`;
- rev 7 took in review-loop round 1 (`goldfish_review_report.md`).

## Goals & Non-Goals
### Goal
On 2026-12-06 the owner ran the Mac batch scripts by hand on real cases (WYP5152, DCD4004). They fixed what went wrong in their own
copies: `from-mac/` in the handoff zip, with the brief in `PROMPT.md`.

This PR brings those fixes into this repo and merges them with the repo's own work, without overwriting it:
- PR 251: the Select Parts STOP / "at" contract (Terms);
- PR 255: the dashboard and case-list display of those stops;
- the per-account Chrome code in `tools/batch/mrm.py`.

This PR is done when all of these hold:
- every Design item is in the repo with a test, except the applyall reuse layer (`REUSE` / `FRESH` / `DIRTY`), which is off by
  default and is covered by the gate run (Rollout);
- the full worker suite passes, and the browser tests (below) pass in a local run with no skips;
- `node --test worker/cdp.test.mjs` and `node --test tools/mrm-bot/waitready.test.mjs` pass;
- in `web/`: lint, typecheck and `npm test` pass (case-stop pins the new stop sentences);
- `sync-playbook.mjs --check` passes. This is item 8's test.

CI installs no Chromium, so the browser tests are skipped there: `test_saved_manual_rows.py`, `test_delrow_bracket_match`,
`test_selcheck_reads_values_and_labels` and the whole of `test_applyall_fake.py`. The merge gate for those is a local run that
shows them passed.

### Non-Goals
These Mac pieces are not ported:
- **autorun / slim_brief**: the Mac's WhatsApp-to-batch runner and its shorter planner brief. The website does intake and planning.
- **phase_a lanes, intake RC auto**: Mac intake paths the website replaces.
- **LOGIN_OK**: a Mac login banner. The worker logs in by itself.
- **The close_tabs change**: it closes tabs that other runs still hold through `run.lock`'s shared locks.

Also out of scope:
- turning `APPLYALL` on;
- a shared page-code module for the `.mjs` scripts (Alternatives).

### Constraints (owner rules, `egm-mac/owner_rules_context.md`)
- The worker never submits to the insurer.
- It stops only for:
  - a missing document;
  - the user's 「完成」;
  - safety stops.

  Each stop is shown in the UI with a reason and a fix.
- The playbook is the law for every Merimen step.
- Never start two Merimen scripts in the same instant.
- Never use `dsp_docmanage` / `act_docinfo` / `dsp_getfile` URLs, never press Logout, and never close the automation Chrome.
- "No rewritten workflow next to the Mac scripts" (2026-11-29).
  - Item 7 is the owner's own Mac script, with the changes listed in §7, behind a switch that is off.
  - Whether it may replace the old chain is the owner's decision after the gate run (Rollout). That decision is not made yet.

## Terms and where things run
- **Merimen**: the insurers' web claims system.
  - A case has a Select Parts page (`dsp_selection`, checkboxes) and an estimate details page (`dsp_details`, one row per part).
  - The scripts drive it in a Chrome over the DevTools port (`MRM_CDP`).
- **Thatcham "Apply & Submit"**: a dialog Merimen shows after a Select Parts Save.
  - Pressing its button applies Thatcham's repair method.
  - That method adds parts of its own (problem 4).
- **Checkbox kinds on Select Parts**:
  - `CP`: a part. Its value is `<group>@<part no>`.
  - `CL`: labour "N" (replace).
  - `CLR`: labour "R" (repair).
  - `CM`: a misc item, for example "Electrical (check & diagnose)".

  The plan names them `CP`, `N`, `R` and `CM`. One label can have both an N box and an R box, and Merimen keeps only one of the
  two ticked.
- **Details page fields**:
  - `PDS<i>`: the description input of an unsaved row.
  - `PTDS<i>`: the description cell of a saved row.
  - `PPN<i>`: the part-number field. Only a manual row has one.
  - `PDC<i>`: the condition. An "empty condition" is a row whose `PDC` is blank.
  - `PROWCNT`: the row count.
- **Plate / `<P>`**: the car plate. It is the key of a case in every file name. `<c>` and `<e>` are the Merimen case id and
  ext id.
- **Phase A**: case creation and the Adjuster Report.
- **「完成」**: the user's "done" button on the photo-naming page. The worker waits for it.
- **Phase B**: everything after 「完成」. It includes Step 2, which is `apply_plan.py`, then `finish.py`. finish.py ends with
  `checkall.py`.
- **The old chain**: apply_plan's script order. Each script opens its own tab.
  1. tickall: tick, Save, Thatcham.
  2. The read-back: `selstate.mjs` before this PR, `selcheck.mjs` after it (§6).
  3. gonext: Next ("Save & Edit Estimates"), which builds the detail rows.
  4. addparts: the manual rows.
  5. estfill: conditions and misc prices.
  6. setqty.
  7. setcmt: comments. A key is a row name, `Name#n` for the n-th row of that name, or `=<full text>`.
  8. fillempty.
  9. rows: the details read-back.
- **PR 251 STOP / "at" contract**:
  - tickall and gonext end with either one `STOP: ...` line (a Save or Next not confirmed) or the last line `at <fuseaction>`
    (the page they ended on).
  - No `at` line means the script died.
  - apply_plan's `nostop(p, line)` prints the STOP and puts the plate in `NO_NEXT`. Despite its name, it *makes* a stop.
  - `mac_run.parse` turns such a line into a case stop with a reason and a fix.
- **Hinge rule** (`hinge_cmt.hinge_rule`, plan #246 E): finish.py writes the door hinge comments (Upper / Lower, LH / RH) from
  the rows, never from the plan.
- **Manual prices by code** (`MANUAL_PRICES` on, `manual_prices.apply`, plan #246 A): manual row prices are set by code from
  the price rules in playbook 08, never by the planner.
- **`names_for`** (`side_guard.py`): the case's photo names plus Space extras. It returns `None` when there is no names file.
- **`one()`**: the per-case function in apply_plan.py and in finish.py.
- **Where things run**:
  - The website worker runs on the owner's Mac mini, from its checkout `~/apc-worker/mrm`, with `HOME=~/apc-worker/home`.
  - So its `~/mrm-bot` is `~/apc-worker/home/mrm-bot`. That folder holds the `.mjs` copies, the session files and `state/`, and
    `sync.sh install` fills it.
  - With `RULES_DIR` set, the Python scripts and the `.mjs` copies come from that clone of the owner's rules repo, not from this
    repo (Rollout).
  - The owner's hand runs on the same Mac mini use the owner's own `~/mrm-bot` and Chrome on port 9222.
  - The worker's Chrome is on port 9322, plus one auto Chrome per added Merimen account (plan #254).
  - The 9322 and 9222 Chromes can both be logged in as TC0607.

## What goes wrong today (from the live test)
1. **Scripts start in the same instant.** On 2026-11-30, 6 scripts started together and all failed, and TC0607 was logged out.
   Started 0.5 s apart, 12 ran together with no failure or logout (14 of 14 OK).
2. **A saved manual row is added again.** A saved manual row shows its name in a `PTDS<i>` cell with a `PPN<i>` field, not in a
   `PDS<i>` input. addparts did not see it, so a second run added the same row again.
3. **A delete does nothing but says "deleted".** delrow compared the wanted name with the whole row text. `Windscreen Front` did
   not match `Windscreen Front [Tinted Glass]`, so nothing was deleted, yet finish.py printed "deleted".
4. **Thatcham adds parts that have no photo.** It adds Door Front/Rear LH/RH (from Quarter Panel Outer) and Windscreen Front
   (from N Front Pillar Outer). Without a photo of them they must go (playbook 07). The repo deleted only the doors, and only on
   the worker.
5. **The regulator comment can name the wrong end.** `Door Regulator Motor [LHF & RHR same]` is one part for two doors. The
   plan's comment had the right side but sometimes the wrong end. The row's bracket says which end goes with each side.
6. **Unticked boxes go unseen.** After tickall's Save, Merimen sometimes leaves a planned part box unticked, or takes a labour box
   off by itself. Nobody saw this until the estimate was checked by hand.
7. **The old chain is slow.** It opens a tab per script. On WYP5152 the owner's one-tab script did the same work in about 40 s
   instead of about 6.5 min.

## Design
### 1. Start gap (problem 1)
Contract: no node script that `mrm.py` starts on the Mac mini starts within `START_GAP` (0.5 s) of the previous one. This holds
across every case and account of the worker, for the scripts started through `mrm.py`. The worker's own Python page opens
(`relogin.py`, `login_flow.py`, `keepalive.py`, the `merimen_*` modules) do not take this lock: they were not spaced before this PR
either, and no incident has come from them (Risks). It also holds against the owner's hand runs once the `mrm.py` they use has the same
`_stagger` (this repo's, or the owner's rules repo after the same change; see Rollout). The decision and its cost are in
`web/DECISIONS.md`.

Covered starts:
- `run()`, which `safe()` calls;
- `logged_in()`: `chklogin_passive.mjs`, then `chklogin.mjs`;
- `wait_login()`: `ensuretab.mjs`.

Every apply_plan, finish and checkall run starts with the login checks.

- **The lock**: one lock file shared by every HOME of the same macOS user (`/tmp/mrm-start-<uid>`, or `MRM_START_LOCK`). The
  worker and the owner can drive the same account, so a lock per `~/mrm-bot` would not space them. If the file cannot be opened
  (a link, or a file of another user), the start waits one full gap instead and prints a warning.
- **Throughput**: see Risks.
- **`mac_run._gap` stays**: it spaces the worker's Python starts, which open no Merimen page. Its docstring now points here.
- **`run()` and `safe()` gain an `env` argument**, merged over the account environment (used by §7).
- **Unchanged**: `run.lock`, `MRM_CDP` and the per-port session files.

### 2. Saved manual rows (problem 2)
addparts.mjs, and the worker's copy of the same check (`merimen_step2._ADD`), count a row as an existing manual row when it has a
`PDS<i>` input **or** a `PPN<i>` field. Its name is the first text node of the `PTDS<i>` cell, so the `[bracket]` after it is not
part of the name.

### 3. Delete by name without the bracket (problem 3)
- delrow.mjs matches each wanted name against the full row names first. Only when no row has that exact name does it match
  against the row name cut at its first ` [`. So deleting a manual copy "Door Striker" keeps the catalogue row
  "Door Striker [FRT & RR Same]".
- It deletes every row that matches, so two rows with the same name both go.
- finish.py reads the rows again after its fixes. For each wanted delete still on the page it prints
  `<P> NOT DELETED, delete by hand: [...]` (`side_guard.not_deleted`). `not_deleted` uses delrow's rule: a name that had an exact
  row before the delete is checked by exact name only, any other by the bracket-free name.
- `mac_run.parse` turns that line into a case stop.

### 4. Thatcham adds with no photo, every run (problem 4)
`side_guard.thatcham_extra(rows, names)` returns two kinds of row:
- **Door Front/Rear LH/RH rows with no photo of that door.** The test is the one `guard()` uses before ticking: a photo of that
  door position (front / rear), with the same side or no side, keeps the row. So a door the plan kept on purpose is never deleted
  here.
- **Windscreen Front / Front Windscreen / Windscreen rows with no windscreen photo.** A rear, washer or wiper photo does not count.

It returns nothing when there are no photo names, or only view photos (the same as `guard()`). A row whose name is the label of
a CP the plan ticked (`s2/cat_<P>.json`) is never returned: a windscreen the plan chose stays even with no photo named
"windscreen".

finish.py deletes these rows, together with the plan's `delete` rows, on every run that applies the plan. This includes the
owner's runs. It prints one line per case, `<P> THATCHAM DELETED (no photo): [...]`, which `mac_run.parse` keeps on the case
timeline (not a stop). The finish-only run after a hand fix (`FINISH_ONLY=1` from `mac_run`) deletes no Thatcham row: a row a
person added there stays, and Thatcham re-adds only come with a Select Parts Save, which that run does not do. checkall.py only
reports them, as `DOOR?` / `WINDSCREEN?`.

The worker-only second delete after checkall is removed. It could only retry what `one()` had already tried and reported as a
NOT DELETED stop.

### 5. Door Regulator Motor comment from its bracket (problem 5)
`hinge_cmt.regulator_rule(rows)` looks at every `Door Regulator Motor` row whose comment names one side (LH or RH, no `&`). The
bracket entry for that side (`LHF`, `RHR`, ...) gives Front or Rear.

- A comment that disagrees with the bracket is rewritten through setcmt's `=<full>` key (`#n` among identical rows) and printed
  as `REGULATOR CMT ...`.
- A comment with `&`, or with two sides, is left alone. So is a row with no usable bracket.

finish.py runs it after the hinge rule.

### 6. Tick read-back after tickall (problem 6)
`selcheck.mjs` is read-only. It opens Select Parts and prints one JSON line with four parts:
- `sel`: what is ticked now (CP, CL, CLR, CM), and whether the Save / Next buttons are there;
- `miss`: planned items on the page that are not ticked;
- `gone`: planned items that are not on the page;
- `n`: the number of CP boxes on the page.

apply_plan's `tick_readback` runs after tickall's own STOP / "at" check, in this order:
1. **Re-tick.** If `miss` has a CP or CM entry, tickall runs once more on a retry file (`s2/apply2_<P>.json`) that holds only the
   missing CP / CM entries, so no labour box is clicked a second time. A STOP from that run, or no `at` line, is a STOP.
   `_selcheck` itself tries twice, 2 s apart. Labour misses never re-run tickall, for three reasons:
   - Merimen takes those boxes off again;
   - a second click on an N/R label can swap which column stays ticked;
   - every extra Save is another Thatcham round.
2. **Read again.** No JSON line, or no Save / Next on the page, is a STOP: Select Parts did not load.
3. **Print** (`tick_check.readback_lines`). None of these lines stops the case:
   - `LABOUR NOT TICKED (Merimen took it off, check): [...]`: N / R boxes Merimen took off. The line starts with the plate, so
     it is on the case timeline; the case still ends "ready to submit by hand" with no flag (Alternatives).
   - `kept the N/R already ticked: [...]`: a planned N or R whose other column is ticked on the same label. For example, the
     plan wants R Bodyside Section Front RH, and N Bodyside Section Front RH is ticked.
   - `planned but not on the page: [...]`: the `gone` items. On the old chain, a CP that is not on the page also fails the
     worker's landing check: `_apply_clean` requires tickall's found-count to equal the plan's CP count. The case then gets
     "Step 2 did not fully land".
4. **Part / misc stop.** A CP or CM box that is still off is
   `STOP: parts not ticked after 2 tries: [...] - tick them in Select Parts by hand, then Try again`.
5. **Lost Save (PR 251).** Suppose a planned kind that tickall found has no tick at all. That is
   `STOP: Select Parts Save did not keep the ticks` when the kind is CP or CM, or when nothing at all is ticked. Labour that is
   empty while parts are ticked is Merimen taking it off: step 3 prints it, and it is not a stop.

Every STOP goes through `nostop`, so gonext, the estimate steps and finish.py do not run for that plate.

The worker's own sentence for the stop (`mac_run.phase_b`):
- **Step 4 stop**: "Some parts or misc did not stay ticked on Select Parts after 2 tries: tick them in Merimen by hand, then press Try
  again (the rest of Step 2 runs then)". No done mark is written, so Try again applies the plan again.
- **Any other STOP**: the existing PR 251 "not confirmed: press Try again without changing anything" sentence.

The web shows both as a hand stop with the Try again button (`web/src/lib/case-stop.ts`).

### 7. `applyall.mjs` behind `APPLYALL=1`, default off (problem 7)
**What it does.** With `APPLYALL=1`, apply_plan.py writes `s2/applyall_<P>.json`. The file holds CP, N, R, CM, qty, delete,
comments, manual rows and `codePrices`. apply_plan.py then runs `applyall.mjs` once per case, in one tab:
1. Select Parts: tick, Save, Thatcham.
2. Read Select Parts back. If a CP or CM box is missing: tick only those again, Save, read again.
3. If any `ok` condition of Select Parts failed: stop here (no Next, no details writes; PR 251), and the old chain runs. Otherwise
   Next, and the same check after Next.
4. On the details page: manual rows, conditions, misc, qty, comments and deletes, then one Save.
5. Read the details page back, and read the Adj Rpt total.

It prints one `RESULT {...}` line holding:
- `ok` and `why`;
- the Select Parts read-back (`sel`), and `notTicked`, `notOnPage`, `keptOther` and `labourNotTicked`, which apply_plan prints
  as in §6;
- the rows, in the same 7 fields as `rows.mjs` (the row function is cut from rows.mjs's source at run time; see Risks);
- the comments, the empty conditions and the total.

**`ok` is false when any of these holds, including:**
- there are no CP checkboxes on Select Parts (logged out, or the wrong case);
- there is no Save button on Select Parts;
- an Apply & Submit is still showing after the Save, after the second Save, or after Next;
- a planned CP is not on Select Parts (the old chain fails the same case in `_apply_clean`);
- nothing at all is ticked after the Save (lost Save);
- a CP or CM box is still off after the second Save;
- Next did not reach `dsp_details`;
- a manual row was not saved;
- a condition is empty;
- a planned qty or comment is not on a row that exists;
- there are no rows after the details Save, or the rows read with rows.mjs's function are not as many as the page's rows;
- the paint popup was not saved;
- the script threw an error;
- `APPLYALL_FORCE_FAIL=1` is set (for the gate run's fallback check; it prints a not-`ok` `RESULT` before any page opens).

Comments keyed `=<full>` (setcmt's full-text key) are written only by finish.py, never by applyall; the planner does not write
such keys.

apply_plan also takes a `RESULT` with no rows as not clean.

A qty or comment whose row is absent is not checked here; the final photo-vs-rows check reports the missing row. Labour that
Merimen took off is printed as in §6 and does not change `ok`.

**Changes from the owner's Mac copy:**
- `STAGE` (below);
- `codePrices`: with it, a manual price is never replaced by a catalogue price;
- door hinge comments are left out when the hinge rule is on, and its bracket-comment rule (`fixc`) keeps only the regulator
  branch: hinge comments come from finish.py on both paths;
- the row function is cut from rows.mjs;
- Thatcham Apply & Submit is pressed with PR 251's `PRESS_AS` (imported from `waitready.mjs`): each button is pressed once and
  marked, and there are at most 3 presses per Save;
- the CP/CM-only re-tick;
- the `ok` conditions above.

**Two stages.** Manual rows priced by code need the catalogue rows that Merimen priced after Next. So with `MANUAL_PRICES` on and
manual rows in the plan, it runs in two stages:
1. `STAGE=sel`: Select Parts and Next.
2. `manual_prices.apply` on the rows Next built.
3. `STAGE=det`.

Otherwise it runs once, with `STAGE=all`.

**Fallback.** If applyall is not `ok`, or prints no `RESULT` line, the old chain runs for that case from tickall on.
- tickall only ticks what is not ticked, and addparts skips rows already there, so half-done work is completed, not doubled.
- Prices set before a failed `det` stage are kept: `price_manual` runs once per case.

**Success.** When applyall is `ok`:
- the read-back is written to `state/sel_<P>_mine.json` and `state/sel_<P>_now.json` (both hold the ticks just read);
- the rows are written to `state/rows_<P>_now.json`;
- the time, comments, empty conditions and total are written to `state/fresh_<P>.json`;
- `manual_prices.missing_after_apply` runs on its rows;
- apply_plan prints `<P> applyall done in N s`;
- the plate goes in `FRESH`.

The worker's landing check `mac_run._apply_clean` normally needs tickall / estfill / fillempty lines. It accepts
`applyall done` instead, and still checks the plan's manual rows against the rows read after the run.

**Reuse.**
- `FRESH` is a list in apply_plan.py. It reaches finish.py as an env list, limited to plates that reach finish.
- `DIRTY` is a set in finish.py: the cases finish.py wrote to in Merimen.
- A case is *fresh* when it is in `FRESH`, its `fresh_<P>.json` is under 15 min old, and it is not in `DIRTY`.

For a fresh case:
- finish.py uses the read-back instead of `rows.mjs` / `cmtread.mjs`;
- fillprices.py gets `ROWS_STATE=1`, so it reads `state/rows_<P>_now.json` instead of the page;
- checkall.py gets `ROWS_STATE=1` and `REUSE=<fresh plates>`, so it also takes comments, empty conditions and the total from
  `fresh_<P>.json` and opens no page;
- the final photo-vs-rows check reads no page again (finish's `one()` writes the rows file after its last change; only a missing
  file is read again).

On every path, applyall or not, finish.py's `one()` writes `state/rows_<P>_now.json` after its last change, and checkall.py
reads that file (`ROWS_STATE=1`) instead of opening the page again seconds later.
- A rows read that fails is never written: the file is removed, and checkall reads the page itself.
- checkall treats an empty or unreadable file the same way.
- After a delete, a failed rows read prints every wanted delete as `NOT DELETED ... (rows unreadable after the delete)`, a stop.
  The wording avoids "could not be read", which the web would classify as "our side broke" and drop the "delete by hand" note.
- checkall's own page read uses finish's rule (cut at the first `[`, 3 tries); a failed read is never written, and the case
  gets `ROWS NOT READ`, which is not OK.
- A corrupt `rows_<P>_now.json` on the fresh path is treated as not fresh: finish reads the page.
- finish writes the rows file from its last read when nothing changed since then, instead of reading again.
- Deletes are matched on the full row name (rows field 4) as well as the 45-character field 0.

**Install.** `worker/mac_host/setup.sh` installs and checks `applyall.mjs` and `selcheck.mjs`.

### 8. Playbook
playbook/07 gains the 2026-12-06 lines:
- a saved manual copy row (a manual row with the same name as a catalogue row) counts as manual;
- comments come from the row's bracket;
- Thatcham adds with no photo are deleted on every run;
- the labour read-back.

playbook/08 gains two lines under "Save + verify":
- delrow's bracket match and the NOT DELETED line;
- `APPLYALL`'s one-tab run, and that the single scripts stay the fallback and the way to fix by hand.

`node scripts/sync-playbook.mjs` updates the copies. Item 8 has no problem of its own: it records items 2-7.

## Alternatives Considered
| Decision | Rejected option | Why rejected |
|---|---|---|
| §1 gap scope | One lock per `~/mrm-bot` (the first port) | The worker (9322) and the owner (9222) both use TC0607. Separate files let their starts coincide, which is problem 1. |
| §1 gap scope | One lock per account | The only evidence (6 at once logged out, 12 spaced were fine) is on one account. Nothing tested two accounts starting together, and a per-account lock allows exactly that. |
| §1 what is paced | Pace every navigation and Save inside a script | It needs a pacer that every `.mjs` imports. No incident has come from requests inside one script. It is too large for this port. |
| §4 Thatcham rows | Stop the case for a person to delete them | Playbook 07 says delete them. On the worker nobody deletes, and the owner allows only missing-document, 「完成」 and safety stops. |
| §4 door test | The Mac copy's "a photo name starts with `Door Front LH`" | It can delete a door that `guard()` kept on a "Front Door Hinge LH" photo. One test for both is safer. |
| §6 re-tick trigger | Re-tick on any miss (the first port) | Labour that Merimen takes off comes off again, a second tickall can swap an N/R tick, and each extra Save is another Thatcham round. |
| §6 re-tick scope | Re-run tickall with the full apply file | It clicks labour again, the N/R swap the trigger avoids. The retry file holds only the missing CP / CM. |
| §6 labour taken off | A case stop, or a warning flag on the case | A stop breaks the owner's stop rule (only missing document, 「完成」, safety). A flag needs a web change; the timeline line is enough until a person reports missing one. The person checks the estimate before submitting. |
| §4 finish-only run | Delete Thatcham rows there too | That run follows a hand fix; a row a person added on purpose would go. Thatcham re-adds only come with a Save, which it does not do. |
| §7 delivery | applyall in its own PR after the gate run | The brief asks for it in this port. Behind a switch that is off, the worker runs only the old chain, so nothing changes until the owner turns it on after the gate run. |
| §7 page code | One shared ES module imported by rows, estfill, tickall, selcheck and applyall | It would change five scripts the worker runs today, for a path that is off. |
| §7 reuse | No reuse: finish and checkall read every page again | That gives up most of the applyall path's saved page opens, about 5-8 per case. Its cost is the staleness window (Risks), and only with `APPLYALL=1`. |

## Risks & Mitigations
- **Start-gap throughput.**
  - Risk: one lock for the whole Mac mini allows at most 2 starts a second. The old chain starts about 25-30 node scripts per case
    in Phase B. That count comes from apply_plan, finish and checkall: the login checks, the 9-script chain, delrow, fillprices'
    reads, setqty, setcmt and the rows re-reads. With 100 cases started together, the wait for start slots is up to about
    20-25 min. That counts Phase B only; Phase A, head-start runs and the owner's hand runs share the lock, so the real wait is
    longer. That conflicts with the owner's targets of 100 cases at once and 3.5 min per case.
  - Risk: `flock` does not serve waiters in order, so one case can wait longer than that.
  - Mitigation: none in this PR. The planned fix is fewer starts per case: applyall needs 1-3 starts, against the chain's 9.
    Moving to a per-account lock needs a live test with two accounts starting together.
  - The owner's OK is asked for before the merge (`web/DECISIONS.md`). The first multi-case worker run measures the start-queue
    wait (Rollout step 5).
- **Start-lock failure modes.** The lock never waits longer than one gap and recovers from a bad file (tests). A lock that cannot
  be opened (a link) makes each start wait a full gap. It does not span macOS users.
- **Starts outside the lock.** The worker's Python page opens (login, relogin, keepalive, case guard) do not take it. Re-login
  runs at once after a kick, while put-back jobs restart. This is unchanged from before this PR; bringing them under the lock is
  follow-up work if a kick is ever traced to it.
- **Evidence for the gap.** The 2026-11-30 test is the evidence: 6 started together logged out, 12 spaced 0.5 s apart ran
  (14 of 14 OK). The older "96 at once were fine" comment in `mac_run.START_GAP` is about Python starts that open no page.
- **Rollout.**
  - Risk: with `RULES_DIR` set, the worker runs `tools/` from a clone of the owner's separate rules repo, so a merge here does not
    reach it until the same changes are in that repo.
  - Risk: without `RULES_DIR`, nothing is pulled. The checkout needs `git pull` and `FORCE=1 bash worker/mac_host/setup.sh`.
    FORCE is needed because sync.sh skips a changed live copy without it.
  - Risk: new scripts under an old worker process. finish.py's NOT DELETED line is a stop only in the new `mac_run`. If the
    scripts are pulled under a worker that was not restarted, that line is no stop, and the case fails silently.
  - Risk: with `RULES_DIR` set, `rules.refresh()` pulls the rules repo and runs `sync.sh install` with FORCE=1 before jobs, while
    `mac_run.py` comes from `~/apc-worker/mrm`. Commits that land in the rules repo first reach a worker still on the old
    `mac_run`: the NOT DELETED line is then no stop, and "parts not ticked after 2 tries" reads as "press Try again without
    changing anything".
  - Mitigation: stop the worker, then pull and set up, then restart it. With `RULES_DIR`, update `~/apc-worker/mrm` and restart
    the worker before the commits are pushed to the rules repo (the new `mac_run` reads the old scripts' lines the same way), or
    keep the worker stopped until both are updated.
  - `refresh()` pulls only when no other case's script is running, so the new code takes effect from the next successful pull,
    not from the next job.
- **Items 1-6 go live without a live run.**
  - Risk: item 4 deletes rows and item 6 can add a Save, and both are tested only on fixtures and the fake Merimen.
  - The fake Merimen (`worker/tests/fake_merimen.py`) models Select Parts checkboxes, Save, Next, the details rows, `PQty`, the
    comment and condition inputs and the Adj Rpt total. It does not model the Thatcham Apply & Submit dialog (so `PRESS_AS` and the
    3-press cap are not exercised), Thatcham auto-adds, the paint popup (it is preset to "anything"), `PG(...)` scripts or a
    logged-out page. `test_applyall_fake` runs with `FINISH=0`, so item 4's delete is not run end to end there.
  - Mitigation: the gate run (Rollout) starts with a default-path run (`APPLYALL` off) on 22322366. It watches the case's rows
    and the STOP lines.
- **Deletes on the owner's hand runs.**
  - Risk: a door or windscreen row the owner wanted, with no photo, is deleted.
  - Mitigation:
    - the playbook 07 rule;
    - the same door test as `guard()`;
    - nothing deleted without photo names;
    - a planned CP is never deleted;
    - every Thatcham delete is printed as `<P> THATCHAM DELETED (no photo): [...]` on the case timeline;
    - no Thatcham delete on the finish-only run after a hand fix.
- **applyall copies page code.**
  - Risk: a reformat of rows.mjs that loses the row function gives a not-`ok` `RESULT`, and the old chain runs. If the function
    start is found but its end is not, the slice runs to the end of the file and the failure shows only at the read-back, after
    every Save; that is still not `ok`, so the old chain runs.
  - Risk: a changed `cond` / `misc` in estfill.mjs would write different conditions or misc prices. The details read-back checks
    only for empty conditions, so that can pass.
  - Mitigation: accepted while `APPLYALL` is off. The fake-Merimen test runs against the current files.
- **The regulator rule exists twice.** applyall's `fixc` and `hinge_cmt.regulator_rule` both apply it. finish.py runs the Python
  rule after applyall, so the Python rule decides. The hinge branch of `fixc` is removed.
- **Reuse staleness.**
  - Risk: a person's edit in Merimen between applyall's read-back and the end of finish is not seen by this run. The window is up
    to 15 min (the reuse limit), usually seconds to a few minutes.
  - Mitigation: the worker never submits, and the person checks the case in Merimen before submitting. This applies only with
    `APPLYALL=1`.
- **Security.**
  - No new URL, credential or page.
  - selcheck.mjs is read-only.
  - The start lock holds only a time.
  - delrow still deletes only through the details page's `PQty(i, 0)`.

## Rollout (after the merge, not part of this PR)
1. Stop the worker on the Mac mini.
2. Get the changes into the code the worker runs:
   - without `RULES_DIR`: `cd ~/apc-worker/mrm && git pull && FORCE=1 bash worker/mac_host/setup.sh`;
   - with `RULES_DIR`: the same commits must first be in the owner's rules repo.
3. Keep the worker stopped through step 4, so no other job runs and `APPLYALL=1` reaches only this case.
4. Gate run on spare case 22322366, by hand, from `~/apc-worker/mrm`, with this environment:
   `HOME=~/apc-worker/home BATCH_DIR=<a new batch folder holding ids.txt with only 22322366's plate and its plan>
   MRM_ACCOUNT=<the worker's account> MRM_CDP=http://127.0.0.1:9322 MANUAL_PRICES=1`, no `MRM_WORKER`, then
   `python tools/step2/apply_plan.py <PLATE>` (it ends with finish.py). Without `MRM_CDP` mrm.py would use port 9222, the
   owner's Chrome.
   - **The plan has:**
     - a Quarter Panel Outer (Thatcham door);
     - an N Front Pillar Outer (Thatcham windscreen);
     - one manual row, with `MANUAL_PRICES` on;
     - a Door Regulator Motor;
     - a door hinge.
   - **Before:** read the case's rows and comments (`rows.mjs`, `cmtread.mjs`).
   - **Runs:**
     1. one with `APPLYALL` off;
     2. two with `APPLYALL=1` (two stages: `sel`, then `det`, because of the manual row);
     3. one with `APPLYALL=1` and `MANUAL_PRICES=0`, to run the one-stage path (`STAGE=all`);
     4. one `APPLYALL=1` run with `APPLYALL_FORCE_FAIL=1`, to see the fallback.
   - **Clean means:**
     - no STOP line;
     - each `APPLYALL=1` run without `APPLYALL_FORCE_FAIL` prints `applyall done`;
     - the `APPLYALL_FORCE_FAIL` run prints the fallback lines and then lands clean on the old chain;
     - the second `APPLYALL=1` run adds no row;
     - no row of the case's own is deleted (Thatcham re-adds after each Save are deleted and listed);
     - the comments follow the bracket rules.
   - **Record:** the time of each stage. Target: under 60 s per case on applyall, against the 6.5 min baseline.
   - **After:** take off by hand every row and tick the runs added, and compare a fresh read with the one from before. Then
     restart the worker (step 3's stop ends here).
5. On the first multi-case worker run after the restart, compare each case's Phase B time (start and end in the worker log) with
   a single-case run. The difference is mostly the start-slot wait.
6. Turn `APPLYALL=1` on only after a clean gate run and the owner's decision on the old chain.

## Detailed Implementation Plan
Changes on branch `claude/project-thread-z52ma7`. Verification, all passing on the branch (2026-12-06, rev 7):
- `python -m pytest worker/tests -q`: 1265 passed, 82 skipped (CI has no Chromium);
- the browser files with Chromium (`PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers python -m pytest -rs
  worker/tests/test_saved_manual_rows.py worker/tests/test_thatcham_delete.py worker/tests/test_tick_check.py
  worker/tests/test_applyall_fake.py`): 20 passed, only the `FAKE_MERIMEN_SLOW` case skipped. This local run is the merge gate
  for items 2, 3 (delrow), 6 (selcheck) and 7;
- `node --test worker/cdp.test.mjs`, `node --test tools/mrm-bot/waitready.test.mjs`, `node scripts/sync-playbook.mjs --check`;
- in `web/`: `src/lib/case-stop.test.ts`; lint, typecheck and the full `npm test` run in CI.

**Order.** The items are built, and land, in this order. Each step leaves the suite green.
1. Items 1, 2 and 5: independent.
2. Item 3 together with its `mac_run._STOP` entry, then Item 3b.
3. Item 4.
4. Item 6, which needs item 2's PPN check on re-runs.
5. Item 7, which needs items 2, 3 and 6.
6. Item 8.

**Item 1. Start gap.**
- Modify `tools/batch/mrm.py`:
  - add `GAP` (env `START_GAP`, default 0.5 s) and `START_LOCK` (env `MRM_START_LOCK`, default `/tmp/mrm-start-<uid>`);
  - new `_stagger(clock, sleep)`: it sleeps for the rest of the gap (last + GAP - now) when that is between 0 and GAP. A larger
    value means the clock went back, and then it does not wait. It opens the lock 0600 without following a link, and overwrites
    a file it cannot parse with the current time;
  - `run(*a, timeout, env)` calls it after `sync_session()`, and `logged_in()` / `wait_login()` call it before each node start;
  - `safe()` passes a new `env` argument to `run()`;
  - add `selcheck.mjs` to `READ_ONLY`. These are the scripts `safe()` may run once more under the worker when their output
    looked like a logout but the login check says OK.
- Modify `worker/autopilot_worker/mac_run.py`: the `_gap` docstring now says node starts are spaced in `mrm.py`.
- Tests in `worker/tests/test_mrm_stagger.py` (new):
  - `test_second_start_waits_the_gap`;
  - `test_clock_jump_and_bad_file_never_block`;
  - `test_run_staggers_every_start_and_keeps_the_cdp`;
  - `test_processes_started_together_are_spread`;
  - `test_login_checks_are_staggered_too`;
  - `test_an_unusable_lock_waits_a_full_gap` (a link at the lock path: one full gap, nothing written through the link).

**Item 2. Saved manual rows.**
- Modify `tools/mrm-bot/addparts.mjs` and `worker/autopilot_worker/merimen_step2.py` (`_ADD`): a row with a `PDS<i>` input or a
  `PPN<i>` field is a manual row; its name is the first text node of `PTDS<i>`.
- Tests in `worker/tests/test_saved_manual_rows.py` (new): `test_worker_add_skips_a_saved_manual_row` and
  `test_addparts_reads_saved_manual_rows`. Both run the page function on a fixture page.

**Item 3. Delete by name.**
- Modify `tools/mrm-bot/delrow.mjs`: per wanted name, only when no row has the exact name, compare the row name without its
  `[bracket]`.
- Modify `tools/step2/side_guard.py`: new `not_deleted(gone, rows, before)`. It matches on field 0 and on field 4 (the full
  name), with delrow's exact-first rule decided on `before` (the rows delrow saw).
- Modify `tools/step2/finish.py`: print `<P> NOT DELETED, delete by hand: [...]`; when the rows could not be read after the
  delete, every wanted delete plus `(rows unreadable after the delete)`.
- Modify `worker/autopilot_worker/mac_run.py`: add `NOT DELETED, delete by hand` to `_STOP`.
- Modify `web/src/lib/case-stop.test.ts`: pin both NOT DELETED forms and the step 4 hand-tick sentence (§6) as `hand`.
- Tests:
  - `worker/tests/test_thatcham_delete.py` (new): `test_delrow_bracket_match` (Chromium), `test_not_deleted_matches_with_and_without_bracket`,
    `test_not_deleted_is_exact_first_like_delrow`;
  - `worker/tests/test_mac_run.py` (modify): `test_parse_a_delete_left_on_the_page_is_a_stop`.

**Item 3b. One rows read for the final checks (default path, on every case).**
- Modify `tools/step2/finish.py`:
  - `one()` writes `state/rows_<P>_now.json` after its last change: from its last rows read when nothing changed since (a
    change counter on `DIRTY`), else from a new read; a failed read removes the file;
  - pass `ROWS_STATE=1` to checkall;
  - the final photo-vs-rows check reads the page only for plates with no rows file.
- Modify `tools/batch/checkall.py`: with `ROWS_STATE=1` take the rows file; a missing, empty or unreadable file means not read.
  Its own page read cuts at the first `[` and tries 3 times; a failed read is never written and gives `ROWS NOT READ`.
- Coverage: the worker suite's finish / checkall tests and gate run 1 (`APPLYALL` off).

**Item 4. Thatcham adds.**
- Modify `tools/step2/side_guard.py`: new `thatcham_extra(rows, names, keep)`, using `door_pos` / `side` as `why_not` does;
  nothing with no photo names or only view photos; never a row named like a label in `keep`.
- Modify `tools/step2/finish.py`:
  - new `_cp_labels(p)`: the labels of the plan's CP values from `s2/cat_<P>.json`, passed as `keep`;
  - `one()`'s `gone` is the plan's deletes that are on the page (all of them when the first rows read was empty), plus
    `thatcham_extra` unless `FINISH_ONLY=1`;
  - print `<P> THATCHAM DELETED (no photo): [...]` when there are Thatcham deletes.
- Modify `worker/autopilot_worker/mac_run.py` `phase_b`: the finish-only branch runs finish.py with `FINISH_ONLY=1`.
- Delete from `tools/step2/finish.py`: the worker-only delete after checkall.
- Modify `tools/batch/checkall.py`: report `DOOR?` / `WINDSCREEN?` from `thatcham_extra`.
- Tests: `worker/tests/test_thatcham_delete.py`: `test_thatcham_rows_without_a_photo`,
  `test_a_windscreen_photo_keeps_it_and_no_names_deletes_nothing`, `test_a_door_the_side_guard_keeps_is_never_a_thatcham_add`,
  `test_only_view_photos_or_a_planned_part_delete_nothing`; `worker/tests/test_mac_run.py` (modify):
  `test_parse_keeps_the_thatcham_delete_line_on_the_timeline`.

**Item 5. Regulator comment.**
- Modify `tools/step2/hinge_cmt.py`: new `REGULATOR`, `regulator_cmt` and `regulator_rule`.
- Modify `tools/step2/finish.py`: call `regulator_rule` after the hinge rule.
- Tests: `worker/tests/test_hinge_cmt.py` (modify): `test_regulator_comment_from_the_bracket`,
  `test_regulator_rule_writes_only_wrong_rows_with_full_keys`.

**Item 6. Tick read-back.**
- Create `tools/mrm-bot/selcheck.mjs` (read-only) and `tools/step2/tick_check.py` (`readback_lines`).
- Modify `tools/step2/apply_plan.py`:
  - new `_selcheck`;
  - new `tick_readback(p, c, e, o)`, which takes the plate, case id, ext id and tickall's output. It replaces the selstate
    read-back. selstate.mjs stays for checkall's `sel_<P>_now.json`. The re-tick writes `s2/apply2_<P>.json` with only the
    missing CP / CM.
- Modify `worker/autopilot_worker/mac_run.py` `phase_b`: the step 4 stop gets its own sentence and is not "not confirmed".
- Tests:
  - `worker/tests/test_tick_check.py` (new):
    - `readback_lines`, including a CM box being a stop;
    - selcheck's page function on a fixture page;
    - `tick_readback` run with fake selcheck answers: labour-only miss, part miss re-ticked then a stop, unreadable page, lost
      Save, and a re-tick that stops; the part-miss test checks the retry file. The `_tick_readback` helper runs the source
      of `apply_plan.py` cut from `def tick_readback` to `def price_manual` (apply_plan runs a batch on import), so those two
      functions must stay in that order;
  - `worker/tests/test_mac_run.py` (modify): `test_parts_not_ticked_twice_asks_for_a_tick_by_hand_not_change_nothing`.

**Item 7. applyall.**
- Create `tools/mrm-bot/applyall.mjs`. It is based on the owner's `from-mac/applyall.mjs` (handoff zip), with the §7 changes.
  A failed Select Parts check throws `selfail` before Next, and again after Next, so no details write follows it.
- Modify `tools/step2/apply_plan.py`:
  - new `FRESH`, `applyall_on`, `_applyall_run`, `applyall` and `sel_lines`;
  - new `price_manual`, shared by both paths and run once per case.
- Modify `worker/autopilot_worker/mac_run.py` `_apply_clean`: accept the line `<P> applyall done in N s` as a clean apply.
- Modify `tools/step2/finish.py`: new `FRESH`, `fresh()` (a corrupt rows file is not fresh) and `DIRTY`.
- Modify `tools/batch/checkall.py`: new `REUSE`.
- Modify `tools/batch/fillprices.py`: new `ROWS_STATE`.
- Modify `worker/mac_host/setup.sh` and `tools/mrm-bot/README.md`. `tools/mrm-bot/sync.sh` needs no change: it installs every file
  of the folder.
- Tests:
  - `worker/tests/test_applyall_fake.py` (new) with `worker/tests/fake_merimen.py` (new; HTTPS fake Merimen in real Chromium):
    - `test_applyall_two_stages_then_a_second_run_adds_nothing`;
    - `test_old_chain_reads_back_ticks_and_does_not_add_saved_manual_rows_twice`, behind `FAKE_MERIMEN_SLOW=1` (about 4 min, so CI skips it);
  - `worker/tests/test_mac_run.py` (modify): `test_an_applyall_run_counts_as_landed_when_its_manual_rows_are_on_the_page`.
- Not unit-tested: the reuse of applyall's read-back (`FRESH` / `DIRTY` / `REUSE`, and fillprices' `ROWS_STATE` on a fresh
  case), and the fallback after a not-`ok` run. Both are covered by gate runs 2-4, before `APPLYALL` is turned on. Accepted
  because that path is off by default (Item 3b is on by default and is not in this exception).

**Item 8. Playbook and decisions.**
- Modify `playbook/07-select-parts-and-labour.md` and `playbook/08-estimate-details.md` (the §8 lines).
- Modify the generated copies: `web/src/lib/playbook/generated.ts`, `worker/autopilot_worker/playbook/*` and `manifest.json`
  (`node scripts/sync-playbook.mjs`).
- Modify `web/DECISIONS.md`: add "Mac live-test port (2026-12-06)".
- Test: `sync-playbook.mjs --check` in CI.
