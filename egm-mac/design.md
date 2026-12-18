# Website worker runs the Mac batch scripts (rev 24, 2026-12-15)

Rev 1 (2026-11-29) was the plan; the code was built from it and has moved on (Mac mini host, several cases at once, head-start
planner). Rev 2-22 came from the egm review of 2026-12-05 (`egm-mac/goldfish_review_report.md`).
Owner rules this design must keep: `egm-mac/owner_rules_context.md`.
Rev 23 (2026-12-15, plan review `egm-mac/resolve-2026-12-15/`; rev 2-23 describe the code as it is now, plus decisions still to build).
Rev 24 (2026-12-15, owner: "when the worker gets kicked out, log in again at once, no limit, until it logs in successfully"): the
re-login has **no waits, caps or holds any more**. Gone: the 25 min pause limit (`FORCE_TTL`) and the 6 h re-login hold (`RELOGIN_HELD`,
`_hold`, `held_*`), the 30 min..8 h push-out hold (`WORKER_KICK_HOLD`, its mail), the 10 min cool-down, the 1 min cool-down after a good
try, the 12-failed / 150-typed daily caps, the 24 h block after an unclear answer, the stop after two unclear answers, the orphan block
and the put-back streak (with their mails). One new guard: a try typed under 3 minutes ago with no outcome row yet (a crash after typing) holds one booking back, so a rejected password is retyped at most once after a crash. What is left: a logout puts the case back and marks the org (`loop.FORCE_RELOGIN`); the mark
ends **only** when a re-login works; every tick books and types a try for an org with a Merimen job waiting (5 s apart, only to keep the loop from spinning; one real try per tick); the org's jobs
wait while the mark stands. The mark also goes when the saved login cannot be used (`cred`: nothing acts on it) or a login the user saved again works. The one stop kept (owner chose it 2026-12-15): a password Merimen rejected (or an account it locked, or a
code prompt) is not typed again until the user saves the login again, so the firm's account is not locked by us; a saved login that is not ok or is blocked (`cred`) waits the same way; a wrong worker key (`key_mismatch`) are asked again after 60 s (nothing typed); a DB read error is asked again on the next tick (5 s). Where text below still describes a removed limit, this paragraph wins.
What changed since rev 22:
- A logout no longer stops a case (PR #301, owner 2026-12-11). Each logout books a re-login that stays booked until one works (no
  time limit since rev 24); with more than one slot the worker takes none of that org's Merimen jobs meanwhile.
- A logout is a counted try, and so can stop a case, only when re-login is off or not built. Stops "Put back" lists the switches.
- Head-start cap 2 → 6 (2026-12-11, `mac_headstart._live_max()` / `WORKER_HEADSTART_MAX`, no PR number recorded); the plan runs
  beside the photo work when there was no head start (PR #310); Phase A runs on two lanes (PR #309); colour / odometer kept per case (PR #311).
- Step 2 notes vs stops follow `egm-260/design.md` §9; where this file and §9 differ on stops and notes, §9 wins.
- Slots stay 20 (owner 2026-12-15). Owner answers to open questions 5, 8, 10, 11 are recorded below (10 partly; what is left is noted
  there); 12 decided 2026-12-15 (one mail per stop, to build); 6, 7, 9 and 13 are still open.

## Goal
Owner decision 2026-11-29 16:08 MYT: the website worker does a case by running the existing Mac scripts
(`tools/batch/phase_a.py`, `tools/batch/phase_b.py`, `tools/step2/apply_plan.py`, `tools/step2/finish.py` and the
`tools/mrm-bot/*.mjs` they call). `tools/batch/intake.py` (WhatsApp zip → batch folder) and the Mac's step-1 reading agents are
**not** run: the website already holds the files and the read case data, so `mac_batch.write_batch` / `data_json` build the batch
folder in their place. The scripts carry hooks the worker uses (`MRM_WORKER` exit 75, `MRM_CDP`, the per-window session file,
`NAMES_DIR`, `PHOTOPLAN`, the `fillempty` "empty left" line, and finish.py's worker-only delete of a door row with no
photo, see Risks "Mapping") and the worker reads their output lines (see Risks). The repo's `playbook/` is the law for every Merimen step. The worker never submits to the insurer.

Targets (owner 2026-12-02 / 2026-12-05): **3.5 minutes per case end to end** (upload to "ready to submit by hand", the user's
naming time left out), and **100 cases at once**.

Done when: one real case goes website upload → 「完成」 → "Ready to submit in Merimen by hand", every Merimen step done by the Mac
scripts, and the timeline shows each step. As built this is met for Phase A only: every `== <n>` step header of phase_a.py and
the Step 2 planner line of a run are always kept, then the newest of the other lines `mac_run.parse` keeps (lines naming the
plate, lines starting with `==`, STOP / Traceback lines with their frames, the worker's own Step 2 and 完成 lines, and the soft stops such as
`manual []`). phase_b.py, apply_plan.py and finish.py print no `== <n>` header, so Phase B's steps show only through those lines;
showing Phase B's steps is a next-plan item. In all at most 36 script rows after at most 3 header rows (prep, rules, one odometer cost; 4 kept as room), inside `store.SCRIPT_ROWS` 40. Measuring the end-to-end time against the targets is the next plan
(today only `phase_a_timing.json` browser minutes, the prep line, and each job's start and end in the worker log, not on the
timeline, are measured; its "waited" part also holds the job's own rules pull).

**The targets are not reachable as built** (review round 2): Phase A alone took about 4 min (`config.py`; two lanes since PR #309, not re-measured), at most 6 (default, `WORKER_HEADSTART_MAX`) Step 2 head
starts run on the host at once (`mac_headstart._live_max()`, 2 → 6 on 2026-12-11, `WORKER_HEADSTART_MAX`; a case with no head start plans beside Phase B's photo work instead, see Flow 3), so most cases plan in full after 「完成」 (a planner run of up to 900 s,
retried after 30 s and 90 s on a busy API), and a head start is thrown away when the rules commit moved. Reaching 3.5 min and 100
cases needs, at least: a measured time budget per step (Phase A, desk dump, phase_b.py, planner, apply_plan, finish), a host head-start
limit at least as high as the slots in use (it went from 2 to 6, still below 20 slots), and a load test on the Mac mini (below). The rest is not built yet.

## Non-goals
- No Merimen step written in the worker itself (the old worker steps stay only behind the switch for rollback).
- No submit to the insurer, ever.
- No change to the Mac scripts' rules for the worker's sake: a rule change goes into the repo and both run it (except the step-1
  rules the worker holds in its own code, see Risks "Worker-held playbook rules").
- Not in this plan (CLAUDE.md workflow steps the worker does not do yet): the Google Sheet row, the "done" push notification,
  the car-model report as a page (phase_a.py writes `car_model_report.md`; only its plate lines reach the timeline, and purge
  deletes it), and adding learned model notes to `playbook/10-car-models.md`. Each is a next-plan item.

## Alternatives that were not taken
| Option | Why not |
|---|---|
| Keep the rewritten worker steps | Owner 2026-11-29 (`egm-mac/owner_rules_context.md`): they drifted from the playbook; the Mac scripts are the ones the owner trusts. |
| Queue cases to the owner's own Mac runs | Needs a person at the Mac; the website must run 24/7. |
| One batch for many cases (`PAR>1`) | A batch-level stop would stop every case in it; one case = one batch keeps stops apart. |
| Several Chrome windows / Merimen accounts for 100 cases | One worker Chrome **per firm account** (one org per Chrome port, `chrome_taken_by_other`; each needs its own `MRM_PORT_ACCOUNTS` entry, never two ports for one account). One account can be logged in many times (owner 2026-12-01, `egm-mac/owner_rules_context.md`), so one worker Chrome with one tab per case is the simplest; not yet load-tested (below). |
| Rules pull that never waits (per-commit copy of the rules per job) | Not built: today a pull waits for running scripts (host lock). A per-job copy is the fix if the load test shows the wait (the worker's own `mrm-bot`, open question 5, does not end this wait). |
| Same plate: per-case copies of the plate-keyed files instead of a wait | The files are named by plate inside the owner's scripts (`extmap_b4.json`, `s2/*_<PLATE>`, `state/rows_`): keying them by case is a change to the owner's scripts and to the owner's own runs; the owner chose the wait (2026-12-05, `egm-mac/owner_rules_context.md`). |
| Head-start limit per case instead of one host-wide limit | Not built: a limit per case would let every case's head start run, so the number of opus runs at once and their cost would have no bound on the host (100 cases = up to 100 runs); a host limit (6 since 2026-12-11) keeps that bounded, at the price that with 20 slots most cases still plan in full after 「完成」 (beside the photo work since PR #310). |

## Host and Chrome
- The worker runs on the **Mac mini** (since 2026-12-02), next to the owner's own Chrome on 9222.
- The worker has its **own Chrome on another port** (for example 9322). `MRM_PORT_ACCOUNTS="9322:TC0607"` maps that port to the
  Merimen account (`mac_run.py`), and `MRM_CDP` points the scripts at it (`tools/batch/mrm.py`). A port with no mapping stops the
  case as `no_account`.
- **Session file per window** (rev 2 fix): the scripts copy the window's newest session into a file before every script
  (`mrm.sync_session`). A window on a port other than its account's default uses `<account's session file stem>_<port>.txt` (for
  example `session_base_9322.txt`, `session_nv_9323.txt`), the owner's 9222 window keeps `session_base.txt`, so neither overwrites the other's. The file is written on the host only, never logged,
  and the planning agent may not read it (`agent.py` deny list).
- One Merimen account can be logged in from several places at once (owner 2026-12-01).
- The worker's Chrome port comes from `WORKER_ACCOUNTS` / `WORKER_ORG_ACCOUNTS` (default `default:9222`, the owner's port: the
  Mac host must set its own port there), while the scripts' `MRM_CDP` comes from `MRM_PORT_ACCOUNTS` by account name. The two must
  name the same port, or the scripts drive another window than the one the worker logs in. Ports 9222-9225 are already mapped to
  the owner's four accounts (`mac_run.ACCOUNT_OF_PORT`), so a worker set to one of them silently uses the owner's window. Nothing checks this at start yet: the
  roll-out checklist must (open question 6).
- Scripts run from the rules checkout (`RULES_DIR`, **set in production**; unset = the website repo copy, no pull and no
  `~/mrm-bot` sync, so the `.mjs` there stay as last installed). The worker pulls it before a job
  whenever no worker script is running, and after `PULL_DUE` (2 h) a pull waits for running scripts. Each pull runs
  `tools/mrm-bot/sync.sh install` with `FORCE=1` into `~/mrm-bot`. On the Mac mini the worker runs with `HOME=~/apc-worker/home`
  (the worker process is launched with that HOME, a host setting recorded 2026-12-02; no repo code sets it. `rules.py` runs
  `sync.sh install` with the worker's own environment, so this launch HOME, not setup.sh's, decides the folder); in this file `~/` in a worker path (`~/mrm-bot`, `~/.claude/projects/`) means
  the worker's `$HOME` (on the Mac mini `~/apc-worker/home/…`), so that is the worker's own `~/apc-worker/home/mrm-bot`, not the owner's; with the normal
  HOME it would be the folder the owner's own runs use and a changed `.mjs` would be replaced (old copy kept as `.bak`) even while an
  owner batch runs (open question 5). An old `reportpar.mjs` there stops the case.
- **Process supervision on the Mac** (roll-out requirement): the worker code's stop timings were written for the old Linux
  unit (`config.py` comments: `WORKER_STOP_SECONDS` 80, at most 85, below a 130 s stop timeout). On the Mac mini the worker must
  run under a launchd agent with `KeepAlive` (restart after a crash) and `ExitTimeOut` of at least 130 s (on a stop the worker ends
  every batch script at once and lets each running job write its put-back before launchd kills it; the put-back is "interrupted",
  which uses one of the job's 3 tries, so many restarts close together can turn a job's third try into a Retry stop), and the Mac must not sleep, nap the worker
  (App Nap) or log the host user out. None of this is checked by code: the roll-out checklist must (open question 6). Without
  `KeepAlive` a crash leaves the worker down until someone starts it; with a shorter `ExitTimeOut` a stop is a kill, and the
  running jobs come back after their lease (15 min) and run again from the scripts' own marks.

## Code (all exists)
| File | Job |
|---|---|
| `worker/autopilot_worker/mac_batch.py` | `fix_lone_sides` (lone LH/RH desk names; `mac_phase.build` writes them to `report/side_fixes_<P>.json`), `data_json` (impact guess, workshop match), `write_batch`: builds `<WORKER_BATCH_ROOT>/<case id>/` (default `~/mrm-bot/worker_batches`): files, desk photos, `data/<PLATE>.json`, `db/names|orders|extras`, `report/rows_<P>.json`, `meta.json`, and `ids.txt` once the case has Merimen ids |
| `mac_run.py` | runs a script as a subprocess in its own process group, env contract below, reads back `ids.txt` and `phase_a_timing.json`, turns lines into timeline rows and stops, post-run checks |
| `mac_phase.py` | the `phase_a` / `phase_b` job steps, colour/odometer extras (`_extras`, `_odo_by_claude`: a second agent read of the odometer photo, Read only, 180 s per try, up to 3 tries on a 429/5xx error only, cost on the timeline), retries, put-backs, the host rules-pull lock, `purge` |
| `mac_plan.py`, `mac_headstart.py` | the Step 2 planner (below) |
| `loop.py`, `pool.py`, `store.py`, `jobs.py` | claim, slots, login, re-login, the same-plate wait (`store.plate_ahead`) |
| `agent.py`, `rules.py`, `pipeline.py`, `__main__.py` | the agent runner and its deny list, the rules checkout, the `checks` job; `__main__._creates_one_at_a_time` is off on this path, so new cases are created side by side |
| `relogin.py`, `config.py` | the re-login and its database limits (the saved-login check and the rejected-password stop; no caps or cool-downs since rev 24); the worker's core switches (the others are read where they are used, see Switches) |

## Flow
1. **Same plate** (owner 2026-12-05), before every Phase A / B job: (a) a host lock per plate (`loop._plate_lock`, a file lock in
   `WORKER_LOCK_DIR` named by a hash of the plate) is held for the whole job, so two Phase jobs of one plate never run at once on
   the host, whichever account; (b) another open case of the plate (any status but done / failed / deleted) that **already
   has a Merimen case** holds this one back, the one uploaded first winning between two that both have one (`store.plate_ahead`).
   A case with no Merimen case yet never holds another back: if the first upload stops before its create (`pending_doc`), the
   second goes ahead, and the first later waits for it; it then stops as "duplicate case" (phase_a.py's guard) only while the
   second's Merimen case is still in the account's worklist; once that case has left the worklist, a second Merimen case is
   made (see Risks). The files are
   shared by every account on the host, so a case of another firm holds this one too. A waiting job is put back for 2 min, not
   counted as a try; a failed database look or a lock file that cannot be made waits too (fails closed). The case line says, once
   while it is the newest line (written again after any other line),
   for the same firm: "Waiting: another case of plate X is still open in this account's work … finish that case (press 完成 or
   fix what stopped it)"; for another firm's case or a job running now: "Waiting: another case of plate X is being worked on …",
   with nothing about that case. It waits as long as that case stays open (see Risks). The owner's own Mac runs are not covered.
2. **phase_a job** → `phase_a.py <batch> <PLATE>`: model pick (UNSURE → closest, flagged), create, ids, report, rates + betterment,
   narratives, documents, naming page, photos with the **model's** names (the user's renames are applied in Phase B; a case already marked 「完成」 is uploaded by
   phase_b.py with the final names, `DONE_PLATES`), car-model
   report, Step 2 catalogue + draft plan (step 12, skipped with `SPEC=0`; with no fresh catalogue there is no head start, and with no
   catalogue file at all Phase B stops: phase_b.py prints "NO head-start catalogue", a stop only we can fix; an older catalogue
   another case or the owner's run left is not refused by Phase B, see Risks), then, on a live run only (TEST / dry run starts
   none), the **Step 2 head start**. How it is timed:
   - Lanes: phase_a.py's numbered steps 5 to 12 run on two threads, "lanes" (`run_lanes`; steps 1 to 4 run before, in order; step 2 starts the photo model in the background and step 9 waits for it).
     Lane 1 runs steps 5 and 6, waits for step 9, then runs 12, the head start and 7 (if step 9 failed, 12 and the head start are skipped and the run ends non-zero). Lane 2 runs 9, then 8, 10 and 11 at the
     same time as lane 1. With `LANES=0` all run in one order: 5, 6, 9, 12, head start, 7, 8, 10, 11.
   - Early start: only on worker runs (`MRM_WORKER`; the owner's own Mac runs never start one) and with `HEADSTART_EARLY` on
     (default), phase_a.py starts the head start right after step 12, by calling the worker's `mac_headstart.start` in a child
     Python process, so the same checks and the same limit apply. It starts only if this run's final names already exist. The
     detached run is outside the host lock and outlives Phase A.
   - End-of-Phase-A start: the worker's `mac_headstart.start` keeps the early run only when names, rules commit and catalogue are
     unchanged, else ends it and starts again, and starts one when the early start did not.
   - Limit: at most 6 at once on the host, checked and recorded under one file lock; a skipped one means a full plan in Phase B.
3. **phase_b job** (on 「完成」) → desk dump to `db/` → `phase_b.py <batch> <batch>/db <PLATE>` → planner → `apply_plan.py`
   (ends with `finish.py`). Since PR #310, with no head start, on a case's first Phase B the planner starts as soon as phase_b.py has
   written the final names, beside its photo work (`mac_run._PlanBeside`), and is waited for, not ended, as soon as phase_b.py ends (on every path, also when Phase B failed; a planner not yet started is not started), so before `apply_plan.py`. If the plan for the same names is already applied, only `finish.py` runs. If phase_b.py wrote no final
   names and no extra parts (`report/final_<P>.json` and `extras_<P>.json` both empty files or missing; a file holding `[]` is not empty) Step 2 does not start (a
   person stop).
   What this path writes back: the case line, the timeline rows, the Merimen ids and Phase A's browser minutes. The photo model's
   learning rows are written by the website itself on 「完成」 (`recordLearning`), now their only writer; a failed write is only
   logged, with no retry (a next-plan item). Not written on this path
   (next-plan items): the estimate total (`total_rm`), Phase B's browser minutes, the `photo_upload_log` / `step2_log` rows and the
   playbook 09 completion line, which the worker's own steps used to fill.
4. **Planner**: a headless Claude Code agent (`mac_plan.py`, `WORKER_PLANNER_CMD`, `WORKER_PLANNER_TIMEOUT` 900 s per try; a time-out is
   not retried, only a 429/5xx error, up to 3 tries with 30 s and 90 s waits, so the figures below are upper bounds; Phase B may first wait up to `WORKER_PLANNER_TIMEOUT` (900 s) for a running head start, so the worst case is about
   1.8 h: 900 s wait + REVISE up to 2820 s + full plan up to 2820 s). A head start Phase B stops waiting for is ended with the
   agent it started (`mac_headstart.stop`: its own process group and the agent's groups in its running file, each only if pid
   AND start time match, never a reused pid; the agents are read after the head start is ended, and also when it died and left an
   agent running), so in almost every case it writes no plan later (not when a start time cannot be read, or when an agent was
   started but not yet recorded at that instant). A Phase A / B of a plate also ends every head start of that plate in
   another case's folder (`stop_others`: a case deleted or failed while it planned, or another open case's; its cost is lost).
   Phase B uses a head-start plan only if the copy it makes has the hash the head start recorded in its done file (the batch
   folder, which no agent may write; a done file with no hash is not trusted), since any planner run can write `s2/`. This proves
   the plan is unchanged since the head start ended; a write by another run during the head start's own run is not detected
   (open question 8). A head
   start runs only on a catalogue not older than this Phase A's final names (not one an earlier case or the owner's run left in
   `s2/`). Tools: Read/Glob/Grep/WebSearch, `price_lookup.py`, and Write/Edit in `~/mrm-bot/s2` (acceptEdits), with a deny list on
   this case's batch files and the session files. It can write any other plate's file in `s2` (only the prompt says not to), and
   read every case folder under `worker_batches` (the odometer read, Read only, can too), and Read/Glob/Grep reach any file the host user can read outside the deny list (for example under the host user's own home `~/Library`), since the agent has no folder limit for reading. The planner runs in the rules checkout
   with `--setting-sources project` and `--strict-mcp-config` (no MCP servers) (owner brief 2026-11-30), so that checkout's `.claude/settings.json` allow rules and its
   `CLAUDE.md` (which asks for Chinese replies, so a note may be in Chinese) also apply; the worker's deny list wins over them and
   also refuses other shells and runners (for example `node`, `npx`, `bash`, `curl`, `python3 -c`) and every Merimen script (`*.mjs`, `phase_a.py` … `mrm.py`;
   `mac_plan.PLANNER_DENY`), whatever the checkout allows. Any other command the checkout allows outside `PLANNER_DENY` (which also refuses `git`, `gh`, `ssh`, `scp`) still runs, for example other `python3` runs (open question 11). `mac_headstart.plan` reuses the head-start plan, revises only changed names, or
   plans in full. In Phase B a batch file the agent changed anyway is put back and the case stops; the head-start run has only the
   deny list (no snapshot check). There is no host-wide limit on Phase B planner runs, the plan beside the photo work included (only head starts count toward the 6), so with 20 slots up to 20 Phase B planner runs plus up to 6 head starts (detached, they outlive Phase A's slot) can be live at once. Every head-start
   attempt of a case (including one then skipped for the limit, a stale catalogue or the switch) and a Phase B with no snapshot first
   end an earlier head start of the same case still running (a second Phase A, for new files); the one exception is the end-of-Phase-A start, which keeps an unchanged early run (Flow 2); one whose pid cannot be proven to
   be that run is left, and then no new head start runs (Phase B plans in full).
   Its cost and its notes, every script line on the timeline and every case line (the stop text the popup shows; not the worker's own "Prepared:" and
   "Rules:" rows) have any
   "Claude" / "Anthropic" wording taken out (`mac_run.no_vendor`, `mac_phase._with_odo`).
5. **Same estimate on a re-run** (plan #246): plans are reused by a hash of the names (`plan_made_` / `plan_applied_` /
   `plan_done_` marks); manual prices and door hinge comments are set by code (`manual_prices.py`, `hinge_cmt.py`).
6. **Finished case** (owner 2026-12-05): on this path the `checks` job only purges and marks the case done, right after "Ready to
   submit in Merimen by hand" (before the person submits; "done" here means the worker's part is finished, not that the claim was submitted. The `checks` job needs no Merimen login and no open org gate on this path: the claim takes it while the gate is closed, while the org is paused for a re-login or its login is blocked, whatever org owns the shared Chrome and past the org's running cap, but only for a case at `checking`; a blocked login does not pause it (neither `pause_statements`, a job's own `invalidate` nor `handle_job`'s blocked-login / OTP branch parks it).
   **Roll-out check:** before round 20 a blocked login on this path moved `checking` cases to `waiting_user` with their `checks`
   job paused; such a case is never claimed now. Before switching on, list cases at `waiting_user` with a queued or paused
   `checks` job and set them back to `checking` (not yet run: the production query needs the owner's OK); a done case gets no further worker job, and once purged the price record and logs are gone (a small per-case record without IC numbers or addresses is planned, `plan.md` §A4 N1.4), so
   a later question about a price is answered from Merimen). It runs `mac_phase.purge` just before it marks the case done. It ends a
   head start still running, then deletes the batch folder's contents (PDFs, photos, `up/`, `data/<PLATE>.json`, logs, head-start
   files in the folder; the head-start plan copy in `s2/` stays, see Risks) and `~/mrm-bot/{cases,report,uploads}_<case id>.json`. It keeps (`KEEP_AFTER_DONE`, no customer details): `ids.txt`
   and the `create_submitted_` / `create_next_` marks (plate, Merimen case ids, account name), which phase_a.py's duplicate guard
   reads, so the same claim uploaded again stops as "duplicate case" while the first Merimen case is still in the account's
   worklist; and the Step 2 `plan_made_` / `plan_applied_` / `plan_done_` / `plan_unloaded_` marks and `final_plan_` copy, so a
   re-run never ticks a second plan (defensive: no path reruns a done case today; the files are tiny). A done case gets no further Phase job (`store.followup_cases` takes only phase_a /
   waiting_user / phase_b cases, and the claim's Phase steps the same). `purge` runs whatever `WORKER_MAC_SCRIPTS` says, so a case
   the scripts started and that is finished after a rollback is purged too. A file that will not go is named in the worker log. The kept folders and
   the plate lock files are small and never removed (phase_a.py lists the folders on every create).

## Env contract for the scripts (`mac_run._env`)
`BATCH_DIR`, `DONE_PLATES`, `PAR=1`, `MRM_ACCOUNT`, `MRM_CDP` (only when `MRM_PORT_ACCOUNTS` maps a port to the account; otherwise removed, so the scripts use the account's default 9222-9225 window), `MRM_WORKER=1`, `PYTHONUNBUFFERED=1`, `TEST`, `MGR`, `ADJ` (only when the profile has the name; otherwise the worker's own environment passes through); in
Phase B `NAMES_DIR` and `DONE_PRESSED_AT` = when a person last asked for Phase B: the newer of the 「完成」 time and the newest
"Trying again" line (review 2026-12-18 r5). A PRICE STOP shown after that moment is not confirmed by the run (a Phase B queued by
itself must not confirm a price nobody saw); a Try again pressed on the stop is newer than it, so it confirms the price on the
page (and `PHOTOPLAN` under TEST). The worker's own secrets (`WORKER_ONLY` list, `PG*`, `DATABASE_*`) are removed.
`MRM_WORKER=1` makes a logout end the script with exit 75 (the job is put back and re-run after the re-login) instead of waiting
for a hand login, and a write script is never re-run after a logout. Timeout: 7200 s per script run (the process group is killed,
exit 124 with a `STOP:` line, a person stop, not a put-back); each `.mjs` inside has its own limit: 900 s by default (`mrm.run`),
longer where phase_a.py sets it (the Merimen create form: 1800 dry run / 2400 save, never an insurer submit; the 1200 retry
is not run under the worker; `reportpar` 2400, `uploadpar` 2400, `disclabourpar` 1800,
`narrpar` 1800). Everything not on
the removed list passes to the scripts, including the agent's API credentials.

## Switches
`WORKER_MAC_SCRIPTS=on` (this path), `MERIMEN_WRITES` + `WORKER_SUBMIT` and not `MERIMEN_DRYRUN` (= live writes; dry run forces
`TEST=1`; counts only as `on`), `MERIMEN_CREATE_ONLY_CASE` (every other case runs as TEST), `WORKER_HEADSTART` (default on), `WORKER_HEADSTART_MAX` (env, head starts at once on the host, default 6; this is the limit that governs, read again at each start by `mac_headstart._live_max()`), `LANES` (phase_a.py, default on; only `0` runs the steps in one order, see Flow 2), `HEADSTART_EARLY` (phase_a.py, default on, only the value `off` turns it off: start the head start in lane 1 right after step 12; lane 1 runs step 12 only once lane 2 has finished step 9, so the final names exist), `WORKER_PLAN_BESIDE_PHOTOS` (default on; `off` / `0` / `no` turn it off; never on TEST runs),
`WORKER_SLOTS` (up to 200), `ORG_CONCURRENCY`, `WORKER_ACCOUNTS`, `MRM_PORT_ACCOUNTS`, `WORKER_AGENT_MODEL` / `WORKER_AGENT_EFFORT`,
login: `EXT_CONNECT`, `MERIMEN_LOGIN`, `MERIMEN_RELOGIN`, `RELOGIN_BUSY_WAIT` (default 0; `WORKER_KICK_HOLD` was removed in rev 24); host:
`WORKER_LOCK_DIR` (start gap, head-start file, alerts state, plate locks, running files, pull-failure files, the one-worker-per-Chrome-port lock, agent settings; **must be set** on the Mac mini so
every worker process shares the plate locks; unset = the temp folder), `WORKER_STATE`, `WORKER_BATCH_ROOT`, `WORKER_PLANNER_CMD`,
`WORKER_PLANNER_TIMEOUT`, `WORKER_JOB_MAX_SECONDS`, `WORKER_LOGIN_ONLY`.
**Production values** (they keep owner rules): for many cases of one firm at once raise `WORKER_SLOTS`; `ORG_CONCURRENCY`
(the claim's cap of running jobs per firm) follows it when unset, and an older explicit value such as 1 must be removed or raised;
the load test sets the values. `WORKER_ALERT_EMAIL` must be set to the operator (the owner): without it the
host-wide alert mails (out of credit, rules pull failing) go to the owner of the first firm with Merimen work, with any vendor name
taken out (`alerts._send`); `MANUAL_PRICES` on (default on), `FINISH=1` and `SPEC=1` (defaults; must be exactly `1`, any other value skips step 12 in phase_a.py and in the worker's check; `SPEC=0`
writes no catalogue, so every Phase B of such a case stops at "NO head-start catalogue": not a production value). `LABOUR_TABLE` defaults to **off** and stays off until plan #246's PR 2 switch-on (#248 merged it
off); turning it on is that plan's step, not this one. `WORKER_SUBMIT` only gates Merimen writes; nothing ever submits to the
insurer.
Rollback = `WORKER_MAC_SCRIPTS=off` + restart **for new cases only**: a case already part-done by the scripts keeps its marks in
its batch folder that the old steps do not read, so it must be finished with the switch on (or by hand).

## Stops
Owner rule: the worker stops only for a missing document and the user's 「完成」; anything that stops a case is shown in the UI with
the reason and the fix (stopped-case popup).
- **Missing document** → `pending_doc` naming the document (`create_spec.pending_doc`), including "no documents at all".
  Every create-data code `pending_doc` names a document for (`missing_data`, `insurer_unknown` → "<AT-FAULT PLATE> insurer
  name", `client_insurance` → "claimant insurance policy", `liberty_branch` → "police report (accident place)") waits for it
  (plan #178 §3). Each guess the worker took building the case data (data/<PLATE>.json "notes": Liberty branch from the postcode,
  model from the schedule, impact tie, colour confidence, odometer, city / postcode) is a "Guessed: …" line on the timeline (at
  most 6, `mac_phase._guesses`). Jev giving no colour at all (`colour_unknown`, Jev down) is put back up to 3 tries.
- **Put back, not a person stop**: a Phase job whose org session is not connected when it starts (rare: the claim already
  requires a connected session, so only a change since the claim, usually another job's logout): put back for 60 s, not a try,
  the case line says once "Waiting for Merimen to be logged in again on the worker" (`store.SESSION_WAIT`). With re-login on the
  worker logs in by itself; with it off the job keeps coming back until someone logs in on the worker. A logout (exit 75 / `LOGGEDOUT`) is put back: with `EXT_CONNECT`, `MERIMEN_LOGIN` and `MERIMEN_RELOGIN`
  on and the re-login built (`MERIMEN_CRED_KEY` set) it is not counted as a try; no cap since PR #301 (owner 2026-12-11 "always auto login until success"): every logout is put back with a longer wait each time
  (`store.lost_wait_seconds`: 30 s, doubling, at most 15 min), not a case stop, and no org hold for the number of logouts. Each logout also books a forced re-login (`loop.FORCE_RELOGIN`); with
  `WORKER_SLOTS > 1` the worker takes none of that org's Merimen jobs until a re-login works (`paused_orgs`; no time limit since rev 24; with one slot there is no other job to hold back). There is no re-login hold any more. Logouts are
  still counted for the log (with `WORKER_SLOTS > 1`, logouts within 12 min with no good re-login between count once).
  **Re-login stops** (rev 24: there are no blocks, caps, cool-downs or holds any more): relogin.py refuses to type in only these cases. These wait for the user to save the login again: a password Merimen rejected, an account it locked, a code prompt (mailed once), a saved login that is not ok or is blocked (`cred`). These are asked again after 60 s with nothing typed (detail `relogin_stopped`): a wrong worker key (`key_mismatch`), an unreadable saved login. A try typed under 3 minutes ago with no outcome row yet holds one booking back (crash safety). An unclear answer, a put-back (no login page, Chrome not answering) and a try that did not log in are simply tried again on the next tick (at least 5 s apart). Open question 7 is closed by this. With re-login
  off a logout is an ordinary try: the 4th gives up (error "session: gave up after 4 tries", event "Stopped after 4 tries", shown with Retry). Also put back: a killed or
  crashed script (up to 3 tries), an unreadable stored file (after 4 tries "Stopped after 4 tries", shown with Retry), and the same-plate wait (not a try). A
  `.mjs` over its own limit raises in mrm.py: a crash, put back up to 2 times (3 tries) (a person stop in Phase B's photo stage); only the
  node process is ended. 「完成」 taken back mid-run is seen before the photo work, the plan (or, beside the photo work, before its result is used) and the ticking (the part running then finishes first), and the run ends quietly there; the next 「完成」 starts Phase B again.
- **Person stops that exist today beyond the owner's two** (see Open questions): a script `STOP` line not about a document
  (workshop mismatch, duplicate case, no model option in the family), PRICE / HINGE STOP, narratives not verified, Adjuster
  Report not saved / pink fields / rates not read back / Manager or Adjuster name missing, photo mismatch, planner
  changed control files, names changed after ticking, half-done Phase B photo write, `no_account`,
  `rules_missing`, Phase B with no Merimen case, script timeout, a crash after 3 tries, Step 2 plan not
  written (planner failed, timed out, not installed, out of credit), `apply_plan.py` non-zero,
  `FINISH=0`, an old `reportpar.mjs`, the pink-box check did not run, phase_b.py wrote no final names, 4 logouts with
  re-login off. (`case_mismatch` / `home_tab_write` belong to the worker's own Playwright steps, not this path.)
  How the popup shows them (`web/src/lib/case-stop.ts`, pinned in its test): a field the user can fix (Manager / Adjuster /
  workshop) opens Details; a stop only we can fix (`no_account`, every `rules_missing` including a
  failed `~/mrm-bot` sync, the planner not installed or out of credit, duplicate case or an unclear create ("a case may exist",
  "not created again"), no Merimen model option in the family, the create-data codes `insurer_lonpac` and the rare
  `insurer_unknown` / `liberty_branch` / `client_insurance` / `missing_data` for which no document can be named (when one can,
  `mac_phase._spec_stop` waits for that document, plan #178 §3), an old script copy, Phase B with no Merimen case, Phase B's "NO head-start catalogue") shows the reason with no button; our own failure (a crash, a logout stop after 4 counted tries ("Stopped after 4 tries", only with re-login off), phase_a.py / phase_b.py over 7200 s, also mid photo write, a plain Retry on purpose since phase_b.py resumes from its own marks (an apply_plan.py time-out shows its "check the estimate" sentence), a planner time-out or
  no plan written, phase_b.py wrote no final names, Phase A's "Step 2 catalogue not written") shows Retry; something to mend in Merimen by hand, and every stop whose
  sentence says what to press (photos out of order: 完成 twice; apply_plan.py failed: check
  the estimate; PRICE / HINGE STOP: fix that row or comment in Merimen, then 完成 again) shows the worker's sentence and Try again; anything else shows Try again.
  **Gap:** a stop only we can fix tells nobody on our side by itself: alerts.py mails only a stuck job (to that firm's owner, whose
  mail asks for a worker restart they cannot do), an
  account out of credit and repeated failed rules pulls (to `WORKER_ALERT_EMAIL`) (open question 12).
- Owner 2026-12-05 (question 1): **keep these safety stops**, each shown in the UI with its reason and fix.

## Several cases at once
- WORKER_SLOTS up to 200; on this path new cases are created side by side (PR #249; `__main__._creates_one_at_a_time` is off when
  `WORKER_MAC_SCRIPTS` is on), each case is a tab in the one Chrome.
- Shared host gates: a 0.5 s gap between the worker's top-level script starts (simultaneous starts logged the account out); the
  `.mjs` starts inside them are **not** spaced across cases or against the owner's own runs. A host lock so a rules pull waits for
  running scripts (held for a whole Phase B: phase_b.py + planner + apply_plan, so about 5.8 h (7200 s phase_b.py + about 6540 s planning + 7200 s apply_plan, added up; can be less since PR #310) worst case, and while a due pull waits,
  every new start waits). `run.lock` for closing tabs (tabs close only when no other run is alive, so under steady load they pile up).
  File locks (writers) on `extmap_b4.json`, `photoplan.json` and `model_opts_sinar.json` (flock on `model_opts_sinar.json.lock` in
  `dumpmodels_sinar.mjs`, PR #250; phase_a.py reads it without a lock, safe because the writer replaces the file in one rename).
- One logout puts every running case back at once; the re-login goes ahead at once (owner 2026-12-01; `RELOGIN_BUSY_WAIT` default 0),
  with no wait after a try that did not log in (rev 24; before: 10 min / 1 min cool-downs, 12 failed / 150 typed tries per 24 h, and the
  re-login holds). A password Merimen rejected is never typed again until the user saves the login again. The owner's older "at most 2 tries, then stop and notify" is superseded
  (2026-12-11, and fully since 2026-12-15) for logouts: with re-login on, logouts do not stop a case, and nothing but a rejected password pauses the org's re-login.
- The Mac mini runs `WORKER_SLOTS=20` (set 2026-12-05; owner 2026-12-15: keep this number). Not yet measured: memory and CPU of N tabs,
  and per-case minutes with many cases at once; the timeline will show per-case minutes (project plan N2).

## Risks and limits
Where a risk below says files are shared "with the owner's own runs", that holds only when the worker runs with the normal HOME. On
the Mac mini (`HOME=~/apc-worker/home`, open question 5) those files are shared among the worker's own cases only; the plate-keyed
risks between two worker cases stay.
- **Same plate twice at once** (now held back by the plate lock and wait, owner 2026-12-05; the owner's own Mac runs are not): `~/mrm-bot/extmap_b4.json` (plate → Merimen case id, read by `estfill.mjs`), `photoplan.json`,
  for example `s2/final_plan_`, `apply_`, `autocmt_`, `plan_<P>.log`, `cat_`, `headstart_plan_`, `man_`, `cmt_`, `tick_`, `miss_<PLATE>` and `state/rows_` / `sel_<PLATE>_*`
  are keyed by plate only, shared by all batches and by the owner's own runs. Two cases of one plate running together can write one
  case's estimate details into the **other case's Merimen case**. Only `final_plan` has a per-batch copy put back over it. The
  owner's own Mac runs are not covered by the wait.
- **One hung run** can hold the rules pull, and with it every new start on the host, for about 5.8 h (7200 s phase_b.py + about 6540 s planning + 7200 s apply_plan, added up; since PR #310 the planning can run beside phase_b.py's photo work, so it can be less; a plan thrown away after a name change keeps the worst case) (see Several cases at once).
  Under steady load a due pull (every 2 h) waits for the longest Phase B in flight. Mitigation: a per-job copy of the rules (Alternatives); the worker's own `mrm-bot` does not end this wait.
- **Duplicate Merimen case through the owner's own runs**: a claim run both on the owner's Mac and through the website on the
  same account gets two Merimen cases (open question 10: the decided worklist check covers this case once built, plan N1.2).
- **Duplicate Merimen case after a long wait**: the same-plate wait can push the first upload's create to after the second case
  is finished and submitted; phase_a.py's duplicate guard only sees Merimen cases still in the worklist, so that create can make
  a second Merimen case for the same claim. Mitigation: open question 10 (decided in part).
- **Planner write scope** covers every plate's files in `s2` and its inputs include user-typed photo names and text read from the
  documents (prompt injection path); only this case's batch files are checked and put back. It can also read other cases'
  folders and has WebSearch, a path for customer data to leave the host, and can write another plate's `final_plan_` /
  `headstart_plan_` / `cat_` while that case waits for 「完成」. Mitigation: the head-start plan hash (Flow 4); own folder per run (open question 8, to build). WebSearch
  stays on (owner 2026-12-15; the owner may still say otherwise): the path for data to leave the host through a search query is
  an accepted risk.
- **Script output contract and bad rules commits**: the worker decides stop or pass from about 25 patterns on the scripts'
  output lines. Most missing lines fail closed (a stop), but a reworded stop line (for example "NOT uploaded") would pass silently.
  The rules checkout is pulled from `main` (`rules.refresh`, about every 2 h or before an idle job) while the patterns live in the
  deployed worker, so a commit that rewords a line and fixes the pattern takes effect in two steps, and a bad rules commit
  (including one an AI session on the owner's Mac pushed) reaches the 24/7 worker with no review. Rollback today: revert the
  commit on `main` (the next pull takes it). Mitigation: open question 11 (pinned tag + CI, decided, to build; then rollback = move the tag back).
- **One worker Chrome crash** (memory, a restart) cuts every running case of that firm at once. Each shows its own symptom: a
  Python crash is put back, a `.mjs` `ERR` / empty read or a cut in Phase B's photo stage is a person stop, a create cut after
  Next is "check Merimen by hand". So one crash can mean N hand checks. The session sync relaunches Chrome and re-logs in.
  Next plan: detect "Chrome went away" after a run and put the case back like a logout; the load test must include a Chrome
  crash under N tabs.
- **Planner load**: no host-wide limit on Phase B planner runs, nor on the odometer agent reads (`_odo_by_claude`, opus, 180 s per try, up to 3 tries,
  in Phase A and Phase B whenever Jev cannot read the odometer and this worker process has no answer for that photo yet); at 100 cases up to ~100 of each at once (API limits, memory).
  The load test must measure it; a limit is the fix if it fails.
- **Customer data on disk**: each case folder keeps PDFs, photos, `up/` copies, `data/<PLATE>.json` (names, IC numbers,
  addresses) and the last 20 script logs, and `~/mrm-bot/cases_`, `report_`, `uploads_<case id>.json` hold the same details.
  Deleted as soon as the case is done (owner 2026-12-05, `mac_phase.purge`). **Still left after done** (known gaps, next PR): the
  agent runs' own session transcripts under the worker's `~/.claude/projects/` (the planner and the odometer read may have read
  `data/<PLATE>.json`); plate-keyed files shared with the owner's runs (`photoplan.json` photo names, `extmap_b4.json`,
  `state/rows_` / `sel_`, `s2/*_<PLATE>`); and every file of a case the user deletes or that never finishes (it never reaches
  `checks`). Kept on purpose: `ids.txt` and the create marks (plate + Merimen case id) for the duplicate guard.
- **Stale Step 2 catalogue**: when Phase A's step 12 failed (it prints no STOP) but an older `s2/cat_<PLATE>.json` is still there
  (an earlier case of the plate or the owner's run), Phase B's draft and full plan could use it. Phase A now checks it after a live
  run with `SPEC` on (`mac_phase._no_catalogue`): no catalogue, or one older than this run's `report/final_<PLATE>.json`, puts the
  job back (up to 3 tries; each try re-runs all of phase_a.py, about 4 min, re-saving the Adjuster Report, rates and narratives,
  which skip nothing already equal; a dead session then makes it a logout put-back), then stops with "Step 2 catalogue not written"
  (or "wrote no final photo names" when step 9's `report/final_<PLATE>.json` is missing; both kind "ours", Retry). Re-running only step 12 is a next-plan item. Left: the owner's own run writing
  the same plate's catalogue in between (only with the normal HOME, see the Risks note), another worker case of the plate (held back by the same-plate wait); open question 8 (own folder per run).
- **Same-plate wait has no end**: a first case left open (stopped for a person, never 「完成」, an abandoned double upload) holds the
  second for as long as it stays open. Within one firm the line says how to free it; across firms the waiting user cannot act
  (open question 9).
- **Chrome tabs pile up**: `mrm.close_tabs_if_alone` closes tabs only when no other script run is alive on the host, and the
  owner's runs share that registry, so under 24/7 load tabs grow in the worker's window and in the owner's 9222 window. To fix in
  the next plan (close per run or per port, or on a timer); tab count goes into the load test.
- **Worker-held playbook rules**: on the Mac the step-1 agents read playbook 01/02/04/12 at run time; here the worker builds that
  data with its own code (`create_spec.build_spec`, `report_spec.build_report` / `resolve_impact`, `mac_batch` side / workshop /
  lone-side rules, `merimen_report.NEVER_SAVES`, the colour / odometer reads). A playbook commit reaches the Mac at once but these
  copies only with a worker code change and redeploy, so they can drift (the reason the old worker steps were dropped). Nothing
  checks it today: the golden mapping test waits for the owner's files. Mitigation: open question 13.
- **Mapping**: finish.py (worker only, `MRM_WORKER=1`) deletes a Front/Rear LH/RH door estimate row that has no photo by
  itself (`delrow.mjs`), where on the Mac a person looks first; a check that flags a door wrongly (a photo named differently) removes
  a needed part, shown only as a plate line on the timeline. `mac_batch.fix_lone_sides` flips lone LH/RH desk names, `data_json` guesses the impact side and matches the
  workshop, `mac_phase._extras` / `_odo_by_claude` read colour and odometer (Jev, then a second agent read of the odometer photo). Each can put wrong data in Merimen; only partly tested.
- **Shared `~/mrm-bot`** with the owner's own runs (`state/`, `s2/`, `photoplan.json`, `extmap_b4.json`, `cases_*.json`): only when
  the worker runs with the normal HOME; on the Mac mini it uses `~/apc-worker/home/mrm-bot` (open question 5).
- **Mac mini disk** was 93% full on 2026-12-08; a full disk stops Chrome and every script. Watch it on the website's admin Platforms page (`/admin/platforms`).

## Tests
- `worker/tests/test_mac_*.py`: a fake runner (no Merimen; the head-start tests in `test_mac_headstart.py` and the purge and
  stop tests in `test_same_plate_and_purge.py` start sleeping child processes) checks lines → timeline rows, ids, stops, timing,
  put-backs; `test_mrm_session_file.py` checks the per-window session file; `test_mac_no_vendor.py` the timeline wording;
  `test_same_plate_and_purge.py` the same-plate order on Postgres and the delete when done; `test_mac_headstart.py` the locked limit.
- Still to write (the next plan, not this one; each needs its own plan issue): an end-to-end time per case on the timeline, a
  time budget per step, and a load test of N cases on the Mac mini (memory, CPU, tabs, logouts, planner runs, API cost per case).
- `TEST=1` / `MERIMEN_DRYRUN` run on one existing Merimen case, then `MERIMEN_CREATE_ONLY_CASE` for one new case watched end to end.
- Golden mapping test against a real Mac case JSON: still waiting for the owner's files.

## Open questions for the owner
1. ~~Extra stops~~ decided (owner 2026-12-05): keep them as safety stops, each shown in the UI with its fix.
2. ~~Re-login wait~~ decided (owner 2026-12-01 10:47 MYT): log in again at once; `RELOGIN_BUSY_WAIT` now defaults to 0.
3. ~~Keep files~~ decided (owner 2026-12-05): delete at once when the case is done (`mac_phase.purge`).
4. ~~Same plate~~ decided (owner 2026-12-05): the second case waits until the first is finished (`store.plate_ahead`).
5. **Decided (owner 2026-12-15): the worker keeps its own `mrm-bot` (the per-run folder is Q8). Partly built:** the worker's `.mjs` already come from its own `~/apc-worker/home/mrm-bot`
   because the worker process is launched with `HOME=~/apc-worker/home`; this rests on that host launch setting, not on repo code (`rules.py` installs into whatever `$HOME` the worker has; `worker/mac_host/setup.sh`'s HOME only sets where it copies once). What is left for Q5: the worker should refuse to start when its HOME is the owner's home (not built; it can be built alone or together with Q6's suggested start checks). The folder per run is Q8 (project plan `plan.md` §A4 N1.1). Original question (2026-12-05): the worker's rules pull overwrites changed `.mjs` files in the `~/mrm-bot` folder the owner's own runs use. Give the worker its own
   `~/mrm-bot` copy, or keep one shared folder? (Note 2026-12-15: the host-lock pull wait stays either way.)
6. Should the worker refuse to start when its Chrome port is 9222 or has no `MRM_PORT_ACCOUNTS` entry? (Suggested: yes.)
7. **Decided (owner 2026-12-15): the 6 h re-login hold, the 25 min pause limit and every re-login cap are removed** (rev 24). Only a rejected password stops the re-login until the user saves it again.
8. **Decided (owner 2026-12-15): own folder per run (with Q5). Web search stays (the owner may still say otherwise): `tools/step2/brief.md` checks part numbers with it.** The Step 2 planner (and the odometer read) can read other cases' folders, the planner can write other plates' Step 2 files,
   and it can search the web. Give each run its own folder (the worker copies the result into `s2/`), and/or drop web search?
9. A case of the same plate in **another firm** that stays open holds this firm's case with no end, and this user cannot act.
   Add a time limit after which an operator is alerted, or let the second case go after N hours?
10. **Decided (owner 2026-12-15): stop case creation when the account's worklist has an open case of the plate, whoever made it (project plan `plan.md` §A4 N1.2).** phase_a.py's guard already stops on the worker's own cases; the new part is the wider check. Still open: case (a) below, when the first Merimen case has already left the worklist (the "worker folder in the last N days" check), and who changes phase_a.py (the owner's script). A second Merimen case for the same claim: (a) after a long same-plate wait (the duplicate guard only sees worker cases still
   in the worklist), and (b) when one claim goes both through the owner's own Mac run and through the website on the same account
   (the guard only looks at the worker's own batch folders; on the worker path phase_a.py creates the case and confirms Merimen's
   "already an active claim"). Stop whenever the account's worklist (or a worker folder in the last N days) already has an open
   case of the plate, whoever made it? (A change to phase_a.py's guard, the owner's script.)
11. **Decided (owner 2026-12-15): pinned tag + CI on rules commits (project plan `plan.md` §A4 N1.3).** Needs `rules.py`'s "must be on main" guard changed. To settle when it is built: who moves the tag (suggested: the thread that merges a rules change, after CI is green) and whether the same check refuses planner allow rules (suggested: yes). Rules safety: pull a pinned tag instead of `main`, and/or run the worker's output-line tests (`worker/tests/test_mac_*.py`)
   in CI on every rules commit before it reaches `main`? The same check could refuse a commit that adds planner allow rules in
   the rules checkout's `.claude/settings.json` (the planner loads them) or changes its `CLAUDE.md` reply language.
12. **Owner decided 2026-12-15 13:21 MYT: one mail per stop, to build.** A stop only we can fix (no Chrome account mapping, rules checkout, planner missing, duplicate case, no model option in the
   family (its sentence asks to pick the model by hand, which the website cannot do), create-data codes, no catalogue) leaves the
   case waiting with nothing the user can press, and today no mail tells the owner. Mail the owner once per such case
   (suggested), or show these on an operator page?
13. Step-1 rules the worker holds in its own code (create_spec / report_spec: create form, Adjuster Report, narratives;
   mac_batch side, workshop and lone-side rules; `merimen_report.NEVER_SAVES`; the colour / odometer reads) mirror playbook 01-04
   and 12 but do not change with a rules pull. Move them into the rules checkout, or add a check that flags every change to
   those playbook files for a matching worker change (plus the golden mapping test)?
