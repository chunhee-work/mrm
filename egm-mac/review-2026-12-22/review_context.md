# Workflow review 2026-12-22: context for reviewers
Settled owner decisions: `egm-whole-2026-12-18/review_context.md` and `egm-mac/owner_rules_context.md`. They are not findings.
Rows settled in `egm-whole-2026-12-18/goldfish_review_report.md` (S1-S53, E1-E3) stay settled.
Later owner decisions:
- 2026-12-19: part-price reference on an even count = the upper-middle value (keep). Real plates in `tools/merimen-part-prices-data.md` are accepted.
- 2026-12-20: naming desk saves a name with Enter or when the box is left; no timed auto-save. Front Pillar Inner = Broken.
- **2026-12-22: "It all should be automatic, should never stop and ask user".** It replaces the 2026-12-05 line "keep the worker's safety-check
  stops". Still valid beside it: what stops a case is shown on the case with its reason (2026-11-30). The rule as built:
  `egm-mac/design.md`, "What stops a case".
- **2026-12-23, about a flag "check before submitting" on a finished case: "never this, when done then it's done".** A finished case says Done and
  nothing else. The worker's notes stay in the database (`case_events`) for us; that the website does not show them is decided, not a finding.
- **2026-12-23: "i dont want u to change any UI, unless it's bug".** The website keeps the look and the words it has on `main`. A finding about a
  page is valid only when the page is broken or says something that is not true; a new text, flag, list or question is not a fix.
- 2026-12-15: planner keeps web search; one mail to the operator per stop that only we can fix (built 2026-12-22, `worker/autopilot_worker/alerts.py`;
  the three mail settings of the host are `plan.md` N1.9); slots stay 20.
- A read-only re-open check after case create and a "close case" button for a blocked plate are separate plans, not built yet.
- 2026-12-15, built 2026-12-23: nothing is created in Merimen while a case of the plate is open there, whoever made it.
Host: macOS, the worker's Python is 3.10 or newer (`setup.sh` checks it; CI also compiles the production Python files on 3.9). The database, the
live host's switch values and Merimen itself cannot be seen by reviewers.

Accepted with the change of 2026-12-22, not findings (each is written down where the code is):
- A wrong price, a door side no photo shows, a part code the catalogue does not have, photos still short, a finding of the last checks: a note on
  the case's record, not a stop. A person submits in Merimen.
- A script that hangs for its full 2 hours can use up to 9 tries. The firm's first member gets the "stuck" mail after 15 minutes.
- A photo that is short and has the same name as another one is never guessed; a photo a person deleted by hand in Merimen is sent again at the
  next 「完成」; what a person unticked by hand comes back when a new plan has it.
- A run cut off between the Select Parts save and its read-back does not know what Merimen added by itself in that save.
- With no page of the website open, only the document reads inside the upload's own request run; the others start when a page is opened.
- Closing the photo-name page with text in an open name box loses that text, as before this change.
- Parts the worker takes off again after changed photo names (`tools/step2/replan.py`): a manual row a person added with the same name,
  quantity and comment as one of the worker's own cannot be told apart; what Thatcham added in a run that was cut off before its read-back,
  or in the round of Next, counts as somebody else's and stays; with `APPLYALL=1` only the ticks of the plan are recorded. `APPLYALL` stays
  off until a clean live run.
- A newly saved login is checked at most 3 times (at once, after 1 minute, after 20 minutes). The Connection card asks for the state only during
  the first 3 minutes after a save; later it shows the state at the next page load. A save of names only during a check renews its time stamp.
- `retryStopped` starts the count of tries at 1 again. A stop of kind `check` has no button; the "close case" button has its own plan.
- The old in-worker Merimen steps (`WORKER_MAC_SCRIPTS=off`) are not touched and not reviewed: whether they are removed is an open question for
  the owner.
- Not proven on the live site, only on fake pages and in unit tests: photos sent again in Phase B, the take-off of ticked parts, a create whose
  case the worklist does not show, how an empty worklist looks, which page follows the create's save, two messages in one box, a tab of its own
  for a new login beside a session of an earlier Merimen user. The pull request says so.

Accepted with the second round (2026-12-23), not findings:
- Step 2, run again: a person's own quantity 2 on the second row of a pair's name goes back to 1; what Thatcham adds in the round of Next is not
  read back; rows that cannot be read before a take-off are not compared; a price a person typed on a catalogue row that has none is not kept
  (the catalogue is the rule for catalogue rows).
- Photos: two photos of one name of which one is missing are not guessed. A photo whose upload ran over its limit and lands later stays at the end
  of the list with its final name; the case says so.
- Login: for a firm that has no typed login since this change, an open live session is accepted as it was before (nobody knows its user yet).
- A line of the second document check that an earlier read wrote stays on the case after a new read.
- Step 11 (car-model report) stays on the worker (playbook 09).
- A mail about cases that are being tried again is a candidate, not a gap (`plan.md` §A4).

Accepted with the third round (2026-12-23), not findings:
- Step 2: a price a person types while the worker is between adding the rows and its last look is named in a note, not kept. In the run that adds a
  row, a price that did not land can be named twice. A Select Parts page whose Save kept nothing is put back and never passed: turning every part into a
  manual row could bill parts twice when a slow Save lands later.
- Step window: while Phase A runs, it stays on its first Merimen steps, because the batch scripts write their lines at the end.
- Photo page: two tabs on the same photo can show one "changed elsewhere" message.
- Chrome: a hanging Chrome is never closed by the worker (`CLAUDE.md`). Two short silences about 30 minutes apart in a quiet night can give one
  mail too many. For a worker that is stopped the page's sentence goes after 5 minutes.
- Same plate: a second case of one claim is not put back by the operator; a new claim is released by the operator with the mark
  `create_ok_<PLATE>` (`worker/README.md`). A first case that was deleted or has failed after a Create with no known result holds the plate for
  3 days.
- The marks against a second Merimen case are files on one disk until the rest of `plan.md` N1.2 is built (the database knows since round 4 only that
  Create was pressed with no known result); the planner's list of denied folders is made when the run starts (`plan.md` N1.1); the worker does not
  restart itself after a pull (candidate, `plan.md` §A4).
- `APPLYALL` and `LABOUR_TABLE` are off and stay in the code until the owner decides (`plan.md` N1.11). Findings that need one of them switched on are at
  most a Nit.
- The candidates in `plan.md` §A4 are known and not decided. Naming one of them again is not a finding.
- The test case 22322366 of `CLAUDE.md` holds a real claim. The owner was asked on 2026-12-18 which case is allowed for tests.

Accepted with the fourth round (2026-12-23), not findings:
- Create: a new accident of a car whose earlier case is still open in Merimen stops for our side too; the operator compares the at-fault cars. A create
  mark of another batch folder that nobody can read holds the plate for 3 days. What the account's personal worklist does not show is not seen (risk
  row of the design).
- Documents: while the list does not load nothing is uploaded blindly (owner, 2026-12-14: a list that is short or unreadable never stops a case). While
  none of the case's documents is in Merimen, Phase A is put back twice, then goes on with a note.
- Photos of an upload that had to be killed at its time limit are not sent again by any run (never the same photo twice, owner 2026-11-29); a note names
  what is missing.
- Step 2: when a ticked part has no row on the estimate, Next is pressed once more on every run, also the first one. In 20 of 217 submitted estimates a
  ticked part has no row at all, so those cases pay for one more press. On a page where no part was ticked before the run, a Save that lost two or more
  new parts twice counts as a Save that kept nothing: put back, never passed.
- Waiting at night: work that nobody can take is looked at after 30 minutes, after 1 more hour, then every 2 hours (`doorbell.py`). A case that waits
  for another case of its plate costs the same looks. A ring that R2 did not take is made up for by the next query of that website server; when that
  server gets none, the next write of anybody or the daily look finds the work.
- The keys of the two AI services stay in the scripts' environment on purpose (`test_agent.py` pins it).
- Stopped cases are started again with a command (`python -m autopilot_worker.again`), not on a page.
- The number of planner runs a case with refused plans can use has no limit of its own (candidate, `plan.md` §A4).

Measured, so not to be raised again without a new measurement:
- In Chromium a page function waits while a form is on its way (a pending main-frame navigation), so a script can neither give up nor press OK
  again in that time. The tests that show it are in `tools/mrm-test`.
- A new connection to a running Chrome (`connectOverCDP`) waits until every tab of it has its server's answer, and gives up after 30 s. Such a
  script has done nothing, so starting it again is safe (`tools/batch/mrm.py`, `HELD`).
- A page that uploads goes on sending after the script that opened it is gone; closing the page ends it.
- Names of parts, on 217 submitted estimates (`tools/mrm-bot/labour_all.json`, 5,429 ticked parts) and the real rows of
  `tools/merimen-part-prices-data.md`: a label on Select Parts reads `CODE [bracket] Name (number)`, its row on the estimate `Name [bracket]`, without the
  bracket for `[All]`; "- as above -" is a variant of the item with the same code. `side_guard.part_names` finds the exact row name for 4,776 parts.
