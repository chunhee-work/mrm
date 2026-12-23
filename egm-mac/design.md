# The website worker runs the Mac batch scripts (rev 28, 2026-12-23)

- **Status:** built. The first real case went through the website on 2026-11-30 (`plan.md` §A2); the worker runs on the Mac mini since
  2026-12-02. What is decided and not built yet is in `plan.md` §A4 (N1).
- **Binding:** `egm-mac/owner_rules_context.md` (owner decisions) and `playbook/` (how each Merimen step is done).
- **Related:** `egm-260/design.md` (Step 2 in detail), `web/DECISIONS.md` (technical decisions by date), `worker/README.md` (setting up
  and running the host, main switches). Reviews: `egm-mac/goldfish_review_report.md`, `egm-mac/resolve-2026-12-15/`,
  `egm-mac/review-2026-12-22/`.

## Words

| Word | Meaning here |
|---|---|
| Merimen | The insurers' claims website. It has no API: a script fills its pages in Chrome |
| Worklist | Merimen's list of an account's open cases. The personal worklist shows a case only once it has an Adjuster |
| Firm | A customer of the website (`org_id` in the database). It saves one Merimen login, which is one Merimen account |
| Operator | The person on our side who looks after the worker: today the owner |
| Operator mail | A mail from the worker to the operator. None leaves until three mail settings are on the host; on 2026-12-19 they were missing (`plan.md` N1.9). The worker's mails to a firm need two of the three |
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
| Planner, plan | A headless Claude Code run that writes which parts, labour, quantities and comments the estimate gets: `~/mrm-bot/s2/final_plan_<PLATE>.json`. The prices come from code |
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

The long-term targets are 3.5 minutes per case end to end (owner, 2026-12-02; this document counts from upload to ready, without the user's
naming time) and 100 cases at once (owner, 2026-12-05). The setting today is 20 jobs at once (`WORKER_SLOTS`), never measured under that
load. No website case has been timed since Phase A was split into two lanes that run side by side; see "Risks and mitigations".

### Non-goals

- Submitting a case to the insurer. A person does that in Merimen.
- Merimen steps written in the worker itself.
- Rules that hold only on the worker. A changed rule goes into the playbook and the scripts, so the owner's own runs follow it too.
- Parts of the owner's Mac flow that the website replaces or does not offer: WhatsApp intake, the reading agents of Step 1, the Google
  Sheet row, push notifications, the car-model report as a page.

### Cost and proof

- **Cost:** about US$1.05 (RM4.4) of AI per case, from the production database on 2026-12-08: reading the documents US$0.15 (average of the
  December cases), one plan US$0.80 to 0.89 (four runs of one test case), the odometer US$0.02 to 0.07. The two website cases planned since
  then cost US$1.76 and US$0.81 for a head start and its revision. The target is at most US$2.5 (`plan.md` §A1). A retry uses the finished
  plan again and adds nothing. The highest cost is two planner runs per try (one beside the photo work and one after it, or a revision and
  then a full plan): 18 runs, about US$7 to 16, for a case whose plan is refused at every try.
- **Not proven live.** Tested on fake Merimen pages and in unit tests only: photos sent again in Phase B; parts taken off after changed
  names; a create whose case the worklist does not show; a login typed in a tab of its own beside an earlier user's session; going on when
  Merimen did not confirm a press for the second time. Not known: whether Merimen moves the price boxes below a manual row that is deleted,
  and those of rows without a catalogue price. The operator watches the first live case of each.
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
| Planner | Decides parts, labour, quantities and comments from the catalogue, the photo names and the playbook. It never touches Merimen and sets no price: the prices come from `tools/step2/manual_prices.py` and `tools/batch/fillprices.py` | `mac_plan.py`, `mac_headstart.py`; prompt: `tools/step2/slim_brief.py` |
| Rules checkout | A clone of this repository on the Mac mini (`RULES_DIR`). Scripts, playbook and planner run from it; the worker pulls `main` before a job when no script runs | `rules.py` |

The Python files say in their first lines what they hold; `tools/mrm-bot/README.md` describes the browser scripts. Tests: `worker/tests/`;
`test_*.py` beside the scripts; `tools/mrm-test/` (browser scripts against fake Merimen pages; the workflow `merimen-forms.yml` runs them,
and `apply_plan.py` without `finish.py`, on a stand-in for Merimen); `web/src/**/*.test.ts`, `web/test/`, `web/e2e/`.

### The jobs of one case

| # | Who | What happens | Result |
|---|---|---|---|
| 1 | User, website | Uploads the files. A firm with several workshops confirms the case's workshop | Case and files saved |
| 2 | Website, `intake` | Reads the documents (`web/src/lib/scan-case.ts`, `read-docs.ts`) | `cases.case_data` |
| 3 | Worker, `photo_model` | The photo model on the Mac mini suggests a name for each photo | Names on the photo-name page |
| 4 | Worker, `phase_a`, once every photo has a name or job 3 has given up | Creates the Merimen case and fills everything that does not depend on the final photo names | A Merimen case with report, rates, texts, documents, photos |
| 5 | User | Checks the photo names (also while 4 runs) and presses 「完成」 | Final names |
| 6 | Worker, `phase_b` | Final photo names, parts, labour, prices, comments, last checks | "Ready to submit in Merimen by hand" |
| 7 | Worker, `checks` | Deletes the case's files from the Mac mini | Case done |
| 8 | A person | Checks the estimate in Merimen and submits it | The insurer has the case |

### Phase A

`tools/batch/phase_a.py` prints a line `== <number> …` for each step. Steps 1, 3 and 4 run in order (step 2, the photo model, is job 3
above). Then two lanes run at the same time: the report side (5, 6, 7, 12 and the head start) and the files side (8 to 11).

| Step | Work | If it does not go through |
|---|---|---|
| 1 | Car model | The closest option of Merimen's list, with a note. A make Merimen does not list stops the case, a model list that did not load puts the job back (see "What stops a case") |
| 1 | Second check of the two insurers and of the region of Liberty (an insurer Merimen lists once per region) | A different answer is a note; what the documents gave is entered |
| 3 | Create the case | See "What stops a case" |
| 4 | Read the case's two Merimen numbers from the worklist, or take the ones the create printed | See "What stops a case" |
| 5 | Adjuster Report | Done once more. Fields that stay empty: a note. Report still not saved: Merimen then gives no catalogue (step 12), so the job is put back |
| 6 | Discount and labour rates; reads the betterment (the percentage Merimen takes off new parts for the car's age) | Set once more inside the step, then a note |
| 7 | Report texts, read back after saving. The save sends the whole report form, so the step waits up to 20 s for the Manager and Adjuster lists and never saves without them | Done once more, then a note |
| 8 | Document upload (what is there already is skipped) | What the list shows as missing is sent once more inside the step, then a note names it. When the list does not show which file is missing, nothing is sent again and the note gives the count. A file whose type and name could not be set, or that stands there twice, is a note too |
| 9 | Final names and photo plan (which photo gets which name and which place in Merimen's list) from the model's names | Put back |
| 10 | Photo upload with the model's names | Done once more, then left to Phase B, which sends what is missing |
| 11 | Car-model report file | Goes on without a note: the website does not use this file |
| 12 | Catalogue, and a draft plan: a first list of parts by rule, which the planner corrects | No catalogue: put back. No draft plan: goes on, Phase B makes a new one |

"Done once more" for steps 5, 7 and 10 is a second run of `phase_a.py` in the same job: steps 1 to 4 find the case again, then only the
steps that failed and the steps that need them run.

**Step 3 exists twice in `phase_a.py`.** On the worker one run fills the form without sending it and a second run sends it; the mark
`create_submitted_*` is written before that second run, `create_next_*` right before Next is pressed. On the owner's Mac one run fills and
sends the form, with marks of its own. So the owner's daily runs do not test the worker's create. One procedure for both is a candidate
(`plan.md` §A4).

Colour and odometer come from the documents, then from Jev, then from a second reader (the planner's program with only its Read tool). An
unknown odometer is entered as 0; an unknown colour is left as Merimen has it. What the worker worked out by itself stands in the case's
record as `Guessed: …`, at most 6 lines.

### Phase B

1. `phase_b.py` compares Merimen's photo list with the case: it sends missing photos (at most twice each), renames, sets the order. It
   writes a record before every change, so a run that was cut off goes on from there. One or two names of the other side of the car inside a
   run of one side are turned by rule (playbook 03), with a note. A name the user typed, or confirmed as it stood, is never turned.
2. The planner makes the plan. A head start is used as it is when no photo name changed, and revised when some did. A full plan is made
   when there is no usable head start, when the revision fails, or when the rules commit has changed since the head start. When no head
   start was started, the plan is made beside the photo work. A plan file `apply_plan.py` could not work with counts as no plan.
3. `apply_plan.py` ticks the parts on Select Parts, opens Estimate Details, adds the rows Merimen does not offer, and sets paint,
   quantities, comments and prices. A part that does not stay ticked is ticked once more, then added as a manual row.
4. `finish.py` deletes the rows the plan wants gone, and doors, front windscreen and inner boot-lid lamp that no photo shows and the plan
   did not tick. Another row is a note only when it belongs to a photo name the user changed and no photo carries any more; every other row
   without a photo is not reported. It then sets prices, quantities, comments and door hinge texts by rule and runs the last checks. A page
   that did not load is read once more, a price that did not land is written once more.

**What `apply_plan.py` passes and what it does not:**

- **The page did not load, a Save kept nothing, or Estimate Details came up empty:** the job is put back each time. An estimate is never
  finished without its parts.
- **Merimen did not confirm a press** (Apply & Submit, or Next): the job is put back once. The next run for the same photo names goes on
  when it happens again: it does everything that follows and leaves a note. After Next at least one ticked part must be on the estimate.
- **One part, row or value is missing on a page that did load:** tried once more, then a note. The same when the script that writes rows,
  quantities, comments or empty fields printed no result.

A car model without a catalogue has nothing to tick, so its page counts as loaded. A second run for the same photo names applies nothing
twice: marks say which names the plan was made for, applied for and finished for.

When the user changes photo names after the parts were ticked, the plan is made again, and the worker takes off what its own earlier run put
there and the new plan does not have (`tools/step2/replan.py`; the rules are in playbook 07). What Thatcham (a repair method Merimen applies
to the ticked parts) added goes with the parts it came for. What a person ticked, added or typed stays, in this run and in every later one;
the price a person typed on a manual row is kept when that row is added again. A new plan without any part takes nothing off, with a note.
Names that are changed back use the plan of the finished estimate again. The rules of `finish.py` still apply to every row, a person's too:
the deletes above, the fixed quantities, and the catalogue price on catalogue rows.

Two more ways are in the code and switched off: `applyall.mjs`, which does the work of `apply_plan.py` in one tab (`APPLYALL`), and a table
of labour rules (`LABOUR_TABLE`). `plan.md` §A4 (N1) says what decides about them.

### How the worker drives a script

- **One process per run**, in its own process group, with a time limit of 2 hours. Each browser script inside has its own limit: at most 40
  minutes, for the photo upload 1 hour per 30 photos. From 31 photos on, the 2 hours of the run end first or at the same time.
- **Settings go in as environment variables** (`mac_run._env`): the batch folder, the account, the address of the account's Chrome,
  Manager and Adjuster names, `MRM_WORKER=1`. The worker's own secrets are removed first.
- **Results come back as printed lines and an exit code.** 75 = logged out, 76 = the account's Chrome went away, 124 = over the time
  limit, any other code but 0 = the script failed. The line patterns are in `mac_run.py`; `worker/tests/test_script_texts.py` compares the
  patterns for stops, notes and success lines with the source of the script that prints the line.
- **The wording of a stop is read again by the website** (`web/src/lib/case-stop.ts`), which decides from it who has to act. Tests on both
  sides pin the words. A stop kind as a field of its own is a candidate (`plan.md` §A4).
- **A script that could add something twice** (create, documents, photos, manual rows) reads Merimen first. A logout or a crash ends the
  run; the next run starts by reading.
- **A new connection to a Chrome waits until every tab of it has Merimen's answer.** A script that could not connect for that reason has
  done nothing yet, so it is started again, at most twice more (`tools/batch/mrm.py`).
- `MRM_WORKER=1` turns on what only an unattended run needs: exit 75 instead of waiting for a hand login, the worker's own create, a second
  upload of missing documents, the take-off of the worker's own earlier ticks, notes instead of questions.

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
| The Merimen login: password rejected, account locked, a code asked for, or a newly saved login that got no clear answer in 3 checks over about 21 minutes | Saves the login again under "Fix login" on the website's Cases page | The login works |
| No credit left when a case is started or its documents are read again | Buys credits | The user starts the case, or presses Read again |

### Somebody on our side looks at the case

The worker may be about to create a second Merimen case, which could not be deleted. The user sees one sentence that asks for nothing, and
no button.

| What | When |
|---|---|
| The Merimen worklist has an open case of this plate that an earlier case of the website made (that case is done or deleted here); or new open cases of the plate appeared since this case pressed Create | At once |
| Create was pressed, by this case or by another website case of this plate, and nothing shows whether a Merimen case came out of it | After at most 4 tries, the first of these answers included: 30 s, 2 min and 10 min apart when it comes at the job's first try, further apart when it comes later |

What the operator does: look for the plate in Merimen among all cases of the firm, because the personal worklist hides a case without an
Adjuster. `worker/README.md` has the exact steps (first section, "放行一个停在「等我们看一看」的案子").

- **No case there:** remove the marks that hold the case back, then put the stopped job back in the queue.
- **A case that this website case made:** write its two Merimen numbers into it, then put the job back.
- **A case that another website case made** (the stop says so): never write its numbers here, or this case's report and parts would go into
  that one. Compare the at-fault plates of the two. The same plate: one claim was uploaded twice, and the job is not put back. Another
  plate: a new claim, put back once the earlier case has left the worklist.

Until then the case goes on holding its plate.

### The worker tries again by itself

| What | Tries | After the last one |
|---|---|---|
| A script crashed, failed or ran over its limit; the account's Chrome went away during the run; a Merimen page did not load, or a Save on Select Parts kept nothing; Merimen refused the form; the Adjuster Report was not saved; no catalogue; no plan; a file could not be read; the worker crashed | 9, with waits of 30 s, 2 min, 10 min, 30 min, 1 h, 2 h, 4 h, 4 h (about 12 h) | Stop "on our side" |
| The car make is not in Merimen's list; the case data would give the same refusal every time | 1 | Stop "on our side" at once |
| The photo reader gave no answer about the car's colour | 3 | A note; the colour stays as Merimen has it |
| The photo model fails | 3 (30 s, 2 min) | The user names the photos by hand; Phase A goes on |
| Reading the documents fails on our side (website) | 6 over about 1 h 45 min; 3 when a read timed out | The case fails, the credit comes back, the user can press Read again |
| Logged out of Merimen; another case of the same plate is not done yet here; the firm's Chrome is starting, or the firm has none; the worker was restarted | Not counted | It waits as long as the reason lasts |

### The case goes on with a note

- **Reading the documents:** a value that a second look reads another way.
- **Phase A:** a car model that is only the closest, an insurer or Liberty region a second check reads another way, report fields that
  stayed empty, rates, report texts, documents. Colour, odometer, town, labour type and other values the worker worked out stand in the list
  of guesses.
- **Phase B photos:** a photo that is missing, out of order, not renamed after the second run, or that cannot be told by its name; names
  that were turned to the other side.
- **Phase B estimate:** a press on Select Parts that Merimen did not confirm for the second time; a part that is not on the page although it
  loaded; a part code the catalogue does not have (planned again once, then left out); a row, quantity, comment or price that was not
  written; a price with no exact reference, or from fewer than 5 reference rows (`PRICE CHECK`); a door hinge whose side no photo shows
  (`HINGE CHECK`); the findings of the last checks, or that they did not run and why; the planner's doubts.

### What the pages show

A stop is one event line, however long; `web/src/lib/case-stop.ts` sorts it into four kinds. `names`
and `workshop` show a button to the field to correct. `check` (somebody on our side looks) and `ours` show a sentence and ask for nothing;
`ours` also offers Try again and Delete once the case is opened. Each missing document is named by its own name. A case that is being
retried looks like any case that is worked on. A case that waits for another case of its plate says "Queued"; one whose firm's Chrome has
not answered for 10 minutes, or that has none, says "Waiting: we are fixing the worker". The timeline shows what has a title in the user's
language; the scripts' own lines and the notes stay in the database. A finished case says "Done".

### The notes

- The worker writes one line `NOTE <text>` per finding beside "Ready to submit in Merimen by hand", at most 24 lines; the last one says how
  many more there are. The planner's doubts (at most 10), the guesses and what a second look at the documents reads another way are lines of
  their own.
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
- **A Chrome that does not work** holds up only its own firm. One that cannot be started is tried again as long as cases wait for it. One
  that hangs is never closed by the worker (`CLAUDE.md`, "Never"). After 10 minutes without an answer the firm's waiting
  cases say that we are fixing it, and the operator gets a mail. The same happens for a firm that has no Chrome.
- **A Chrome for each new firm** can be started by the worker itself (`chrome_ports.py`, switch `WORKER_CHROME_AUTO`, off until its own
  rollout ends).
- **Rules pull.** Before a job the worker pulls the rules checkout and installs the browser scripts into `~/mrm-bot`, but only while no
  script runs. A job that starts beside a running script keeps the old commit. When the last pull is more than 2 hours old, new starts are
  held for at most 10 minutes to make room for one. The first job after a worker restart always pulls. A pull that fails keeps the last
  commit; after three in a row the operator gets a mail. A checkout with local changes, or on another branch than `main`, is not used: every
  job then uses up its tries. A merge to `main` can cost the waiting cases a full plan (see "Phase B").
- **Worker code.** The worker's own Python code changes only at its restart; a head start is a new process and runs the new code at once.
  The timeline line `Rules: <commit>` also names the worker's commit while that one is older. A merge that changes scripts and worker code
  together therefore goes in this order: stop the worker, merge, pull, `setup.sh`, start.
- **Doorbell.** The website writes a small file to R2 when there is work. The worker looks at that file, not at the database, so the
  database can sleep, because Neon bills the hours it is awake (`doorbell.py`). A job or a login check that was put back for later wakes the
  worker at its time.
- **Login.** The worker logs in with the firm's saved, encrypted login when a job needs Merimen. After a logout it logs in again at once
  and keeps trying until it works, with no limit (owner, 2026-12-15). The job is put back without losing a try and starts again soon after.
  This ends only when Merimen rejects the password, locks the account or asks for a code. Then nothing is typed until the user saves the
  login again, so that we do not lock the firm out.
- **A newly saved login** is checked by one login. When the firm's Chrome is already logged in, the check passes without typing, so the
  saved password is not tested. When Merimen gives no clear answer, the check is done again after 1 minute and after 20 minutes (Merimen
  locks an account for 15). Only the third unclear answer asks the user to save the login again. The worker opens the firm's Chrome when it
  is not running, and a tab of its own when the open one shows no login form. When the new Merimen user is not the one the worker logged in
  last for the firm, it types in a tab of its own and closes the tabs of the earlier user; without a record of the last user, an open
  session is accepted. When nothing could be typed for 10 minutes, the operator gets a mail.
- **Worker restart.** On a stop signal the worker takes no new job and ends the running scripts at once. Their jobs go back to the queue
  without using a try and later go on from what Merimen shows. A job whose outcome could not be written in the time allowed is taken back at
  the next start, with its try counted. The time limits are in `worker/README.md`.

## The planner

- It runs `claude -p` in the rules checkout with a short prompt (`tools/step2/slim_brief.py`) and a time limit. It can read, search, write
  and edit files, search the web, and start one shell command, the price lookup script (needed only with `MANUAL_PRICES=off`). It has no
  browser script and no git.
- It writes only in its own folder for this run. The worker checks the plan and copies it to its place. In Phase B the batch files that
  later scripts trust (`mac_run._control_files`) are compared before and after; when one changed, the worker restores it and plans once
  more.
- The text it reads comes from customers' documents and can hold instructions. That is why the price lookup is the only script it can start,
  and why reading is denied to it for the folders of other cases and for the owner's home, except the folders it works with. The second
  reader of colour and odometer can read only its own folder there. What stays open (`plan.md` N1.1): the list is made when the run starts,
  so a case folder created later is not on it; files of other plates in `~/mrm-bot/s2` can be read; a web search can carry text out. The
  owner keeps the web search (2026-12-15).
- It keeps no transcript of a run (`CLAUDE_CODE_SKIP_PROMPT_HISTORY=1`, since 2026-12-22).
- At most 6 head starts run on the host at once (`WORKER_HEADSTART_MAX`); a case above that plans in Phase B.
- The case page never names the vendor of the model (owner, 2026-12-01).

## Several cases at once

- Up to 20 jobs run side by side, each with its own tabs and batch folder. Browser scripts of one account start 0.5 s apart; six in the
  same instant once logged the account out.
- **Same plate:** many files of the scripts are named by plate, so two cases of one plate never run together on the host, whichever firm
  they belong to (owner, 2026-12-05). The second waits until the first is done or deleted, perhaps for days; a first case that stopped still
  holds the plate. A case of the same firm holds it once Create was pressed for it or it has a Merimen case, but not after it has failed. A
  case of another firm holds it from its first Phase A run on, also after it has failed. The operator gets a mail when a case has waited
  more than 4 hours for another firm's.
- **Same claim twice:** the marks `create_submitted_*` and `ids.txt` stay in the batch folder for ever. With them a claim uploaded a second
  time is found before Create is pressed, as long as its first Merimen case is still in the account's worklist. A first case that was
  deleted or has failed after a Create with no known result holds the plate for 3 days after the press.

## Files kept and deleted

When a case is done, `mac_phase.purge` empties its batch folder at once: documents, photos, case data, logs. It keeps the files named in
`KEEP_AFTER_DONE`: plates, Merimen numbers, the Merimen account name, the plan, what the worker ticked and the notes; no customer names,
identity card numbers or addresses of customers. A note can quote the place of the accident. Folders of deleted cases are emptied within
about 2 hours.

Two things stay outside the batch folder:
- **Files named by plate** in `~/mrm-bot` (catalogue, plan, photo plan, the rows read from Merimen): parts, prices and Merimen numbers, no
  customer names. The next case of the plate overwrites them.
- **Planner transcripts** from before the worker's first restart with `CLAUDE_CODE_SKIP_PROMPT_HISTORY=1` in its code (December 2026;
  `~/.claude/projects/`). They can hold case data. Claude Code deletes them after 30 days, and then this point can go too.

## Pause and rollback

- **Hold all Merimen work:** stop the worker. Queued jobs wait.
- **Take back a script or a rule:** revert the commit on `main` and restart the worker: its first job pulls. Without the restart the revert
  arrives with the next pull, on a busy host after 2 hours or more. The timeline line `Rules: <commit>` shows which commit a job ran on.
- **Take back worker code,** alone or together with scripts: stop the worker, revert, `git pull` in the rules checkout, `setup.sh`, start.
- **Go back to an older way of one step:** `LANES`, `HEADSTART_EARLY`, `SETTLE_POLL`, `WORKER_SLIM`, `WORKER_PLAN_BESIDE_PHOTOS`,
  `MANUAL_PRICES`, `HINGE_CMT_RULE`, `UNTICK_THATCHAM`. All stand on the new way. They are removed once `plan.md` N2 has passed.
- **Last step, after a fault that hit several cases:** start the stopped cases again. A stopped case never starts again by itself, and "Try
  again" on the website is one case at a time, for that firm's own people. `python -m autopilot_worker.again` lists the stopped cases by the
  kind of their stop; with `ours` it puts back every case that stopped on our side, under the conditions of "Try again", and wakes the worker.
  Not covered: a case whose documents the website could not read (status `failed`, as on 2026-12-09); its user presses "Read again".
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
| Files of the scripts named by case instead of plate | Would end the wait between two cases of one plate. A HOME of its own per case would do it without a change in every script. Not now: how often that wait happens is not measured, and the owner's rule is that the second case waits |
| Lock the photo names once ticking has begun | The take-off of parts would go, about 350 lines that had faults of their own. But the user's correction would be refused while their case is still running. How often names change that late is counted first (`plan.md` N2) |
| Stop when the worker is not sure (until 2026-12-22) | The user cannot judge a part code or a door side from a sentence, the case waits, and the estimate stays half filled. The person who submits has the whole estimate in front of them in Merimen anyway |
| A list of the notes on the finished case, and a flag on its line (built on 2026-12-22, taken out before the merge) | Owner, 2026-12-23: "never this, when done then it's done" |
| Retry without an end | A case that can never pass (a bug, a changed Merimen page) would start again and again, keep its plate blocked and hide the bug. 12 hours covers a night without anybody |
| A result file with codes instead of printed lines | Every script and more than 20 patterns would change at once. Kept as a candidate (`plan.md` §A4) |
| Planner without web search | Part numbers are checked against the maker's part names; without the search those parts become rows without a catalogue price |

## Risks and mitigations

| Risk | Today | Mitigation |
|---|---|---|
| **A line the worker was not sure of goes to the insurer** | Possible: the worker does not stop for a price or a side, and the website does not name them (accepted by the owner, 2026-12-23) | A person submits and has the estimate in front of them in Merimen, where a price nobody found is 0.00. The notes are in the case's record. Planned: the owner checks ten real cases in a row in Merimen, with the notes beside them (`plan.md` N2) |
| **A second Merimen case for one claim** | The guard knows this host's batch folders and the account's worklist. It misses a first case that has left the worklist, a case made by hand in Merimen, a first case with no known result that was deleted or has failed here more than 3 days after its Create, and every case once the disk is lost | "What stops a case", second table. Planned: a wider check before Create, from the database too (`plan.md` N1.2), and the batch folders in the restore recipe (N1.5) |
| **Nobody notices a stop on our side** | It shows on the case and, with its reason, on the admin page `/admin/flow`. The case goes on holding its plate | One operator mail per stop |
| **One fault hits every case** (a bad commit, a changed Merimen page, a planner that does not start) | Each case is tried 9 times over about 12 hours, so the first stop mail comes only then. Two faults are mailed as soon as the worker sees them: no credit left at the AI vendor, and a rules checkout that failed to pull three times in a row | "Pause and rollback". A mail while several cases are being retried is a candidate (`plan.md` §A4) |
| **A printed line changes** and the worker reads it wrongly | The worker reads more than 20 patterns. A failure line that no pattern knows is not seen when the script ends with code 0 | The patterns are compared with the scripts' source (`test_script_texts.py`). Report, rates, report texts, documents, photo list, ticks and last checks count as done only with their own success line. Planned: a pinned rules tag (`plan.md` N1.3) |
| **New scripts run under the old worker process** | A merge is live for the scripts at the next pull, for the worker only at its restart. In between the worker reads the new lines with its old patterns, for as long as nobody restarts it | The order in "Host, Chrome and login", worker code. The `Rules:` line of each job shows it. A worker that restarts itself after such a pull is a candidate (`plan.md` §A4) |
| **A script that broke ends in a note** instead of a put-back | Four places: the second run of `phase_a.py`; the second run of `phase_b.py` once its photo work has started; the price script and the check scripts inside `finish.py`; `apply_plan.py` when Merimen did not confirm a press for the second time | Rule 1 of "What stops a case": the case can go on without them. The note says what did not run |
| **The planner is misled** by text in a document | See "The planner" for what it can reach | A plan is checked against the catalogue, the photos and the price table before and after it is applied |
| **Somebody gets at the saved Merimen logins** | They are encrypted in the database. The key to them (`MERIMEN_CRED_KEY`) is on the Mac mini, with the access to the database and the logged-in Chromes, and in the website's settings on Vercel | The scripts and the planner run without the worker's secrets. To check: disk encryption of the Mac mini, who can log in to it and to Vercel. After a loss: a new key, and the firms change their Merimen passwords (`plan.md` N1.5) |
| **The long-term targets are missed** | Speed: on the website Phase A took 3 min 35 s for one case before the two lanes (2026-12-11), and no website case was timed since; on the owner's Mac it took 50 s for one case after 2026-12-22 (`playbook/00-start-and-rules.md`). A plan in Phase B adds 1 to 5 minutes. Load: 20 slots, 16 GB of memory, 6 head starts, planners in Phase B not limited, one host; never measured | Minutes per case on the timeline (`plan.md` N2), then a load test that decides about a limit for all planners and a second host (N1.8) |
| **The Mac mini fails, or its disk is full** (93 % on 2026-12-08) | One machine. Jobs come back after 15 minutes without a sign of life, but only a running worker takes them. An admin page warns from 90 % on | Planned: a daily sign of life, a written restore recipe, a mail and a rule for what is cleaned (`plan.md` N1.5, N1.7) |
| **A second firm gets no service** | It needs its own Chrome: a line in `WORKER_ORG_ACCOUNTS` made by hand, or `WORKER_CHROME_AUTO`, which is off. Without one its cases wait with no end | One of the two before a second firm signs up (`plan.md` N3). An operator mail, once per firm |
| **A newly saved login cannot be checked** because of something on our side | It is tried again as long as the reason lasts | An operator mail after 10 minutes |

Accepted limits:

- A script that hangs holds its slot for at most 2 hours per try. After 15 minutes without a sign of life the firm's first member gets a
  mail.
- When a photo is missing in Merimen and another photo of the case has the same name, the worker does not guess which one it is and writes
  a note.
- A part a person unticked in Merimen is ticked again when a new plan has it, and a photo deleted by hand is sent again at the next 「完成」.
  A deleted manual row with a price to check stays off once the last checks of a later run saw that it is gone.
- A document read that has to be done again much later starts only when somebody opens a page of the website.

## Open questions

1. **Same plate** ("Several cases at once"). Should the second case start after some hours although the first is still open, or is the mail
   enough? Needs the owner once a second firm is live.
2. **The old in-worker steps.** They are about 3,300 lines and still imported, and in December a rule about bumper sensors had to be changed
   in them too. Remove them, so nobody can switch to outdated rules? Needs the owner. Suggested: yes, right after `plan.md` N2.
3. **Rules for the values read from the documents (Step 1)** that the worker holds itself (`create_spec.py`, `report_spec.py`,
   `mac_batch.py`). Suggested: one small JSON file with the insurers' patterns, codes and names and the Liberty regions, carried into both
   programs by `scripts/sync-playbook.mjs` and read by `create_spec.py` and `web/src/lib/insurers.ts`; for the rest a test that compares.
