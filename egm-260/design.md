# Port the Mac live-test fixes into the website worker (PR 260, rev 2, 2026-12-06)

Rev 2: fixes from the Stage 5 review (`egm-260/zoom_out_report.md`). Rev 3: terms and gaps from the Stage 6 comprehension test.

## Goal
On 2026-12-06 the owner ran the Mac batch scripts by hand on real cases (WYP5152, DCD4004) and fixed what went wrong in the Mac
copies (`from-mac/` in the handoff zip, brief `PROMPT.md`). This change brings those fixes into the repo the website worker runs,
merged with what the repo already has (PR 251's Select Parts STOP / "at" contract, PR 255, the per-account Chrome code in
`tools/batch/mrm.py`). Nothing in the repo is overwritten wholesale.

This PR is done when every item below is in the repo with a test and the full worker suite passes.

Rollout gate (after the PR, not part of it): `APPLYALL` stays off until a live run on spare case 22322366 with `APPLYALL=1` is
clean: two runs in a row, each `applyall done` with no STOP line, the second run adds no row and deletes nothing, each stage
timed. Before the run the case's rows and comments are read (`rows.mjs`, `cmtread.mjs`); afterwards every row and tick the run
added is taken off by hand in Merimen and the read is compared with the one before. This build has no Mac access, so that run is done on the Mac mini.

The Mac copies the fixes come from are not in the repo (the owner's handoff zip). Ported from them: the 8 items below. Not ported:
autorun / slim_brief (the Mac's own WhatsApp-to-batch runner and its shorter planner brief: the website does intake and planning),
phase_a lanes and intake RC auto (Mac intake paths the website replaces), LOGIN_OK (a Mac login banner: the worker logs in by
itself), and a close_tabs change that conflicts with run.lock's shared locks.
Item 7 (`applyall.mjs`) is ported because the brief asks for it, behind a switch that is off; whether it later replaces the old
chain is the owner's decision after the live run. Owner rule 2026-11-29 is "no rewritten workflow next to the Mac scripts":
applyall is the owner's own Mac script from the live test, not a rewrite by the worker, and while the switch is off the worker
runs only the old chain.

Owner rules this change keeps (`egm-mac/owner_rules_context.md`): the worker never submits to the insurer; it stops only for a
missing document, the user's 「完成」, and safety stops that are shown in the UI with a reason and a fix; the playbook is the law for
every Merimen step; never two Merimen scripts started in the same instant; never `dsp_docmanage` / `act_docinfo` / `dsp_getfile`
URLs, never Logout, never close the automation Chrome.

## Terms and where things run
- **Merimen**: the insurers' web claims system. A case there has a Select Parts page (`dsp_selection`: checkboxes) and an estimate
  details page (`dsp_details`: one row per part). The scripts drive it in a Chrome over the DevTools port (`MRM_CDP`).
- **Thatcham "Apply & Submit"**: a dialog Merimen shows after a Select Parts Save; pressing its button applies Thatcham's repair
  method, which adds parts of its own (see problem 4).
- **Checkbox kinds on Select Parts**: `CP` part (value `<group>@<part no>`), `CL` labour "N" (replace), `CLR` labour "R" (repair),
  `CM` misc item (e.g. "Electrical (check & diagnose)"). The plan names them `CP`, `N`, `R`, `CM`. One label can have an N and an
  R box; Merimen keeps only one of the two ticked.
- **Details page fields**: `PDS<i>` the description input of an unsaved row, `PTDS<i>` the description cell of a saved row,
  `PPN<i>` the part-number field only a manual row has, `PDC<i>` the condition, `PROWCNT` the row count. "Empty condition" = a
  row whose `PDC` is blank.
- **Plate / `<P>`**: the car plate, the key of a case in every file name. `<c>`, `<e>`: Merimen case id and ext id.
- **Phase A**: case creation and Adjuster Report (before the user names the photos). **「完成」**: the user's "done" button on the
  photo naming page; the worker waits for it. **Phase B**: everything after 「完成」, including Step 2 (Select Parts and the
  estimate: `apply_plan.py`, then `finish.py`, which ends with `checkall.py`).
- **The old chain**: apply_plan's script order tickall (tick + Save + Thatcham) → read-back → gonext (Next = "Save & Edit
  Estimates", builds the detail rows) → addparts (manual rows) → estfill (conditions, misc) → setqty → setcmt (comments) →
  fillempty → rows (read-back). Each opens its own tab.
- **PR 251 STOP / "at" contract**: tickall and gonext end with either one `STOP: ...` line (a Save or Next not confirmed) or a
  last line `at <fuseaction>` (the page they ended on). No `at` line means the script died. apply_plan's `nostop(p, line)` prints
  such a STOP and puts the plate in `NO_NEXT`; `mac_run.parse` makes it a case stop the user sees with a reason and a fix.
- **Hinge rule** (`hinge_cmt.hinge_rule`, plan #246 E): door hinge comments (Upper / Lower, LH / RH) are written by finish.py from
  the rows, never from the planner's plan.
- **Where things run**: the website worker runs on the owner's Mac mini, from its checkout `~/apc-worker/mrm`, with
  `HOME=~/apc-worker/home`: its `~/mrm-bot` (the `.mjs` copies, session files, `state/`) is `~/apc-worker/home/mrm-bot`, filled by
  `sync.sh install`. The owner's own hand runs ("the Mac" in the live test) use the owner's own `~/mrm-bot` and Chrome (port 9222);
  the worker's Chrome is port 9322. The two never share a window or a `~/mrm-bot`.

## What goes wrong today (from the live test)
1. Several scripts start in the same instant (the worker runs cases in parallel). On 2026-11-30, 6 scripts started together all
   failed and the account was logged out; started 0.5 s apart, 12 ran together without trouble.
2. A manual row that was already saved shows its name in a `PPN<i>` field, not in a `PDS<i>` input. `addparts.mjs` did not see
   it as present, so a second run added the same manual row again.
3. `delrow.mjs` compared the wanted name with the whole row text. `Windscreen Front` did not match
   `Windscreen Front [Tinted Glass]`, nothing was deleted, and finish.py still printed "deleted".
4. Thatcham's "Apply & Submit" adds parts by itself: Door Front/Rear LH/RH (from Quarter Panel Outer) and Windscreen Front (from
   N Front Pillar Outer). With no photo of them they must go (playbook 07). The repo deleted only doors, and only on the worker.
5. `Door Regulator Motor [LHF & RHR same]` is one part for two doors. The plan's comment gave the side (LH / RH) but sometimes
   the wrong end (Front / Rear). The row's own bracket says which end goes with which side.
6. After tickall's Save, Merimen sometimes leaves a planned box unticked (a part), or takes a labour box off by itself. Nobody saw
   it until the estimate was checked by hand.
7. The old chain (tickall → selstate → gonext → addparts → estfill → setqty → setcmt → fillempty → rows) opens a page per script.
   The Mac test did the same work in one tab in about 40 s instead of about 6.5 min.

## Design
### 1. Start gap (`tools/batch/mrm.py`)
Contract: every node script `mrm.py` starts on the host (`run()`, which `safe()` calls, and the login checks: `logged_in()` starts
`chklogin_passive` and `chklogin`, `wait_login()` starts `ensuretab`; every apply_plan / finish / checkall starts with them) starts at least `START_GAP` (0.5 s) after the previous one started from the
same `~/mrm-bot`: across every case and account of the worker, and separately across the owner's own runs (each has its own
`~/mrm-bot/state/last_start` and its own Chrome). The gap is host-wide, as on the Mac where it was tested (6 at once logged TC0607 out;
0.5 s apart, 12 at once were fine); whether it can be per account is not known yet. That makes a ceiling of 2 script starts a
second on the host, which is a limit for the 100-cases-at-once target (the old chain starts about 25-30 scripts per case after
Phase B; `applyall` 1-3): 100 cases started together wait up to about 20-25 min for start slots on the old chain. This PR accepts
that for now; the gap is what the live tests support, and fewer starts per case (applyall) is the way out once it is proven. `mac_run._gap` stays: it spaces the worker's Python starts (phase_a.py, apply_plan.py ...), which open no
Merimen page; its docstring now says the node starts are spaced by `mrm.py`. `run.lock`, `MRM_CDP` and the per-port session files are
unchanged. `run()` and `safe()` gain an `env` argument that is merged over the account environment (used by item 7).

### 2. Saved manual rows
In `addparts.mjs` (the list of rows already on the page) and in `merimen_step2.py` `_ADD` (the worker's own copy of the same
check), a row counts as an existing manual row when it has a `PDS<i>` input **or** a `PPN<i>` field. Its name is the first text
node of the `PTDS<i>` cell, so the `[bracket]` drawn after it is not part of the name.

### 3. Delete by name without the bracket
`delrow.mjs` matches a wanted name with the row name, and when that fails with the row name cut at its first ` [`. finish.py
reads the rows again after its fixes and prints `<plate> NOT DELETED, delete by hand: [...]` for every wanted delete still on the
page (`side_guard.not_deleted`). `mac_run.parse` turns that line into a case stop, so the user sees it in the UI.

### 4. Thatcham adds with no photo, every run
`side_guard.thatcham_extra(rows, names)` returns the Door Front/Rear LH/RH rows with no photo of that door and the Windscreen
Front / Front Windscreen / Windscreen row with no windscreen photo (a rear, washer or wiper photo does not count). With no photo
names at all it returns nothing: it never deletes blind. finish.py deletes these together with the plan's `delete` rows on every
run, owner's runs included. checkall.py reports them as `DOOR?` / `WINDSCREEN?` (a report only). The worker-only second delete after
checkall is removed: it could only retry what `one()` already tried and reported as a NOT DELETED stop.

### 5. Door Regulator Motor comment from its bracket
`hinge_cmt.regulator_rule(rows)` looks at every `Door Regulator Motor` row with a one-side comment (LH or RH, no `&`). The bracket
entry for that side (`LHF`, `RHR`, ...) gives Front or Rear. A comment that disagrees is rewritten through setcmt's full-text key
(`=<full>` plus `#n` among identical rows) and printed as `REGULATOR CMT ...`. A comment with `&`, two sides, or no usable
bracket is left alone. finish.py calls it after the hinge rule.

### 6. Tick read-back after tickall
`selcheck.mjs` (read-only) opens Select Parts and prints one JSON line: what is ticked now (`sel`: CP, CL, CLR, CM, and whether
the Save / Next buttons are there), the planned items that are on the page but not ticked (`miss`), and the planned items that
are not on the page (`gone`). apply_plan.py `tick_readback`, run after tickall's own STOP / "at" check:
- When something is missing it runs tickall once more. A STOP from that run, or no "at" line, is a STOP (PR 251 `nostop`).
- It reads again. No answer, or no Save / Next on the page, is a STOP: the Select Parts page did not load.
- `tick_check.readback_lines` turns the result into lines. Labour (N / R) Merimen took off is printed as
  `LABOUR NOT TICKED (Merimen took it off, check)`; a planned N or R whose other column is ticked on the same label is
  `kept the N/R already ticked` (example: the plan wants R Bodyside Section Front RH, and N Bodyside Section Front RH is ticked);
  neither stops the case. A part (CP) or misc (CM) box still off is
  `STOP: parts not ticked after 2 tries: [...] - tick them in Select Parts by hand, then Try again` through `nostop`.
- `gone` (planned but not on the page) is printed as `planned but not on the page: [...]` and does not stop the case (the
  catalogue differs from the plan; the final photo-vs-rows check reports what is missing).
- PR 251's lost-Save check stays. A kind (CP, CL, CLR, CM) that tickall found planned boxes for and that has no tick now means the
  Save did not land, and is a STOP, in two cases: (a) CP or CM is that kind; (b) only labour kinds are empty but nothing at all is
  ticked. Labour empty while parts are ticked is Merimen taking it off (a LABOUR NOT TICKED line), not a stop.
`nostop` puts the plate in `NO_NEXT`: gonext, the estimate steps and finish.py do not run for it. The web's `case-stop.ts`
already shows a "by hand" STOP as a hand stop with the Try again button.

### 7. `applyall.mjs` behind `APPLYALL=1` (default off)
When `APPLYALL=1`, apply_plan.py writes `s2/applyall_<P>.json` (CP, N, R, CM, qty, delete, comments, manual rows, `codePrices`)
and runs `applyall.mjs` once per case in one tab: Select Parts ticks + Save + Thatcham + Next, then the details page (manual rows,
estimate fields, qty, comments, empty conditions), then a read-back. It prints one `RESULT {...}` line: `ok`, `why`, the Select
Parts read-back, the rows (same 7 fields as `rows.mjs`, its row function is the same code), comments, empty conditions, total.
- Manual rows priced by code (`MANUAL_PRICES` on, plan has manual rows) need the catalogue rows Merimen priced after Next, so it
  runs in two stages: `STAGE=sel` (Select Parts + Next), then `manual_prices.apply` on the rows that Next built, then `STAGE=det`.
  Otherwise one `STAGE=all` run.
- Door hinge comments are left out of its comments when the hinge rule is on (finish.py's code rule writes them).
- With `codePrices` it never overrides a manual price with a catalogue price.
- Thatcham "Apply & Submit" is pressed with PR 251's `PRESS_AS` (imported from `waitready.mjs`): each button is pressed once and
  marked, never pressed again after a wait.
- A planned CP or CM box still off after its second Save makes the run not `ok` (the old chain then runs and its read-back stops
  the case); labour Merimen took off is printed as in §6.
- The worker's landing check (`mac_run._apply_clean`) needs tickall / estfill / fillempty lines that an applyall run does not
  print. apply_plan prints `<P> applyall done in N s` only after a clean read-back (every planned CP / CM ticked, every manual row
  saved, no empty condition, qty and comments saved); `_apply_clean` takes that line as landed and still checks the plan's manual
  rows against the rows read after the run.
- `FRESH` and `DIRTY` are sets inside apply_plan.py / finish.py; `FRESH` reaches finish.py as an env list. `ROWS_STATE=1` (env)
  makes fillprices.py / checkall.py read `state/rows_<P>_now.json` instead of opening the page; `REUSE=<plates>` (env) makes
  checkall.py take comments, empty conditions and the total from `state/fresh_<P>.json` too. `sel_<P>_mine.json` is what this run
  ticked (read after its Save), `sel_<P>_now.json` what the final check saw.
- Not `ok`, or no `RESULT` line: the old chain runs for that case from tickall on (tickall only ticks what is not ticked, so a
  half-done applyall is completed, not doubled).
- `ok`: the read-back is written to `state/sel_<P>_{mine,now}.json`, `state/rows_<P>_now.json` and `state/fresh_<P>.json`
  (time, comments, empty conditions, total), `manual_prices.missing_after_apply` runs on its rows, and the plate goes in `FRESH`.
- finish.py gets `FRESH` (only plates that reach finish). For a fresh case (read-back under 15 min old) it reuses the read-back
  instead of `rows.mjs` / `cmtread.mjs` until it changes something in Merimen (`DIRTY`); fillprices gets `ROWS_STATE=1` while the
  case is clean. checkall gets `ROWS_STATE=1` and `REUSE=<clean fresh plates>` and then opens no page for them. The final
  photo-vs-rows check reads again only the plates that changed.
- `worker/mac_host/setup.sh` installs and checks `applyall.mjs` and `selcheck.mjs`.

### 8. Playbook
playbook/07 gains the 2026-12-06 lines (saved manual copy rows, bracket comments, Thatcham adds with no photo every run, labour
read-back) and playbook/08 two lines under "Save + verify". `node scripts/sync-playbook.mjs` updates the copies.

## Risks
- **Rollout**: with `RULES_DIR` set, `rules.refresh()` pulls before each Phase A / Phase B job and runs `sync.sh install` with
  `FORCE=1` (a live copy that differs is replaced, the old one kept as `.bak`), so the new scripts reach `~/mrm-bot` by themselves
  and jobs started after the merge run the new code. Without `RULES_DIR` nothing is pulled or synced: run `git pull` and
  `FORCE=1 bash worker/mac_host/setup.sh` on the Mac mini. A job already running when the pull lands keeps its old files.
- **applyall copies page code**: it takes `cond` / `misc` from estfill.mjs and the row function from rows.mjs by cutting their
  source text, and has its own tick / label code and a bracket-comment rule (`fixc`) that `hinge_cmt.regulator_rule` repeats in
  Python. A reformat of those files makes applyall return not `ok` (old chain), not a wrong estimate, because its read-back
  checks the result. Accepted while `APPLYALL` is experimental; a shared page module is the owner's call with the decision on
  applyall's future.
- **Deletes every run**: the Thatcham delete now runs on the owner's own runs too. It depends on photo names being found
  (`names_for`); with none it deletes nothing.
- **Reuse staleness**: the read-back is reused only while nothing in this finish run wrote to the case and it is under 15 min old.
  For such a case nothing after applyall reads the page again (finish, checkall and the final photo-vs-rows check all use it), so a
  person editing the case in Merimen between applyall and the end of finish (seconds to a few minutes) is not seen by this run. The
  case is not submitted by the worker; the person checks it in Merimen before submitting. Accepted while `APPLYALL` is off by
  default.

## Detailed Implementation Plan
Files (as built on branch `claude/project-thread-z52ma7`):
Item 8 has no problem of its own: it records items 2-7 in the playbook. Every `.mjs` change has a test that runs its page
function in Chromium on a fixture page (addparts, delrow, selcheck) or the whole script on the fake Merimen (applyall).
1. `tools/batch/mrm.py`: `GAP` (from env `START_GAP`), `_stagger(clock, sleep)` (exclusive `flock` on `~/mrm-bot/state/last_start`; waits only
   when 0 < last + gap - now <= gap, so a clock that jumped back, which makes that value larger than the gap, never waits; a file it cannot parse is rewritten);
   `run(*a, timeout, env)` calls it after `sync_session()`; `logged_in()` / `wait_login()` call it before each node start;
   `safe(..., env)`; `selcheck.mjs` in `READ_ONLY` (the scripts `safe()` may run again after a relogin on the worker;
   the gap applies to them as to every script). `mac_run._gap` docstring corrected. Test `worker/tests/test_mrm_stagger.py` (gap kept across calls, clock jump back, bad file, run() calls it).
2. `tools/mrm-bot/addparts.mjs`, `worker/autopilot_worker/merimen_step2.py` `_ADD`: PDS or PPN. Test
   `worker/tests/test_saved_manual_rows.py` (a page with a saved PPN row: no second add).
3. `tools/mrm-bot/delrow.mjs` bracket fallback; `side_guard.not_deleted`; finish.py `NOT DELETED` line; `mac_run._STOP` gains
   `NOT DELETED, delete by hand`. Tests `test_thatcham_delete.py`, `test_mac_run.py::test_parse_a_delete_left_on_the_page_is_a_stop`.
4. `side_guard.thatcham_extra`; finish.py `one()` builds `gone` from plan deletes present on the page plus `thatcham_extra`;
   checkall.py uses it (`DOOR?` / `WINDSCREEN?`); finish.py's worker-only post-checkall delete removed. Test `test_thatcham_delete.py`.
5. `tools/step2/hinge_cmt.py` `REGULATOR`, `regulator_cmt`, `regulator_rule`; finish.py calls it. Tests in `worker/tests/test_hinge_cmt.py`.
6. `tools/mrm-bot/selcheck.mjs`, `tools/step2/tick_check.py`, apply_plan.py `_selcheck`, `tick_readback(p, c, e, o)` (plate, case id, ext id, tickall's output) replacing the
   selstate read-back (selstate.mjs stays for checkall's `sel_<P>_now.json`). Tests `test_tick_check.py` (lines, CM is a stop,
   parse, the source calls, selcheck's page function on a fixture page).
7. `tools/mrm-bot/applyall.mjs`; apply_plan.py `FRESH`, `applyall_on`, `_applyall_run`, `applyall`, `sel_lines`, `price_manual`
   (shared by both paths); applyall.mjs imports `PRESS_AS`, CM counts with CP; `mac_run._apply_clean` accepts `applyall done`
   (test `test_an_applyall_run_counts_as_landed_when_its_manual_rows_are_on_the_page`); finish.py `FRESH`, `fresh()`, `DIRTY`; checkall.py `REUSE`, `ROWS_STATE`; fillprices.py `ROWS_STATE`;
   setup.sh. Test `test_applyall_fake.py` with `fake_merimen.py` (HTTPS fake Merimen, real Chromium): two `APPLYALL=1` runs, the
   second adds no row; the old chain end to end behind `FAKE_MERIMEN_SLOW=1` (it takes about 4 min, so CI skips it).
8. playbook/07, playbook/08, synced copies (`sync-playbook.mjs --check` in CI).
