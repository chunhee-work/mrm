# The website worker runs the Mac batch scripts (rev 25, 2026-12-22)

- **Status:** built. The first real case went through the website on 2026-11-30 (`plan.md` §A2); the worker runs on the Mac mini since
  2026-12-02.
- **This revision** replaces rev 24 in full and describes the system as it is now. New in it: the worker no longer stops a case so
  that a person decides something (owner, 2026-12-22). What is decided and not built yet is in "Detailed Implementation Plan" and in
  `plan.md` §A4.
- **Binding:** `egm-mac/owner_rules_context.md` (owner decisions) and `playbook/` (how each Merimen step is done).
- **Related:** `egm-260/design.md` (Step 2 in detail), `web/DECISIONS.md` (technical decisions by date), `worker/README.md` (setting up
  and running the host, all switches). Reviews: `egm-mac/goldfish_review_report.md`, `egm-mac/resolve-2026-12-15/`, `egm-mac/review-2026-12-22/`. Older
  revisions are in the git history.

## Words

| Word | Meaning here |
|---|---|
| Merimen | The insurers' claims website. It has no API: a script fills its pages in Chrome |
| Firm | A customer of the website (`org_id` in the database). It saves one Merimen login, which is one Merimen account |
| Worker | `worker/autopilot_worker`, one Python process on the owner's Mac mini. It takes jobs from the database |
| Job | One row of the table `jobs`: `photo_model`, `phase_a`, `phase_b` or `checks` for one case |
| Batch scripts | `tools/batch/*.py`, `tools/step2/*.py` and the browser scripts they call, `tools/mrm-bot/*.mjs`. The owner also runs them by hand |
| Batch folder | `~/mrm-bot/worker_batches/<case id>/`: the files of one case, laid out as the scripts expect. `~` is the worker's own HOME |
| Playbook | `playbook/*.md`, the owner's rules for every Merimen step |
| 「完成」 | "Done": the button a user presses after checking the photo names |
| Phase A, Phase B | The Merimen work before and after 「完成」 |
| Step 1, Step 2 | Step 1 reads the documents (on the website). Step 2 chooses parts, labour and prices (Merimen's pages Select Parts and Estimate Details) |
| Catalogue | The parts Merimen offers for the car model, saved as `~/mrm-bot/s2/cat_<PLATE>.json` |
| Planner, plan | A headless Claude Code run that writes which parts, labour and prices the estimate gets: `~/mrm-bot/s2/final_plan_<PLATE>.json` |
| Head start | A planner run that starts in Phase A, before the user has checked the photo names |
| Put back | The job goes back to the queue and starts again later by itself |
| Try | A start of a job that counts towards the limit of 9 |
| Note | One line on the finished case: something a person looks at before submitting |
| Stop | The job has ended and goes no further without a person |

## Problem statement

An adjusting firm types every motor claim into Merimen. By hand this takes 15 to 20 minutes a case (`plan.md` §1). The owner's Mac does
most of it with scripts that a person starts, watches and corrects. The website's customers have no such Mac and no such person: their
cases must run day and night with nobody watching.

Two things stood in the way:

1. The first worker had its own, rewritten Merimen steps. Every playbook rule then existed twice, and the two copies drifted apart.
2. The scripts were written for a person who reads their output. The worker turned their findings (a price that differs, a door side no
   photo shows, a missing photo) into stops that asked the firm's user to decide or to press a button. Such a question needs the
   estimate open in Merimen, which the user does not have in front of them, and the case waited.

## Goals and non-goals

**Goals**
1. A case goes from upload to "Ready to submit in Merimen by hand" without a person deciding anything on the way. The user uploads,
   checks the photo names and presses 「完成」.
2. A case waits for its user only for what nobody else can supply (first table of "What stops a case").
3. There is one set of Merimen steps and one set of rules: the scripts and the playbook of this repository.
4. Nothing is skipped silently. What the worker could not do, or guessed, is listed on the finished case's page.
5. One claim never gets a second Merimen case, because Merimen cases cannot be deleted. The worker never submits to the insurer.

The long-term targets are 3.5 minutes per case from upload to ready (the user's naming time left out) and 100 cases at once (owner,
2026-12-02 and 2026-12-05). The system does not reach them today; see "Risks and mitigations".

**Non-goals**
- Submitting a case to the insurer. A person does that in Merimen.
- Merimen steps written in the worker itself.
- Rules that hold only on the worker. A changed rule goes into the playbook and the scripts, so the owner's own runs follow it too.
- Parts of the owner's Mac flow that the website replaces or does not offer: WhatsApp intake, the step 1 reading agents, the Google
  Sheet row, push notifications, the car-model report as a page.

## Architecture

### Components and data flow

```
 user ─ upload, 「完成」 ─▶ website (Vercel) ◀─ timeline, notes ─ database (Neon): cases, jobs, case_events
                               │                                      ▲  │ jobs
                               ▼                                      │  ▼
                        file store (Cloudflare R2) ── files ──▶ worker (Mac mini) ── starts ──▶ planner
                                                                      │  ▲
                                                       starts, settings │  │ printed lines, exit code
                                                                      ▼  │
                                                               batch scripts ── fill pages ──▶ Chrome of that account ──▶ Merimen
```

| Component | What it does |
|---|---|
| Website (`web/`) | Upload, document reading, photo-name page, case timeline, the list of notes |
| Worker | Claims jobs, writes the batch folder, runs the scripts, turns their printed lines into timeline rows, notes, put-backs and stops, logs in |
| Batch scripts | All work in Merimen. They read what is already there before they write, so a second run of the same case adds only what is missing |
| Planner | Decides parts, labour and prices from the catalogue, the photo names and the playbook. It never touches Merimen |
| Rules checkout | A clone of this repository on the Mac mini (`RULES_DIR`). Scripts, playbook and planner run from it; the worker pulls `main` before a job |

### The jobs of one case

| # | Who | What happens | Result |
|---|---|---|---|
| 1 | User, website | Uploads the files. A firm with several workshops confirms the case's workshop | Case and files saved |
| 2 | Website | Reads the documents (`web/src/lib/scan-case.ts`, `read-docs.ts`) | `cases.case_data` |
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
| 1 | Car model: the closest option of Merimen's list | Always goes on. A guess across model families is a note |
| 2 | Photo model (already done by job 3) | |
| 3 | Create the case; the worker marks "Create pressed" first | See "What stops a case" |
| 4 | Read the case's two Merimen numbers from the worklist, or take the ones the create printed | See "What stops a case" |
| 5 | Adjuster report | Done once more, then a note |
| 6 | Discount and labour rates, betterment | Done once more, then a note |
| 7 | Report texts, read back after saving | Done once more, then a note |
| 8 | Document upload (what is there already is skipped) | A note |
| 9 | Final names and photo plan from the model's names | Put back |
| 10 | Photo upload with the model's names | Left to Phase B, which sends what is missing |
| 11 | Car-model report file | |
| 12 | Catalogue and draft plan for the planner | Put back |

"Done once more" is a second run of `phase_a.py` in the same job, limited to the steps that failed (`REDO=5,6,…`).
Colour and odometer come from the documents, then from Jev (a small outside model that answers multiple-choice questions about a photo),
then from a second reader (the planner's program with only its Read tool). An unknown odometer is entered as 0; an unknown colour is left
as Merimen has it. Each guess is a line `Guessed: …` on the case.

### Phase B

1. `phase_b.py` compares Merimen's photo list with the case: it sends missing photos (at most twice each), renames, sets the order. It
   writes a record before every change, so a run that was cut off goes on from there.
2. The planner makes the plan. With a head start whose photo names did not change, the plan is used as it is; with changed names it is
   revised; without a head start it is made beside the photo work.
3. `apply_plan.py` ticks the parts on Select Parts, opens Estimate Details, adds the rows Merimen does not offer, and sets paint,
   quantities, comments and prices.
4. `finish.py` removes rows that no photo supports, sets prices, quantities, comments and door hinge texts by rule, and runs the last
   checks.

A second run for the same photo names applies nothing twice: marks in the batch folder say which names the plan was made for, applied for
and finished for. When the user changes photo names after the parts were ticked, the plan is made again, and the worker takes off what
its own earlier run put there and the new plan does not have (`tools/step2/replan.py`). What a person ticked or added is not touched.

### How the worker drives a script

- **One process per run**, in its own process group, with a time limit of 2 hours. Each browser script inside has its own limit (15 to
  40 minutes).
- **Settings go in as environment variables** (`mac_run._env`): the batch folder, the account, the address of the account's Chrome,
  Manager and Adjuster names, `MRM_WORKER=1`. The worker's own secrets are removed first.
- **Results come back as printed lines and an exit code.** 75 = logged out, 76 = the account's Chrome went away, 124 = over the time
  limit, any other code but 0 = the script failed. The line patterns are in `mac_run.py`; each has a test with the script's exact text.
- **A script that saves is never repeated blindly.** A logout or a crash ends the run; the next run reads Merimen first.
- `MRM_WORKER=1` turns on what only an unattended run needs: exit 75 instead of waiting for a hand login, the take-off of the worker's
  own earlier ticks, notes instead of questions. The owner's own runs behave as before.

## What stops a case

Two rules decide (owner: "It all should be automatic, should never stop and ask user", 2026-12-22):

1. **A step that does not go through is done once more in the same job. If the case can go on without it, it goes on with a note.**
2. **What the case cannot go on without is our failure.** The job is put back and tried again by itself; the user is asked for nothing.

### The case waits for its user

| What | What the user does | What starts the case again |
|---|---|---|
| A document is missing: not uploaded, or a field Merimen needs is in none of the documents | Uploads it | The upload: the documents are read again |
| The case's workshop, when the firm has several | Confirms it on the upload page | The confirmation |
| 「完成」 | Checks the photo names, presses the button | The press |
| A Manager, Adjuster or workshop name that Merimen's list does not have, or none saved | Corrects it on the Details page | Saving: every case of the firm that stopped for it runs again |
| The Merimen login: password rejected, account locked, or a code asked for | Saves the login again on the Connection page | The login works |
| No credit left when a case is started or its documents are read again | Buys credits | The user starts the case, or presses Read again |

### Somebody on our side looks at the case

The worker may be about to create a second Merimen case, which could not be deleted. The user sees a calm sentence and no button.

| What | When |
|---|---|
| Another case of the website already made an open Merimen case of this plate; or new open cases of the plate appeared since this case pressed Create | At once |
| Create was pressed and nothing shows whether a case came out of it | After 4 looks (30 s, 2 min and 10 min apart) |

### The worker tries again by itself

| What | Tries | After the last one |
|---|---|---|
| A script crashed, failed or ran over its limit; a Merimen page did not load; Merimen refused the form; no plan; no catalogue; a file could not be read; the worker crashed; no Chrome is set up for the firm | 9, with waits of 30 s, 2 min, 10 min, 30 min, 1 h, 2 h, 4 h, 4 h (about 12 h) | Stop "on our side" |
| The car make is not in Merimen's list; the case data would give the same refusal every time | 1 | Stop "on our side" at once |
| The photo model fails | 3 (30 s, 2 min) | The user names the photos by hand; Phase A goes on |
| Reading the documents fails on our side (website) | 6 over about 1 h 45 min; 3 when a read timed out | The case fails, the credit comes back, the user can press Read again |
| Logged out of Merimen; another case of the same plate is running or open; another create is running; the firm's Chrome is starting; the worker was restarted | Not counted | It waits as long as the reason lasts |

### The case goes on with a note

- **Phase A:** report, rates, report texts, documents; model guessed across families; colour, odometer, town, labour type and other
  guesses.
- **Phase B photos:** a photo that is short, out of order or not renamed after the second run.
- **Phase B estimate:** a Select Parts save Merimen did not confirm; a part code the catalogue does not have (planned again once, then
  left out); a row, quantity, comment or price that was not written; a price that differs from the fixed one (`PRICE CHECK`); a door
  hinge whose side no photo shows (`HINGE CHECK`); every finding of the last checks; every doubt the planner wrote down.

### What the pages show

A stop is one event line; `web/src/lib/case-stop.ts` sorts it into four kinds. `names` and `workshop` show a button to the field to
correct. `check` (somebody on our side looks) and `ours` show a sentence and ask for nothing; `ours` also offers Try again and Delete. A
case that is being retried shows "Trying again by itself" from the third failed try on. A crash keeps the exact text `Worker error`,
which the Delete rule reads.

## Notes on the finished case

- The worker writes one row `NOTE <text>` per finding beside "Ready to submit in Merimen by hand", at most 24. When there are more, the
  last one says how many and asks to look over the whole estimate.
- Notes of Phase A are kept in the batch folder and joined into Phase B's list.
- The done case's page shows them under "Check before you submit" in the user's language; the case list marks such a case for 7 days.
- A put-back or a stop writes no notes, so a list never mixes two runs.

## Host, Chrome and login

- **Host.** One Mac mini, launchd service `com.apc.worker`, 20 jobs at once (`WORKER_SLOTS`). The worker's HOME is
  `~/apc-worker/home`, so its `~/mrm-bot` is not the owner's.
- **Chrome.** One Chrome window per Merimen account, one tab per case. The worker uses ports from 9322 on; 9222 to 9225 are the owner's
  own windows. Two settings name the same port and must agree: `WORKER_ACCOUNTS` (where the worker logs in) and `MRM_PORT_ACCOUNTS`
  (where the scripts work).
- **A Chrome for each new firm** can be started by the worker itself (`chrome_ports.py`, switch `WORKER_CHROME_AUTO`, off until its own
  rollout ends).
- **Rules pull.** Before a job the worker pulls the rules checkout and installs the browser scripts into `~/mrm-bot`. It does so only
  while no script runs; a pull more than 2 hours old holds new starts for at most 10 minutes. New scripts and rules are live at the next
  job. The worker's own Python code changes only at its next restart.
- **Doorbell.** The website writes a small file to R2 when there is work. The worker looks at that file, not at the database, so the
  database can sleep (`doorbell.py`).
- **Login.** The worker logs in with the firm's saved, encrypted login when a job needs Merimen. After a logout it logs in again at once
  and keeps trying until it works, with no limit (owner, 2026-12-15). The job is put back without losing a try and starts again within
  30 s to 15 min. One case ends this: Merimen rejects the password, locks the account or asks for a code. Then nothing is typed
  until the user saves the login again, so that we do not lock the firm out.
- **Worker restart.** On a stop signal the worker takes no new job and gives running scripts up to 80 s to end. What is still running is
  cut off and its job is given back without using a try, which takes up to 20 s more. launchd must allow at least 130 s.

## The planner

- It runs `claude -p` in the rules checkout with a short prompt (`tools/step2/slim_brief.py`), at most 900 s per try, 3 tries on a busy
  API. Its tools are Read, Glob, Grep, WebSearch and the price lookup script; no shell, no browser script, no git.
- It writes only in its own folder for this run. The worker checks the plan and copies it to its place. The batch files it may read are
  compared before and after; when one changed, the worker restores it and plans once more.
- The text it reads comes from customers' documents and can hold instructions. That is why it cannot start a script, and why the folders
  of other cases are denied to it.
- At most 6 head starts run on the host at once (`WORKER_HEADSTART_MAX`); a case above that plans in Phase B.
- The case page never names the vendor of the model (owner, 2026-12-01).

## Several cases at once

- Up to 20 jobs run side by side, each with its own tab and batch folder. Browser scripts of one account start 0.5 s apart; six in the same
  instant once logged the account out.
- **Same plate:** many files of the scripts are named by plate, so two cases of one plate never run together on the host, whichever firm
  they belong to. The second waits until the first is done, failed or deleted (owner, 2026-12-05).
- **Same case twice:** the marks `create_submitted_*` and `ids.txt` stay in the batch folder for ever, so a claim uploaded a second time is
  found before Create is pressed.

## Files kept and deleted

When a case is done, `mac_phase.purge` empties its batch folder at once: documents, photos, case data, logs. It keeps the marks named in
`KEEP_AFTER_DONE`: plates, Merimen numbers, the plan and what the worker ticked; no names, IC numbers or addresses. Folders of deleted cases
are emptied within the hour. Still on the Mac mini afterwards: the planner's transcripts (`~/.claude/projects/`) and the files named by
plate, which the next case of the plate overwrites.

## Code map

| File | Holds |
|---|---|
| `worker/autopilot_worker/mac_batch.py` | The batch folder: files, case data, photo names |
| `worker/autopilot_worker/mac_run.py` | Running a script, its settings, reading its lines, the second run, the order of Phase B |
| `worker/autopilot_worker/mac_phase.py` | The two phase jobs: preparation, colour and odometer, stop or put back, notes, purge, the rules-pull lock |
| `worker/autopilot_worker/mac_plan.py`, `mac_headstart.py` | The planner and the head start |
| `worker/autopilot_worker/jobs.py`, `store.py`, `loop.py`, `pool.py` | Tries and waits, database, claiming, login, slots |
| `worker/autopilot_worker/alerts.py`, `rules.py`, `chrome_ports.py`, `doorbell.py` | Mails, rules checkout, Chrome per firm, doorbell |
| `tools/batch/phase_a.py`, `phase_b.py`, `photos.py`, `checkall.py`, `mrm.py` | The phases, photo upload, last checks, shared runner |
| `tools/step2/apply_plan.py`, `finish.py`, `replan.py`, `manual_prices.py`, `hinge_cmt.py`, `side_guard.py` | Step 2 |
| `tools/naming-desk/naming.py`, `sync_check.py` | Final photo names; the check that photos and parts agree |
| `tools/mrm-bot/*.mjs` | One script per Merimen page |
| `web/src/lib/case-stop.ts`, `case-text.ts`, `case-notes.ts` | Stops, timeline lines and notes in the user's language |

Tests: `worker/tests/` (worker), `tools/batch/test_*.py` and `tools/step2/test_*.py` (scripts), `tools/mrm-test/` (browser scripts against
fake Merimen pages, workflow `merimen-forms.yml`), `web/src/**/*.test.ts`, `web/test/` and `web/e2e/` (website).

## Pause and rollback

To hold all Merimen work, stop the worker: queued jobs wait. To take back a bad script or rule, revert the commit on `main`: the next job
runs without it. A case that the scripts have started is always finished by the scripts; `WORKER_MAC_SCRIPTS=off` is not a rollback
(see "Risks and mitigations"). The switches and the steps to set up a new host are in `worker/README.md`, first section.

## Alternatives considered

| Alternative | Why not |
|---|---|
| Keep Merimen steps in the worker | Each rule exists twice, so every correction has to be made and tested twice, and the copies drift apart. Decided against by the owner on 2026-11-29 (`egm-mac/owner_rules_context.md`) |
| Send the cases to the owner's own Mac runs | Needs a person at that Mac for every batch; the website takes cases at any hour |
| One script run for many cases | The scripts share one output and one exit code, so a failure in one case ends or hides the others. One case per run keeps failures apart |
| One Chrome window per case | One window per account with a tab per case needs less memory and only one login |
| Files of the scripts named by case instead of plate | Would end the wait between two cases of one plate. It changes every script and the owner's own runs, for something that is rare |
| Stop and ask the user when the worker is not sure (until 2026-12-22) | The user cannot judge a part code or a door side from a sentence, and the case waits. A note at the end reaches the person who looks at the estimate before submitting anyway |
| Stop on any doubt, without asking | The estimate stays half filled, and finishing it by hand takes longer than checking one line |
| Retry without an end | A case that can never pass (a bug, a changed Merimen page) would hold a slot and hide the bug. 12 hours covers a night without anybody |
| A result file with codes instead of printed lines | Every script and more than 20 patterns would change at once. Kept as a candidate (`plan.md` §A4) |
| Planner without web search | Part numbers are checked against the maker's part names; without the search those parts become rows without a catalogue price |

## Risks and mitigations

| Risk | Today | Mitigation |
|---|---|---|
| **A note is overlooked** and a wrong line goes to the insurer | Possible: the worker no longer stops for a price or a side | The list stands on the finished case's page and in the case list; a person submits. The first ten real cases are checked one by one in Merimen (`plan.md` N2) |
| **A second Merimen case for one claim** | Seen only while the first is still in the account's worklist, and not for cases made by hand in Merimen | "What stops a case", second table. The wider check before Create is planned (`plan.md` N1.2) |
| **Nobody notices a stop on our side** | It shows on the case and, with its reason, on the admin page `/admin/flow`; nobody gets a mail | Detailed Implementation Plan, phase 1 |
| **A printed line changes** and the worker reads it wrongly | The worker reads more than 20 patterns; a script change on `main` is live at the next job | Tests hold the scripts' exact texts. An unknown failure is a put-back, never "done". Planned: a pinned rules tag (`plan.md` N1.3) |
| **The planner is misled** by text in a document | It cannot run scripts or write outside its folder. The list of denied folders is made when it starts; files of other plates in `s2` stay readable | A plan is checked against the catalogue, the photos and the price table before and after it is applied. Rest: `plan.md` N1.1 |
| **The speed target is missed** | Phase A took about 4 minutes before the two lanes; no measurement since. A plan in Phase B adds 1 to 5 minutes | Per-case minutes on the timeline come first (`plan.md` N2), then decisions |
| **100 cases at once is not reachable** | 20 slots, 16 GB of memory, 6 head starts, planners in Phase B not limited, one host. Never measured under load | A load test on the Mac mini decides about a limit for all planners and a second host |
| **The Mac mini fails** | One machine. Jobs come back after 15 minutes without a sign of life, but only a running worker takes them | Planned: a daily sign of life and a written restore recipe (`plan.md` N1.5) |
| **Two cases of one plate from different firms** | The second waits as long as the first is open, perhaps for days | A mail to the operator when the wait passes 4 hours. Open question 1 |
| **A hanging script holds a slot** | At most 2 hours per try, up to 9 tries | After 15 minutes without a sign of life the firm's first member gets a mail |
| **Customer data stays on the host** | Planner transcripts and files named by plate | See "Files kept and deleted" |
| **The switch back to the old steps** (`WORKER_MAC_SCRIPTS=off`) | Those steps follow outdated rules and do not know the scripts' marks | Not a rollback. Open question 2 |

Accepted limits: two cases of the same plate with the same missing photo are told apart only by the user; what a person removed by hand in
Merimen comes back when the plan asks for it; a photo deleted by hand in Merimen is sent again at the next 「完成」.

## Open questions

1. **Same plate, other firm.** Should the second case be let go after some hours, or is the mail enough? Needs the owner once a second firm
   is live.
2. **The old in-worker steps.** Remove them from the code, so nobody can switch to outdated rules? Needs the owner. Suggested: yes.
3. **Rules of step 1 held in the worker** (`create_spec.py`, `report_spec.py`, `mac_batch.py`). Move them into the scripts, or add a test that
   compares both? Suggested: a test first.
4. **Finding a new case that has no Adjuster.** Merimen's personal worklist hides it. Test on the spare case whether the full worklist
   (`PERSONAL=0`) shows it.

## Detailed Implementation Plan

Two items are decided and small enough to plan here. Each is built in its own PR with its own plan issue. Everything else that is planned
has its place in `plan.md` §A4.

### Phase 1: one mail to the operator per stop on our side

**Decision:** owner, 2026-12-15 ("one mail per stop"). **Needs on the host:** `WORKER_ALERT_EMAIL`, `RESEND_API_KEY`, `EMAIL_FROM` (not set
on the Mac mini on 2026-12-19). Without them nothing is sent and nothing is marked as sent.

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
   ORDER BY e.id
   ```
2. `alerts.py`:
   - add the two patterns of `web/src/lib/case-stop.ts` (`classifyStop`): `OURS = re.compile(r"^(Phase [AB] stopped on our side|Stopped after
     [0-9]+ tries over )")` and `USER_MENDS = re.compile(r"Merimen's list has no |profile_incomplete|workshop not matched|workshop_missing")`;
   - add the key `"ours"` (list of strings, the last 200) to `_load` (both returns) and `_save`;
   - in `_check`, after the block that mails the same-car waits: read `repo.stops_for_us()` when the repository has it (an exception =
     an empty list); for each row build the key `<job>:<event>`; skip it when the key is in `st["ours"]`, when `WORKER_ALERT_EMAIL` is
     empty, or when `OURS` does not match and `USER_MENDS` finds something in the message (the user mends it on the Details page); else
     call `_send(cfg, fixed, subject, body)` and, when it returns True, append the key to `st["ours"]` and `ours:<key>` to `done`.
   - Subject: `一个案子停在我们这边 / A case stopped on our side`. Body: `案子 <case> 在 <step> 停了，不会再自己重试。请在后台的 Workflow 页面看原因。 / Case <case>
     stopped in <step> and is not tried again by itself. See the reason on the admin Workflow page.` Case id only: no plate, no firm, no reason text.
3. `README.md`, first section, step 4 of 装一台新机器: name what is mailed to `WORKER_ALERT_EMAIL`, with this mail in the list.

**Tests** (`test_alert_stops.py`):

- the mails, with a fake repository and mailer as in `test_login_rules.py`: one mail per stop and none on the second pass; none after a
  restart (the state file is read again); a second stop of the same job (new event id) mails again; the four user-mended messages send
  nothing, and a stop "on our side" whose reason quotes one of them does send; without `WORKER_ALERT_EMAIL` nothing is sent or marked, and
  the mail goes out on the first pass after it is set; an exception in `stops_for_us` does not keep the other mails back;
- the SELECT, on the test database of `test_claim.py` (`needs_pg`, `run`, `SEED`; how to record a statement: `_same_car_waits_sql` in
  `test_slots.py`): a failed Phase A with its stop event is returned; not returned are a case with a job queued again, a deleted case, a
  stop event older than the job, a stop older than a day, and a Phase B from before the present 「完成」.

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
