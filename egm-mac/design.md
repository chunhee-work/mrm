# The website worker runs the Mac batch scripts (rev 26, 2026-12-22)

- **Status:** built. The first real case went through the website on 2026-11-30 (`plan.md` §A2); the worker runs on the Mac mini since
  2026-12-02.
- **This revision** replaces rev 24 in full and describes the system as it is now. New in it: the worker no longer stops a case to ask the
  firm's user for a decision about the Merimen work (owner, 2026-12-22). What is decided and not built yet is in "Detailed Implementation
  Plan" and in `plan.md` §A4.
- **Binding:** `egm-mac/owner_rules_context.md` (owner decisions) and `playbook/` (how each Merimen step is done).
- **Related:** `egm-260/design.md` (Step 2 in detail), `web/DECISIONS.md` (technical decisions by date), `worker/README.md` (setting up
  and running the host, main switches). Reviews: `egm-mac/goldfish_review_report.md`, `egm-mac/resolve-2026-12-15/`,
  `egm-mac/review-2026-12-22/`. Older revisions are in the git history.

## Words

| Word | Meaning here |
|---|---|
| Merimen | The insurers' claims website. It has no API: a script fills its pages in Chrome |
| Worklist | Merimen's list of an account's open cases. The personal worklist shows a case only once it has an Adjuster |
| Firm | A customer of the website (`org_id` in the database). It saves one Merimen login, which is one Merimen account |
| Operator | The person on our side who looks after the worker: today the owner |
| Worker | `worker/autopilot_worker`, one Python process on the owner's Mac mini. It takes jobs from the database |
| Job | One row of the table `jobs`: `intake`, `photo_model`, `phase_a`, `phase_b` or `checks` for one case |
| Slot | A place for one running job; 20 on the Mac mini (`WORKER_SLOTS`) |
| Batch scripts | `tools/batch/*.py`, `tools/step2/*.py` and the browser scripts they call, `tools/mrm-bot/*.mjs`. The owner also runs them by hand |
| Batch folder | `~/mrm-bot/worker_batches/<case id>/`: the files of one case, laid out as the scripts expect. `~` is the worker's own HOME |
| Mark | A small file in the batch folder that says what an earlier run already did |
| Playbook | `playbook/*.md`, the owner's rules for every Merimen step |
| 「完成」 | "Done": the button a user presses after checking the photo names |
| Phase A, Phase B | The Merimen work before and after 「完成」 |
| Step 1, Step 2 | Step 1 reads the documents (on the website). Step 2 chooses parts, labour and prices (Merimen's pages Select Parts and Estimate Details). The step numbers inside `phase_a.py` are a numbering of their own, used only in the section "Phase A" |
| Catalogue | The parts Merimen offers for the car model, saved as `~/mrm-bot/s2/cat_<PLATE>.json` |
| Planner, plan | A headless Claude Code run that writes which parts, labour and prices the estimate gets: `~/mrm-bot/s2/final_plan_<PLATE>.json` |
| Head start | A planner run that starts in Phase A, before the user has checked the photo names |
| Put back | The job goes back to the queue and starts again later by itself |
| Try | A start of a job that counts towards the job's limit (9; photo model 3) |
| Timeline | The event lines of a case on its page (table `case_events`) |
| Note | One line on the finished case: something a person looks at before submitting |
| Stop | The job has ended and goes no further without a person |

## Problem statement

An adjusting firm types every motor claim into Merimen. By hand this takes 15 to 20 minutes a case (`plan.md` §1). The owner's Mac does
most of it with scripts that a person starts, watches and corrects. The website's customers have no such Mac and no such person: their
cases must run day and night with nobody watching.

There were two problems:

1. The first worker had its own, rewritten Merimen steps. Every playbook rule then existed twice, and the two copies became different.
2. The scripts were written for a person who reads their output. The worker turned their findings (a price that differs, a door side no
   photo shows, a missing photo) into stops that asked the firm's user to decide or to press a button. Such a question needs the
   estimate open in Merimen, which the user does not have in front of them, and the case waited.

## Goals and non-goals

**Goals**
1. A case goes from upload to "Ready to submit in Merimen by hand" without asking the user for a decision about the Merimen work. The user
   uploads, checks the photo names and presses 「完成」.
2. A case waits for its user only for what nobody else can supply (first table of "What stops a case").
3. There is one set of Merimen steps and one set of rules: the scripts and the playbook of this repository.
4. Nothing is skipped silently. What the worker could not do, or guessed, is listed on the finished case's page.
5. One claim never gets a second Merimen case, because Merimen cases cannot be deleted. The worker never submits to the insurer.

The long-term targets are 3.5 minutes per case from upload to ready (the user's naming time left out) and 100 cases at once (owner,
2026-12-02 and 2026-12-05). Today 20 cases run at once, and the time per case has not been measured since the two lanes of Phase A; see
"Risks and mitigations".

**Non-goals**
- Submitting a case to the insurer. A person does that in Merimen.
- Merimen steps written in the worker itself.
- Rules that hold only on the worker. A changed rule goes into the playbook and the scripts, so the owner's own runs follow it too.
- Parts of the owner's Mac flow that the website replaces or does not offer: WhatsApp intake, the reading agents of Step 1, the Google
  Sheet row, push notifications, the car-model report as a page.

### Cost and proof

- **Cost:** about US$1.05 (RM4.4) of AI per case, measured in the production database on 2026-12-08: reading the documents US$0.15, one
  plan US$0.80 to 0.89, the odometer US$0.02 to 0.07. The target is at most US$2.5 (`plan.md` §A1). A head start that is not used, or a plan
  made again, adds about the cost of one plan. A retry uses the finished plan again and adds nothing. The highest cost is nine plans, about
  US$8, for a case whose plan is refused at every try.
- **Acceptance test:** ten real cases in a row, each checked by the owner in Merimen (`plan.md` N2). Not done yet.
- **Numbers to watch:** cases that end without a stop, notes per case, minutes per case, AI cost per case. All four can be read from
  `case_events` and `llm_calls`; no page adds them up yet.

## Architecture

### Components and data flow

```
 user ─1─▶ website ─2─▶ database ◀─3─▶ worker ─5─▶ batch scripts ─6─▶ Chrome of the account ──▶ Merimen
              └────2─▶ file store ─4─▶ worker ─5─▶ planner
```

1. Files, corrected photo names, 「完成」.
2. The case, its files, and the jobs `intake` and `photo_model`.
3. The worker takes jobs and writes job states, timeline lines and notes; the website shows them. The jobs `phase_a`, `phase_b` and
   `checks` are queued by the worker itself, `phase_b` when it sees that the user has pressed 「完成」.
4. The case's files, copied into the batch folder.
5. Settings go in as environment variables; printed lines and an exit code come back. The planner gives back a plan file.
6. The scripts fill Merimen's pages.

| Component | What it does | Code |
|---|---|---|
| Website, on Vercel | Upload, document reading, photo-name page, case timeline, the list of notes | `web/`; stops, timeline and notes in the user's language: `web/src/lib/case-stop.ts`, `case-text.ts`, `case-notes.ts` |
| Database (Neon), file store (Cloudflare R2) | `cases`, `jobs`, `case_events`; the uploaded files | |
| Worker | Claims jobs, writes the batch folder, runs the scripts, turns their printed lines into timeline lines, notes, put-backs and stops, logs in | `worker/autopilot_worker/`: `mac_phase.py` (the two phases), `mac_run.py` (running a script, reading its lines), `mac_batch.py` (the batch folder), `jobs.py` (tries and waits), `relogin.py`, `login_flow.py` (login), `alerts.py` (mails) |
| Batch scripts | All work in Merimen except the login. A second run makes no second case and sends no document or photo that is already there; report, rates and report texts are saved again | `tools/batch/`, `tools/step2/`, `tools/naming-desk/` (photo names), `tools/mrm-bot/` (one browser script per Merimen page) |
| Planner | Decides parts, labour and prices from the catalogue, the photo names and the playbook. It never touches Merimen | `mac_plan.py`, `mac_headstart.py`; prompt: `tools/step2/slim_brief.py` |
| Rules checkout | A clone of this repository on the Mac mini (`RULES_DIR`). Scripts, playbook and planner run from it; the worker pulls `main` before a job when no script runs | `rules.py` |

Each file says in its first lines what it holds. Tests: `worker/tests/`; `test_*.py` beside the scripts; `tools/mrm-test/` (browser scripts
against fake Merimen pages, workflow `merimen-forms.yml`); `web/src/**/*.test.ts`, `web/test/`, `web/e2e/`.

### The jobs of one case

| # | Who | What happens | Result |
|---|---|---|---|
| 1 | User, website | Uploads the files. A firm with several workshops confirms the case's workshop | Case and files saved |
| 2 | Website, `intake` | Reads the documents (`web/src/lib/scan-case.ts`, `read-docs.ts`) | `cases.case_data` |
| 3 | Worker, `photo_model` | The on-site photo model suggests a name for each photo | Names on the photo-name page |
| 4 | Worker, `phase_a` | Creates the Merimen case and fills everything that does not depend on the final photo names | A Merimen case with report, rates, texts, documents, photos |
| 5 | User | Checks the photo names (also while 4 runs) and presses 「完成」 | Final names |
| 6 | Worker, `phase_b` | Final photo names, parts, labour, prices, comments, last checks | "Ready to submit in Merimen by hand" |
| 7 | Worker, `checks` | Deletes the case's files from the Mac mini | Case done; its page lists the notes |
| 8 | A person | Looks at the notes and submits in Merimen | |

### Phase A

`tools/batch/phase_a.py` prints a line `== <number> …` for each step. Steps 1 to 4 run in order. Then two lanes run at the same time:
lane 1 = 5, 6, 12, head start, 7; lane 2 = 9, 8, 10, 11. Step 12 waits for step 9.

| Step | Work | If it does not go through |
|---|---|---|
| 1 | Car model | Goes on with the closest option of Merimen's list; a guess across model families is a note. A make Merimen does not list stops the case, a model list that did not load puts the job back (see "What stops a case") |
| 2 | Photo model | Nothing to do: job 3 did it |
| 3 | Create the case. The scripts write the mark `create_submitted_*` before the submit and `create_next_*` right before Next is pressed | See "What stops a case" |
| 4 | Read the case's two Merimen numbers from the worklist, or take the ones the create printed | See "What stops a case" |
| 5 | Adjuster Report | Done once more. Fields that stay empty: a note. Report still not saved: Merimen then gives no catalogue (step 12), so the job is put back |
| 6 | Discount and labour rates; reads the betterment (the percentage Merimen takes off new parts for the car's age) | Set once more inside the step, then a note |
| 7 | Report texts, read back after saving | Done once more, then a note |
| 8 | Document upload (what is there already is skipped) | What is missing is sent once more inside the step, then a note names it |
| 9 | Final names and photo plan from the model's names | Put back |
| 10 | Photo upload with the model's names | Done once more, then left to Phase B, which sends what is missing |
| 11 | Car-model report file | Goes on without a note: the website does not use this file |
| 12 | Catalogue, and a draft plan for the planner | No catalogue: put back. No draft plan: goes on, Phase B makes a new one |

"Done once more" for steps 5, 7 and 10 is a second run of `phase_a.py` in the same job: steps 1 to 4 find the case again, then only the
steps that failed and the steps that need them run (for example `REDO=5,6,12,7` after a report that was not saved).

Colour and odometer come from the documents, then from Jev (a small outside model that answers multiple-choice questions about a photo),
then from a second reader (the planner's program with only its Read tool). An unknown odometer is entered as 0; an unknown colour is left
as Merimen has it. What the worker worked out by itself is listed on the case as `Guessed: …`, at most 6 lines.

### Phase B

1. `phase_b.py` compares Merimen's photo list with the case: it sends missing photos (at most twice each), renames, sets the order. It
   writes a record before every change, so a run that was cut off goes on from there. Tested on fake Merimen pages only (2026-12-22):
   somebody watches the first live Phase B that has a missing photo.
2. The planner makes the plan. A head start is used as it is when no photo name changed, and revised when some did. A full plan is made
   when there is no head start, then beside the photo work, or when the rules commit has changed since. So a merge to `main` can cost the
   waiting cases a full plan.
3. `apply_plan.py` ticks the parts on Select Parts, opens Estimate Details, adds the rows Merimen does not offer, and sets paint,
   quantities, comments and prices.
4. `finish.py` deletes the rows the plan wants gone, and doors, front windscreen and inner boot-lid lamp that no photo shows and the plan
   did not tick. Any other row without a photo is a note. It then sets prices, quantities, comments and door hinge texts by rule and runs
   the last checks.

A second run for the same photo names applies nothing twice: marks say which names the plan was made for, applied for and finished for.

When the user changes photo names after the parts were ticked, the plan is made again, and the worker takes off what its own earlier run
put there and the new plan does not have (`tools/step2/replan.py`). A row that stood for both sides goes back to one side when the other
side gets its own row. This take-off leaves what a person ticked, added or changed, and what Thatcham added for a part that stays. A price
a person typed goes with a row that is added again. The rules of `finish.py` still apply to every row, a person's too: the deletes above,
the fixed quantities, and the catalogue price on catalogue rows.

### How the worker drives a script

- **One process per run**, in its own process group, with a time limit of 2 hours. Each browser script inside has a shorter limit of its
  own.
- **Settings go in as environment variables** (`mac_run._env`): the batch folder, the account, the address of the account's Chrome,
  Manager and Adjuster names, `MRM_WORKER=1`. The worker's own secrets are removed first.
- **Results come back as printed lines and an exit code.** 75 = logged out, 76 = the account's Chrome went away, 124 = over the time
  limit, any other code but 0 = the script failed. The line patterns are in `mac_run.py`; `worker/tests/test_script_texts.py` compares each
  of them with the source of the script that prints the line.
- **A script that could add something twice** (create, documents, photos, manual rows) reads Merimen first. A logout or a crash ends the
  run; the next run starts by reading.
- `MRM_WORKER=1` turns on what only an unattended run needs: exit 75 instead of waiting for a hand login, the take-off of the worker's
  own earlier ticks, notes instead of questions.

## What stops a case

Two rules decide (owner: "It all should be automatic, should never stop and ask user", 2026-12-22):

1. **A step that does not go through is done once more in the same job. If the case can go on without it, it goes on with a note.**
2. **If the case cannot go on without the step, the failure is ours.** The job is put back and tried again by itself; the user is asked
   for nothing.

### The case waits for its user

| What | What the user does | What starts the case again |
|---|---|---|
| A document is missing: not uploaded, or a field Merimen needs is in none of the documents | Uploads it | The upload: the documents are read again |
| A file cannot be used: empty, broken, too large, too many pages, or a zip the website refuses | Sends another file | The upload |
| The case's workshop, when the firm has several | Confirms it on the upload page | The confirmation |
| 「完成」 | Checks the photo names, presses the button | The press |
| No Merimen login saved yet, or the Details page or the signed authorisation is not complete | Completes them | Saving: cases that wait start by themselves |
| A Manager, Adjuster or workshop name that Merimen's list does not have, or none saved | Corrects it on the Details page | Saving: every case of the firm that stopped for it runs again |
| The Merimen login: password rejected, account locked, a code asked for, or a newly saved login that got no clear answer in 3 checks over about 21 minutes | Saves the login again on the Connection page | The login works |
| No credit left when a case is started or its documents are read again | Buys credits | The user starts the case, or presses Read again |

### Somebody on our side looks at the case

The worker may be about to create a second Merimen case, which could not be deleted. The user sees one sentence that asks for nothing, and
no button.

| What | When |
|---|---|
| Another case of the website already made an open Merimen case of this plate; or new open cases of the plate appeared since this case pressed Create | At once |
| Create was pressed and nothing shows whether a case came out of it | After 4 tries (30 s, 2 min and 10 min apart) |

### The worker tries again by itself

| What | Tries | After the last one |
|---|---|---|
| A script crashed, failed or ran over its limit; the account's Chrome went away during the run; a Merimen page did not load; Merimen refused the form; the Adjuster Report was not saved; no catalogue; no plan; a file could not be read; the worker crashed | 9, with waits of 30 s, 2 min, 10 min, 30 min, 1 h, 2 h, 4 h, 4 h (about 12 h) | Stop "on our side" |
| The car make is not in Merimen's list; the case data would give the same refusal every time | 1 | Stop "on our side" at once |
| The car's colour could not be read from any photo | 3 | A note; the colour stays as Merimen has it |
| The photo model fails | 3 (30 s, 2 min) | The user names the photos by hand; Phase A goes on |
| Reading the documents fails on our side (website) | 6 over about 1 h 45 min; 3 when a read timed out | The case fails, the credit comes back, the user can press Read again |
| Logged out of Merimen; another case of the same plate is running or open; the firm's Chrome is starting, or the firm has none; the worker was restarted | Not counted | It waits as long as the reason lasts |

### The case goes on with a note

- **Phase A:** report fields that stayed empty, rates, report texts, documents, a model guessed across families. Colour, odometer, town,
  labour type and other values the worker worked out stand in the list of guesses.
- **Phase B photos:** a photo that is short, out of order or not renamed after the second run.
- **Phase B estimate:** a Select Parts save Merimen did not confirm; a part code the catalogue does not have (planned again once, then
  left out); a row, quantity, comment or price that was not written; a price with no exact reference, or from fewer than 5 reference
  rows (`PRICE CHECK`); a door hinge whose side no photo shows (`HINGE CHECK`); the findings of the last checks; the planner's doubts.

### What the pages show

A stop is one event line; `web/src/lib/case-stop.ts` sorts it into four kinds. `names` and `workshop` show a button to the field to
correct. `check` (somebody on our side looks) and `ours` show a sentence and ask for nothing; `ours` also offers Try again and Delete. A
case that is being retried shows "Trying again by itself" from the third failed try on. A crash keeps the exact text `Worker error`,
which the Delete rule reads.

### The notes on the finished case

- The worker writes one line `NOTE <text>` per finding beside "Ready to submit in Merimen by hand", at most 24; the last one then says how
  many more there are. The planner's doubts follow as lines of their own.
- The done case's page shows them under "Check these in Merimen before you submit" in the user's language; the text of doubts and guesses
  stays English. The case list shows "Check first" for 7 days on a case with notes; doubts and guesses alone do not count.
- A put-back or a stop writes no notes. The list holds what the run that finished the case found, the kept notes of Phase A and, when only
  the last checks ran again, the kept notes of the earlier apply run.

## Host, Chrome and login

- **Host.** One Mac mini, launchd service `com.apc.worker`. The worker's HOME is the folder `apc-worker/home` in the owner's home, so the
  worker's `~/mrm-bot` is not the owner's.
- **Chrome.** One Chrome window per Merimen account. Each browser script opens its own tab, so a case can have several tabs open at a time.
  The worker uses ports from 9322 on; 9222 to 9225 are the owner's own windows. Three settings belong together: `WORKER_ORG_ACCOUNTS`
  (which account a firm uses; needed from the second firm on), `WORKER_ACCOUNTS` (on which port the worker logs that account in) and
  `MRM_PORT_ACCOUNTS` (on which port the scripts work).
- **A Chrome for each new firm** can be started by the worker itself (`chrome_ports.py`, switch `WORKER_CHROME_AUTO`, off until its own
  rollout ends).
- **Rules pull.** Before a job the worker pulls the rules checkout and installs the browser scripts into `~/mrm-bot`, but only while no
  script runs. A job that starts beside a running script keeps the old commit. About every 2 hours new starts are held for at most 10
  minutes to make room for a pull. The first job after a worker restart always pulls. The worker's own Python code changes only at its
  next restart.
- **Doorbell.** The website writes a small file to R2 when there is work. The worker looks at that file, not at the database, so the
  database can sleep (`doorbell.py`). A job or a login check that was put back for later wakes the worker at its time.
- **Login.** The worker logs in with the firm's saved, encrypted login when a job needs Merimen. After a logout it logs in again at once
  and keeps trying until it works, with no limit (owner, 2026-12-15). The job is put back without losing a try and starts again within
  30 s to 15 min. This ends only when Merimen rejects the password, locks the account or asks for a code. Then nothing is typed until the
  user saves the login again, so that we do not lock the firm out.
- **A newly saved login** is checked by one login. When Merimen gives no clear answer, the check is done again after 1 minute and after 20
  minutes (Merimen locks an account for 15). Only the third unclear answer asks the user to save the login again. The worker opens the
  firm's Chrome when it is not running, and a tab of its own when the open one shows no login form. A session of the firm's earlier
  Merimen user is never taken for the new one: the new user is typed in a tab of its own, and the tabs of the earlier one are closed. When
  nothing could be typed for 10 minutes, the operator gets a mail.
- **Worker restart.** On a stop signal the worker takes no new job and ends the running scripts at once. Their jobs go back to the queue
  without using a try and later go on from what Merimen shows. The time limits are in `worker/README.md`.

## The planner

- It runs `claude -p` in the rules checkout with a short prompt (`tools/step2/slim_brief.py`), at most 900 s per try, 3 tries on a busy
  API. It can read, search, write and edit files, search the web, and start one shell command, the price lookup script. It has no browser
  script and no git.
- It writes only in its own folder for this run. The worker checks the plan and copies it to its place. The batch files it may read are
  compared before and after; when one changed, the worker restores it and plans once more.
- The text it reads comes from customers' documents and can hold instructions. That is why the price lookup is the only script it can
  start, and why the folders of other cases are denied to it. A web search remains as a way for that text to leave the host.
- It keeps no transcript of a run (`CLAUDE_CODE_SKIP_PROMPT_HISTORY=1`, since 2026-12-22).
- At most 6 head starts run on the host at once (`WORKER_HEADSTART_MAX`); a case above that plans in Phase B.
- The case page never names the vendor of the model (owner, 2026-12-01).

## Several cases at once

- Up to 20 jobs run side by side, each with its own tabs and batch folder. Browser scripts of one account start 0.5 s apart; six in the
  same instant once logged the account out.
- **Same plate:** many files of the scripts are named by plate, so two cases of one plate never run together on the host, whichever firm
  they belong to (owner, 2026-12-05). The second waits until the first is done or deleted. A first case that stopped still holds the plate:
  for the same firm once it has a Merimen case, for another firm from its first Phase A run on, even after it has failed.
- **Same claim twice:** the marks `create_submitted_*` and `ids.txt` stay in the batch folder for ever. With them a claim uploaded a second
  time is found before Create is pressed, as long as its first Merimen case is still in the account's worklist.

## Files kept and deleted

When a case is done, `mac_phase.purge` empties its batch folder at once: documents, photos, case data, logs. It keeps the files named in
`KEEP_AFTER_DONE`: plates, Merimen numbers, the Merimen account name, the plan, what the worker ticked and the notes; no customer names, IC
numbers or addresses. Folders of deleted cases are emptied within about 2 hours.

Two things stay outside the batch folder:
- **Files named by plate** in `~/mrm-bot` (catalogue, plan, photo plan, the rows read from Merimen): parts, prices and Merimen numbers, no
  customer names. The next case of the plate overwrites them.
- **Planner transcripts** from before the worker's first restart with this version (`~/.claude/projects/`). They can hold case data. Claude
  Code deletes them after 30 days.

## Pause and rollback

- **Hold all Merimen work:** stop the worker. Queued jobs wait.
- **Take back a script or a rule:** revert the commit on `main` and restart the worker: its first job pulls. Without the restart the revert
  arrives with the next pull, on a busy host after 2 hours or more. The timeline line `Rules: <commit>` shows which commit a job ran on.
- **Take back worker code:** revert, `git pull` in the rules checkout, restart the worker.
- **Not a rollback:** `WORKER_MAC_SCRIPTS=off`, the switch to the worker's old Merimen steps. Nothing stops those steps from taking a case
  the scripts have started, and they follow outdated rules and do not read the scripts' marks.

The steps to set up a new host are in `worker/README.md`, first section.

## Alternatives considered

| Alternative | Why not |
|---|---|
| Keep Merimen steps in the worker | Each rule exists twice, so every correction has to be made and tested twice, and the copies become different. Decided against by the owner on 2026-11-29 ([PR 180](https://github.com/chunhee-work/mrm/pull/180)) |
| Send the cases to the owner's own Mac runs | Needs a person at that Mac for every batch; the website takes cases at any hour |
| The worker on a cloud machine (used until 2026-12-02) | The provider paused that machine for up to 14.5 minutes at a time. The Mac mini is always on ([PR 239](https://github.com/chunhee-work/mrm/pull/239)) |
| Chrome in a cloud browser service (Browserbase) | The scripts ran in it unchanged in a test on 2026-11-14 (`plan.md`, "Stage-0 facts"). It is paid by the minute; the owner decided against it |
| A second host | The plate lock, the 0.5 s gap and the marks against a second Merimen case are files on one host. A second one needs a fixed split of the firms between the hosts first. The load test decides (`plan.md` N1.8) |
| One script run for many cases | The scripts share one output and one exit code, so a failure in one case ends or hides the others. One case per run keeps failures apart |
| Files of the scripts named by case instead of plate | Would end the wait between two cases of one plate. It changes every script and the owner's own runs; how often that wait happens is not measured |
| Stop when the worker is not sure (until 2026-12-22) | The user cannot judge a part code or a door side from a sentence, the case waits, and the estimate stays half filled. A note at the end reaches the person who looks at the estimate before submitting anyway |
| Retry without an end | A case that can never pass (a bug, a changed Merimen page) would hold a slot and hide the bug. 12 hours covers a night without anybody |
| A result file with codes instead of printed lines | Every script and more than 20 patterns would change at once. Kept as a candidate (`plan.md` §A4) |
| Planner without web search | Part numbers are checked against the maker's part names; without the search those parts become rows without a catalogue price |

## Risks and mitigations

| Risk | Today | Mitigation |
|---|---|---|
| **A note is overlooked** and a wrong line goes to the insurer | Possible: the worker no longer stops for a price or a side | The finished case's page lists notes, doubts, labour lines Merimen did not keep, and guesses; the case list marks a case with notes for 7 days. A person submits. Planned: the owner checks ten real cases in a row in Merimen (`plan.md` N2) |
| **A second Merimen case for one claim** | The guard knows this host's batch folders and the account's worklist. It misses a first case that has left the worklist, a case made by hand in Merimen, and every case once the disk is lost | "What stops a case", second table. Planned: a wider check before Create (`plan.md` N1.2) and the batch folders in the restore recipe (N1.5) |
| **Nobody notices a stop on our side** | It shows on the case and, with its reason, on the admin page `/admin/flow`; nobody gets a mail. The case goes on holding its plate | Detailed Implementation Plan, phase 1 |
| **One fault hits every case** (a bad commit, a changed Merimen page, a planner that does not start) | Each case is tried 9 times over about 12 hours, and nobody gets a mail meanwhile | A mail while cases are being retried: Detailed Implementation Plan, phase 1. Then "Pause and rollback" |
| **A printed line changes** and the worker reads it wrongly | The worker reads more than 20 patterns; a script change on `main` is live at the next pull. A failure line that no pattern knows is not seen when the script ends with code 0 | Every pattern is compared with the scripts' source (`test_script_texts.py`). Report, rates, report texts, documents, photo list, ticks and last checks count as done only with their own success line. A script that ends with another code is put back; only the second run of `phase_a.py` and the price script inside `finish.py` end in a note. Planned: a pinned rules tag (`plan.md` N1.3) |
| **The planner is misled** by text in a document | It can start only the price lookup script and write only in its own folder. The list of denied folders is made when it starts; files of other plates in `s2` stay readable; a web search can carry text out | A plan is checked against the catalogue, the photos and the price table before and after it is applied. Still open: `plan.md` N1.1 |
| **The long-term targets are missed** | Speed: Phase A took about 4 minutes before the two lanes, no measurement since; a plan in Phase B adds 1 to 5 minutes. Load: 20 slots, 16 GB of memory, 6 head starts, planners in Phase B not limited, one host; never measured | Minutes per case on the timeline (`plan.md` N2), then a load test that decides about a limit for all planners and a second host (N1.8) |
| **The Mac mini fails** | One machine. Jobs come back after 15 minutes without a sign of life, but only a running worker takes them | Planned: a daily sign of life and a written restore recipe (`plan.md` N1.5) |
| **The disk of the Mac mini is full** | 93 % on 2026-12-08. A full disk stops Chrome and every script. An admin page warns from 90 % on; nobody gets a mail | Planned: a mail and a rule for what is cleaned (`plan.md` N1.7) |
| **A second firm gets no service** | It needs its own Chrome: a line in `WORKER_ORG_ACCOUNTS` made by hand, or `WORKER_CHROME_AUTO`, which is off. Without one its cases wait with no end | One of the two before a second firm signs up (`plan.md` N3). A mail to the operator, once per firm (1) |
| **Two cases of one plate from different firms** | The second waits as long as the first is open, perhaps for days | A mail to the operator when the wait passes 4 hours (1). Open question 1 |
| **A hanging script holds a slot** | At most 2 hours per try, up to 9 tries | After 15 minutes without a sign of life the firm's first member gets a mail (1) |
| **Customer data stays on the host** | Planner transcripts from before 2026-12-22 | No new ones are written, the old ones go after 30 days (see "Files kept and deleted") |

(1) No mail leaves the worker until `RESEND_API_KEY` and `EMAIL_FROM` are set on the host, for the operator also `WORKER_ALERT_EMAIL`. On
2026-12-19 they were not set.

Accepted limits:
- When a photo is missing in Merimen and another photo of the case has the same name, the worker does not guess which one it is and writes
  a note.
- What a person removed by hand in Merimen comes back when the plan asks for it. A photo deleted by hand in Merimen is sent again at the
  next 「完成」.
- A document read that has to be done again much later starts only when somebody opens a page of the website.

## Open questions

1. **Same plate.** Should the second case start after some hours although the first is still open, or is the mail enough? A first case that
   stopped on our side blocks every later claim of that car until somebody finishes or deletes it. Needs the owner once a second firm is
   live.
2. **The old in-worker steps.** Remove them from the code, so nobody can switch to outdated rules? Needs the owner. Suggested: yes.
3. **Rules for the values read from the documents (Step 1)** that the worker holds itself (`create_spec.py`, `report_spec.py`,
   `mac_batch.py`). Move them into the scripts, or add a test that compares both? Suggested: a test first.
4. **Finding a new case that has no Adjuster.** Merimen's personal worklist hides it. Test on the spare case
   (`CLAUDE.md`, "Work rules of this repo") whether the full worklist (`PERSONAL=0`) shows it.

## Detailed Implementation Plan

Two items are decided and small enough to plan here. Each is built in its own PR with its own plan issue. Everything else that is planned
has its place in `plan.md` §A4.

### Phase 1: mails to the operator, one per stop on our side and one a day while cases are being retried

**Decision:** the mail per stop: owner, 2026-12-15 ("one mail per stop"). The mail while cases are retried: added by the review of
2026-12-22, because one fault can hit every case and each case stops only after about 12 hours. **Needs on the host:**
`WORKER_ALERT_EMAIL`, `RESEND_API_KEY`, `EMAIL_FROM` (not set on the Mac mini on 2026-12-19). Without them nothing is sent and nothing is
marked as sent.

**Files:** modify `worker/autopilot_worker/store.py`, `worker/autopilot_worker/alerts.py`, `worker/README.md`; create
`worker/tests/test_alert_stops.py`.

1. `store.py`: add the method `stops_for_us(self) -> list[dict]` to `PgRepo`, after `same_car_waits`. It runs one SELECT with the website's
   own rule for a stopped case (`stoppedSql` in `web/src/lib/case-stop-server.ts`) and returns one
   `{"job": int, "case": str, "step": str, "event": int, "message": str}` per row:

   ```sql
   SELECT j.id, c.id, j.step, e.id, e.message
   FROM cases c
   JOIN LATERAL (SELECT k.id, k.step, k.state, k.created_at FROM jobs k
                 WHERE k.case_id = c.id AND k.step IN ('phase_a', 'phase_b', 'checks') ORDER BY k.id DESC LIMIT 1) j ON true
   JOIN LATERAL (SELECT v.id, v.message FROM case_events v
                 WHERE v.case_id = c.id AND v.step = j.step AND v.at >= j.created_at AND v.at > now() - interval '1 day'
                   AND v.message ~ '^(Phase [AB] stopped|Stopped after [0-9]+ tries|Worker error$)'
                 ORDER BY v.id DESC LIMIT 1) e ON true
   WHERE c.deleted_at IS NULL AND c.status IN ('phase_a', 'phase_b', 'waiting_user', 'checking') AND j.state = 'failed'
     AND NOT EXISTS (SELECT 1 FROM jobs o WHERE o.case_id = c.id AND o.state IN ('queued', 'running', 'paused')
                     AND o.step IN ('intake', 'phase_a', 'phase_b', 'checks'))
     AND (j.step <> 'phase_b' OR (c.photos_done_at IS NOT NULL AND c.photos_done_at <= j.created_at))
     AND NOT (j.step = 'phase_a' AND coalesce(c.error, '') LIKE 'photos%')
     AND NOT (j.step = 'phase_a' AND c.status = 'phase_a' AND EXISTS (SELECT 1 FROM jobs i WHERE i.case_id = c.id AND i.step = 'intake'
                                                                      AND i.created_at > j.created_at))
   ORDER BY e.id
   ```
2. `store.py`: add the method `retrying(self) -> list[str]` after it: the ids of the cases whose Merimen step failed 3 times or more and
   still starts again by itself. It is the website's rule for "Trying again by itself" (`tryingAgain` in `web/src/lib/case-stop-server.ts`)
   without the check of the waiting time, and it also finds a job while its next try runs, so the answer does not depend on the moment of
   the pass:

   ```sql
   SELECT DISTINCT c.id FROM cases c JOIN jobs j ON j.case_id = c.id
   WHERE c.deleted_at IS NULL AND (j.step = 'phase_a' OR (j.step = 'phase_b' AND c.photos_done_at IS NOT NULL))
     AND ((j.state = 'queued' AND j.attempts >= 3) OR (j.state = 'running' AND j.attempts >= 4))
   ORDER BY c.id
   ```
3. `alerts.py`, the mail per stop:
   - add the two patterns of `web/src/lib/case-stop.ts` (`classifyStop`): `OURS = re.compile(r"^(Phase [AB] stopped on our side|Stopped after
     [0-9]+ tries over )")` and `USER_MENDS = re.compile(r"Merimen's list has no |profile_incomplete|workshop not matched|workshop_missing")`;
   - add the key `"ours"` (list of strings, the last 200) to `_load` (both returns) and `_save`;
   - in `_check`, after the block that mails the same-car waits: read `repo.stops_for_us()` when the repository has it (an exception =
     an empty list); for each row build the key `<job>:<event>`; skip it when the key is in `st["ours"]`, when `WORKER_ALERT_EMAIL` is
     empty, or when `OURS` does not match and `USER_MENDS` finds something in the message (the user mends it on the Details page); else
     call `_send(cfg, fixed, subject, body)` and, when it returns True, append the key to `st["ours"]` and `ours:<key>` to `done`.
   - Subject: `一个案子停在我们这边 / A case stopped on our side`. Body: `案子 <case> 在 <step> 停了，不会再自己重试。请在后台的 Workflow 页面看原因。 / Case <case>
     stopped in <step> and is not tried again by itself. See the reason on the admin Workflow page.` Case id only: no plate, no firm, no reason text.
4. `alerts.py`, the mail while cases are retried:
   - add the key `"retry_at"` (float, 0.0 when missing) to `_load` (both returns) and `_save`;
   - in `_check`, after the mails of item 3: read `repo.retrying()` when the repository has it (an exception = an empty list). When the
     list is not empty, `WORKER_ALERT_EMAIL` is set and `now() - st["retry_at"] > 24 * 3600`, call `_send(cfg, fixed, subject, body)`; when it
     returns True, set `st["retry_at"] = now()` and append `retry` to `done`.
   - Subject: `<n> 个案子一直在重试 / <n> cases keep failing and are tried again`. Body: `这些案子已经失败 3 次以上，还会自己再试（最多 9 次，大约 12 小时）：<ids>。几个案子同时这样，多半是同一个原因，请在后台的
     Workflow 页面看。 / These cases have failed 3 times or more and are still tried again (9 tries over about 12 hours): <ids>. Several at once
     mostly have one cause: see the admin Workflow page.` `<ids>` = at most 10 case ids; no plate, no firm, no reason text.
5. `README.md`, first section, step 4 of 装一台新机器: name what is mailed to `WORKER_ALERT_EMAIL`, with these two mails in the list.

**Tests** (`test_alert_stops.py`):

- the mails, with a fake repository and mailer as in `test_login_rules.py`: one mail per stop and none on the second pass; none after a
  restart (the state file is read again); a second stop of the same job (new event id) mails again; the four user-mended messages send
  nothing, and a stop "on our side" whose reason quotes one of them does send; one mail for several retried cases, none again within 24
  hours, one again after; without `WORKER_ALERT_EMAIL` nothing is sent or marked, and the mail goes out on the first pass after it is set;
  an exception in `stops_for_us` or `retrying` does not keep the other mails back;
- the two SELECTs, on the test database of `test_claim.py` (`needs_pg`, `run`, `SEED`; how to record a statement: `_same_car_waits_sql` in
  `test_slots.py`). `stops_for_us`: a failed Phase A with its stop event is returned; not returned are a case with a job queued again, a
  deleted case, a stop event older than the job, a stop older than a day, a Phase A whose documents were read again since, and a Phase B
  from before the present 「完成」. `retrying`: a queued job with 3 tries and a running one with 4 are returned; not returned are a queued one
  with 2, a running one with 3, a deleted case, and a Phase B without a 「完成」.

**Done when:** the tests and `python -m pytest worker/tests -q` pass, and after the next worker restart a stop on the spare case sends one
mail.

### Phase 2: the worker refuses a wrong host set-up at start

**Decision:** HOME check, owner, 2026-12-15 (`plan.md` N1.1b); the port check goes with it. **Files:** modify
`worker/autopilot_worker/__main__.py`, `worker/README.md`; create `worker/tests/test_start_checks.py`.

1. `__main__.py`: add `refuse_wrong_host(cfg, env=None, *, platform=None, login_home=None) -> None` after `refuse_unsafe_start`. `env`
   defaults to `os.environ`, `platform` to `sys.platform`, `login_home` to `pwd.getpwuid(os.getuid()).pw_dir`. It returns at once unless
   `platform == "darwin"` and `mac_phase.enabled(env)`. Then it raises `SystemExit` with one sentence that names the setting and the fix:
   - HOME (`env["HOME"]`) and `login_home` are the same folder after `os.path.realpath`: the worker would use the owner's own `~/mrm-bot`;
   - a port in `cfg.accounts` is 9222 to 9225: the owner's own windows;
   - a port in `cfg.accounts` is not a key of `mac_run._extra_ports(env.get("MRM_PORT_ACCOUNTS", ""))`: every case of that account would
     stop.
2. Call it in `main()` directly after `refuse_unsafe_start(cfg)`.
3. `_say_merimen_path`: remove the WARNING about a worker Chrome on port 9222 to 9225. The refusal covers it.
4. `README.md`, first section, step 5 of 装一台新机器: add the three settings with which the worker does not start.

**Before merging**, read the three settings of the running service on the Mac mini (`HOME`, `WORKER_ACCOUNTS`, `MRM_PORT_ACCOUNTS`; no
others, because the same list holds secrets) and check that they pass. A failing check would keep the worker down after its next restart.

**Tests:** each of the three refusals; the Mac mini's settings pass; Linux passes with any setting; `WORKER_MAC_SCRIPTS` off passes.

**Done when:** the tests pass, and the worker starts on the Mac mini after the merge.
