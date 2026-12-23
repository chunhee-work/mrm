# The website worker runs the Mac batch scripts (rev 27, 2026-12-23)

- **Status:** built. The first real case went through the website on 2026-11-30 (`plan.md` §A2); the worker runs on the Mac mini since
  2026-12-02. What is decided and not built yet is in `plan.md` §A4 (N1).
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
| Note | One line in the case's record (`case_events`): something the worker could not do or was not sure of. The website does not show it |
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

### Goals

1. A case goes from upload to "Ready to submit in Merimen by hand" without asking the user for a decision about the Merimen work. The user
   uploads, checks the photo names and presses 「完成」.
2. A case waits for its user only for what nobody else can supply (first table of "What stops a case").
3. There is one set of Merimen steps and one set of rules: the scripts and the playbook of this repository.
4. Nothing is dropped without a trace. What the worker could not do, or guessed, stays in the case's record. For the user a finished case is
   done and nothing else (owner, 2026-12-23: "when done then it's done").
5. One claim never gets a second Merimen case, because Merimen cases cannot be deleted. The worker never submits to the insurer.

The long-term targets are 3.5 minutes per case from upload to ready (the user's naming time left out) and 100 cases at once (owner,
2026-12-02 and 2026-12-05). Today 20 cases run at once, and the time per case has not been measured since Phase A was split into two lanes
that run side by side; see "Risks and mitigations".

### Non-goals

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
- **Acceptance test:** ten real cases in a row, each checked by the owner in Merimen (`plan.md` N2, with the numbers to watch). Not done
  yet.

## Architecture

### Components and data flow

```
 user ─1─▶ website ─2─▶ database ◀─3─▶ worker ◀─5─▶ batch scripts ─6─▶ Chrome of the account ──▶ Merimen
              └────2─▶ file store ─4─▶ worker ◀─5─▶ planner
                                       worker ─────────7───────────▶ Chrome of the account
```

1. Files, corrected photo names, 「完成」.
2. The case, its files, and the jobs `intake` and `photo_model`.
3. The worker takes jobs and writes job states, timeline lines and notes; the website shows them. The jobs `phase_a`, `phase_b` and
   `checks` are queued by the worker itself, `phase_b` when it sees that the user has pressed 「完成」.
4. The case's files, copied into the batch folder.
5. Settings go in as environment variables; printed lines and an exit code come back. The planner gives back a plan file.
6. The scripts fill Merimen's pages.
7. The worker logs the account in.

| Component | What it does | Code |
|---|---|---|
| Website, on Vercel | Upload, document reading, photo-name page, case timeline | `web/`; stops and timeline in the user's language: `web/src/lib/case-stop.ts`, `case-text.ts` |
| Database (Neon), file store (Cloudflare R2) | `cases`, `jobs`, `case_events`; the uploaded files | `web/src/db/schema.ts`, `web/drizzle/` (tables); `web/src/lib/store/` (files) |
| Worker | Claims jobs, writes the batch folder, runs the scripts, turns their printed lines into timeline lines, notes, put-backs and stops, logs in | `worker/autopilot_worker/`: `mac_phase.py` (the two phases), `mac_run.py` (running a script, reading its lines), `mac_batch.py` (the batch folder), `jobs.py` (tries and waits), `relogin.py`, `login_flow.py` (login), `alerts.py` (mails) |
| Batch scripts | All work in Merimen except the login. A second run makes no second case and sends no document or photo that is already there; report, rates and report texts are saved again | `tools/batch/`, `tools/step2/`, `tools/naming-desk/` (photo names), `tools/mrm-bot/` (one browser script per Merimen page) |
| Photo model | Suggests a name for each photo. It runs on the Mac mini, inside the worker | `typesafe/photo_train/`, `worker/autopilot_worker/photos.py` |
| Outside AI services | Anthropic: reads the documents (they are sent from the website) and runs the planner. Jev (the owner's name for TypeSafe System One): answers multiple-choice questions; it gets the insurers' names from the website and single photos from the worker | `web/src/lib/read-docs.ts`, `jev-checks.ts`; `agent.py`, `jev.py`, `jev_colour.py` in the worker |
| Planner | Decides parts, labour and prices from the catalogue, the photo names and the playbook. It never touches Merimen | `mac_plan.py`, `mac_headstart.py`; prompt: `tools/step2/slim_brief.py` |
| Rules checkout | A clone of this repository on the Mac mini (`RULES_DIR`). Scripts, playbook and planner run from it; the worker pulls `main` before a job when no script runs | `rules.py` |

Each file says in its first lines what it holds. Tests: `worker/tests/`; `test_*.py` beside the scripts; `tools/mrm-test/` (browser scripts
against fake Merimen pages; the workflow `merimen-forms.yml` runs them and the whole estimate part of Phase B on a stand-in for Merimen);
`web/src/**/*.test.ts`, `web/test/`, `web/e2e/`.

### The jobs of one case

| # | Who | What happens | Result |
|---|---|---|---|
| 1 | User, website | Uploads the files. A firm with several workshops confirms the case's workshop | Case and files saved |
| 2 | Website, `intake` | Reads the documents (`web/src/lib/scan-case.ts`, `read-docs.ts`) | `cases.case_data` |
| 3 | Worker, `photo_model` | The on-site photo model suggests a name for each photo | Names on the photo-name page |
| 4 | Worker, `phase_a`, once every photo has a name or job 3 has given up | Creates the Merimen case and fills everything that does not depend on the final photo names | A Merimen case with report, rates, texts, documents, photos |
| 5 | User | Checks the photo names (also while 4 runs) and presses 「完成」 | Final names |
| 6 | Worker, `phase_b` | Final photo names, parts, labour, prices, comments, last checks | "Ready to submit in Merimen by hand" |
| 7 | Worker, `checks` | Deletes the case's files from the Mac mini | Case done; its page lists the notes |
| 8 | A person | Looks at the notes and submits in Merimen | The insurer has the case |

### Phase A

`tools/batch/phase_a.py` prints a line `== <number> …` for each step. Steps 1 to 4 run in order. Then two lanes run at the same time: the
report side (5, 6, 7, 12 and the head start) and the files side (8 to 11).

| Step | Work | If it does not go through |
|---|---|---|
| 1 | Car model | Goes on with the closest option of Merimen's list and says so in a note, as it does when a second check reads the insurer another way, or the region of Liberty (an insurer Merimen lists once per region). A make Merimen does not list stops the case, a model list that did not load puts the job back (see "What stops a case") |
| 2 | Photo model | Nothing to do: job 3 did it |
| 3 | Create the case. The scripts write the mark `create_submitted_*` before the submit and `create_next_*` right before Next is pressed | See "What stops a case" |
| 4 | Read the case's two Merimen numbers from the worklist, or take the ones the create printed | See "What stops a case" |
| 5 | Adjuster Report | Done once more. Fields that stay empty: a note. Report still not saved: Merimen then gives no catalogue (step 12), so the job is put back |
| 6 | Discount and labour rates; reads the betterment (the percentage Merimen takes off new parts for the car's age) | Set once more inside the step, then a note |
| 7 | Report texts, read back after saving | Done once more, then a note |
| 8 | Document upload (what is there already is skipped) | What is missing is sent once more inside the step, then a note names it. A file whose type and name could not be set, or that stands there twice, is a note too |
| 9 | Final names and photo plan (which photo gets which name and which place in Merimen's list) from the model's names | Put back |
| 10 | Photo upload with the model's names | Done once more, then left to Phase B, which sends what is missing |
| 11 | Car-model report file | Goes on without a note: the website does not use this file |
| 12 | Catalogue, and a draft plan: a first list of parts by rule, which the planner corrects | No catalogue: put back. No draft plan: goes on, Phase B makes a new one |

"Done once more" for steps 5, 7 and 10 is a second run of `phase_a.py` in the same job: steps 1 to 4 find the case again, then only the
steps that failed and the steps that need them run.

Colour and odometer come from the documents, then from Jev, then from a second reader (the planner's program with only its Read tool). An
unknown odometer is entered as 0; an unknown colour is left as Merimen has it. What the worker worked out by itself is listed on the case
as `Guessed: …`.

### Phase B

1. `phase_b.py` compares Merimen's photo list with the case: it sends missing photos (at most twice each), renames, sets the order. It
   writes a record before every change, so a run that was cut off goes on from there. Tested on fake Merimen pages only (2026-12-22):
   somebody watches the first live Phase B that has a missing photo.
2. The planner makes the plan. A head start is used as it is when no photo name changed, and revised when some did. A full plan is made
   when there is no head start, then beside the photo work, or when the rules commit has changed since. So a merge to `main` can cost the
   waiting cases a full plan. A plan file `apply_plan.py` could not work with counts as no plan.
3. `apply_plan.py` ticks the parts on Select Parts, opens Estimate Details, adds the rows Merimen does not offer, and sets paint,
   quantities, comments and prices.
4. `finish.py` deletes the rows the plan wants gone, and doors, front windscreen and inner boot-lid lamp that no photo shows and the plan
   did not tick. Any other row without a photo is a note. It then sets prices, quantities, comments and door hinge texts by rule and runs
   the last checks. A page that did not load is read once more, a price that did not land is written once more.

A second run for the same photo names applies nothing twice: marks say which names the plan was made for, applied for and finished for.

When the user changes photo names after the parts were ticked, the plan is made again, and the worker takes off what its own earlier run put
there and the new plan does not have (`tools/step2/replan.py`). A row that stood for both sides goes back to one side when the other side
gets its own row. This take-off leaves what a person ticked, added or changed, and what Thatcham (a repair method Merimen applies to the
ticked parts) added for a part that stays. A price a person typed goes with a row that is added again. The rules of `finish.py` still apply
to every row, a person's too: the deletes above, the fixed quantities, and the catalogue price on catalogue rows.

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
- **A new connection to a Chrome waits until every tab of it has Merimen's answer.** A script that could not connect for that reason has
  done nothing yet, so it is started again, at most twice more (`tools/batch/mrm.py`).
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
| No Merimen login saved yet, or something is missing on the website's Details page (company, Manager, Adjuster, workshops) or on the signed authorisation that lets us log in for the firm | Completes them | Saving: cases that wait start by themselves |
| A Manager, Adjuster or workshop name that Merimen's list, once loaded, does not have, or none saved | Corrects it on the website's Details page | Saving: every case of the firm that stopped for it runs again |
| The Merimen login: password rejected, account locked, a code asked for, or a newly saved login that got no clear answer in 3 checks over about 21 minutes | Saves the login again on the website's Connection page | The login works |
| No credit left when a case is started or its documents are read again | Buys credits | The user starts the case, or presses Read again |

### Somebody on our side looks at the case

The worker may be about to create a second Merimen case, which could not be deleted. The user sees one sentence that asks for nothing, and
no button.

| What | When |
|---|---|
| The Merimen worklist has an open case of this plate that an earlier case of the website made (that case is done or deleted here); or new open cases of the plate appeared since this case pressed Create | At once |
| Create was pressed and nothing shows whether a case came out of it | After 4 tries (30 s, 2 min and 10 min apart), counted from the first of these answers |

What the operator does: look for the plate in Merimen among all cases of the firm, because the personal worklist hides a case without an
Adjuster. No case there: remove the marks that hold the case back. A case there: write its two Merimen numbers into our case. Then put the
stopped job back in the queue. `worker/README.md` has the exact steps (first section, "放行一个停在「等我们看一看」的案子"). Until then the case goes
on holding its plate.

### The worker tries again by itself

| What | Tries | After the last one |
|---|---|---|
| A script crashed, failed or ran over its limit; the account's Chrome went away during the run; a Merimen page did not load; Merimen refused the form; the Adjuster Report was not saved; no catalogue; no plan; a file could not be read; the worker crashed | 9, with waits of 30 s, 2 min, 10 min, 30 min, 1 h, 2 h, 4 h, 4 h (about 12 h) | Stop "on our side" |
| The car make is not in Merimen's list; the case data would give the same refusal every time | 1 | Stop "on our side" at once |
| The photo reader gave no answer about the car's colour | 3 | A note; the colour stays as Merimen has it |
| The photo model fails | 3 (30 s, 2 min) | The user names the photos by hand; Phase A goes on |
| Reading the documents fails on our side (website) | 6 over about 1 h 45 min; 3 when a read timed out | The case fails, the credit comes back, the user can press Read again |
| Logged out of Merimen; another case of the same plate is not done yet here; the firm's Chrome is starting, or the firm has none; the worker was restarted | Not counted | It waits as long as the reason lasts |

### The case goes on with a note

- **Reading the documents:** a value that a second look reads another way.
- **Phase A:** a car model that is only the closest, an insurer or Liberty region a second check doubts, report fields that stayed empty,
  rates, report texts, documents. Colour, odometer, town, labour type and other values the worker worked out stand in the list of guesses.
- **Phase B photos:** a photo that is short, out of order, not renamed after the second run, or that cannot be told by its name.
- **Phase B estimate:** a Select Parts save Merimen did not confirm; a part code the catalogue does not have (planned again once, then
  left out); a row, quantity, comment or price that was not written; a price with no exact reference, or from fewer than 5 reference
  rows (`PRICE CHECK`); a door hinge whose side no photo shows (`HINGE CHECK`); parts an earlier run may have ticked for other photo names
  when there is no record of it; the findings of the last checks, or that they did not run and why; the planner's doubts.

### What the pages show

A stop is one event line; `web/src/lib/case-stop.ts` sorts it into four kinds. `names` and `workshop` show a button to the field to correct.
`check` (somebody on our side looks) and `ours` show a sentence and ask for nothing; `ours` also offers Try again and Delete once the case is
opened. A case that is being retried looks like any case that is worked on. A case that waits for another case of its plate says "Queued". The
timeline shows what has a title in the user's language; the scripts' own lines and the notes stay in the database. A finished case says "Done".

### The notes

- The worker writes one line `NOTE <text>` per finding beside "Ready to submit in Merimen by hand"; a long list ends with how many more
  there are. The planner's doubts, the guesses and what a second look at the documents reads another way are lines of their own.
- They are our record of the case and the measure for `plan.md` N2 (notes per case). The website does not show them (owner, 2026-12-23).
- A put-back or a stop writes no notes. The record holds what the run that finished the case found, the kept notes of Phase A and, when only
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
  script runs. A job that starts beside a running script keeps the old commit; when that goes on for hours, new starts are held for a
  short time to make room for a pull. The first job after a worker restart always pulls. The worker's own Python code changes only at its
  next restart.
- **Doorbell.** The website writes a small file to R2 when there is work. The worker looks at that file, not at the database, so the
  database can sleep (`doorbell.py`). A job or a login check that was put back for later wakes the worker at its time.
- **Login.** The worker logs in with the firm's saved, encrypted login when a job needs Merimen. After a logout it logs in again at once
  and keeps trying until it works, with no limit (owner, 2026-12-15). The job is put back without losing a try and starts again soon after.
  This ends only when Merimen rejects the password, locks the account or asks for a code. Then nothing is typed until the user saves the
  login again, so that we do not lock the firm out.
- **A newly saved login** is checked by one login. When Merimen gives no clear answer, the check is done again after 1 minute and after 20
  minutes (Merimen locks an account for 15). Only the third unclear answer asks the user to save the login again. The worker opens the
  firm's Chrome when it is not running, and a tab of its own when the open one shows no login form. A session of the firm's earlier
  Merimen user is never taken for the new one: the new user is typed in a tab of its own, and the tabs of the earlier one are closed. When
  nothing could be typed for 10 minutes, the operator gets a mail (once the mail settings are on the host, see "Risks and mitigations").
- **Worker restart.** On a stop signal the worker takes no new job and ends the running scripts at once. Their jobs go back to the queue
  without using a try and later go on from what Merimen shows. The time limits are in `worker/README.md`.

## The planner

- It runs `claude -p` in the rules checkout with a short prompt (`tools/step2/slim_brief.py`) and a time limit. It can read, search, write
  and edit files, search the web, and start one shell command, the price lookup script. It has no browser script and no git.
- It writes only in its own folder for this run. The worker checks the plan and copies it to its place. The batch files it may read are
  compared before and after; when one changed, the worker restores it and plans once more.
- The text it reads comes from customers' documents and can hold instructions. That is why the price lookup is the only script it can start,
  and why the folders of other cases are denied to it. What stays open (`plan.md` N1.1): that list is made when the run starts, files of
  other plates in `~/mrm-bot/s2` can be read, the second reader of colour and odometer has no such list, and a web search can carry text
  out. The owner keeps the web search (2026-12-15).
- It keeps no transcript of a run (`CLAUDE_CODE_SKIP_PROMPT_HISTORY=1`, since 2026-12-22).
- At most 6 head starts run on the host at once (`WORKER_HEADSTART_MAX`); a case above that plans in Phase B.
- The case page never names the vendor of the model (owner, 2026-12-01).

## Several cases at once

- Up to 20 jobs run side by side, each with its own tabs and batch folder. Browser scripts of one account start 0.5 s apart; six in the
  same instant once logged the account out.
- **Same plate:** many files of the scripts are named by plate, so two cases of one plate never run together on the host, whichever firm
  they belong to (owner, 2026-12-05). The second waits until the first is done or deleted, perhaps for days: a first case that stopped still
  holds the plate, for the same firm once it has a Merimen case, for another firm from its first Phase A run on, even after it has failed.
  The operator gets a mail when a case has waited more than 4 hours for another firm's (once the mail settings are on the host).
- **Same claim twice:** the marks `create_submitted_*` and `ids.txt` stay in the batch folder for ever. With them a claim uploaded a second
  time is found before Create is pressed, as long as its first Merimen case is still in the account's worklist.

## Files kept and deleted

When a case is done, `mac_phase.purge` empties its batch folder at once: documents, photos, case data, logs. It keeps the files named in
`KEEP_AFTER_DONE`: plates, Merimen numbers, the Merimen account name, the plan, what the worker ticked and the notes; no customer names,
identity card numbers or addresses. Folders of deleted cases are emptied within about 2 hours.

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
| Another host | A cloud machine (used until 2026-12-02) was paused by its provider for up to 14.5 minutes at a time ([PR 239](https://github.com/chunhee-work/mrm/pull/239)); a cloud browser service is paid by the minute, and a case keeps its browser open for minutes. A second host beside the Mac mini needs a fixed split of the firms first, because the plate lock, the 0.5 s gap and the marks against a second Merimen case are files on one host. The load test decides (`plan.md` N1.8) |
| One script run for many cases | The scripts share one output and one exit code, so a failure in one case ends or hides the others. One case per run keeps failures apart |
| Files of the scripts named by case instead of plate | Would end the wait between two cases of one plate. It changes every script and the owner's own runs; how often that wait happens is not measured |
| Stop when the worker is not sure (until 2026-12-22) | The user cannot judge a part code or a door side from a sentence, the case waits, and the estimate stays half filled. The person who submits has the whole estimate in front of them in Merimen anyway |
| A list of the notes on the finished case, and a flag on its line (built on 2026-12-22, taken out before the merge) | Owner, 2026-12-23: "never this, when done then it's done" |
| Retry without an end | A case that can never pass (a bug, a changed Merimen page) would hold a slot and hide the bug. 12 hours covers a night without anybody |
| A result file with codes instead of printed lines | Every script and more than 20 patterns would change at once. Kept as a candidate (`plan.md` §A4) |
| Planner without web search | Part numbers are checked against the maker's part names; without the search those parts become rows without a catalogue price |

## Risks and mitigations

| Risk | Today | Mitigation |
|---|---|---|
| **A line the worker was not sure of goes to the insurer** | Possible: the worker does not stop for a price or a side, and the website does not name them (accepted by the owner, 2026-12-23) | A person submits and has the estimate in front of them in Merimen, where a price nobody found is 0.00. The notes are in the case's record. Planned: the owner checks ten real cases in a row in Merimen, with the notes beside them (`plan.md` N2) |
| **A second Merimen case for one claim** | The guard knows this host's batch folders and the account's worklist. It misses a first case that has left the worklist, a case made by hand in Merimen, and every case once the disk is lost | "What stops a case", second table. Planned: a wider check before Create (`plan.md` N1.2) and the batch folders in the restore recipe (N1.5) |
| **Nobody notices a stop on our side** | It shows on the case and, with its reason, on the admin page `/admin/flow`. The case goes on holding its plate | One mail to the operator per stop (1) |
| **One fault hits every case** (a bad commit, a changed Merimen page, a planner that does not start) | Each case is tried 9 times over about 12 hours, so the first stop mail comes only then. Two faults are mailed as soon as the worker sees them: no credit left at the AI vendor, and a rules checkout that failed to pull several times in a row (1) | "Pause and rollback". A mail while several cases are being retried is a candidate (`plan.md` §A4) |
| **A printed line changes** and the worker reads it wrongly | The worker reads more than 20 patterns; a script change on `main` is live at the next pull. A failure line that no pattern knows is not seen when the script ends with code 0 | Every pattern is compared with the scripts' source (`test_script_texts.py`). Report, rates, report texts, documents, photo list, ticks and last checks count as done only with their own success line. A script that ends with another code is put back; only the second run of `phase_a.py` and the price script inside `finish.py` end in a note. Planned: a pinned rules tag (`plan.md` N1.3) |
| **The planner is misled** by text in a document | See "The planner" for what it can reach | A plan is checked against the catalogue, the photos and the price table before and after it is applied |
| **The long-term targets are missed** | Speed: Phase A took about 4 minutes before the two lanes, no measurement since; a plan in Phase B adds 1 to 5 minutes. Load: 20 slots, 16 GB of memory, 6 head starts, planners in Phase B not limited, one host; never measured | Minutes per case on the timeline (`plan.md` N2), then a load test that decides about a limit for all planners and a second host (N1.8) |
| **The Mac mini fails, or its disk is full** (93 % on 2026-12-08) | One machine. Jobs come back after 15 minutes without a sign of life, but only a running worker takes them. An admin page warns from 90 % on | Planned: a daily sign of life, a written restore recipe, a mail and a rule for what is cleaned (`plan.md` N1.5, N1.7) |
| **A second firm gets no service** | It needs its own Chrome: a line in `WORKER_ORG_ACCOUNTS` made by hand, or `WORKER_CHROME_AUTO`, which is off. Without one its cases wait with no end | One of the two before a second firm signs up (`plan.md` N3). A mail to the operator, once per firm (1) |
| **A login saved for the first time cannot be checked** because of something on our side | It is tried again as long as the reason lasts | A mail to the operator after 10 minutes (1) |

(1) No mail leaves the worker until its three mail settings are on the host. On 2026-12-19 they were not (`plan.md` N1.9).

Accepted limits:
- A script that hangs holds its slot for at most 2 hours per try. After 15 minutes without a sign of life the firm's first member gets a
  mail (1).
- When a photo is missing in Merimen and another photo of the case has the same name, the worker does not guess which one it is and writes
  a note.
- What a person removed by hand in Merimen comes back when the plan asks for it. A photo deleted by hand in Merimen is sent again at the
  next 「完成」.
- A document read that has to be done again much later starts only when somebody opens a page of the website.

## Open questions

1. **Same plate** ("Several cases at once"). Should the second case start after some hours although the first is still open, or is the mail
   enough? Needs the owner once a second firm is live.
2. **The old in-worker steps.** Remove them from the code, so nobody can switch to outdated rules? Needs the owner. Suggested: yes.
3. **Rules for the values read from the documents (Step 1)** that the worker holds itself (`create_spec.py`, `report_spec.py`,
   `mac_batch.py`). Move them into the scripts, or add a test that compares both? Suggested: a test first.
4. **Finding a new case that has no Adjuster.** Merimen's personal worklist hides it. Test on the spare case
   (`CLAUDE.md`, "Work rules of this repo") whether the full worklist (`PERSONAL=0`) shows it.
