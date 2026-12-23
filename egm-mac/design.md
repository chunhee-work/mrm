# The website worker runs the Mac batch scripts (rev 29, 2026-12-23)

- **Status:** built. The first real case went through the website on 2026-11-30 (`plan.md` §A2); the worker has run on the Mac mini since
  2026-12-02. What is decided and not built yet is in `plan.md` §A4 (N1).
- **Binding:** `egm-mac/owner_rules_context.md` (owner decisions) and `playbook/` (how each Merimen step is done).
- **Related:** `egm-260/design.md` (Step 2 in detail), `web/DECISIONS.md` (technical decisions by date), `worker/README.md` (setting up and
  running the host, switches). Reviews: `egm-mac/goldfish_review_report.md`, `egm-mac/resolve-2026-12-15/`, `egm-mac/review-2026-12-22/`.
- **Numbers:** a limit or a waiting time stands here only when a decision depends on it. The code and `worker/README.md` hold the others.

## Words

| Word | Meaning here |
|---|---|
| Merimen | The insurers' claims website. It has no API: a script fills its pages in Chrome |
| Worklist | Merimen's list of open cases. The worker reads the personal list of the account's user. Not on it: a case without an Adjuster, a case that was handed in, another user's case |
| Firm | A customer of the website (`org_id` in the database). It saves one Merimen login, which is one Merimen account |
| Operator | The person on our side who looks after the worker: today the owner |
| Operator mail | A mail from the worker to the operator; see "Mails" |
| Worker | `worker/autopilot_worker`, one Python process on the owner's Mac mini. It takes jobs from the database |
| Job | One row of the table `jobs`: `intake`, `photo_model`, `phase_a`, `phase_b` or `checks` for one case |
| Slot | A place for one running job; 20 on the Mac mini (`WORKER_SLOTS`) |
| Batch scripts | `tools/batch/*.py`, `tools/step2/*.py`, `tools/naming-desk/` (photo names), `typesafe/step2_plan.py` (the draft plan) and the browser scripts they call, `tools/mrm-bot/*.mjs`. The owner also runs them by hand |
| Batch folder | `~/mrm-bot/worker_batches/<case id>/`: the files of one case, laid out as the scripts expect. `~` is the worker's own HOME |
| Mark | A small file in the batch folder that says what an earlier run already did |
| Playbook | `playbook/*.md`, the owner's rules for every Merimen step |
| 「完成」 | "Done": the button a user presses after checking the photo names |
| Phase A, Phase B | The Merimen work before and after 「完成」 |
| Create | The press that makes a case in Merimen: Next on Merimen's form for a new case |
| Step 1, Step 2 | Step 1 reads the documents (on the website). Step 2 chooses parts, labour and prices (Merimen's pages Select Parts and Estimate Details). The step numbers inside `phase_a.py` are a numbering of their own, used only in the section "Phase A" |
| Catalogue | The parts Merimen offers for the car model, saved as `~/mrm-bot/s2/cat_<PLATE>.json` |
| Planner, plan | A headless Claude Code run that writes which parts, labour, quantities and comments the estimate gets: `~/mrm-bot/s2/final_plan_<PLATE>.json`. The prices come from code |
| Head start | A planner run that starts in Phase A, before the user has checked the photo names |
| Manual row | A row of the estimate that we add because Merimen's catalogue does not offer the part: name, quantity, comment, price |
| Price table, reference row | `tools/merimen-part-prices-data.md`: parts and prices of earlier estimates. One line of it is a reference row |
| At-fault plate | The plate of the car that caused the accident |
| Put back | The job goes back to the queue and starts again later by itself |
| Try | A start of a job that counts towards the job's limit: 9 for a job that works in Merimen, 3 for the photo model. The website counts its reads of the documents by itself |
| Timeline | The event lines of a case on its page (table `case_events`) |
| Note | One line in the case's record (`case_events`): something the worker could not do or was not sure of. The website does not show it |
| Stop | The job has ended and goes no further without a person |
| Failed (case) | `cases.status` is `failed`: the website could not read the documents, or no credit was left. A case the worker stopped is not a failed case |

## Problem statement

An adjusting firm types every motor claim into Merimen. By hand this takes 15 to 20 minutes a case (`plan.md` §1). The owner's Mac does most
of it with scripts that a person starts, watches and corrects. The website's customers have no such Mac and no such person: their cases must
run day and night with nobody watching.

There were two problems:

1. The first worker had its own, rewritten Merimen steps. Every playbook rule then existed twice, and the two copies became different.
2. The scripts were written for a person who reads their output. The worker turned their findings (a price that differs, a door side no
   photo shows, a missing photo) into stops that asked the firm's user to decide or to press a button. Such a question needs the estimate
   open in Merimen, which the user does not have in front of them, and the case waited.

## Goals and non-goals

### Goals

1. A case goes from upload to "Ready to submit in Merimen by hand" without asking the user for a decision about the Merimen work. The user
   uploads, checks the photo names and presses 「完成」.
2. A case waits for its user only for what nobody else can supply (first table of "What stops a case"). One exception: a case whose
   documents our side could not read waits, after several tries, until its user presses "Read again".
3. There is one set of Merimen steps and one set of rules: the scripts and the playbook of this repository.
4. What the worker could not do, or guessed, stays in the case's record, up to the limits in "The notes". One step leaves no trace on
   purpose: the car-model report file, which the website does not use. For the user a finished case is done and nothing else (owner,
   2026-12-23: "when done then it's done").
5. One claim never gets a second Merimen case, because Merimen cases cannot be deleted. The worker never submits to the insurer.

The long-term targets are 3.5 minutes per case end to end (owner, 2026-12-02; this document counts from upload to ready, without the user's
naming time) and 100 cases at once (owner, 2026-12-05). The setting today is 20 jobs at once. Both are far from proven: see "Risks and
mitigations".

### Non-goals

- Submitting a case to the insurer. A person does that in Merimen.
- Merimen steps written in the worker itself.
- Rules that hold only on the worker. A changed rule goes into the playbook and the scripts, so the owner's own runs follow it too.
- Parts of the owner's Mac flow that the website replaces or does not offer: WhatsApp intake, the reading agents of Step 1, the Google Sheet
  row, push notifications, the car-model report as a page.

## Cost and proof

- **Cost:** about US$1 to 2 of AI per case, from the production database.
  - Reading the documents: US$0.15 (average of the December cases). The odometer: US$0.02 to 0.13.
  - The plan: US$0.80 to 1.76. One full plan cost US$0.80 to 0.89 (four runs of one test case, long prompt). A head start and its revision
    cost US$1.76 with the long prompt and US$0.81 with the short one that is used now (one case each).
  - The target is at most US$2.5 (`plan.md` §A1). A retry uses the finished plan again and adds nothing.
  - A case whose plan is refused at every try costs more: two or more planner runs per try, about US$7 to 16 over 9 tries. No limit ends
    that earlier (a candidate in `plan.md` §A4). A planner run that was ended at its time limit leaves no cost in the database.
- **Not proven live.** These ways ran only on fake Merimen pages and in unit tests:
  - photos sent or renamed again in Phase B
  - parts taken off after changed photo names
  - a create whose case the worklist does not show, and which page follows the save of the create form
  - how an empty worklist looks: a firm without an open case can create its first case only when the script recognises that page. It is
    looked at once, reading only, before `plan.md` N3
  - two messages of Merimen in one box
  - a login typed in a tab of its own beside an earlier user's session
  - going on after Merimen did not confirm a press for the second time
- **How the operator finds the first live case of each.** No mail and no page says that one of these happened. The words to look for in
  `case_events` are `TAKEN OFF`, `sent with the final name`, `does not show in the worklist yet` and `Select Parts was not confirmed twice`;
  then the case is checked in Merimen. A login in a tab of its own leaves no line, and a long run can lose one, because only 36 script lines
  of a run are kept.
- **Not known:** whether the price boxes below a manual row move when that row is deleted, and whether that also happens to rows without a
  catalogue price.
- **Acceptance test:** ten real cases in a row, each checked by the owner in Merimen (`plan.md` N2, with the numbers to watch). Not done
  yet.

## Architecture

### Components and data flow

```
 user ─1─▶ website ─2─▶ database ◀─3─▶ worker ◀─5─▶ batch scripts ─6─▶ Chrome of the account ──▶ Merimen
              └────2─▶ file store ─4─▶ worker ◀─5─▶ planner
                                       worker ─────────7─────────────▶ Chrome of the account
```

Left out of the picture: the photo model and the rules checkout (both on the Mac mini) and the outside AI services (second table below).

1. Files, corrected photo names, 「完成」.
2. The case, its files, and the jobs `intake` and `photo_model`. The website also reads the case's state here.
3. The worker takes jobs and writes job states, timeline lines and notes. The website shows the job states and the timeline lines that have
   a title, not the notes. The worker itself queues the jobs `phase_a`, `phase_b` and `checks`; `phase_b` when it sees that the user has
   pressed 「完成」.
4. The case's files, copied into the batch folder.
5. Settings go in as environment variables; printed lines and an exit code come back. The planner gives back a plan file.
6. The scripts fill Merimen's pages.
7. The worker logs the account in.

| Component | What it does | Code |
|---|---|---|
| Website, on Vercel | Upload, document reading, photo-name page, case timeline | `web/`; stops and timeline in the user's language: `web/src/lib/case-stop.ts`, `case-text.ts` |
| Database (Neon), file store (Cloudflare R2) | `cases`, `jobs`, `case_events`; the uploaded files | `web/src/db/schema.ts`, `web/drizzle/` (tables); `web/src/lib/store/` (files) |
| Worker | Claims jobs, writes the batch folder, runs the scripts, turns their printed lines into timeline lines, notes, put-backs and stops, logs in | `worker/autopilot_worker/`: `mac_phase.py` (the two phases), `mac_run.py` (running a script, reading its lines), `mac_batch.py` (the batch folder), `jobs.py` (tries and waits), `relogin.py`, `login_flow.py` (login), `alerts.py` (mails) |
| Batch scripts | All work in Merimen except the login. A second run makes no second case and sends no document or photo that is already there; report, rates and report texts are saved again | `tools/batch/`, `tools/step2/`, `tools/naming-desk/`, `typesafe/step2_plan.py`; `tools/mrm-bot/` (browser scripts, one task each) |
| Photo model | Suggests a name for each photo. It runs on the Mac mini, inside the worker | `typesafe/photo_train/`, `worker/autopilot_worker/photos.py` |
| Planner | Decides parts, labour, quantities and comments from the catalogue, the photo names and the playbook. It never touches Merimen and sets no price | `mac_plan.py`, `mac_headstart.py`; prompt: `tools/step2/slim_brief.py` |
| Rules checkout | A clone of this repository on the Mac mini (`RULES_DIR`). Scripts, playbook and planner run from it; the worker pulls `main` before a job when no script runs | `rules.py` |

**What goes to an outside AI service.** Anthropic's models read and plan. Jev, the owner's name for TypeSafe System One, answers
multiple-choice questions.

| Service | What it gets | For what, and from where |
|---|---|---|
| Anthropic | The uploaded documents; the pages that matter once or twice more | Reading the documents; from the website (`read-docs.ts`, `second-check.ts`) |
| Anthropic | Catalogue, photo names, case data, playbook. The planner can also open the case's photos and read its batch folder | The plan; from the worker (`mac_plan.py`) |
| Anthropic | The odometer photo, up to 3 photos of the body | Odometer and colour when Jev gave no answer; from the worker (`mac_phase.py`) |
| Jev | Both insurers' names and the place of the accident | Second check of the insurers; from the website (`jev-checks.ts`) and again in step 1 of Phase A (`phase_a.py`) |
| Jev | Single photos | Colour and odometer; from the worker (`jev_colour.py`) |
| Jev | Photo names with the rows and quantities of the estimate | The last checks of Phase B (`sync_check.py`) |
| Jev | Every page of the case's PDFs, at most 60, with identity card numbers and addresses of both sides | Only with `JEV_PAGES=1` on the host: a check after Phase A that only warns (`jev_pages.py`; allowed by the owner, 2026-11-27). Whether the switch is on there is not known here |

The Python files say in their first lines what they hold; `tools/mrm-bot/README.md` describes the browser scripts. Tests: `worker/tests/`;
`test_*.py` beside the scripts; `tools/mrm-test/` (browser scripts against fake Merimen pages; the workflow `merimen-forms.yml` runs them,
and `apply_plan.py` without `finish.py`, on a stand-in for Merimen); `web/src/**/*.test.ts`, `web/test/`, `web/e2e/`.

### The jobs of one case

| # | Who | What happens | Result |
|---|---|---|---|
| 1 | User, website | Uploads the files. A firm with several workshops confirms the case's workshop | Case and files saved |
| 2 | Website, `intake` | Reads the documents (`web/src/lib/scan-case.ts`, `read-docs.ts`) | `cases.case_data` |
| 3 | Worker, `photo_model` | The photo model suggests a name for each photo | Names on the photo-name page |
| 4 | Worker, `phase_a`, once every photo has a name or job 3 has given up | Creates the Merimen case and fills everything that does not depend on the final photo names | A Merimen case with report, rates, texts, documents, photos |
| 5 | User | Checks the photo names (also while job 4 runs) and presses 「完成」 | Final names |
| 6 | Worker, `phase_b` | Final photo names, parts, labour, prices, comments, last checks | "Ready to submit in Merimen by hand" |
| 7 | Worker, `checks` | Deletes the case's files from the Mac mini | Case done |
| 8 | A person | Checks the estimate in Merimen and submits it | The insurer has the case |

### Phase A

`tools/batch/phase_a.py` prints a line `== <number> …` for each step. Steps 1, 3 and 4 run one after the other (step 2, the photo model, is
job 3 above). Then two lanes run side by side: the report side (5, 6, 12, head start, 7) and the files side (9, 8, 10, 11). Step 12 waits
for 6 and 9; step 7 waits for the betterment that 6 reads.

| Step | Work | If it does not go through |
|---|---|---|
| 1 | Car model | The closest option of Merimen's list, with a note. A make Merimen does not list: see "What stops a case". A model list that did not load: put back |
| 1 | Second check, by Jev, of the two insurers and of the region of Liberty (an insurer Merimen lists once per region) | What the documents gave is entered. A different answer Jev is sure of (0.80 or more) is a note |
| 3 | Create the case | See below, and "What stops a case" |
| 4 | Read the case's two Merimen numbers from the worklist, or take the ones the create printed | See "What stops a case" |
| 5 | Adjuster Report | Done once more. Fields that stay empty: a note. Report still not saved: Merimen then gives no catalogue, so the job is put back |
| 6 | Discount and labour rates; reads the betterment (the percentage Merimen takes off new parts for the car's age) | Rates are set once more inside the step, then a note. A betterment that was not read: done once more, then a note |
| 12 | Catalogue, and a draft plan: a first list of parts by rule, which the planner corrects | The page did not load: put back. A car model without a catalogue goes on; every part becomes a manual row. No draft plan: goes on, Phase B makes a new one |
| 7 | Report texts, read back after saving. The save sends the whole report form, so the step never saves before the Manager and Adjuster lists are there | Done once more, then a note |
| 9 | Photo plan (which photo gets which name and which place in Merimen's list) from the photo model's names | Put back |
| 8 | Document upload (what is there already is skipped) | A file the list shows as missing is sent once more inside the step, then a note names it. While the list does not load nothing is sent blindly, and the step is done once more. While none of the case's documents is in Merimen the job is put back, at most twice, then it goes on with a note: never a stop (owner, 2026-12-14) |
| 10 | Photo upload with the photo model's names | Done once more, then left to Phase B, which sends what is missing |
| 11 | Car-model report file | Goes on without a note: the website does not use this file |

"Done once more" (steps 5, 7, 8, 10 and a betterment that was not read) is a second run of `phase_a.py` in the same job: steps 1 to 4 find
the case again, then only the steps that failed and the steps that need them run (`_REDO_A` in `mac_run.py`).

**How often a form for a new case is sent.** Before a create the worklist is read; see "What stops a case" for what holds it back. A form
whose field did not take is not sent, but filled once more at once. When Merimen answers "must have Handling Insurer indicated", the form is
sent again after a short wait, at most 5 times in all (playbook 00); the worklist is read before each, and nothing is sent when it does not
load or shows a new case of the plate. Any other refusal ends the run, and the next try begins afresh.

**Step 3 exists twice in `phase_a.py`.** On the worker one run fills the form without sending it and a second run sends it; the mark
`create_submitted_*` is written before that second run, `create_next_*` right before Create is pressed. On the owner's Mac one run fills and
sends the form, with marks of its own. So the owner's daily runs do not test the worker's create. One procedure for both is a candidate
(`plan.md` §A4).

Colour and odometer come from the documents, then from Jev, then from a second reader (the planner's program with only its Read tool). An
unknown odometer is entered as 0; an unknown colour is left as Merimen has it. What the worker worked out by itself stands in the case's
record as `Guessed: …`.

### Phase B

1. **Photos.** `phase_b.py` compares Merimen's photo list with the case: it sends missing photos (at most twice each), renames, sets the
   order. It writes a record before every change, so a run that was cut off goes on from there. Photos of an upload that had to be killed at
   its time limit are not sent again (playbook 06). Before the script starts, the worker turns one or two names of the other side of the car
   that stand between names of one side (`mac_batch.fix_lone_sides`, playbook 03), with a note. A name the user typed, or confirmed as it
   stood, is never turned.
2. **Plan.** A head start is used as it is when no photo name changed, and revised when some did. A full plan is made when there is no
   usable head start, when the revision fails, or when the rules commit has changed since the head start. When no head start was started,
   the plan is made beside the photo work. A plan file `apply_plan.py` could not work with counts as no plan.
3. **Estimate.** `apply_plan.py` ticks the parts on Select Parts, opens Estimate Details, adds the manual rows, and sets paint, quantities,
   comments and prices. A part that does not stay ticked is ticked once more, then added as a manual row. A catalogue row keeps its
   catalogue price. The price of a manual row comes from code, in this order: the owner's fixed prices; the catalogue price of the same part
   on this estimate; the price table; the owner's price lists for the make; the price of the closest name; else 0.00
   (`tools/step2/manual_prices.py`, playbook 08).
4. **Last checks.** `finish.py` deletes the rows the plan wants gone, and doors, front windscreen and inner boot-lid lamp that no photo
   shows and the plan did not tick. Another row is a note only when it belongs to a photo name the user changed and no photo carries any
   more; every other row without a photo is not reported. It then sets prices, quantities, comments and door hinge texts by rule and runs
   the last checks. A page that did not load is read once more, a price that did not land is written once more.

**When Step 2 goes on, and when the job is put back:**

- **Put back each time:** Select Parts or Estimate Details did not load, a Save on Select Parts kept nothing, or the estimate shows no row
  at the end although the plan has one. An estimate is never finished without its parts.
- **Put back once, then on with a note:** Merimen did not confirm a press (Apply & Submit, or Next), or none of a changed plan's new ticks
  stayed. When it happens again in the next run for the same photo names, the run does everything that follows. At least one ticked part
  must then be on the estimate.
- **Tried once more, then a note:** one part, row or value is missing on a page that did load, or a script for rows, quantities, comments or
  empty fields printed no result. The rows are read after every Next; when a ticked part has no row, Next is pressed once more.

A car model without a catalogue has nothing to tick, so its page counts as loaded. A second run for the same photo names applies nothing
twice: marks say which names the plan was made for, applied for and finished for.

**When the user changes photo names after the parts were ticked.** The website locks the names once "Ready to submit" is written, so this
happens only while Phase B runs, is retried or has stopped. The plan is made again, and the worker takes off what its own earlier run put
there and the new plan does not have (`tools/step2/replan.py`; the rules are in playbook 07).

- What Thatcham (a repair method Merimen applies to the ticked parts) added goes with the parts it came for.
- What a person ticked, added or typed stays, in this run and in every later one (exceptions: "Accepted limits"). The price a person typed
  on a manual row is kept when that row is added again.
- A new plan without any part takes nothing off, with a note.
- Names that are changed back use the plan of the finished estimate again, unless another plan was applied in between.
- The rules of `finish.py` still apply to every row, a person's too: the deletes above, the fixed quantities, and the catalogue price on
  catalogue rows.

Two more ways are in the code and switched off for everybody, the owner's own runs included: `applyall.mjs`, which does the work of
`apply_plan.py` in one tab (`APPLYALL`), and a table of labour rules (`LABOUR_TABLE`). `plan.md` §A4 (N1) says what decides about them.

### How the worker drives a script

- **One process per run**, in its own process group, with a time limit of 2 hours. Each browser script inside has its own limit: at most 40
  minutes, for the photo upload 1 hour per 30 photos. From 31 photos on, the 2 hours of the run end first or at the same time. The photo
  upload also ends itself after 15 minutes without a finished photo.
- **Ending a run:** the worker asks the scripts to stop, waits up to 3 s, then kills them. The upload scripts use that time to close their
  page, because a page that uploads goes on sending after its script is gone.
- **Settings go in as environment variables** (`mac_run._env`): the batch folder, the account, the address of the account's Chrome, Manager
  and Adjuster names, `MRM_WORKER=1`. The keys for the database, the file store, the mails and the saved logins are removed first. The keys
  of the two AI services stay when they are set, so a script must never print its environment.
- **Results come back as printed lines and an exit code.** 75 = logged out, 76 = the account's Chrome went away, 124 = over the time limit,
  any other code but 0 = the script failed. The line patterns are in `mac_run.py`, those that decide who has to act in `mac_phase.py`.
  `worker/tests/test_script_texts.py` checks that every stop and note pattern is still printed by one of the scripts, and every success line
  by its own script.
- **The wording of a stop is read again by the website** (`web/src/lib/case-stop.ts`), which decides from it who has to act. Tests on both
  sides pin the words. A stop kind as a field of its own is a candidate (`plan.md` §A4).
- **A script that could add something twice** (create, documents, photos, manual rows) reads Merimen first. A logout or a crash ends the
  run; the next run starts by reading.
- **A new connection to a Chrome waits until every tab of it has Merimen's answer.** A script that could not connect for that reason has
  done nothing yet, so it is started again, at most twice more (`tools/batch/mrm.py`).
- `MRM_WORKER=1` turns on what only an unattended run needs: exit 75 instead of waiting for a hand login, the worker's own create, a second
  upload of missing documents, the removal of the worker's own earlier ticks, notes instead of questions.

## What stops a case

Two rules decide (owner: "It all should be automatic, should never stop and ask user", 2026-12-22):

1. **A step that does not go through is done once more in the same job. If the case can go on without it, it goes on with a note.**
2. **If the case cannot go on without the step, the failure is ours.** The job is put back and tried again by itself; the user is asked for
   nothing. The one exception is the last row of the first table.

### The case waits for its user

| What | What the user does | What starts the case again |
|---|---|---|
| A document is missing: not uploaded, or a field Merimen needs is in none of the documents | Uploads it | The upload: the documents are read again |
| A file cannot be used: empty, broken, too large, too many pages, or a zip the website refuses | Sends another file | The upload |
| The case's workshop, when the firm has several | Confirms it on the upload page | The confirmation |
| 「完成」 | Checks the photo names, presses the button | The press |
| The firm's details are not complete: Merimen login with the signed authorisation, Manager, Adjuster, a workshop | Completes them on the website | No new case can be started before that. A case that already waits starts by itself |
| A Manager, Adjuster or workshop name that Merimen's list, once loaded, does not have | Corrects it on the website's Details page | Saving: every case of the firm that stopped for it runs again |
| The Merimen login: password rejected, account locked, a code asked for, or no clear answer to a newly saved login in 3 checks | Saves the login again under "Fix login" on the website's Cases page. The firm also gets a mail | The login works |
| No credit left when a case is started or its documents are read again | Buys credits | The user starts the case, or presses "Read again" |
| Our side could not read the documents after all tries (third table) | Presses "Read again"; the credit has come back | The press |

### Somebody on our side looks at the case

The worker may be about to create a second Merimen case, which could not be deleted. The user sees one sentence that asks for nothing, and
no button.

| What | When |
|---|---|
| The worklist has an open case of this plate that this case did not make, whoever made it: a person in Merimen, or another case of the website (owner, 2026-12-15) | At once |
| More than one new case of this plate has appeared in the worklist since this case pressed Create | At once |
| Create was pressed, by this case or by another website case of this plate, and nothing shows whether a Merimen case came out of it | After at most 4 tries |

Merimen's own page "this car has an active claim already" stops nothing: the worker confirms it, and a note says so (owner, 2026-08-10).

What the operator does then is in `worker/README.md`, first section ("放行一个停在「等我们看一看」的案子"): look for the plate in Merimen among all cases of
the firm and compare the at-fault plates. A new claim is released with the mark `create_ok_<PLATE>`. One rule stands above the steps: the
numbers of a Merimen case that another case made are never written into this one, or this case's report and parts would go into that other
case.

### The worker tries again by itself

| What | Tries | After the last one |
|---|---|---|
| A script crashed, failed or ran over its limit; the account's Chrome went away during the run; a Merimen page did not load, or a Save on Select Parts kept nothing; the estimate shows no row; Merimen refused the form; the Adjuster Report was not saved; the catalogue page did not load; no plan; a file could not be read; the worker crashed | 9 over about 12 hours, the first ones close together | Stop "on our side" |
| Merimen made the case, but the worklist does not show it and the create did not say its second number | 9, as above | Stop "on our side", although the case is in Merimen |
| The car make is not in Merimen's list; the case data would give the same refusal every time | 1 | Stop "on our side" at once |
| The photo reader (Jev, then the second reader) gave no answer about the car's colour | 3 | A note; the colour stays as Merimen has it |
| None of the case's documents is in Merimen after the upload | 3 | A note |
| The photo model fails | 3 | The user names the photos by hand (the website mails the firm); Phase A goes on |
| Reading the documents fails on our side (website) | 6 over about 1 h 45 min; 3 when a read timed out | The case fails, the credit comes back, the user can press "Read again" |
| Logged out of Merimen; the login does not work for a reason on our side; another case of the same plate is not done yet here; the firm's Chrome is starting, or the firm has none; the worker was restarted | Not counted | It waits as long as the reason lasts |

### The case goes on with a note

**Reading the documents**

- a value that a second look reads another way

**Phase A**

- a car model that is only the closest
- an insurer or a Liberty region that Jev reads another way
- Merimen's own page that the car has an active claim already
- report fields that stayed empty; rates, betterment, report texts or documents that did not go through
- colour, odometer, town, labour type and other values the worker worked out: they stand in the list of guesses

**Phase B, photos**

- a photo that is missing, out of order, not renamed after the second run, or that cannot be told by its name
- names that were turned to the other side

**Phase B, estimate**

- a press on Select Parts that Merimen did not confirm for the second time
- a part that is not on Select Parts although the page loaded, or that is ticked and has no row after Next was pressed once more
- a part code the catalogue does not have (planned again once, then left out)
- a row, quantity, comment or price that was not written
- what only the earlier photo names needed and could not be taken off; rows that could not be deleted; a new plan without any part
- a price with no exact reference, or from fewer than 5 reference rows (`PRICE CHECK`)
- a door hinge whose side no photo shows (`HINGE CHECK`)
- the findings of the last checks, or that they did not run and why
- the planner's doubts

### What the pages show

A stop is one event line, however long. `web/src/lib/case-stop.ts` sorts it into four kinds: `names` and `workshop` show a button to the
field to correct; `check` (somebody on our side looks) and `ours` show a sentence and ask for nothing. `ours` also offers Try again and
Delete once the case is opened.

- Each missing document is named by its own name.
- A case that is being retried looks like any case that is worked on.
- A case that waits for another case of its plate says "Queued". A case whose firm has no Chrome, or whose Chrome or login has not worked
  for 10 minutes, says "Waiting: we are fixing the worker". The list and the case's own page say the same.
- A job Phase A had to leave (report, documents, photos) gets no tick at the end of Phase A.
- The timeline shows what has a title in the user's language; the scripts' own lines and the notes stay in the database.
- A finished case says "Done" and nothing else.

### The notes

- The worker writes one line `NOTE <text>` per finding, at most 24; the last one says how many more there are. The planner's doubts (at most
  10), the guesses (at most 6) and what a second look at the documents reads another way are lines of their own.
- The notes of Phase A stand beside "Phase A done" and again, with those of Phase B, beside "Ready to submit in Merimen by hand". A second
  「完成」 writes the set again.
- They are our record of the case and the measure for `plan.md` N2, which counts only the lines beside the last "Ready to submit".
- A put-back or a stop writes no notes. When only the last checks ran again, the notes of the earlier run that ticked the parts are kept.

### Mails

| What happened | When the mail goes out | To |
|---|---|---|
| A case stopped and waits for us (every kind but a wrong name) | When the worker sees it; stops found in the same pass share one mail | Operator |
| A case waits for the same car of another firm | After 4 hours, once per case | Operator |
| A firm has no Chrome; its Chrome does not answer; the login after a logout does not work, with the reason | After 10 minutes, once per wait | Operator |
| A newly saved login cannot be checked because of something on our side | After 10 minutes, once per wait | Operator |
| Merimen logged the same case out again and again | At the 8th logout within 6 hours, once per case | Operator |
| Only with `WORKER_CHROME_AUTO`: the start of Chromes for new firms does not work | After about 5 minutes, or 3 failed starts | Operator |
| No credit or no limit left at the AI vendor | At once, at most once a day | Operator |
| The rules checkout could not be pulled | After 3 failed pulls, then once a day | Operator |
| A job gave no sign of life | After 15 minutes (photo model 90), once per job | The firm |
| Merimen rejected the login, locked the account or asked for a code; or a newly saved login got no clear answer in 3 checks | At once | The firm |
| The photo model gave up on a case | Once | The firm, from the website |

- The worker's mails need three settings on the host: `RESEND_API_KEY` and `EMAIL_FROM` for every mail, `WORKER_ALERT_EMAIL` for the
  operator's. On 2026-12-19 they were missing on the Mac mini. Until `plan.md` N1.9 is done no mail of the worker leaves, and a stop shows
  only on the case and on `/admin/flow`.
- With the first two and no `WORKER_ALERT_EMAIL`, only two of the operator's mails go out, the credit and the pull mail, to the first member
  of the first firm with Merimen work.
- Nobody gets a mail when the website gave up reading a case's documents.

## Host, Chrome and login

- **Host.** One Mac mini, launchd service `com.apc.worker`. The worker's HOME is the folder `apc-worker/home` in the owner's home, so the
  worker's `~/mrm-bot` is not the owner's.
- **Chrome.** One Chrome window per Merimen account. Each browser script opens its own tab, so a case can have several tabs open at a time.
  The worker uses ports from 9322 on; 9222 to 9225 are the owner's own windows.
- **Which Chrome a firm uses** stands in three settings that belong together; a change needs a restart of the worker:
  - `WORKER_ORG_ACCOUNTS`: the account of a firm (needed from the second firm on). Without it the firm's cases wait.
  - `WORKER_ACCOUNTS`: the port on which the worker logs that account in.
  - `MRM_PORT_ACCOUNTS`: the port on which the scripts work. Without it the firm's jobs fail and use up their tries.
- **A Chrome for each new firm** can be started by the worker itself in place of the three settings (`chrome_ports.py`, switch
  `WORKER_CHROME_AUTO`, off until its own rollout ends).
- **A Chrome that does not work** holds up only its own firm. One that cannot be started is tried again as long as cases wait for it
  ("Doorbell" says how often). One that hangs is never closed by the worker (`CLAUDE.md`, "Never").
- **Rules pull.** Before a job the worker pulls the rules checkout and installs the browser scripts into `~/mrm-bot`, but only while no
  script runs. A job that starts beside a running script keeps the old commit. When the last pull is more than 2 hours old, new starts are
  held for at most 10 minutes to make room for one. The first job after a worker restart always pulls. A pull that fails keeps the last
  commit. A checkout with local changes, or on another branch than `main`, is not used: every job then uses up its tries.
- **Worker code.** The worker's own Python code changes only at its restart; a head start is a new process and runs the new code at once.
  The timeline line `Rules: <commit>` also names the worker's commit while that one is older. A merge that changes scripts and worker code
  together therefore goes in this order: stop the worker, merge, pull, `setup.sh`, start.
- **Doorbell.** The website writes a small file to R2 when there is work. The worker looks at that file, not at the database, so the
  database can sleep, because Neon bills the hours it is awake (`doorbell.py`). What else wakes the worker:
  - **Work put back for later** (a job, a login check): at its time.
  - **Work that nobody could take,** because its firm is logged out or its Chrome does not answer: the worker tries without a break for 30
    minutes after the last thing that happened, then for 3 minutes each time after 30 minutes, after 1 more hour, and every 2 hours from
    then on.
  - **A Chrome that lost its login:** the look at the Chromes needs no database and goes on every minute.
  - **Nothing at all:** the database is asked once every `WORKER_IDLE_FULL_SECONDS`, 30 minutes by default, one day on the Mac mini (the
    owner's choice).

  A ring that R2 did not take is made up for by the website's next query.
- **Login.** The worker logs in with the firm's saved, encrypted login when a job needs Merimen. After a logout it logs in again at once and
  keeps trying until it works, with no limit (owner, 2026-12-15). The job is put back without losing a try and starts again soon after. This
  ends only when Merimen rejects the password, locks the account or asks for a code. Then nothing is typed until the user saves the login
  again, so that we do not lock the firm out.
- **A login that does not work for a reason on our side** (no answer from Chrome, no login page, a wrong key, no clear answer) is tried
  again as long as cases wait ("Doorbell" says how often). After 10 minutes the operator gets a mail and the firm's cases say that we are
  fixing it.
- **A newly saved login** is checked by one login.
  - When the firm's Chrome is already logged in, the check passes without typing, so the saved password is not tested.
  - When Merimen gives no clear answer, the check is done again after 1 minute and after 20 minutes (Merimen locks an account for 15). Only
    the third unclear answer asks the user to save the login again.
  - The worker opens the firm's Chrome when it is not running, and a tab of its own when the open one shows no login form. When the new
    Merimen user is not the one the worker logged in last for the firm, it types in a tab of its own and closes the tabs of the earlier
    user; without a record of the last user, an open session is accepted.
- **Worker restart.** On a stop signal the worker takes no new job and ends the running scripts at once. Their jobs go back to the queue
  without using a try and later go on from what Merimen shows. A job whose outcome could not be written in the time allowed is taken back at
  the next start, with its try counted. The time limits are in `worker/README.md`.

## The planner

- It runs `claude -p` in the rules checkout with a short prompt (`tools/step2/slim_brief.py`) and a time limit. It can read, search, write
  and edit files, search the web, and start one shell command, the price lookup script (needed only with `MANUAL_PRICES=off`). It has no
  browser script and no git.
- **Time:** a full plan takes 1 to 2 minutes with the short prompt (about 70 s in a comparison on 6 cases, 89 s on the owner's Mac). When
  the short prompt cannot be built, the worker uses the long one (`tools/step2/brief.md`); a plan with it took 4 min 40 s.
- It writes only in its own folder for this run. The worker checks the plan and copies it to its place. In Phase B the batch files that
  later scripts trust (`mac_run._control_files`) are compared before and after; when one changed, the worker restores it and plans once
  more.
- **Text from documents can hold instructions.** That is why the price lookup is the only script it can start, and why reading is denied to
  it for the folders of other cases and for the owner's home, except the folders it works with. The second reader of colour and odometer can
  read only its own folder there. What stays open (`plan.md` N1.1): the list is made when the run starts, so a case folder created later is
  not on it; files of other plates in `~/mrm-bot/s2` can be read; a web search can carry text out. The owner keeps the web search
  (2026-12-15).
- It keeps no transcript of a run (`CLAUDE_CODE_SKIP_PROMPT_HISTORY=1`, since 2026-12-22).
- At most 6 head starts run on the host at once (`WORKER_HEADSTART_MAX`); a case above that plans in Phase B.
- The case page never shows the words Claude or Anthropic (owner, 2026-12-01).

## Several cases at once

Up to 20 jobs run side by side, each with its own tabs and batch folder. Browser scripts of one account start 0.5 s apart; six in the same
instant once logged the account out.

**Same plate.** Many files of the scripts are named by plate, so two cases of one plate never run together on the host, whichever firm they
belong to: a lock file keeps their jobs apart, and between its jobs the first case holds the plate until it is done (owner, 2026-12-05),
perhaps for days. The same claim uploaded twice must also not get a second Merimen case. What the second case does depends on the first one:

| The first case | The second case | Decided in |
|---|---|---|
| Same firm; Create was pressed for it or it has a Merimen case; not done, failed or deleted | Waits ("Queued") and starts by itself | `store.py` (`PLATE_AHEAD_SQL`) |
| Another firm; from its first Phase A run on, also after it failed, until it is done or deleted | The same. The operator gets a mail after 4 hours | `jobs.py` (`SAME_CAR`); the website has a copy in `web/src/lib/ext/chrome-wait.ts`, which a test compares |
| Done, failed or deleted on the website, or made by hand in Merimen, and its Merimen case still in the worklist | Is not created; somebody on our side looks | `phase_a.py` (the worklist) |
| Deleted or failed after a Create whose result is not known, same Merimen account | For 3 days after that press it is not created: tried 4 times, then somebody on our side looks. Nothing starts it by itself after the 3 days | `phase_a.py` (the marks `create_submitted_*` of the other batch folders) |

A first case that stopped still holds the plate in the first two rows. The marks `create_submitted_*` and `ids.txt` stay in the batch folder
for ever.

## Files kept and deleted

**When a case is done,** `mac_phase.purge` empties its batch folder at once: documents, photos, case data, logs. It keeps the files named in
`KEEP_AFTER_DONE`: plates, Merimen numbers, the Merimen account name, the plan, what the worker ticked and the notes; no customer names,
identity card numbers or addresses of customers. A note can quote the place of the accident. Folders of deleted cases are emptied within
about 2 hours.

**Outside the batch folder:**

- **Files named by plate** in `~/mrm-bot` (catalogue, plan, photo plan, the rows read from Merimen, `moved_<PLATE>.json`): parts, prices and
  Merimen numbers, no customer names. The next case of the plate overwrites them.
- **Planner transcripts** from before the worker's first restart with `CLAUDE_CODE_SKIP_PROMPT_HISTORY=1` in its code (December 2026;
  `~/.claude/projects/`). They can hold case data. Claude Code deletes them after 30 days.
- **The uploaded files** in the file store (R2) go 30 days after they were last written. The files of an open case are written again as long
  as something happens in the case (`web/src/lib/keep-open-case-files.ts`). The files of a case the user deleted go after 7 days.

## Pause and rollback

- **Hold all Merimen work:** stop the worker. Queued jobs wait.
- **Take back a script or a rule:** revert the commit on `main` and restart the worker: its first job pulls. Without the restart the revert
  arrives with the next pull, on a busy host after 2 hours or more. The timeline line `Rules: <commit>` shows which commit a job ran on.
- **Take back worker code,** alone or together with scripts: stop the worker, revert, `git pull` in the rules checkout, `setup.sh`, start.
- **Go back to an older way of one step:** set its switch to `off` in the worker's launch environment and restart. At its start the worker
  prints which older ways are asked for, and a warning for a value it does not know. The switches are removed once `plan.md` N2 has passed.

| Switch | What comes back with `off` |
|---|---|
| `LANES` | The steps of Phase A one after the other |
| `HEADSTART_EARLY` | The head start begins at the end of Phase A |
| `WORKER_SLIM` | The planner's long prompt (`tools/step2/brief.md` and the playbooks) |
| `WORKER_PLAN_BESIDE_PHOTOS` | The plan of Phase B is made after the photo work |
| `MANUAL_PRICES` | The planner prices the manual rows |
| `HINGE_CMT_RULE` | The comments of door hinges come from the plan |
| `UNTICK_THATCHAM` | Labour that Thatcham added and no photo shows stays ticked, with a note |
| `SETTLE_POLL` | Fixed waits after a photo upload |

- **Last step, after a fault that hit several cases:** start the stopped cases again. A stopped case never starts again by itself, and "Try
  again" on the website is one case at a time, for that firm's own people. `python -m autopilot_worker.again` lists the stopped cases by the
  kind of their stop; with `ours` it puts back every case that stopped on our side, under the conditions of "Try again", and wakes the
  worker. Not covered: a case whose documents the website could not read; its user presses "Read again".
- **Not a rollback:** `WORKER_MAC_SCRIPTS=off`, the switch to the worker's old Merimen steps. Nothing stops those steps from taking a case
  the scripts have started, and they follow outdated rules and do not read the scripts' marks.

The steps to set up a new host are in `worker/README.md`, first section.

## Alternatives considered

| Alternative | Why not |
|---|---|
| Keep Merimen steps in the worker | Each rule exists twice, so every correction has to be made and tested twice, and the copies become different. Decided against by the owner on 2026-11-29 ([PR 180](https://github.com/chunhee-work/mrm/pull/180)) |
| Send the cases to the owner's own Mac runs | Needs a person at that Mac for every batch; the website takes cases at any hour |
| The user logs in, and we store no password. Built twice: in the user's own browser with an extension (dropped 2026-11-16), and in a browser window inside the website (`web/DECISIONS.md`, plans #38 and #40) | Merimen logs an account out again and again, and cases run day and night. Each such case would wait for a person. So the firm's login is stored, encrypted (see "Risks and mitigations") |
| Another host | A cloud machine (used until 2026-12-02) was paused by its provider for up to 14.5 minutes at a time ([PR 239](https://github.com/chunhee-work/mrm/pull/239)); a cloud browser service is paid by the minute, and a case keeps its browser open for minutes. A second host beside the Mac mini needs a fixed split of the firms first, because the plate lock, the 0.5 s gap between scripts and the marks against a second Merimen case are files on one host. The load test decides (`plan.md` N1.8) |
| One script run for many cases | The scripts share one output and one exit code, so a failure in one case ends or hides the others. One case per run keeps failures apart |
| Files of the scripts named by case instead of plate | Would end the wait between two cases of one plate. A HOME of its own per case would do it without a change in every script. Not now: how often that wait happens is not measured, and the second case waits by the owner's rule |
| Lock the photo names once ticking has begun | `tools/step2/replan.py` (about 420 lines) and its calls in `apply_plan.py` and `finish.py` would go; two of the larger faults of the last reviews were there. But the user's correction would be refused while their case is still running. How often names change that late is counted first (`plan.md` N2) |
| Make the estimate equal to the new plan from what the page shows, without a record of what the worker ticked | Simpler, and the correction is not refused. But what a person changed on an unfinished estimate would be lost, and playbook 07 keeps a person's work. The owner decides with the number of `plan.md` N2 |
| Stop when the worker is not sure (until 2026-12-22) | The user cannot judge a part code or a door side from a sentence, the case waits, and the estimate stays half filled. The person who submits has the whole estimate in front of them in Merimen |
| A list of the notes on the finished case, and a flag on its line (built on 2026-12-22, taken out in commit `88f57f4`) | It would show the person who submits where to look. But the same objection holds: nobody can judge a part code from one sentence. Owner, 2026-12-23: "never this, when done then it's done" |
| Retry without an end | A case that can never pass (a bug, a changed Merimen page) would start again and again, keep its plate blocked and hide the bug. 12 hours covers a night without anybody |
| A result file with codes instead of printed lines | Every script and more than 20 patterns would change at once. Kept as a candidate (`plan.md` §A4) |
| Planner without web search | Part numbers are checked against the maker's part names; without the search those parts become rows without a catalogue price |

## Risks and mitigations

| Risk | Today | Mitigation |
|---|---|---|
| **A line the worker was not sure of goes to the insurer** | Possible: the worker does not stop for a price or a side, and the website does not name them (accepted by the owner, 2026-12-23). A row without any reference shows 0.00 in Merimen; a price from a similar name or from few reference rows looks like every other price | A person submits and has the estimate in front of them. The notes are in the case's record. Planned: the owner checks ten real cases in a row, with the notes beside them (`plan.md` N2) |
| **A second Merimen case for one claim** | The guard knows this host's batch folders and the account's worklist. It misses a first case that has left the worklist, one without an Adjuster, one that another user of the firm made, and one with no known result more than 3 days after its Create. With the disk every mark is lost | "What stops a case", second table. Planned: the same check from the database (`plan.md` N1.2), and the marks in the restore recipe (N1.5) |
| **Nobody notices a stop on our side** | It shows on the case and, with its reason, on the admin page `/admin/flow`. The case can go on holding its plate | Operator mail |
| **One fault hits every case** (a bad commit, a changed Merimen page, a planner that does not start) | Each case is tried 9 times over about 12 hours, so the first stop mail comes only then; a fault of the planner also costs planner runs at every try. Mailed much earlier: no credit left at the AI vendor, three failed rules pulls, a Chrome or a login that does not work | "Pause and rollback", with its last step. Candidates: a mail while several cases are being retried, a limit on refused plans (`plan.md` §A4) |
| **An outside service is down** | Database: nothing new starts, and the outcome of a finished job is sent several times, else the job is done again. File store: a job that needs a file is put back, with its try counted. Website: nobody can upload or press, queued jobs go on. Anthropic: reading is tried for about 1 h 45 min and planning for 12 hours, then the case fails or stops on our side. Jev: a note | Nothing is lost, the cases are late. After an outage longer than the tries: the last step of "Pause and rollback" |
| **A printed line changes** and the worker reads it wrongly | The worker reads more than 20 patterns. A failure line that no pattern knows is not seen when the script ends with code 0 | The patterns are compared with the scripts' source (`test_script_texts.py`). Report, rates, report texts, documents, photo list, ticks and last checks count as done only with their own success line. Planned: a pinned rules tag (`plan.md` N1.3) |
| **New scripts run under the old worker process** | A merge is live for the scripts at the next pull, for the worker only at its restart. In between the worker reads the new lines with its old patterns, for as long as nobody restarts it | The order in "Host, Chrome and login", worker code. The `Rules:` line of each job shows it. A worker that restarts itself after such a pull is a candidate (`plan.md` §A4) |
| **A script that broke ends in a note** instead of a put-back | Rates, documents, the second runs of `phase_a.py` and `phase_b.py`; in Step 2 every script after Next, and the last checks | Rule 1 of "What stops a case": the case can go on without them. The note says what did not run |
| **The planner is misled** by text in a document | See "The planner" for what it can reach | Before: part codes are checked against the catalogue; a line that names a side, an end, a door, a pillar or a big panel needs a photo name that matches (exceptions: playbook 07); prices come from code. Afterwards the last checks report photo names that are not on the estimate, rows without a price, double rows and a total that is too low. Not checked: the text of comments, and a part whose name says none of these |
| **Somebody gets at the saved Merimen logins** | They are encrypted in the database. The key to them (`MERIMEN_CRED_KEY`) is on the Mac mini, with the access to the database and the logged-in Chromes, and in the website's settings on Vercel. The Mac mini pulls `main` and runs it, so whoever can write to `main` on GitHub can reach every firm's login | The scripts and the planner run without that key and without the database, which does not stop a script that was written to look for them. Planned: the pinned rules tag (`plan.md` N1.3) before the second firm; a look at the disk encryption of the Mac mini and at who can log in to it, to Vercel and to GitHub. After a loss: a new key, and the firms change their Merimen passwords (N1.5) |
| **The long-term targets are missed: 3.5 minutes per case** | Reading takes 111 to 164 s (8 cases), Phase A 50 s for one case on the owner's Mac, applying the plan and the last checks 144 s: together 305 to 358 s before the photo model, and without a plan. On the website no case was timed since the two lanes | Minutes per case on the timeline (`plan.md` N2) |
| **The long-term targets are missed: 100 cases at once** | 20 slots, 16 GB of memory, 6 head starts, planners in Phase B not limited, one host; never measured. Scripts of one account start 0.5 s apart and Phase B starts 25 to 30 of them per case, so 100 cases of one account would wait 20 to 25 minutes for their starts alone. The photo model takes one case at a time | The load test (`plan.md` N1.8), which decides about a limit for all planners and a second host. For cases of one account only fewer script starts per case help |
| **The Mac mini fails, or its disk is full** (93 % on 2026-12-08) | One machine. Jobs come back after 15 minutes without a sign of life, but only a running worker takes them. An admin page warns from 90 % on | Planned: a daily sign of life, a written restore recipe, a mail and a rule for what is cleaned (`plan.md` N1.5, N1.7) |
| **A second firm gets no service** | It needs a Chrome: the three settings of "Host, Chrome and login" and a restart, or `WORKER_CHROME_AUTO`, which is off. Without them its cases wait with no end | One of the two before a second firm signs up (`plan.md` N3). Operator mail |
| **A login never works** because of something on our side | It is tried again as long as the reason lasts, and no try of the case is counted | Operator mail; the cases say "Waiting: we are fixing the worker" |

The operator mails in this table do not leave the host until `plan.md` N1.9 is done ("Mails").

### Accepted limits

- A script that hangs holds its slot for at most 2 hours per try. After 15 minutes without a sign of life the firm gets a mail.
- When a photo is missing in Merimen and another photo of the case has the same name, the worker does not guess which one it is and writes a
  note.
- A part a person unticked in Merimen is ticked again when a new plan has it, and a photo deleted by hand is sent again at the next 「完成」. A
  deleted manual row with a price to check stays off once the last checks of a later run saw that it is gone.
- When Step 2 runs again on an estimate a person has changed, two changes cannot be told from the worker's own work: a manual row with the
  same name, quantity and comment as one of the worker's rows, and a quantity of 2 on the second row of a pair, which goes back to 1. A
  price typed while the worker adds rows is named in a note, not kept.
- A document read that has to be done again much later starts only when somebody opens a page of the website.

## Open questions

1. **Same plate.** Should the second case start after some hours although the first is still open, or is a mail enough? Today a mail goes
   out only when the first case belongs to another firm; inside one firm nobody is told. Needs the owner once a second firm is live.
2. **The old in-worker steps.** They are about 3,300 lines and still imported, and in December a rule about bumper sensors had to be changed
   in them too. Remove them, so nobody can switch to outdated rules? Needs the owner. Suggested: yes, right after `plan.md` N2.
3. **Rules for the values read from the documents (Step 1)** that the worker holds itself (`create_spec.py`, `report_spec.py`,
   `mac_batch.py`). Should they move into one file for both programs? Needs the owner. Suggested: yes, one small JSON file with the
   insurers' patterns, codes and names and the Liberty regions, carried into both programs by `scripts/sync-playbook.mjs` and read by
   `create_spec.py`, `phase_a.py`, `web/src/lib/insurers.ts` and `jev-checks.ts`; for the rest a test that compares.
