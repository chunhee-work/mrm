# Port the Mac live-test fixes into the website worker (PR 260, rev 33, 2026-12-06)

> **Read this first (2026-12-22).** This is the record of PR 260 as it was merged. What stops a case has changed since (owner
> 2026-12-22: "It all should be automatic, should never stop and ask user"), and the rules in force are in `egm-mac/design.md`,
> "What stops a case". Where this text says `PRICE STOP` / `HINGE STOP` (a stop for money), the scripts now print a
> `PRICE CHECK` / `HINGE CHECK` line, which is a note; a `CP not in catalogue` is left out with a note the second time; photo
> names that changed after ticking are planned again and applied; a crash or a non-zero exit is tried again up to 9 times over
> about 12 hours; `MacRun.hard` and `DONE_PRESSED_AT` are gone. Since 2026-12-23 only a press Merimen did not confirm is passed the second
> time (§9, item 2), and Step 2 then does everything after it; a page that did not load, or a Save that kept nothing, is tried again like
> a crash. Only the "Rollout" steps below are kept up to date.

Revisions:
- rev 2 took in `egm-260/zoom_out_report.md`;
- rev 3 took in `comprehension_report.md`;
- rev 4 took in `critic_report.md`;
- rev 5 took in `intermediate_zoom_out_report.md`;
- rev 6 took in `implementation_readiness_report.md`;
- rev 7 took in review-loop round 1 (`goldfish_review_report.md`);
- rev 8 took in review-loop round 2;
- rev 9 took in review-loop round 3;
- rev 10 took in review-loop round 4;
- rev 11 took in review-loop round 5;
- rev 12 took in review-loop round 6;
- rev 13 took in review-loop round 7;
- rev 14 took in review-loop round 8;
- rev 15 took in the owner's 2026-12-06 13:05 MYT rule: no 25-min queue (lock per account) and no hand step in Merimen
  (parts not kept -> manual rows, Thatcham labour unticked, deletes retried);
- rev 16 took in review-loop round 9;
- rev 17 took in review-loop round 10 and the owner's 2026-12-06 14:40 MYT rule ("never stop at a step, all automated, try for
  1 time only, if can't then just pass"): §9 (Step 2 stops become one automatic re-run, then notes on the ready event);
- rev 18 took in review-loop round 11;
- rev 19 took in review-loop round 12;
- rev 20 took in review-loop round 13;
- rev 21 took in review-loop round 14;
- rev 22 took in review-loop round 15;
- rev 23 took in review-loop round 16;
- rev 24 took in review-loop round 17 (clean; Nits only);
- rev 25 took in review-loop round 18;
- rev 26 took in review-loop round 19;
- rev 27 took in review-loop round 20;
- rev 28 took in review-loop round 21;
- rev 29 took in review-loop round 22;
- rev 30 took in review-loop round 23;
- rev 31 took in review-loop round 24;
- rev 32 took in review-loop round 25 (clean; Nits only);
- rev 33 took in review-loop round 26 (clean; Nits only): the loop converged.

## Goals & Non-Goals
### Goal
On 2026-12-06 the owner ran the Mac batch scripts by hand on real cases (WYP5152, DCD4004). They fixed what went wrong in their own
copies: `from-mac/` in the handoff zip, with the brief in `PROMPT.md`.

This PR brings those fixes into this repo and merges them with the repo's own work, without overwriting it. The owner's rule of
2026-12-06 13:05 MYT applies to all of it: nothing the worker can do is left to a person in Merimen ("no let user do. All
automated"), and no machine-wide start queue:
- PR 251: the Select Parts STOP / "at" contract (Terms);
- PR 255: the dashboard and case-list display of those stops;
- the per-account Chrome code in `tools/batch/mrm.py`.

This PR is done when all of these hold:
- every Design item is in the repo with a test, with these exceptions covered by the gate run (Rollout):
  - the applyall reuse layer (`REUSE` / `FRESH` / `DIRTY`), apply_plan's fallback after a not-`ok` applyall run, and its
    `stop` return (no fallback Saves after an unconfirmed Select Parts Save): gate runs 1, 2 and 4-7; all off by default;
  - the wiring inside finish.py's `one()` and checkall.py's `one()` (which rows read is reused, the order of the delete check):
    both scripts run a batch on import. Their rules (`delete_left`, `not_deleted`, `thatcham_extra`, `cp_labels`, `parse_rows`,
    `load_rows`, `save_rows`) live in `side_guard` and are unit-tested; this wiring is on by default, so gate run 3 checks it;
- the full worker suite passes, and the browser tests (below) pass in a local run with no skips;
- `node --test worker/cdp.test.mjs` and `node --test tools/mrm-bot/waitready.test.mjs` pass;
- in `web/`: lint, typecheck and `npm test` pass (case-stop pins the new stop sentences);
- `sync-playbook.mjs --check` passes. This is item 8's test.

CI installs no Chromium, so the browser tests are skipped there: `test_saved_manual_rows.py`, `test_delrow_bracket_match`,
`test_delrow_deletes_only_the_exact_row_next_to_its_bracketed_twin`,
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
- Never start two Merimen scripts of the same Merimen account in the same instant (owner 2026-12-06, §1).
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
- **`names_for`** (`side_guard.py`): the case's photo names plus Space extras. When `report/final_<P>.json` is missing it falls back to `~/mrm-bot/photoplan.json[<P>]`; it returns `None` only when both are missing.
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
Contract: no node script that `mrm.py` starts on the Mac mini starts within `START_GAP` (0.5 s) of the previous start **of the same
Merimen account**. This holds across every case of the worker and the owner's hand runs on that account, for the scripts started
through `mrm.py`; starts of different accounts may coincide (owner 2026-12-06, Alternatives). The worker's own Python page opens
(`relogin.py`, `login_flow.py`, `keepalive.py`, the `merimen_*` modules) do not take this lock: they were not spaced before this PR
either, and no incident has come from them (Risks). It also holds against the owner's hand runs once the `mrm.py` they use has the same
`_stagger` (this repo's, or the owner's rules repo after the same change; see Rollout). The decision and its cost are in
`web/DECISIONS.md`.

Covered starts:
- `run()`, which `safe()` calls;
- `logged_in()`: `chklogin_passive.mjs`, then `chklogin.mjs`;
- `wait_login()`: `ensuretab.mjs`.

Every apply_plan, finish and checkall run starts with the login checks.

- **The lock** (owner 2026-12-06: no machine-wide queue): one lock file per Merimen account, shared by every HOME of the same
  macOS user (`/tmp/mrm-start-<uid>-<account>`, or `MRM_START_LOCK`). The worker and the owner can drive the same account
  (TC0607 on 9322 and 9222), so a lock per `~/mrm-bot` would not space them; different accounts do not wait for each other. The account is the worker's account label `MRM_ACCOUNT` (`mrm.py` `_ACC_TAG`),
  not the Merimen login itself: this assumes one label per Merimen login. Today that holds (TC0607 is the one label of that login;
  each auto account of plan #254 is its own Merimen user). Two labels on one login would get two locks (Risks). The file is created 0600,
  never through a link, and only used when it belongs to this user. If not, the same lock in the user's own home folder
  (`~/.mrm-start-<account>.lock` from the password database, not `$HOME`, which differs for the worker; `MRM_START_LOCK_HOME` in tests) is
  used, so starts stay spaced. Only when neither opens does each start wait one full gap, with a warning.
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
- finish.py reads the rows again after delrow and fillprices (before the sensor qty and comment fixes). For each wanted delete still on the page it prints
  `<P> NOT DELETED after the automatic second delete (left on the estimate, check before submitting): [...]`
  (`side_guard.not_deleted`) only after one more automatic delrow and rows read. `not_deleted` uses delrow's rule: a name that had an exact
  row before the delete is checked by exact name only, any other by the bracket-free name.
- `mac_run.parse` puts that line in the run's notes (`_NOTE`): it is shown on the "ready to submit" event, never a case stop (§9).

### 4. Thatcham adds with no photo, every run (problem 4)
`side_guard.thatcham_extra(rows, names, keep)` returns two kinds of row:
- **Door Front/Rear LH/RH rows with no photo of that door.** The test is the one `guard()` uses before ticking: a photo of that
  door position (front / rear), with the same side or no side, keeps the row. So a door the plan kept on purpose is never deleted
  here.
- **Windscreen Front / Front Windscreen / Windscreen rows with no windscreen photo.** A rear, washer or wiper photo does not count.

It returns nothing when there are no photo names, or only view photos (the same as `guard()`). `keep` is
`side_guard.cp_labels(H, P)`: the labels (`s2/cat_<P>.json`) of the CP values the case was ticked with, from `s2/apply_<P>.json`
(apply_plan's own list after suffix fixes, the pair rule and `guard()`), else `s2/final_plan_<P>.json`, plus the descriptions of
the plan's manual rows (those come from `final_plan_<P>.json`, the plan before `guard()`: a manual row `guard()` dropped still
keeps a row of that name, which can only keep a row, never delete one). A row named like one of
them is never returned: a windscreen the plan chose stays even with no photo named "windscreen", and a door `guard()` took out is
a Thatcham add again.

finish.py deletes these rows, together with the plan's `delete` rows, on every finish.py run: after apply_plan, on the worker's
finish-only run (§9: a new 完成 of the same names, or the pass after a save not confirmed twice), and on the owner's runs. One
rule for every run, because Thatcham's rows come back on more than one path: the owner's own runs, a person's own edits in
Merimen before a later 完成, and §9's automatic re-run (its Select Parts Save and Apply & Submit). After the
NOT DELETED check it prints one line per case, `<P> THATCHAM DELETED (no photo): [...]`, listing only rows that are gone;
`mac_run.parse` keeps it on the case timeline (not a stop). checkall.py reports the same rows, with the same `keep`, as `DOOR?` /
`WINDSCREEN?` ("delete it in Merimen, or add a photo of it"); a row still there after finish's delete is already a NOT DELETED
note. Like every final check line, `DOOR?` / `WINDSCREEN?` is a note on the ready event (§9), not a stop.

The worker-only second delete after checkall is removed. It could only retry what `one()` had already tried and reported as a
NOT DELETED note.

The N labour Thatcham ticked for those rows is unticked by the worker on Select Parts, right after the read-back (§6 step 6;
owner 2026-12-06: no hand step). A wanted delete still on the page after delrow is deleted once more (one more delrow, one more
rows read); only one still there after that is the NOT DELETED note.

### 5. Door Regulator Motor comment from its bracket (problem 5)
`hinge_cmt.regulator_rule(rows)` looks at every `Door Regulator Motor` row whose comment names one side (LH or RH, no `&`). The
bracket entry for that side (`LHF`, `RHR`, ...) gives Front or Rear.

- A comment that disagrees with the bracket is rewritten through setcmt's `=<full>` key (`#n` among identical rows) and printed
  as `REGULATOR CMT ...`.
- A comment with `&`, or with two sides, is left alone. So is a row with no usable bracket.
- A rewrite replaces the whole comment with "Front LH" / "Rear RH": other words in a one-side regulator comment are dropped. The
  playbook comment for this row is the position only.
- A regulator comment setcmt reports `NOT SET` is printed as `<P> comment NOT SET ...` on the timeline, not a stop (the hinge
  keys are stops because the hinge rule is the only writer of hinge comments).

finish.py runs it after the hinge rule.

### 6. Tick read-back after tickall (problem 6)
`selcheck.mjs` is read-only. It opens Select Parts and prints one JSON line with four parts:
- `sel`: what is ticked now (CP, CL, CLR, CM), and whether the Save / Next buttons are there;
- `miss`: planned items on the page that are not ticked;
- `gone`: planned items that are not on the page;
- `n`: the number of CP boxes on the page.

apply_plan's `tick_readback` runs after tickall's own STOP / "at" check, in this order:
1. **Re-tick.** If the read-back shows Save / Next and at least one part box (`n` not 0; a read-back with no `n` counts as loaded, for this and the first lost-Save check of step 4, rev 25) and `miss` has a CP or CM entry, tickall runs once more on a retry file (`s2/apply2_<P>.json`) that holds only the
   missing CP / CM entries, so no labour box is clicked a second time. A STOP from that run, or no `at` line, is a STOP.
   `_selcheck` itself tries twice, 2 s apart. A read-back with Save / Next but no part box at all (`n` = 0) while the plan has
   CPs or misc (rev 25; after the untick Save too, rev 26) is not the case's Select Parts: `STOP: Select Parts did not load (no part boxes on the page after Save)`, as applyall
   treats it, and the same after the untick Save (rev 22: before, every planned part became a manual row). Labour misses never re-run tickall, for three reasons:
   - Merimen takes those boxes off again;
   - a second click on an N/R label can swap which column stays ticked;
   - every extra Save is another Thatcham round.
2. **Read again.** No JSON line, or no Save / Next on the page, is a STOP: Select Parts did not load.
3. **Print** (`tick_check.readback_lines`). None of these lines stops the case:
   - `LABOUR NOT TICKED (Merimen took it off, check): [...]`: N / R boxes Merimen took off. The line starts with the plate, so
     it is on the case timeline; the case still ends "ready to submit by hand" with no flag (Alternatives).
   - `kept the N/R already ticked: [...]`: a planned N or R whose other column is ticked on the same label. For example, the
     plan wants R Bodyside Section Front RH, and N Bodyside Section Front RH is ticked.
   - `planned but not on the page: [...]`: the planned N / R not on the page (printed only).
   - `MISC NOT TICKED (Merimen does not keep / list it, left out): [...]`: a planned misc (CM) still off after the re-tick, or not
     on Select Parts. A misc is never added by hand (playbook 08: only misc lines Merimen lists), so it is left out and the case
     goes on. A damaged-tyre photo whose Tyre misc Merimen does not list then shows as an `ADD?` line of the final photo check
     (playbook 07 / 09); that check is not part of this rework.
4. **Lost Save (PR 251).** Suppose the last tickall run clicked or found boxes (its `ticked p|n|r|m` counts: p = CP boxes found,
   n / r / m = new clicks; after a re-tick, the retry run's counts) and **nothing of any kind** (CP, CL, CLR, CM) is ticked now.
   That is `STOP: Select Parts Save did not keep the ticks`. applyall has the same intent (§7) but counts differently: it fires
   when any planned item is on the page and nothing is ticked, so a re-apply whose labour was all ticked already and whose Save was
   lost stops there and not here (accepted: both then go through §9's one re-run). One kind empty while another is
   ticked is not a lost Save: empty labour is Merimen taking it off (step 3), and every planned part off while labour or misc
   stayed ticked goes to step 5 as manual rows. The rule is checked on the FIRST read-back too, before any re-tick (rev 23, both
   paths: `... nothing ticked after Save, before any re-tick`): a re-tick that lands would otherwise hide a lost first Save (the
   planned labour never saved, then printed as "Merimen took it off"), and it would be one more Save after one that did not land.
5. **Parts to manual rows (owner 2026-12-06, "all automated"; `apply_plan.auto_manual`, shared with applyall).** A CP box still
   off after the re-tick, or a planned CP not on Select Parts at all, is never a stop and never a hand step:
   `tick_check.manual_rows` turns each into a manual estimate row, added to the plan's manual rows before addparts and priced by
   `manual_prices.py` like every manual row (playbook 07: a catalogue miss is a manual row, never a drop).
   - **Name:** the catalogue label without its `<code> [<GROUP>] ` prefix and part number (`tick_check._name`: `side_guard.label`
     when the first word has a digit and is followed by a `[GROUP]`, i.e. is a code; otherwise only the trailing `(part number)` comes off, so `Windscreen [Tinted
     Glass] (123)` keeps "Windscreen"), then cut at the first `[`: `LT0095 [All] Door Mirror RH (87910)` → `Door Mirror RH`. Then the playbook's
     manual-row names apply (`tick_check._playbook_name`; playbook 07 has one: "a manual row is named Quarter Liner LH/RH, never
     'Quarter Panel Liner'"), so `Quarter Panel Liner Rear LH` becomes `Quarter Liner LH` (rev 22). The plan's `qty` / `cmt` are
     looked up by the catalogue name with its bracket, then without it (before the rename), then the playbook name.
   - **Group:** the part's own catalogue group (the value before `@`).
   - **No name** (cat_<P>.json missing, or the value not in it): `<P> AUTO MANUAL ROW NOT ADDED (no name in the catalogue file,
     left out): [...]`, never a silent drop; the case goes on.
   - A part whose row name (the cut name after the playbook rename) is already an auto row of this case (made earlier in this call, in an earlier call of this run, or
     kept from the earlier run by `prev_auto`) is not merged into that row and not renamed: plan qty keys and the price list's
     fixed qty would overwrite an added qty, and a renamed row would lose its reference price. It is never dropped silently
     either: apply_plan prints `<P> AUTO MANUAL ROW NOT ADDED (same name as another auto row of this case; the row is on the
     estimate once, check the qty / add the second part): [...]` ("once" is what was asked for; whether that first row landed
     is the landing check's) (a note on the ready event, §9), and the part is no auto row,
     so a re-apply ticks it again (review rounds 22-23, rev 30). A part that is an auto row already is not passed again.
   - A name the plan already has as a manual row is not added twice. When that row is the plan's own (not an auto row of this run or of the
     earlier run of the same plan), it is a manual copy (playbook 07 "Same catalogue item needed twice": the catalogue row plus a manual copy): only the
     copy is on the estimate, one of the two planned rows. apply_plan prints `<P> AUTO MANUAL ROW NOT ADDED (the plan already has
     a manual copy row of this name; the catalogue row did not stay ticked, ...)` (a note, §9), and the part is not an auto row
     (`items`), so a re-apply ticks the catalogue row again (rev 19).
   - apply_plan prints `<P> AUTO MANUAL ROWS (...)` (a note on the ready event, §9, when `manual_prices` priced the row; rev 22. An auto row whose name has no reference price
     for this car gets the usual `PRICE STOP <P> <name>: no price for this car ...` of `manual_prices.apply`, a money stop, §9.5; rev 25) and writes `s2/automan_<P>.json` (`items`, `manual`, `gone` CP values) with
     every auto row of this run: `P['_auto']` keeps the rows of applyall's sel stage, so the old chain's read-back after a failed
     det stage does not empty the file. `mac_run.phase_b` reads it (mtime of this run): the landing check counts the boxes
     without the gone CPs and wants the new rows on the estimate. The line lists only the parts that became rows (rev 31).
     An auto row that is not on the estimate after apply is that check's "did not fully land" note, never a stop:
     `manual_prices.missing_after_apply` (its `PRICE STOP ... Add it in Merimen`) checks only the plan's own manual rows
     (`apply_plan._plan_manual`, review round 24, owner 2026-12-06 "no let user do").
   - `MANUAL_PRICES` off (rollback only): an auto row has no price from anywhere, so each one prints
     `PRICE STOP <P> <name>: an auto manual row has no price (MANUAL_PRICES off) ...`, the same PRICE STOP as PR 246's.

6. **Thatcham labour untick (owner 2026-12-06).** After the read-back, the ticked N labels whose name (without bracket) is a
   Thatcham row with no photo (`side_guard.thatcham_labour`: Door Front/Rear LH/RH, Windscreen Front, the same photo test as
   §4's delete; never a plan N or CP) are unticked: one `tickall.mjs` run with `UN` (it unchecks those CL boxes, Saves and presses
   Thatcham's Apply & Submit with the same checks), then one more read-back. A planned part that this read-back shows off (the
   untick Save dropped it) becomes a manual row like step 5's, on both paths (old chain: `auto_manual` again; applyall: added to
   `cpStill`; rev 22). The labels match `THATCHAM_ROWS`' exact names (Door Front/Rear LH/RH, Windscreen Front); a labour label in
   another form is not unticked and stays (finish.py's row delete is not affected). `<P> THATCHAM LABOUR UNTICKED: [...]`
   (only when the list is not empty). Planned labour or misc that the untick Save dropped is not reported (only parts are
   checked again; accepted: labour Merimen takes off is a line anyway, rev 23); a label
   Merimen keeps is printed `THATCHAM LABOUR STILL TICKED` (a note on the ready event, §9). The old chain picks the labels with
   `side_guard.labour_to_untick` (the ticked CL labels that `thatcham_labour` names), applyall with `thatcham_labour` itself
   (`T.unNames`). A STOP of that tickall run (Save or Apply & Submit not confirmed) is a STOP like step 1's, on both paths
   (applyall: a `why`, then its stop): PR 251 allows no further Select Parts Save or Thatcham press after a Save that was not
   confirmed, and gonext is both. §9 then runs the job once more by itself (rev 20; rev 19 made it a note on the old chain only).
   A read-back after the untick Save with no JSON line or no Save / Next (`... the untick after Save could not be read back`), or
   with nothing of any kind ticked (the lost-Save rule), is a STOP too. A tickall run with `UN` that finds
   no box to untick (`0|0|0|0 untick 0`) saves nothing and presses no Apply & Submit (`untick nothing to save`).
   - **Switch `UNTICK_THATCHAM`** (worker env, default on; `0` / `off` / `no`, any case = off): off, no untick Save runs and the labour
     stays; both paths still pick the labels (`labour_to_untick` on the read-back's ticked CL) and print
     `<P> THATCHAM LABOUR STILL TICKED (untick off): [...]`, a note (§9), so the person is told (rev 21: checkall's `DOOR?` reads
     part rows, not Select Parts labour).
   - **Evidence against it:** playbook 07 ("Thatcham", user 2026-10-24) says an untick on dsp_selection does not stick: Apply &
     Submit adds it back. The expectation is therefore that `STILL TICKED` is the usual result. The owner asked for the untick on
     2026-12-06 ("all automated"), so it ships on, and gate run 1 decides (Rollout, gate rule below). finish.py deletes Thatcham's
     door rows either way (§4).

Every STOP goes through `nostop`, so gonext, the estimate steps and finish.py do not run for that plate. The STOP lines this
section prints are all the PR 251 "a save was not confirmed / the page did not load" kind; §9 says what the worker does with them
(no hand step). Other Step 2 stops (PRICE STOP, `CP not in catalogue`) are listed in §9.5.

### 7. `applyall.mjs` behind `APPLYALL=1`, default off (problem 7)
**What it does.** With `APPLYALL=1`, apply_plan.py writes `s2/applyall_<P>.json`. The file holds CP, N, R, CM, qty, delete,
comments, manual rows, `codePrices` and `unNames` (the sel-stage file has `manual: []` and no `codePrices`; `write()` adds
them before the det stage). apply_plan.py runs `applyall.mjs` twice per case (`STAGE=sel`, then `STAGE=det`, each in its own tab):
1. Select Parts: tick, Save, Thatcham.
2. Read Select Parts back. If a CP or CM box is missing: tick only those again, Save, read again. A part still off is `cpStill`
   in `RESULT`, a misc still off `miscNotTicked` (neither is a stop). Thatcham's N labour for a door / windscreen with no photo
   (`T.unNames`, from `side_guard.thatcham_labour`) is unticked with one more Save, read back (§6 step 6); a blank page after that
   Save (`n` = 0) or an Apply & Submit still showing is a `why`, so step 3 stops the case.
3. If any `ok` condition of Select Parts failed after a Save, the case stops here (no Next, no details writes, no fallback
   Saves; PR 251): applyall puts `STOP: applyall Select Parts not confirmed: <why>` in `RESULT` and apply_plan calls `nostop`. An Apply & Submit still showing after the first Save stops at once, with
   no re-tick Save. Otherwise Next, and the same check after Next.
4. On the details page: the paint popup with its own Save when paint is not set yet, then manual rows, conditions, misc, qty,
   comments and deletes in one Save. Deletes use delrow's rule (§3): a wanted name with an exact row deletes only that row.
5. Read the details page back, and read the Adj Rpt total.

It prints one `RESULT {...}` line holding:
- `ok` and `why`;
- the Select Parts read-back (`sel`), and `notTicked`, `notOnPage`, `keptOther`, `labourNotTicked` and `miscNotTicked`, which
  apply_plan prints as in §6;
- `cpStill` (parts still off after the re-tick: manual rows, §6 step 5), and `untick` / `untickLeft` (the Thatcham labour
  untick: asked for / still ticked);
- `stop`, the `STOP: applyall Select Parts not confirmed: <why>` line, set only after a Select Parts Save that was not confirmed;
- the rows, in the same 7 fields as `rows.mjs` (the row function is cut from rows.mjs's source at run time; see Risks);
- the comments, the empty conditions and the total.

**`ok` is false when any of these holds, including:**
Before any Save (fallback to the old chain):
- there are no CP checkboxes on Select Parts (logged out, or the wrong case);
- there is no Save button on Select Parts;
- the script threw an error before the Select Parts Save (`selSaved` still false: an `error:` why, no `stop`);

After a Select Parts Save (a `stop` line; the case stops, step 3 above):
- an Apply & Submit is still showing after the Save, after the second Save, after the untick Save, or after Next;
- Select Parts does not load after the Save or after the untick Save (no CP checkboxes: logged out);
- nothing at all is ticked after the Save (lost Save);
- Next did not reach `dsp_details`, or there is no Next button;
- `APPLYALL_FORCE_FAIL=sel` is set (after the first Select Parts Save, for the gate run);

On the details page (fallback to the old chain):
- a manual row was not saved;
- a condition is empty;
- a planned qty or comment is not on a row that exists;
- there are no rows after the details Save, or the rows read with rows.mjs's function are not as many as the page's rows;
- the paint popup was not saved;
- the script threw an error;
- the Adj Rpt total page is logged out (the total is then left empty, never the text `LOGGEDOUT`);
- `APPLYALL_FORCE_FAIL=det` is set (after the details Save, for the gate run's details-stage fallback check).

`APPLYALL_FORCE_FAIL=1` (the gate run's fallback check) is not a page check: it prints a not-`ok` `RESULT` before any page opens.

Comments keyed `=<full>` (setcmt's full-text key) are written only by finish.py, never by applyall; the planner does not write
such keys.

apply_plan also takes a `RESULT` with no rows as not clean.

A qty or comment whose row is absent is not checked here; the final photo-vs-rows check reports the missing row. Labour that
Merimen took off is printed as in §6 and does not change `ok`.

**Changes from the owner's Mac copy:**
- `STAGE` (below: `sel` / `det`; the Mac copy's single run is still there as `STAGE=all` but nothing calls it);
- `codePrices`: with it, a manual price is never replaced by a catalogue price;
- door hinge comments are left out when the hinge rule is on, and its bracket-comment rule (`fixc`) keeps only the regulator
  branch: hinge comments come from finish.py on both paths;
- the row function is cut from rows.mjs;
- Thatcham Apply & Submit is pressed with PR 251's `PRESS_AS` (imported from `waitready.mjs`): each button is pressed once and
  marked, and there are at most 3 presses per Save;
- the CP/CM-only re-tick (only the missing CP / CM are clicked again);
- delrow's exact-first delete rule (the Mac copy deleted every row whose bracket-free name matched);
- no Next and no details writes after a failed Select Parts check;
- the `ok` conditions above.

**Two stages, always.** Parts that do not stick become manual rows between Select Parts and the details page, and manual rows
priced by code need the catalogue rows that Merimen priced after Next. So apply_plan always runs two stages:
1. `STAGE=sel`: Select Parts (tick, read-back, re-tick, Thatcham labour untick) and Next.
2. `auto_manual` on `cpStill` + the CPs in `notOnPage` (§6 step 5), then `price_manual` (`manual_prices.apply` on the rows Next
   built, when `MANUAL_PRICES` is on).
3. `STAGE=det`.

`STAGE=all` (one run) is kept in applyall.mjs from the Mac copy but apply_plan never uses it.

**Fallback.** If applyall is not `ok` without a `stop` line, or prints no `RESULT` line, the old chain runs for that case from
tickall on. apply_plan.py calls `mrm.run` for applyall directly (apply_plan's own `run` helper wraps `safe()`), so applyall
is never run a second time on a logout or error marker in its output. apply_plan's `applyall()` returns True (done), `'stop'`
(a STOP line: nostop, no fallback) or False (fallback). An exception after the Select Parts Save and before Next is confirmed
is a stop, not a fallback: the boxes may already be saved, and the old chain would press Apply & Submit again. applyall prints
`RESULT` in a `finally`, so "no `RESULT` line" happens when node is killed hard, or when `connectOverCDP` fails (it is outside the
`try`; no page was opened, so the fallback is safe). Both fall back (accepted, with `APPLYALL` off by default). A `mrm.run`
time-out (900 s) is not a fallback: it raises `TimeoutExpired` in apply_plan, a crash that mac_phase puts back.
- tickall only ticks what is not ticked, and addparts skips rows already there, so half-done work is completed, not doubled.
- Prices set before a failed `det` stage are kept: `price_manual` runs once per case, unless the old chain's read-back adds new
  auto rows; then it runs once more (all manual rows; the PRICE lines repeat, a stop line is the same sentence and is shown once).
- After a failed `det` stage, the details page may already hold applyall's writes. The
  old chain then runs tickall (only unticked boxes, one more Save and Thatcham round; its re-tick and untick can add one Save
  each, with Thatcham presses) and gonext over it. That is the same
  situation as the worker's existing re-apply over a filled estimate (Try again after a hand tick, or a re-apply when the done
  mark is gone): the details rows stay, addparts skips rows already there, and finish deletes Thatcham re-adds and plan deletes
  again. Gate run 5 (`APPLYALL_FORCE_FAIL=det`) checks this on the spare case.

**Success.** When applyall is `ok`:
- the read-back is written to `state/sel_<P>_mine.json` and `state/sel_<P>_now.json` (both hold the ticks just read);
- the rows are written to `state/rows_<P>_now.json`;
- the time, comments, empty conditions (without locked `(readonly)` rows, which never count as empty) and total are written to
  `state/fresh_<P>.json`;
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
  `fresh_<P>.json` and opens no page (it still runs `adjtotal.mjs` when applyall read no total);
- the final photo-vs-rows check reads no page again (finish's `one()` writes the rows file after its last change; only a missing
  file is read again).

On every path, applyall or not, finish.py's `one()` writes `state/rows_<P>_now.json` after its last change, and checkall.py
reads that file (`ROWS_STATE=1`) instead of opening the page again seconds later.
- A rows read that fails is never written, by finish, checkall or the old chain's end of apply_plan (`side_guard.save_rows`): the
  file is removed, and the next reader reads the page itself. fillprices' `ROWS_STATE` read and `fresh()` use `load_rows`.
- checkall treats an empty or unreadable file the same way.
- After a delete, a failed rows read prints every wanted delete as `NOT DELETED ... (rows unreadable after the delete)`, a
  note (§9). No second delete runs then (nothing to compare against); the line's "after the automatic second delete" wording
  is shared and the suffix says why (accepted).
- checkall's own page read uses finish's rule (cut at the first `[`, 3 tries); a failed read is never written, and the case
  gets `ROWS NOT READ`, which is not OK.
- A corrupt `rows_<P>_now.json` on the fresh path is treated as not fresh: finish reads the page.
- finish writes the rows file from its last read when nothing changed since then, instead of reading again.
- Deletes are matched on the full row name (rows field 4) as well as the 45-character field 0.

**Install.** `worker/mac_host/setup.sh` installs and checks `applyall.mjs` and `selcheck.mjs`. The worker's preflight and
apply_plan's own check (`old_select_parts_copies`) give a check stop, before anything is ticked, when an installed `~/mrm-bot`
has no `selcheck.mjs` (or no `applyall.mjs` with `APPLYALL` on).

### 8. Playbook
playbook/07 gains the 2026-12-06 lines:
- a saved manual copy row (a manual row with the same name as a catalogue row) counts as manual;
- comments come from the row's bracket;
- Thatcham adds with no photo are deleted on every run;
- the Select Parts read-back: a part still off, or not on Select Parts at all, becomes a manual row by the worker
  (`AUTO MANUAL ROWS`); a misc is a `MISC NOT TICKED` line; labour Merimen takes off is a printed line; Thatcham's N labour for a door / windscreen with no photo is
  unticked by the worker; a delete still on the page is tried once more before the NOT DELETED note; the website worker's §9
  (one automatic re-run, then notes) replaces "press Try again" and the PR 251 hand fix in the playbook 07 PR 251 bullet.

It also replaces its 2026-11-30 "worker-only delete after checkall" bullet with a pointer to the new Thatcham section (that delete
is gone), so the playbook holds one rule.

playbook/08 gains two lines under "Save + verify":
- delrow's bracket match and the NOT DELETED line;
- `APPLYALL`'s one-tab run, and that the single scripts stay the fallback and the way to fix by hand.

`node scripts/sync-playbook.mjs` updates the copies. Item 8 has no problem of its own: it records items 2-7.

### 9. Never stop at a Step 2 step: one automatic re-run, then a note (owner 2026-12-06 14:40 MYT)
(As merged with PR 260. The stops of item 5 are replaced since 2026-12-22, see the note at the top.)

The owner: "Never stop at a step, all automated, try for 1 time only, if can't then just pass". In `mac_run.phase_b`:
1. **A Select Parts save not confirmed** (any `<P> STOP:` of apply_plan except `CP not in catalogue`), or **a Select Parts page
   that never loaded** (`ticked 0|0|0|0` while the plan, less the automan `gone` CPs, has CPs; a run with no `ticked` line
   also has a `<P> STOP:` line (tickall's own `STOP: tickall.mjs failed: ...`, or apply_plan's `STOP: tickall.mjs gave no result`),
   so it is a save not confirmed), the first time for these names: no stop and no "press Try again". The run
   is marked `again`; `mac_phase.phase_b` puts the job back (`requeue`, "It runs once more by itself"), which is what the person
   did by pressing Try again. The event says "Select Parts did not go through (a save not confirmed, or the page did not load).
   It runs once more by itself." The marks make it once only:
   - `plan_notconfirmed_<P>.txt` (per names) means "twice in a row": a later apply run that went through (exit 0, not cut off,
     no STOP other than `CP not in catalogue`) removes it, whatever its names (any run in between starts the count again); a crash
     or logout in between does not. The FIRST not-confirmed run that also prints a `PRICE STOP` / `HINGE STOP` is not put back and
     writes no mark, no done mark and no "did not fully land" note: it stops for the money (5.), and the person's Try again
     applies the plan again as the first time (rev 19; the done mark rev 20). When the mark is already there (the second time),
     the pass of 2. wins (done mark, finish.py) and the money line still stops the case: a third apply would break "try for 1
     time only" (rev 21). An unloaded page with a money stop is not put back and writes no unloaded mark either (rev 22);
   - `plan_unloaded_<P>.txt` (per names) is written only by an unloaded run with no STOP line (a STOP run is the case above), and
     stays: a later unloaded run of the same names is "did not fully land" at once.
2. **The second time in a row** (same names): passed. The note `a save on Select Parts was not confirmed twice (tried once more by
   itself), the worker went on: check the ticks, manual rows and estimate details in Merimen before submitting. Cause: <STOP>`,
   the done mark, and `finish.py` runs in the same job (apply_plan skipped it for this plate), so the Thatcham deletes, prices,
   comments and final checks still happen. A second unloaded page is "did not fully land" (3.).
3. **Step 2 did not fully land** (the landing check): the note `Step 2 did not fully land in Merimen (...), the worker went on:
   check the estimate before submitting`, and the done mark (a later 完成 runs only the final checks, as before). Not for
   `STOP: CP not in catalogue`: nothing was ticked, so no done mark (5.).
4. **Notes, not stops:** NOT DELETED (§3), `AUTO MANUAL ROWS (` (also prev_auto's `AUTO MANUAL ROWS (of the earlier run, ...)`
   on a re-run, rev 23), `AUTO MANUAL ROW NOT ADDED`, `THATCHAM LABOUR STILL TICKED`, `MISC NOT TICKED`, what could not be
   written on the estimate (`MISC PRICE NOT SET`, `MANUAL PRICE NOT SET`, `PAINT NOT SET`, `QTY NOT SET`, `quantity NOT SET`,
   `comment NOT SET`, `comment not checked`, `no row for:`, `ESTIMATE DETAILS NOT SET`; 2026-12-22), the whole list being
   `mac_run._NOTE`; the soft lines (`ADD?`, `tick []`, `est []`, `manual []`, said in words by `mac_run._plain`) and every
   final check line (checkall / sync_check problems, "did not run"). The final checks are read whenever the run itself went
   through (exit 0, not cut off, not taken back, no stop of 5.), also next to a soft line.
5. **What stays a stop, and why** (all unchanged by this PR except where said):
   - `PRICE STOP` / `HINGE STOP`: money a person must confirm (plan #246; `MacRun.hard`), including an auto row with
     `MANUAL_PRICES` off (§6 step 5);
   - `STOP: CP not in catalogue`: the plan names a part this case does not have; nothing was ticked (new here: no done mark).
     The same plan would repeat it on every press, so the plan made for these names is dropped (`plan_made_<P>`) and the next
     run plans again; the head start's snapshot (`headstart_snap_<P>.json`) is removed too, or `mac_headstart.plan` would hand
     back the same plan, so the next run makes a full plan (`mac_plan.plan`, rev 23). The first time for these names that run is
     automatic (`again`, mark `plan_cpcat_<P>`; the requeue event names this cause, `MacRun.again_why`), the second time it stays
     a stop whose Try again plans once more (rev 22). With a `PRICE STOP` / `HINGE STOP` in the same run it is not put back: the
     plan and snapshot are dropped and the case stops on both lines, so Try again plans again (rev 25). `plan_cpcat_<P>` is never cleared, not even by a later clean run: the
     automatic re-plan happens once per set of names (rev 24).
     apply_plan takes the plate out of the next steps (`NO_NEXT`, since #339), so finish.py does not run on that case: its
     deletes, prices and comments would be written on an estimate this plan was never applied to;
   - a crash (a `crashed:` line): put back by `mac_phase._cut_off` up to 3 tries, then a stop; a killed run (worker restart) the
     same;
   - a plain non-zero exit of apply_plan.py with no traceback (a time-out, `sys.exit`): `apply_plan.py ended with code N`, a stop
     at once (not put back); of finish.py (a finish-only run, or the pass of 2.): `finish.py ended with code N. Cause: <its first
     stop line>` (rev 19: the cause is in the stop, not only in the notes; a cause with a hand phrase such as "check the
     estimate" can make the website show it as a hand stop; both kinds keep Try again, accepted);
   - `FINISH=0` (a test switch): the final checks did not run (not on a run that is put back);
   - before anything is ticked: the planner wrote no plan, the planner changed a protected batch file, the Merimen scripts in
     `~/mrm-bot` are old copies, the final photo names are missing;
   - outside Step 2: the photo names changing after the parts were ticked, and the Phase B photo work (playbook 06).

The notes are `MacRun.notes`. When the run is otherwise clean, `mac_phase.phase_b` ends the case as before ("Ready to submit in
Merimen by hand", status `checking`) and adds `The worker tried these once and went on, check them in Merimen before submitting
(<n>): <note> | <note>` to the event. The event is cut at `EVENT_MAX` (2000 characters; a note is at most 400), so with many
long notes the last ones are only on the timeline: every note is also a `NOTE <note>` line there. What the planner was not sure of
(`flags` in its plan file) is no note: at most 10 timeline lines `Step 2 plan to check: <doubt>` (2026-12-22). A stopped run (5.) does NOT
add its notes to the stop event (rev 19): the website reads the stop's kind and its button from the event's words
(`web/src/lib/case-stop.ts` `classifyStop`), and a note's words ("check the estimate", `ADD?`) would change that kind; the notes
are on the timeline and come back on the ready event of the next run. Notes are kept per names in `plan_notes_<P>.json` (kept
after the case is done, like the marks `plan_made / applied / done / unloaded / notconfirmed / cpcat`: `mac_phase.KEEP_AFTER_DONE`). A finish-only run of the same names carries over only the
apply-stage notes (`mac_run._APPLY_NOTE`: "did not fully land", "not confirmed twice", `AUTO MANUAL ROWS (`, `AUTO MANUAL ROW NOT ADDED`,
`THATCHAM LABOUR STILL TICKED`, `MISC NOT TICKED`, the prices, quantities and comments that stage could not write, and the soft
lines `tick []` / `est []` / `manual []` in words), because it does not run that stage again; the notes of finish.py (NOT DELETED,
`quantity NOT SET`, `comment NOT SET`, `ADD?`, the final checks) come afresh from its own run, so a
problem a person fixed in Merimen before the new 完成 clears (rev 19). A new apply run starts the file again. The worker never
submits, so a person reads them before submitting.

## Alternatives Considered
| Decision | Rejected option | Why rejected |
|---|---|---|
| §1 gap scope | One lock per `~/mrm-bot` (the first port) | The worker (9322) and the owner (9222) both use TC0607. Separate files let their starts coincide, which is problem 1. |
| §1 gap scope | One lock for the whole Mac mini (rev 14) | The owner rejected it on 2026-12-06 ("why need to queue 25min"): at 2 starts a second for the whole machine, 100 cases queue about 20-25 min. Per account keeps the one evidence-backed rule (one account, 0.5 s apart) and lets accounts run side by side; two accounts starting together is untested (Risks, gate run). (recorded in `web/DECISIONS.md`, PR 260 section) |
| §1 lock key | The Merimen login read from the session | The worker knows only its account label when `mrm.py` starts; the login is not in the environment. One label per login holds today (§1). |
| §1 what is paced | Pace every navigation and Save inside a script | It needs a pacer that every `.mjs` imports. No incident has come from requests inside one script. It is too large for this port. |
| §4 Thatcham rows | Stop the case for a person to delete them | Playbook 07 says delete them. On the worker nobody deletes, and the owner allows only missing-document, 「完成」 and safety stops. |
| §4 door test | The Mac copy's "a photo name starts with `Door Front LH`" | It can delete a door that `guard()` kept on a "Front Door Hinge LH" photo. One test for both is safer. |
| §6 re-tick trigger | Re-tick on any miss (the first port) | Labour that Merimen takes off comes off again, a second tickall can swap an N/R tick, and each extra Save is another Thatcham round. |
| §6 re-tick scope | Re-run tickall with the full apply file | It clicks labour again, the N/R swap the trigger avoids. The retry file holds only the missing CP / CM. |
| §6 labour taken off | A case stop, or a warning flag on the case | A stop breaks the owner's stop rule (only missing document, 「完成」, safety). A flag needs a web change; the timeline line is enough until a person reports missing one. The person checks the estimate before submitting. |
| §4 finish-only run | No Thatcham delete there (rev 7) | Thatcham's rows come back before a finish-only run: the owner's own runs, a person's own edits before a new 完成, and §9's automatic re-run all Save Select Parts and press Apply & Submit; checkall would then flag them every time. One rule on every finish run instead; a door or windscreen a person wants is kept by a photo of it, as the playbook asks. |
| §6 planned N / R not on Select Parts | A stop | Labour labels differ between catalogues (the labour table picks by name); a missing label is a printed line on the timeline, the same as labour Merimen takes off. |
| §6 part not kept / not on Select Parts | A stop with a hand tick in Merimen (rev 13-14) | The owner rejected every hand step in Merimen on 2026-12-06 ("no let user do. All automated"). Playbook 07 already makes a catalogue miss a manual row, so the worker does that. (recorded in `web/DECISIONS.md`, PR 260 section) |
| §6 misc not kept / not listed | A manual part row, like a part (rev 15) | Playbook 08 adds only misc lines Merimen lists, and misc prices exist only for those lines; a misc turned into a part row got a made-up group and a reference price meant for parts. A `MISC NOT TICKED` line, and the case goes on. |
| §6 lost-Save rule | Stop when the parts (CP) alone are all off (rev 15) | applyall stops only when nothing is ticked; one rule on both paths. Parts off with labour ticked means the Save landed, and the parts become manual rows. |
| §6 Thatcham labour with no photo | Leave it for a person to untick (rev 13-14) | Owner 2026-12-06: no hand step. The worker unticks it with one more Save, under the same STOP contract as the first. (recorded in `web/DECISIONS.md`, PR 260 section) |
| §3 delete still on the page | Stop at once with NOT DELETED (rev 13-14), or stop after the retry (rev 15-16) | Owner 2026-12-06 14:40 ("try for 1 time only, if can't then just pass"): one automatic delrow retry, then a note on the ready event. (recorded in `web/DECISIONS.md`, PR 260 section) |
| §9 save not confirmed | "Press Try again", then the PR 251 hand fix (rev 1-16) | Owner 2026-12-06 14:40: the worker puts the job back once by itself, then goes on with a note. A person still checks the estimate before submitting (the worker never submits). (recorded in `web/DECISIONS.md`, PR 260 section) |
| §6 untick Save not confirmed | A note, gonext goes on (rev 19, old chain only) | gonext is one more Select Parts Save with Thatcham presses after a Save that was not confirmed, which PR 251 forbids, and applyall already stopped there: one rule on both paths, a STOP and §9's one re-run. The cost (an untick that never confirms passes without estimate steps) is why `UNTICK_THATCHAM=0` exists and the gate run decides. |
| §9 notes on a stop event | Add them after the stop sentence (rev 18) | The website classifies a stop by the event's words; a note's words changed its kind and button. The timeline has them, and the next ready event shows them. |
| §9 PRICE / HINGE STOP | A note like the others | A wrong price or 0.00 is money on the claim; plan #246 made "0.00 never passes" a rule the owner approved. Kept as a stop until the owner says otherwise. |
| §7 Select Parts failure after a Save | Fall back to the old chain (rev 8) | The old chain's tickall Saves again and may re-tick: up to 4 Select Parts Saves and Thatcham rounds after a Save that was not confirmed, which PR 251 forbids. A stop line keeps the old chain's own stop and sentence. |
| §7 delivery | applyall in its own PR after the gate run | The brief asks for it in this port (`from-mac/PROMPT.md`, item 7). Behind a switch that is off, the worker runs only the old chain, so nothing changes until the owner turns it on after the gate run. |
| §7 page code | One shared ES module imported by rows, estfill, tickall, selcheck and applyall | It would change five scripts the worker runs today, for a path that is off. |
| §7 reuse | No reuse: finish and checkall read every page again | That gives up most of the applyall path's saved page opens, about 5-8 per case. Its cost is the staleness window (Risks), and only with `APPLYALL=1`. |

## Risks & Mitigations
- **A time-out or crash after a Select Parts Save is put back up to 3 times (older behaviour).**
  - Risk: `mac_phase._cut_off` puts back a run cut off by `mrm.run`'s time-out or a crash, and each put-back applies again: one
    more Select Parts Save and Thatcham round each, past §9's "once". The old chain's tickall had the same exposure before this PR.
  - Mitigation: the cap of 3 put-backs, then a stop with its reason (rev 27: recorded, not changed here).
- **Passing a Select Parts save that was not confirmed twice (§9).**
  - Risk: finish.py then runs on a page whose last Save is not known: the ticks, manual rows or details may be incomplete, and
    Thatcham's Apply & Submit state is not known.
  - Mitigation: finish.py only deletes named rows, fills N/A prices and comments, and reads; it presses no Select Parts Save. The
    note is the first thing on the ready event, the worker never submits, and the person checks the estimate before submitting.
- **Notes instead of stops (§9).** A case with notes ends "Ready to submit", the same status as a clean one. Mitigation: the
  event says how many notes and lists them (the rest on the timeline); the owner chose this ("if can't then just pass").
- **The pass's finish.py run** (as built since 2026-12-23). `apply_plan.py` gives finish.py in `FINISH_FROM_APPLY` the plates whose
  manual rows it priced against the page in this run, in a passed run too. For those a price that is not the one just given is one that
  moved, so it is said and never taken for a price a person typed. The finish-only run after a 完成 comes without it.
- **A part billed twice after a re-apply.** A part turned into a manual row is ticked again by a later run of the same plan (the
  §9 put-back) or by the old chain after applyall's det stage failed, and Merimen keeps it this time. Mitigation: `prev_auto`
  takes those parts out of the ticks when the earlier `automan_<P>.json` is of the same plan (hash), and `one()` takes
  `P['_auto']` parts out of `apply_<P>.json` before the fallback tickall; `cp_labels` reads the auto rows too, so finish.py
  never deletes such a row as a Thatcham add. Tests.
- **The Thatcham labour untick Save.**
  - Risk: the untick is one more Select Parts Save with Thatcham presses per case that has such labour, and playbook 07 says the
    untick does not stick (Apply & Submit adds it back), so it may buy nothing.
  - Risk: an untick Save not confirmed is a STOP (PR 251); twice in a row, §9 passes the case without gonext, manual rows or
    details.
  - Mitigation: finish.py deletes Thatcham's rows on every run anyway (§4); an untick run with nothing to untick saves nothing;
    gate run 1 decides, and `UNTICK_THATCHAM=0` turns the untick off (gate rule).
- **Auto manual rows.**
  - Risk: a part Merimen will not keep ticked becomes a manual row with a reference price instead of the catalogue price.
  - Risk (double billing): Merimen may refuse a sub-part because a ticked assembly already covers it, as it does for labour. The
    manual row then bills the part twice (assembly + sub-part). The worker cannot tell this case from a Save that dropped a tick.
  - Risk: with `MANUAL_PRICES` off (rollback only) an auto row has no price: a PRICE STOP line per row (§6 step 5).
  - Mitigation: every auto row is printed `AUTO MANUAL ROWS` on the timeline; its price follows `manual_prices.py`; the worker
    never submits and the person checks the estimate before submitting. Gate run 3 forces one part off (Rollout) to see the row
    land live.
- **Start-gap throughput.**
  - Risk: one lock per account allows at most 2 starts a second for that account. The old chain starts about 25-30 node scripts
    per case in Phase B (the login checks, the 9-script chain, delrow, fillprices' reads, setqty, setcmt and the rows re-reads),
    so many cases on ONE account still queue (100 cases on one account: up to about 20-25 min).
  - Risk: `flock` does not serve waiters in order, so one case can wait longer than that.
  - Mitigation: the lock is per account (owner 2026-12-06), so cases spread over several accounts' Chromes (one Chrome per
    account) do not wait for each other; applyall (1-2 starts instead of the 9-script chain) lowers the per-case count further.
  - Not yet live-tested with two accounts starting together: part of the gate run. The first multi-case worker run measures the
    start-queue wait (Rollout step 5).
- **Start-lock failure modes.** The computed sleep is never longer than one gap, and a bad file is overwritten (tests). `flock`
  itself waits as long as another process holds the lock: a hand run suspended (Ctrl-Z) inside `_stagger` holds every start of
  that account until it resumes; the hold is one time write, so only a suspended process can do this. A lock path that is a link or another
  user's file falls back to the home-folder lock (test), and only when both fail does each start wait a full gap. It does not
  span macOS users.
- **Two labels on one Merimen login.** The lock is keyed on the account label (§1). If the owner ever adds a second label for the
  same Merimen user (for example TC0607 again on /connection), the two labels get two locks and their starts can coincide
  (problem 1). Mitigation: today each label is one login; the rule is in `web/DECISIONS.md`, and adding such a label is a change
  to review against it.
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
  - Risk: new scripts under an old worker process. The old `mac_run` does not know the NOT DELETED, AUTO MANUAL ROWS or MISC
    NOT TICKED lines: they are then plain timeline lines, not notes on the ready event, and the old "press Try again" stops stay.
  - Risk: with `RULES_DIR` set, `rules.refresh()` pulls the rules repo and runs `sync.sh install` with FORCE=1 before jobs, while
    `mac_run.py` comes from `~/apc-worker/mrm`. Commits that land in the rules repo first reach a worker still on the old
    `mac_run`, with the same effect.
  - Mitigation: stop the worker, then pull and set up, then restart it. With `RULES_DIR`, keep the worker stopped until both
    `~/apc-worker/mrm` and the rules repo are updated: a new `mac_run` with a rules checkout that has no `selcheck.mjs` gives
    every Phase B case the old-copies check stop.
  - `refresh()` pulls when `mac_phase._HostLock` allows it: no other case's script running, or no pull tried for `PULL_DUE`, and
    always on the first job after a start (`worker/autopilot_worker/rules.py` docstring). Otherwise a job keeps the checked-out
    commit and says "not pulled".
- **Items 1-6 go live without a live run.**
  - Risk: item 4 deletes rows (and retries a delete once), and item 6 can add a Save (the untick) and adds billed manual rows on
    the default path (auto manual rows); all are tested only on fixtures and the fake Merimen.
  - The fake Merimen (`worker/tests/fake_merimen.py`) models Select Parts checkboxes, Save, Next, the details rows, `PQty`, the
    comment and condition inputs and the Adj Rpt total. It does not model the Thatcham Apply & Submit dialog (so `PRESS_AS` and the
    3-press cap are not exercised), Thatcham auto-adds, the paint popup (it is preset to "anything"), `PG(...)` scripts or a
    logged-out page. `test_applyall_fake` runs with `FINISH=0`, so item 4's delete is not run end to end there.
  - Mitigation: the gate run (Rollout) includes a default-path run (`APPLYALL` off, run 3) on its case from a clean state. It
    watches the case's rows and the STOP lines.
- **Deletes on hand-fixed and owner runs.**
  - Risk: a door or windscreen row a person added by hand (after a hand fix, or on the owner's own run that ends with finish.py),
    with no photo, is deleted by the next finish.py run.
  - Mitigation:
    - the playbook 07 rule;
    - the same door test as `guard()`;
    - nothing deleted without photo names;
    - a part the case was ticked with, or a planned manual row, is never deleted;
    - every Thatcham delete is printed as `<P> THATCHAM DELETED (no photo): [...]` on the case timeline;
    - a person who wants such a row adds a photo of it (playbook 07: no photo, no part).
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
First check whether `RULES_DIR` is set in the worker's launch environment on the Mac mini (project notes say the worker runs the
owner's rules repo; confirm it there).
1. Stop the worker on the Mac mini.
2. Get the changes into the code the worker runs, in this order:
   - always: `cd ~/apc-worker/mrm && git pull && HOME=~/apc-worker/home FORCE=1 bash worker/mac_host/setup.sh` (this checkout
     carries `mac_run.py`). setup.sh installs into `$HOME/mrm-bot`, so `HOME=~/apc-worker/home` is required: without it the
     command overwrites the owner's own `~/mrm-bot` and leaves the worker's copy old. With `RULES_DIR`, put `RULES_DIR=<the
     checkout>` in front too (setup.sh reads it; the operator's shell does not have the worker's launch environment). Without
     `RULES_DIR`, check afterwards that `~/apc-worker/home/mrm-bot/selcheck.mjs` and `applyall.mjs` exist (with `RULES_DIR`
     setup.sh's copy check fails here, because the rules checkout is not updated yet: check after the next bullet);
   - with `RULES_DIR`, then: push the same commits to the owner's rules repo, `git pull` in the `RULES_DIR` checkout, and run
     `FORCE=1 bash tools/mrm-bot/sync.sh install` from it with `HOME=~/apc-worker/home`, so `~/apc-worker/home/mrm-bot` holds the
     rules repo's copies (with the worker stopped, `rules.refresh()` does not do this). Then check that
     `~/apc-worker/home/mrm-bot/selcheck.mjs` and `applyall.mjs` exist. The gate run then runs from the
     `RULES_DIR` checkout, the code the worker will run.
3. Keep the worker stopped through step 4, so no other job runs and `APPLYALL=1` reaches only this case.
4. Gate run on a case the owner names, by hand, from the checkout of step 2 (`RULES_DIR`, else `~/apc-worker/mrm`). Not on 22322366, the
   test case of `CLAUDE.md`: it holds a real claim since 2026-11-29.
   - **Before step 4:** the automation Chrome on port 9322 must be running and logged in (stopping the worker does not close it;
     never close it).
   - **Environment:** `BATCH_DIR=$HOME/apc-worker/home/gate-260 HOME=$HOME/apc-worker/home MRM_ACCOUNT=TC0607
     MRM_CDP=http://127.0.0.1:9322 MANUAL_PRICES=1`, no `MRM_WORKER`, plus the worker's Step 2 switches copied from its launch
     environment (`LABOUR_TABLE`, `HINGE_CMT_RULE`, `UNTICK_THATCHAM`), so run 3 is the path the worker runs (rev 26). Without `MRM_CDP` mrm.py would use port 9222, the owner's
     Chrome. TC0607 is a fixed account, so no `MRM_CDP_BROWSER` is needed (a worker-made `a…` account would need it). applyall
     runs through `mrm.run`, which never runs a script twice; `safe()`'s owner-path re-run applies only to the old chain's scripts.
   - **A logout during the gate run:** without `MRM_WORKER`, `wait_login` waits for a login with no end. Stop the run (Ctrl-C).
     Start the worker with no job queued for it (nothing is queued for this case; `APPLYALL` is not in its environment), let
     it log in on 9322, stop it again, reset the case to "Before" and repeat the interrupted run.
   - **Command:** `python tools/step2/apply_plan.py <PLATE>` (it ends with finish.py).
   - **Input files** (written by hand for this case). The photo names are chosen so that the hinge is kept and the Thatcham
     rows are not: a Quarter Panel Outer **Rear RH** (Thatcham adds `Door Rear RH`; confirm on the page after run 1's Save), a
     Door Front Hinge **LH** with the photo name `Door Front Hinge LH` (keeps only front-LH door items), no other door photo and
     no windscreen photo. So the expected Thatcham deletes are `Door Rear RH` and `Windscreen Front`:
     - `$BATCH_DIR/ids.txt`: one line, `<PLATE> <case id> <extid>`;
     - `$BATCH_DIR/meta.json`: `{"<PLATE>": "<car model>"}` (manual prices use the model);
     - `$BATCH_DIR/report/final_<PLATE>.json` (a list of objects, `[{"n": 1, "name": "Door Front Hinge LH"}, ...]`; a list of
       plain strings crashes `side_guard.names_for`) and `$BATCH_DIR/report/extras_<PLATE>.json` (`["<extra>", ...]`): the photo names and Space extras
       (`side_guard.names_for`);
     - an entry `"<PLATE>": [[n, file, name], ...]` with the same names, MERGED into `~/apc-worker/home/mrm-bot/photoplan.json`
       (never overwrite it: the worker shares the file, naming.py writes it under its lock): finish.py's full photo check
       (`sync_check.py`) reads the names from there, and without the entry it prints `FULL CHECK <PLATE>: DID NOT RUN, check by
       hand`, with stale names `ADD? ...` lines (rev 27). "After" removes the entry again;
     - `~/apc-worker/home/mrm-bot/s2/final_plan_<PLATE>.json` and `~/apc-worker/home/mrm-bot/s2/cat_<PLATE>.json`: the plan and the case's catalogue.
   - **The plan has:**
     - a Quarter Panel Outer Rear RH (Thatcham door);
     - `N Front Pillar Outer LH` (Thatcham windscreen; LH, the side of the hinge photo, so `guard()` keeps it; confirm the
       windscreen row on the page after run 1's Save, as for the door);
     - a Door Front Hinge LH (the hinge rule);
     - one manual row, with `MANUAL_PRICES` on;
     - a misc (CM);
     - a Door Regulator Motor;
     - one CP that is not on this case's Select Parts (auto manual row check): its value and a label are added by hand to
       `cat_<PLATE>.json` with a REAL group of this case's catalogue and a part number that does not exist (for example
       `["<real group>@0000000000", "GT001 [Test] <name> (0000000000)", ""]`; the label needs a code with a digit,
       §6 step 5; a made-up group has no `PGrp` entry and the
       manual row could not be added), so apply_plan finds it in the
       catalogue file but Select Parts does not show it. `<name>` must be a real part name that has a reference price for this
       car, or `manual_prices` gives the auto row a `PRICE CHECK` line in every run (rev 25). A `price_lookup.py ref` hit is not
       enough: its OTHER TIER line (all models) is not a price `manual_prices` takes. Before run 1, from the step-2 checkout and
       with the gate's `HOME` (so the same price data file is read as in the runs; rev 26), run the dry check
       `HOME=$HOME/apc-worker/home python -c "import sys; sys.path.insert(0,'tools/step2'); import manual_prices as m;
       print(m.price_row(['1','<name>','','1',''], model='<the car model in meta.json>', page=[]))"` and pick a name whose result
       has `'check': None` (for example a bracket or clip the case does not have); do the same for the plan's own manual row, and
       write a price in that row for run 4 (`MANUAL_PRICES=0`). The name needs no side or end (LH / RH / Front / Rear), or one
       that matches a photo's side and end, or `side_guard.guard()` drops it before the tick; the same for the plan's manual row
       and the Door Regulator Motor label. The catalogue hinge row must carry LH in its name, or the hinge rule prints
       `HINGE SIDE UNKNOWN` and a `HINGE CHECK`. Below, "the test part" is that name.
   - **Before:** first run `HOME=$HOME/apc-worker/home MRM_ACCOUNT=TC0607 MRM_CDP=http://127.0.0.1:9322 python
     tools/batch/mrm.py` (it syncs `session_base_9322.txt` and checks the login through the start lock; rev 26). Then read the
     case's rows, ticks and comments (`rows.mjs`, `selstate.mjs`, `cmtread.mjs`), run from
     `~/apc-worker/home/mrm-bot` with `CDP=http://127.0.0.1:9322` and `session_base_9322.txt` (never the owner's 9222 Chrome or
     `session_base.txt`). This is the "clean" state; "After" reads the same way.
   - **Runs**, each starting from the clean state unless it says otherwise (between runs, take off by hand every row and tick
     the last run added, delete `~/apc-worker/home/mrm-bot/s2/automan_<PLATE>.json` and `~/apc-worker/home/mrm-bot/s2/applyall_*_<PLATE>.log` (so
     "one RESULT line per stage log" reads this run's logs only), and check a fresh read against "Before"; the gate writes
     no `plan_*` marks (those are `mac_run`'s), and what stays (`$BATCH_DIR/manual_prices_<P>.json`, and `~/apc-worker/home/mrm-bot/state/` `rows_ / fresh_ / sel_`; delete
     `state/sel_<PLATE>_*.json` between runs so run 3's full check reads no misc ticks of an earlier run) does no
     harm: the hinge rule still rewrites a blank comment):
     1. `APPLYALL=1` on the clean case (two stages, `sel` then `det`, as always): the timing run;
     2. `APPLYALL=1` again, **not** reset: it must add no row;
     3. `APPLYALL` off, on the clean case: the default path the worker runs today;
     4. `APPLYALL=1 MANUAL_PRICES=0` on the clean case: the rollback pricing path (still two stages; the auto row prints a
        `PRICE CHECK` line, §6 step 5). This run assumes Merimen saves a manual row with an empty price. The old chain
        (addparts.mjs) adds the row the same way, so if applyall prints `manual row not saved`, the old chain cannot land it
        either: then run 4 is recorded, not counted against the gate, and the owner is told that `MANUAL_PRICES=0` cannot add
        auto rows (its PRICE CHECK then names a row that is not on the estimate; `_apply_clean` reports "did not fully land") (rev 29);
     5. `APPLYALL=1 APPLYALL_FORCE_FAIL=det` on the clean case: the old chain runs over a details page applyall already
        saved;
     6. `APPLYALL=1 APPLYALL_FORCE_FAIL=1` on the clean case: the fallback before any page opens;
     7. `APPLYALL=1 APPLYALL_FORCE_FAIL=sel` on the clean case: a Select Parts failure after a Save stops the case (expected:
        one line `<PLATE> STOP: applyall Select Parts not confirmed: APPLYALL_FORCE_FAIL=sel ...`, exactly one Select Parts Save in the
        applyall log, no Next, no details write, finish.py skipped).
   - **Clean means:**
     - no STOP line except run 7's, and no `PRICE CHECK` line except run 4's for the auto row (a `PRICE CHECK` for the test part or the plan's manual row
       in any other run means the name check before run 1 was skipped: pick another name and start again);
     - runs 1 and 3-6 print `AUTO MANUAL ROWS` with the test part, and the row is on the estimate after each; run 2 (not
       reset, automan kept) prints `AUTO MANUAL ROWS (of the earlier run, kept, not ticked again)` and adds the row no second time;
     - runs 1 and 2 print `applyall done`; run 4 too, unless Merimen refused the empty-price row (run 4's rule above);
     - runs 5 and 6 print the fallback line and then land clean on the old chain; run 5 ends with no doubled row and no row
       brought back that a delete removed;
     - run 2 adds no row of the plan (Thatcham rows its Save brings back are deleted again by finish.py);
     - no row of the case's own is deleted; in runs 1-6, Thatcham re-adds after each Save are deleted and listed in
       `THATCHAM DELETED` (run 7 does not reach finish.py);
     - the comments follow the bracket rules, and in runs 1 and 3-6 a `HINGE CMT` line is printed for the Door Front Hinge LH (run 2 finds the comment already right and
       prints none; run 7 does not reach finish.py);
     - each applyall stage log holds exactly one `RESULT` line.
     - run 1 prints either `THATCHAM LABOUR UNTICKED: ["Door Rear RH", ...]` with that N box off on Select Parts afterwards, or
       `THATCHAM LABOUR STILL TICKED` (what playbook 07 expects, §6 step 6); any door row Thatcham added again is in
       `THATCHAM DELETED`. **Gate rule for the untick:** if run 1 shows `STILL TICKED` (the N box came back), or the untick run's
       Save is not confirmed, put `UNTICK_THATCHAM=0` in the worker's launch environment before the restart (step 4 "After"),
       so the worker spends no Save on it; the labour then stays and the `STILL TICKED (untick off)` note tells the person. Tell the owner
       which way it went. A run 1 whose untick Save is not confirmed has that STOP: rerun run 1 with `UNTICK_THATCHAM=0` (after
       resetting the case) and go on with runs 2-7 under it; the gate is then clean by the other rules. A run 1 with `STILL
       TICKED` also reruns runs 2-7 under `UNTICK_THATCHAM=0`, so the gate tests what the worker will run. A run 1 that prints
       neither line means Thatcham ticked no N labour for a door no photo asks for: nothing to untick, the gate goes on (rev 26);
     - no line asks for a hand step except run 7's `-> fix:` line (the gate runs without `MRM_WORKER`,
       so `nostop` prints the owner-run fix line after run 7's expected STOP). §9 (put back once, then notes) lives in the worker's `mac_run`,
       which the gate run does not use: it is covered by the `test_mac_run.py` tests and watched on the first worker run
       (step 5).
   - **Two accounts at once (read-only, no case):** this step checks the start lock only. The login check of `mrm.py` normally
     opens no new page (its passive check; only an unclear answer falls back to `chklogin.mjs` in the account's own window) and
     saves nothing, and it goes through the start lock. It does NOT show that two accounts can open Merimen pages in the same
     second (for example a limit per IP address): that stays untested after the gate and is watched on the first multi-account
     worker run (step 5, any `LOGGEDOUT` there; rev 25). With a second account's Chrome running and logged in, start in two shells in the same second:
     - `HOME=$HOME/apc-worker/home MRM_ACCOUNT=TC0607 MRM_CDP=http://127.0.0.1:9322 python tools/batch/mrm.py`;
     - the second account the same way with its own label and port (one of mrm.py's fixed `ACCOUNTS` labels or a worker-made
       `a…` account; another label would read and write TC0607's `session_base.txt`): `MRM_ACCOUNT=<its label> MRM_CDP=http://127.0.0.1:<its
       port>`, plus, for a worker-made `a…` account, `MRM_CDP_BROWSER=<its Chrome's browser id>` (the worker's port map,
       `pm.browsers`; mrm.py refuses such an account without it).
     - **Pass:** both print `login: OK`; the same two commands run again 10 s later both still print `login: OK` (nobody was
       logged out); `ls /tmp/mrm-start-$(id -u)-*` shows one lock file per account. Any `LOGGEDOUT`: the per-account lock is not
       enough for that pair; tell the owner before the restart (the fallback is one lock for the machine, rev 14).
   - **Record:** the time of each stage, and which runs started clean. Target: run 1 under 60 s, against the 6.5 min baseline
     (run 3 gives today's time on the same case).
   - **After:** take off by hand every row and tick the runs added, remove the gate's `photoplan.json` entry, and compare a
     fresh read with "Before". During the whole gate run, run no hand script on TC0607 (the owner's 9222 Chrome included): the
     read scripts here are started with plain `node`, outside the start lock. Then restart the
     worker (step 3's stop ends here).
5. On the first multi-case worker run after the restart, compare each case's Phase B time (start and end in the worker log) with
   a single-case run. The difference is mostly the start-slot wait. Also read the ready events: a §9 note ("tried these once and
   went on") on a case is checked against the case in Merimen, and a "runs once more by itself" event must be followed by a
   second run of that case.
6. Turn `APPLYALL=1` on only after a clean gate run and the owner's decision on the old chain.

## Detailed Implementation Plan
Changes on branch `claude/project-thread-z52ma7`. Verification, all passing on the branch (2026-12-06, rev 33):
- `python -m pytest worker/tests -q`: 1320 passed, 82 skipped (CI has no Chromium);
- the browser files with Chromium (`PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers python -m pytest -rs
  worker/tests/test_saved_manual_rows.py worker/tests/test_thatcham_delete.py worker/tests/test_tick_check.py
  worker/tests/test_applyall_fake.py`, with `FAKE_MERIMEN_SLOW=1`): all passed, none skipped. This local run is the merge gate
  for items 2, 3 (delrow), 6 (selcheck) and 7;
- `node --test worker/cdp.test.mjs`, `node --test tools/mrm-bot/waitready.test.mjs`, `node scripts/sync-playbook.mjs --check`;
- in `web/`: `src/lib/case-stop.test.ts` locally; lint, typecheck and the full `npm test` in CI (the "check" job on PR 260;
  the local `web/node_modules` lacks `@types/node`, so typecheck runs only there).

**Order.** The items are built, and land, in this order. Each step leaves the suite green.
1. Items 1, 2 and 5: independent.
2. Item 3 together with its `mac_run._NOTE` entry, then Item 3b.
3. Item 4.
4. Item 6, which needs item 2's PPN check on re-runs.
5. Item 7, which needs items 2, 3 and 6.
6. Item 9, which needs items 3 and 6 (the NOTE lines and the not-confirmed STOPs).
7. Item 8.

**Item 1. Start gap.**
- Modify `tools/batch/mrm.py`:
  - add `GAP` (env `START_GAP`, default 0.5 s) and `START_LOCK` (env `MRM_START_LOCK`, default `/tmp/mrm-start-<uid>-<account>`, one lock per Merimen account);
  - new `_stagger(clock, sleep)`: it sleeps for the rest of the gap (last + GAP - now) when that is between 0 and GAP. A larger
    value means the clock went back, and then it does not wait. It opens the lock 0600 without following a link, and overwrites
    a file it cannot parse with the current time;
  - `run(*a, timeout, env)` calls it after `sync_session()`, and `logged_in()` / `wait_login()` call it before each node start;
  - `safe()` passes a new `env` argument to `run()`;
  - add `selcheck.mjs` to `READ_ONLY` (on purpose before Item 6 creates the script: the set only names scripts). These are the scripts `safe()` may run once more under the worker when their output
    looked like a logout but the login check says OK.
- Modify `worker/autopilot_worker/mac_run.py`: the `_gap` docstring now says node starts are spaced in `mrm.py`.
- Tests in `worker/tests/test_mrm_stagger.py` (new):
  - `test_second_start_waits_the_gap`;
  - `test_clock_jump_and_bad_file_never_block`;
  - `test_run_staggers_every_start_and_keeps_the_cdp`;
  - `test_processes_started_together_are_spread`;
  - `test_login_checks_are_staggered_too`;
  - `test_the_lock_is_per_merimen_account`;
  - `test_an_unusable_lock_falls_back_to_the_home_lock_then_a_full_gap` (a link at the lock path: the home-folder lock spaces
    starts; both unusable: one full gap; nothing written through a link).
- `START_LOCK_HOME` (env `MRM_START_LOCK_HOME`, default `~/.mrm-start-<account>.lock` from `pwd`) is the fallback lock; a lock file that
  is not this user's is not used.

**Item 2. Saved manual rows.**
- Modify `tools/mrm-bot/addparts.mjs` and `worker/autopilot_worker/merimen_step2.py` (`_ADD`): a row with a `PDS<i>` input or a
  `PPN<i>` field is a manual row; its name is the first text node of `PTDS<i>`.
- Tests in `worker/tests/test_saved_manual_rows.py` (new): `test_worker_add_skips_a_saved_manual_row` and
  `test_addparts_reads_saved_manual_rows`. Both run the page function on a fixture page.

**Item 3. Delete by name.**
- Modify `tools/mrm-bot/delrow.mjs`: per wanted name, only when no row has the exact name, compare the row name without its
  `[bracket]`.
- Modify `tools/step2/side_guard.py`: new `not_deleted(gone, rows, before)`, which matches on field 0 and on field 4 (the full
  name) with delrow's exact-first rule decided on `before` (the rows delrow saw); and new `delete_left(gone, after, before)`, the
  NOT DELETED list (with the unreadable note).
- Modify `tools/step2/finish.py`: after the delete, when the rows after it were readable (`left and R`), run delrow once more on
  `left` (the rows still on the page, not the whole `gone` list), read the rows again and recompute `left`; only then print
  `<P> NOT DELETED after the automatic second delete (left on the estimate, check before submitting): [...]`. When the rows
  could not be read after the first delete there is no retry: every wanted delete plus `(rows unreadable after the delete)`.
- Modify `worker/autopilot_worker/mac_run.py`: add the `MacRun.notes` field (Item 9 adds `again` / `hard` and the rest) and a new
  `_NOTE` with `NOT DELETED`: `parse` puts such a line in `MacRun.notes`, never
  in `stops` (§9, Item 9).
- Tests:
  - `worker/tests/test_thatcham_delete.py` (new): `test_delrow_bracket_match` (Chromium), `test_not_deleted_matches_with_and_without_bracket`,
    `test_not_deleted_is_exact_first_like_delrow`, `test_not_deleted_line_when_the_rows_after_the_delete_are_unreadable`,
    `test_delrow_deletes_only_the_exact_row_next_to_its_bracketed_twin` (Chromium) (`test_thatcham_labour_to_untick`, in the same
    file, belongs to Item 6: it calls `side_guard.thatcham_labour`);
  - `worker/tests/test_mac_run.py` (modify): `test_parse_a_delete_left_on_the_page_is_a_note_not_a_stop`.
  - finish.py's second delrow is wiring (finish.py runs a batch on import): covered by the gate run.

**Item 3b. One rows read for the final checks (default path, on every case).**
- Modify `tools/step2/side_guard.py`: new `parse_rows(fetch, tries, sleep)` (cut at the first `[`, 3 tries, `[]` on failure),
  `load_rows(path)` (None for a missing, empty or unreadable file) and `save_rows(path, rows)` (no rows = the file is removed).
- Modify `tools/step2/finish.py`:
  - `rows()` uses `parse_rows`;
  - new `DIRTY`: a set of the plates finish.py changed in Merimen, with a per-plate change counter `DIRTY.n[p]` (every
    `DIRTY.add(p)` counts one);
  - `one()` writes `state/rows_<P>_now.json` with `save_rows` after its last change: from its last rows read when
    `DIRTY.n[p]` has not moved since, else from a new read;
  - pass `ROWS_STATE=1` to checkall;
  - the final photo-vs-rows check reads the page only for plates with no rows file, and writes with `save_rows` (a failed read
    leaves no file, so the full check says DID NOT RUN).
- Modify `tools/batch/checkall.py`: with `ROWS_STATE=1` take the rows file through `load_rows`; otherwise `parse_rows` on the
  page, `save_rows`, and `ROWS NOT READ` when no rows came back.
- Modify `tools/step2/apply_plan.py`: `_rows` uses `parse_rows`; the old chain's end-of-run write uses `save_rows`.
- Modify `tools/batch/fillprices.py` (used from Item 7 on): the rows come from `load_rows` under `ROWS_STATE=1`, else (or when that gives None)
  `parse_rows` on the page.
- Tests in `worker/tests/test_thatcham_delete.py`: `test_rows_read_cuts_noise_retries_and_gives_empty_on_failure`,
  `test_a_failed_read_is_never_written_and_bad_files_are_not_read`. finish.py runs a batch on import, and checkall.py's `one()`
  is a closure inside `main()`, so neither can be called from a test: the rules live in side_guard and are tested there; their wiring is covered by gate run 3 (`APPLYALL` off).

**Item 4. Thatcham adds.**
- Modify `tools/step2/side_guard.py`:
  - new `thatcham_extra(rows, names, keep)`, using `door_pos` / `side` as `why_not` does; nothing with no photo names or only
    view photos; never a row named like a label in `keep`;
  - new `cp_labels(home, plate)`: the labels (`s2/cat_<P>.json`) of the CP values in `s2/apply_<P>.json`, else
    `s2/final_plan_<P>.json`, plus the plan's manual row descriptions.
- Modify `tools/step2/finish.py` `one()`: `gone` is the plan's deletes that are on the page (all of them when the first rows
  read was empty), plus `thatcham_extra(..., cp_labels(H, P))` on every run; after the NOT DELETED check, print
  `<P> THATCHAM DELETED (no photo): [...]` with the Thatcham rows that are gone.
- Delete from `tools/step2/finish.py`: the worker-only delete after checkall.
- Modify `tools/batch/checkall.py`: report `DOOR?` / `WINDSCREEN?` from `thatcham_extra` with the same `cp_labels` keep, worded
  "delete it in Merimen, or add a photo of it".
- Tests: `worker/tests/test_thatcham_delete.py`: `test_thatcham_rows_without_a_photo`,
  `test_a_windscreen_photo_keeps_it_and_no_names_deletes_nothing`, `test_a_door_the_side_guard_keeps_is_never_a_thatcham_add`,
  `test_only_view_photos_or_a_planned_part_delete_nothing`, `test_cp_labels_come_from_what_was_ticked`;
  `worker/tests/test_mac_run.py` (modify): `test_parse_keeps_the_thatcham_delete_line_on_the_timeline`.

**Item 5. Regulator comment.**
- Modify `tools/step2/hinge_cmt.py`: new `REGULATOR`, `regulator_cmt` and `regulator_rule`.
- Modify `tools/step2/finish.py`: call `regulator_rule` after the hinge rule.
- Tests: `worker/tests/test_hinge_cmt.py` (modify): `test_regulator_comment_from_the_bracket`,
  `test_regulator_rule_writes_only_wrong_rows_with_full_keys`.

**Item 6. Tick read-back.**
- Create `tools/mrm-bot/selcheck.mjs` (read-only) and `tools/step2/tick_check.py` (`readback_lines`).
- Modify `tools/mrm-bot/tickall.mjs`: `T.UN` unticks those CL labels (its count is printed as `untick <n>`); an untick-only run
  that found none (`0|0|0|0 untick 0`) prints `untick nothing to save` and `at dsp_selection` and saves nothing (rev 19).
- Modify `tools/step2/apply_plan.py`:
  - new `_selcheck`;
  - new `_tickall(p, c, e, T, name)` (one tickall run on a retry / untick file; returns `(output, STOP line or None)`),
    `auto_manual(p, P, C, cp, gone)` (§6 step 5, shared with applyall; writes `automan_<P>.json` whenever there are auto rows OR
    gone CPs, with `plan` = the plan's hash; sets `P['_priced']` back to False when it adds rows after a priced det stage, so the
    old chain prices them), `prev_auto(p, P)` (called in `one()` right before `apply_<P>.json` is written: a re-apply of the same
    plan, by its hash `P['_hash']` of `final_plan_<P>.json`'s bytes, takes the earlier run's auto-row parts out of the ticks and
    keeps their manual rows, so a part is never billed twice) and
    `tick_readback(p, c, e, o, P, C)`, which takes the plate, case id, ext id, tickall's output, the plan and the catalogue. It replaces the selstate
    read-back. selstate.mjs stays for checkall's `sel_<P>_now.json`. The re-tick writes `s2/apply2_<P>.json` with only the
    missing CP / CM. It writes `state/sel_<P>_mine.json` from the read-back `sel`.
- `tick_check.readback_lines`: CP still off or not on the page are returned for `manual_rows`; CM is the `MISC NOT TICKED`
  line; N / R not on the page the printed `gone` line. New `tick_check.manual_rows` (returns `(rows, skipped)`; name via
  `side_guard.label`, §6 step 5) and `side_guard.thatcham_labour` / `labour_to_untick` (§6 step 6); `tickall.mjs` gains `UN`
  (untick those CL labels); `s2/automan_<P>.json` for mac_run. `manual_rows` strips the `<code> [<GROUP>] ` prefix only when
  the first word has a digit (`tick_check._name`), so a label with no code keeps its first word.
- After the untick Save, both paths apply the lost-Save rule again (nothing of any kind ticked = STOP / `why`). applyall's
  lost-Save rule counts only planned boxes that are on the page (`st.gone` taken out; §6 step 4: a different count from the old chain's, same intent), and a re-tick with no
  Save button is a `why`.
- Modify `worker/autopilot_worker/mac_run.py` `phase_b`: read `s2/automan_<P>.json` of this run into the landing check's plan
  (gone CPs out of the count, the new manual rows in).
- `worker/autopilot_worker/mac_run.py` `_apply_clean` keeps one guard: a `<P> planned but not on the page:` line holding a
  `CP ` or `CM ` entry fails the landing. The current apply_plan never prints one (parts are manual rows, misc a line); the guard
  is for an older apply_plan copy in the rules repo. N / R entries are printed only. In `phase_b`, that line also means the page
  loaded, so a `ticked 0|0|0|0` with it is not the "page did not load" retry.
- Modify `tools/batch/mrm.py` and `worker/autopilot_worker/mac_run.py` `old_select_parts_copies`: in an installed folder
  (`tickall.mjs` there), a missing `selcheck.mjs` is listed as `selcheck.mjs (missing)`, the existing check stop.
- The hand-tick stop sentences of rev 13-14 are gone (owner 2026-12-06), and their pins in `web/src/lib/case-stop.test.ts` are
  removed.
- Tests:
  - `worker/tests/test_tick_check.py` (new): `test_labour_taken_off_is_reported_and_parts_become_manual_rows` (incl. a `gone`
    CM as a MISC NOT TICKED line), `test_manual_rows_take_the_name_without_code_group_part_number_or_bracket` (prefixed labels,
    no label, no catalogue file), `test_all_ticked_says_nothing`, `test_labour_and_auto_manual_lines_are_not_case_stops`,
    `test_apply_plan_rereads_and_reticks_once`, `test_selcheck_reads_values_and_labels` (Chromium),
    `test_a_misc_box_left_off_is_a_line_not_labour_and_not_a_manual_row`, `test_readback_labour_only_miss_does_not_retick_and_goes_on`,
    `test_readback_part_miss_reticks_once_then_becomes_a_manual_row` (checks the retry file),
    `test_readback_unreadable_page_and_lost_save_are_stops`, `test_readback_a_retick_that_stops_is_a_stop`,
    `test_readback_unticks_thatcham_door_labour_with_no_photo`, `test_every_part_off_while_labour_stays_ticked_is_manual_rows_not_a_lost_save`,
    `test_an_unreadable_page_after_the_untick_save_is_a_stop`, `test_a_second_readback_keeps_the_earlier_auto_rows_in_automan`,
    `test_auto_rows_with_manual_prices_off_get_a_price_stop_line`, `test_a_label_with_no_code_keeps_its_first_word`,
    `test_an_untick_save_not_confirmed_is_a_stop_like_on_applyall`, `test_two_parts_of_one_name_are_not_a_manual_copy` (rev 20; its assertion is rev 30's, below),
    `test_gone_parts_with_no_new_row_still_write_automan`, `test_nothing_ticked_after_the_untick_save_is_a_stop`,
    `test_a_reapply_of_the_same_plan_does_not_tick_an_auto_row_part_again` (runs `prev_auto`'s source, cut from `def prev_auto`
    to `def tick_readback`).
    The `_tick_readback` helper runs the source of `apply_plan.py` cut from `def _tickall` to `def price_manual` (apply_plan runs
    a batch on import), so `_tickall`, `untick_on`, `auto_manual`, `prev_auto` and `tick_readback` must stay between those two, in that order;
  - `worker/tests/test_mac_run.py` (modify): `test_an_old_apply_plan_printing_a_part_not_on_the_page_fails_the_landing`, `test_a_select_parts_page_that_never_loaded_is_applied_again` (modify: a gone line is not "did not load"),
    `test_parts_that_do_not_stick_become_manual_rows_and_land_without_a_hand_step` (the auto row
    on the estimate lands clean; missing from it: "did not fully land"),
    `test_old_select_parts_copies` (a missing selcheck.mjs);
  - `worker/tests/test_mrm_old_copies.py` (modify): `test_mrm_names_old_copies` (`_old` drops `APPLYALL` from the environment);
  - `worker/tests/test_thatcham_delete.py`: `test_thatcham_labour_to_untick`.
- Round 12 (rev 19) and later rounds (each bullet names its rev):
  - `tick_check.manual_rows(items, cat, plan, copies=None)`: a part whose name the plan itself has as a manual row (not an auto
    row, `P['_auto']['manual']`) goes to `copies`; `auto_manual` prints the copy line of §6 step 5 and leaves those parts out of
    `items`;
  - `apply_plan.untick_on()` (`UNTICK_THATCHAM`, between `_tickall` and `auto_manual` so the test helper's cut holds it); a STOP of the untick run is a STOP (rev 20, §6 step 6); `manual_rows` counts as a copy only a name of the plan's own manual
    rows from before the call, so two parts of one name are not a copy (rev 20); `P['_hash']` takes the names sorted (mac_run's
    names hash is order-free too);
  - `one()` sets `P['_file']` (the plan bytes' hash) and `P['_hash']` (plan bytes plus `side_guard.names_for`, so a revise for
    new names never brings back the earlier auto rows); `automan_<P>.json` gets `file` too, and `side_guard.cp_labels` reads its
    manual rows only when `file` matches the current `final_plan_<P>.json` bytes;
  - tests in `worker/tests/test_tick_check.py`: `test_a_part_whose_manual_copy_is_planned_is_a_note_not_a_silent_drop`,
    `test_a_copy_part_is_printed_and_not_kept_as_an_auto_row_item`,
    `test_untick_thatcham_off_saves_nothing`,
    `test_cp_labels_ignore_an_automan_file_of_another_plan`;
  - rev 21: with `UNTICK_THATCHAM` off, the old chain's `tick_readback` and `applyall()` (after the sel stage) print
    `THATCHAM LABOUR STILL TICKED (untick off)`; an empty `UNTICKED` list is not printed; mac_run's unloaded branch is not
    taken with a money stop; test `test_untick_thatcham_off_still_notes_the_labour_left`;
  - rev 22: `tick_readback` stops on `n` = 0 with CPs planned (both read-backs; CPs or misc since rev 25 / 26) and runs `auto_manual` on parts the untick Save
    dropped; applyall.mjs adds those to `cpStill`; `tick_check._playbook_name` (Quarter Liner); `sel_lines` prints no empty
    UNTICKED list; mac_run: `AUTO MANUAL ROWS (` is a note (`_NOTE`, `_APPLY_NOTE`), notes are de-duplicated, an unloaded run with
    a money stop writes no unloaded mark, and `CP not in catalogue` drops `plan_made_<P>` and runs once more by itself the first
    time (`plan_cpcat_<P>`); tests in `worker/tests/test_tick_check.py`: `test_buttons_but_no_part_box_is_a_select_parts_stop`,
    `test_a_part_the_untick_save_dropped_becomes_a_manual_row`, `test_an_auto_row_follows_the_playbook_quarter_liner_name`;
    tests in `worker/tests/test_mac_run.py`: `test_a_cp_not_in_the_catalogue_plans_again_once_by_itself`,
    `test_auto_manual_rows_are_a_note_on_the_ready_event`;
  - rev 23: the lost-Save rule on the first read-back before any re-tick (`tick_readback`; applyall.mjs throws `selfail`);
    prev_auto's line is `AUTO MANUAL ROWS (of the earlier run, ...)` (a note); the CP-not-in-catalogue branch also removes
    `headstart_snap_<P>.json`; `MacRun.again_why` and the requeue event's cause; `KEEP_AFTER_DONE` keeps `plan_notconfirmed` /
    `plan_cpcat`; `manual_rows` looks qty / cmt up by the catalogue name before the rename; test in
    `worker/tests/test_tick_check.py`: `test_a_lost_first_save_stops_before_any_retick`; tests in `worker/tests/test_mac_run.py`:
    `test_the_requeue_event_names_the_cause`, `test_the_earlier_runs_auto_rows_are_a_note_too`;
  - rev 24: the re-tick runs only on a loaded Select Parts (`btns` and `n` not 0 in `tick_readback`, `st.n` in applyall.mjs), so a
    page with no part box is a STOP with no extra Save; test in `worker/tests/test_tick_check.py`:
    `test_no_retick_save_on_a_page_with_no_part_box`;
  - rev 25: a read-back with no `n` counts as loaded for both first-read guards; the `n` = 0 STOP covers a misc-only plan;
    the gate's test part must have a reference price; test in `worker/tests/test_tick_check.py`:
    `test_a_misc_only_plan_on_a_page_with_no_part_box_is_a_stop`;
  - rev 26: the `n` = 0 STOP after the untick Save covers a misc-only plan too; test in `worker/tests/test_tick_check.py`:
    `test_a_misc_only_plan_with_no_part_box_after_the_untick_save_is_a_stop`. Item 9 also builds mac_run's CP-not-in-catalogue
    branch with a money stop in the same run (§9.5 rev 25: not put back, plan and snapshot dropped, no `plan_cpcat` mark, both
    stops kept); test in `worker/tests/test_mac_run.py`:
    `test_a_cp_not_in_the_catalogue_with_a_price_stop_is_not_put_back_and_plans_again` (this and the other mac_run /
    mac_phase bullets of rev 21-26, including rev 23's `mac_phase.KEEP_AFTER_DONE` change in
    `worker/autopilot_worker/mac_phase.py`, are built with Item 9, which adds `again`, `hard`, `again_why`);
  - rev 30 (review rounds 22-23): `tick_check.manual_rows(items, cat, plan, copies=None, dups=None)`: a part whose cut name is
    already an auto row of this run (`plan['_auto']['manual']` names plus this call's rows) goes to `dups`; `auto_manual` passes
    only parts that are not auto items yet, prints the dups line (§6 step 5) and keeps dups out of `auto['items']`;
    `untick_on` reads the switch in any case. Tests in `worker/tests/test_tick_check.py`:
    `test_two_parts_of_one_name_are_not_a_manual_copy` (the second part is a dup),
    `test_a_part_matching_an_earlier_auto_row_is_a_dup_not_a_silent_drop`,
    `test_auto_manual_prints_a_dup_and_keeps_it_out_of_the_auto_items`, `test_untick_switch_off_in_any_case`.
  - rev 31 (review round 24): `apply_plan._plan_manual(P)` (the plan's manual rows without `P['_auto']['manual']`) is what both
    `missing_after_apply` calls get (old chain and `applyall()`); the AUTO MANUAL ROWS line lists only the parts that became
    rows. Test in `worker/tests/test_tick_check.py`: `test_an_auto_row_not_on_the_estimate_is_no_price_stop_hand_step` (and
    the line in `test_auto_manual_prints_a_dup_and_keeps_it_out_of_the_auto_items`). The `applyall()` call site lands with
    Item 7. Item 9's mac_run work includes the CP-not-in-catalogue branch of the rev 22 and 23 bullets above.

**Item 7. applyall.**
- rev 27 / 28 (review rounds 20-21): applyall.mjs's untick checks its Save button (`no Save button for the untick`, a `why`, as
  the re-tick); on a page that did not load after the untick Save it reports no UNTICKED / STILL TICKED list (the `why` stops
  the case); an empty UNTICKED list is not printed; `R.untick` / `R.untickLeft` are set on their own code line (rev 27 had put
  them behind a `//`, so `RESULT` never carried them and `sel_lines` printed nothing: round 21 Blocker). Tests:
  `worker/tests/test_tick_check.py` `test_applyall_untick_result_is_code_not_a_comment`,
  `test_sel_lines_prints_the_applyall_untick_result_as_plate_lines`; `worker/tests/test_mac_run.py`
  `test_thatcham_labour_still_ticked_is_a_note`. The untick on a real Thatcham page is checked by gate run 1 only (the fake
  Merimen has no Thatcham). Rev 29: a lost Save after the untick (a `why`) also reports no untick result.
  The mac_run tests named under Items 6 and 7 that assert `again`, notes or `_NOTE` lines build with Item 9.
- Create `tools/mrm-bot/applyall.mjs`. It is based on the owner's `from-mac/applyall.mjs` (handoff zip), with the §7 changes.
  A failed Select Parts check after a Save throws `selfail` (before Next, and again after Next; at once when Apply & Submit is
  still showing after the first Save) and sets `RESULT.stop` = `STOP: applyall Select Parts not confirmed: <why>`, where `<why>`
  is the Apply & Submit reason when there is one (that wins: the boxes' state is not known), else the joined `why`. A part not
  kept is `cpStill` and a misc not kept `miscNotTicked`, never a stop. The Thatcham labour untick runs in the `sel` stage before
  Next (`T.unNames`, `untick` / `untickLeft`); a blank page or an Apply & Submit after its Save is a `why`. apply_plan always
  runs `sel`, then `auto_manual` + `price_manual`, then `det`. A Select Parts page that does not load after the Save is a `why`, and its empty
  read-back is not printed as "not on the page". Deletes use delrow's exact-first rule. A logged-out total page is a `why`.
  `APPLYALL_FORCE_FAIL=1` gives a not-`ok` RESULT before any page opens (the fallback check); `=sel` throws after the first
  Select Parts Save; `=det` adds a `why` after the details Save.
- Modify `tools/step2/apply_plan.py`:
  - new `FRESH`, `applyall_on`, `_applyall_run`, `applyall` and `sel_lines`; `applyall` calls `nostop` with `RESULT.stop` and
    returns (no fallback), and drops `(readonly)` rows from the empty conditions it writes to `fresh_<P>.json`;
  - new `price_manual`, shared by both paths and run once per case.
  - in `one()`, after the apply file is written and before tickall: `if applyall_on() and applyall(p,c,e,P,C): return` (`'stop'`
    is truthy, so a stop returns too);
  - pass `FRESH=<the fresh plates that finish runs>` to finish.py in its environment.
- Modify `worker/autopilot_worker/mac_run.py` `_apply_clean`: accept the line `<P> applyall done in N s` as a clean apply, and
  still check the plan's manual rows against the rows read after the run; the Item 6 gone-line check stays ahead of this branch,
  so it applies to applyall runs too.
- Modify `tools/batch/mrm.py` and `worker/autopilot_worker/mac_run.py` `old_select_parts_copies`: with `APPLYALL` on, a missing
  `applyall.mjs` is listed as `applyall.mjs (missing)` too.
- Modify `tools/step2/finish.py`: new `FRESH` and `fresh()` (the rows file through `load_rows`: missing, empty or corrupt is not
  fresh, so checkall gets no `REUSE` for it); the fresh-path conditions on `DIRTY` (from Item 3b).
- Modify `tools/batch/checkall.py`: new `REUSE`.
- `tools/batch/fillprices.py`'s `ROWS_STATE` read (written in Item 3b) is first used here: finish.py passes it only for a fresh case.
- Tests for the install check: `test_mrm_names_old_copies` and `test_old_select_parts_copies` (modify) also assert that with
  `APPLYALL=1` a missing `applyall.mjs` is listed as `applyall.mjs (missing)`.
- Modify `worker/mac_host/setup.sh` (install and check applyall.mjs / selcheck.mjs) and `tools/mrm-bot/README.md` (the
  `STAGE=all node applyall.mjs ...` usage line and the delrow exact-first line). `tools/mrm-bot/sync.sh` needs no change: it installs every file
  of the folder.
- Tests:
  - `worker/tests/test_applyall_fake.py` (new) with `worker/tests/fake_merimen.py` (new; HTTPS fake Merimen in real Chromium):
    - `test_applyall_two_stages_then_a_second_run_adds_nothing`;
    - `test_applyall_delete_takes_only_the_exact_row_next_to_its_bracketed_twin`;
    - `test_old_chain_reads_back_ticks_and_does_not_add_saved_manual_rows_twice`, behind `FAKE_MERIMEN_SLOW=1` (about 4 min, so CI skips it);
  - `worker/tests/test_mac_run.py` (modify): `test_an_applyall_run_counts_as_landed_when_its_manual_rows_are_on_the_page`.
- Not unit-tested: the reuse of applyall's read-back (`FRESH` / `DIRTY` / `REUSE`, and fillprices' `ROWS_STATE` on a fresh
  case), the fallback after a not-`ok` run and the `stop` path. They are covered by gate runs 1, 2 and 4-7, before `APPLYALL` is turned on. Accepted
  because that path is off by default (Item 3b is on by default and is not in this exception).

**Item 8. Playbook and decisions.**
- Modify `playbook/07-select-parts-and-labour.md` and `playbook/08-estimate-details.md` (the §8 lines).
- In `playbook/07`, replace the "Website worker: Thatcham door with no photo" bullet on the worker-only delete with a pointer to
  the new section, and make the read-back line say a part still off or not on Select Parts becomes a manual row by the worker
  (a misc is a `MISC NOT TICKED` line), the lost-Save rule is "nothing ticked at all", the tyre misc line (185) points to the
  `ADD?` final check, and Thatcham's door / windscreen N labour with no photo is unticked by the worker (no hand step, owner 2026-12-06).
- Modify the generated copies: `web/src/lib/playbook/generated.ts`, `worker/autopilot_worker/playbook/*` and
  `worker/autopilot_worker/playbook/manifest.json`
  (`node scripts/sync-playbook.mjs`).
- Modify `web/DECISIONS.md`: add "Mac live-test port (2026-12-06)".
- Test: `sync-playbook.mjs --check` in CI.

**Item 9. One automatic re-run, then notes (§9).**
- Modify `worker/autopilot_worker/mac_run.py`:
  - `MacRun` gains `again` and `hard` (`notes` comes with Item 3) (PRICE / HINGE STOP sentences, added in `parse`);
  - `phase_b`: the first not-confirmed / unloaded run sets `again` (its STOP lines leave `stops`, a line says why); the second
    writes the note and the done mark, removes the not-confirmed mark and runs `finish.py` (when `FINISH=1`), merging its
    lines, stops, notes and code; "did not fully land" is a note; after the final checks every stop that is not `hard`, a crash,
    an exit code, `FINISH=0` or `CP not in catalogue` moves to `notes`; `run.notes` / `again` / `hard` carry the apply part's.
- Modify `worker/autopilot_worker/mac_phase.py` `phase_b`: after `_cut_off`, `again` (with no stop) is a `requeue` ("It runs once
  more by itself"); the ready event gets the notes (cut at `EVENT_MAX`); a "Phase B stopped" event does not (rev 19, §9).
- Round 11 (in `mac_run.phase_b`): `_NOTE` also takes `AUTO MANUAL ROW NOT ADDED`, `THATCHAM LABOUR STILL TICKED`,
  `MISC NOT TICKED`; `_plain` says the soft lines in words; the final checks are read when the run went through, not only when
  `ok`; `plan_notes_<P>.json` keeps the notes per names and every note is a `NOTE` timeline line; no done mark after
  `CP not in catalogue`; `plan_unloaded_<P>` only on a run with no STOP; `plan_notconfirmed_<P>` removed only by a run that went
  through; `FINISH=0` never fails a run that is put back.
- Round 11 (in `apply_plan.py`): `auto_manual` keeps in `items` only parts that are manual rows (not skipped ones); `one()` takes
  `P['_auto']` parts out of `apply_<P>.json` before the old chain's tickall after an applyall fallback. In `side_guard.cp_labels`:
  the auto rows of `automan_<P>.json` are in the keep list.
- Round 12 (rev 19, in `mac_run.phase_b` / `mac_phase`): `_APPLY_NOTE` names the apply-stage notes, the only ones a
  finish-only run carries over; `plan_notes_<P>.json` is written with the run's notes (no carry of finish notes) and kept after
  the case (`KEEP_AFTER_DONE`); a not-confirmed run with a `hard` stop is not put back and writes no mark; a finish.py run that
  ends non-zero gets `finish.py ended with code N. Cause: <first stop>` as its first stop; `parse`'s fallback stop names the
  script (`script or (...)`, the precedence fixed); the stop event carries no notes. Rev 20: a not-confirmed run with a `hard`
  stop takes its own branch (no done mark, no "did not fully land" note).
- `web/src/lib/case-stop.test.ts` keeps its PR 251 "press Try again" / "not confirmed twice" pins on purpose: an old worker
  (before the restart) still writes those events, and the classifier must still show them. The only new stop sentence is `<P>: finish.py ended with code N. Cause: ...` (classified as an "ours" stop by its
  ` ended with code `, unless the cause holds a hand phrase: accepted, §9.5), and
  no note reaches a stop event, so the classifier sees only stop sentences.
- Modify `tools/step2/finish.py`: the NOT DELETED wording (§3).
- Modify `web/src/lib/case-stop.test.ts`: remove the NOT DELETED pins (no longer a stop).
- Modify `playbook/07` (the PR 251 bullet: the worker's re-run and pass; the NOT DELETED line) and `playbook/08` (NOT DELETED).
- Tests in `worker/tests/test_mac_run.py` (modify): `test_a_next_that_did_not_go_through_runs_once_more_by_itself`,
  `test_every_select_parts_stop_runs_once_more_by_itself`, `test_not_confirmed_twice_goes_on_with_a_note_and_runs_the_final_checks`,
  `test_a_long_cause_never_cuts_the_note`, `test_a_run_in_between_clears_the_not_confirmed_mark`,
  `test_not_confirmed_twice_removes_the_mark`, `test_a_select_parts_page_that_never_loaded_is_applied_again`,
  `test_live_phase_b_needs_the_final_photos_and_clean_final_checks` (final checks are notes),
  `test_a_put_back_phase_b_applies_the_same_plan_again_not_a_new_one`,
  `test_phase_b_puts_a_not_confirmed_run_back_once_and_shows_notes_on_the_ready_event`,
  `test_final_checks_are_read_and_kept_as_notes_next_to_a_soft_line`, `test_notes_come_back_on_the_finish_only_run_of_the_same_names`,
  `test_a_cp_not_in_the_catalogue_writes_no_done_mark`, `test_finish_off_does_not_fail_a_run_that_is_put_back`,
  `test_a_stop_event_does_not_carry_the_notes`, `test_finish_notes_do_not_come_back_on_a_clean_finish_only_run`,
  `test_a_not_confirmed_run_that_also_stops_for_money_is_not_put_back`, `test_a_finish_failure_names_its_cause_in_the_stop` (new); in
  `worker/tests/test_tick_check.py`: `test_a_part_with_no_name_is_not_kept_as_an_auto_row_item`.
- Modify `CLAUDE.md`: the "Stops" row says which lines are stops and which are notes, the full §9.5 list and the §9.4 notes.
