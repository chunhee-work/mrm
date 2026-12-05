# Website worker runs the Mac batch scripts (rev 3, 2026-12-05)

Rev 1 (2026-11-29) was the plan; the code was built from it and has moved on (Mac mini host, several cases at once, head-start
planner). Rev 2-3 describe what the code does now, from the egm review of 2026-12-05 (`egm-mac/goldfish_review_report.md`).
Owner rules this design must keep: `egm-mac/owner_rules_context.md`.

## Goal
Owner decision 2026-11-29 16:08 MYT: the website worker does a case by running the existing Mac scripts unchanged
(`tools/batch/phase_a.py`, `tools/batch/phase_b.py`, `tools/step2/apply_plan.py`, `tools/step2/finish.py` and the
`tools/mrm-bot/*.mjs` they call). The repo's `playbook/` is the law for every Merimen step. The worker never submits to the insurer.

Targets (owner 2026-12-02 / 2026-12-05): **3.5 minutes per case end to end** (upload to "ready to submit by hand", the user's
naming time left out), and **100 cases at once**.

Done when: one real case goes website upload → 「完成」 → "Ready to submit in Merimen by hand", every Merimen step done by the Mac
scripts, the timeline shows each step, and the end-to-end time is measured (today only `phase_a_timing.json` browser minutes and the
prep line are measured; the end-to-end number is still to be added).

**The targets are not reachable as built** (review round 2): Phase A alone takes about 4 min (`config.py`), at most 2 Step 2 head
starts run on the host at once (`mac_headstart.LIVE_MAX`), so most cases plan in full after 「完成」 (a planner run of up to 900 s,
retried after 30 s and 90 s on a busy API), and a head start is thrown away when the rules commit moved. Reaching 3.5 min and 100
cases needs, at least: a measured time budget per step (Phase A, desk dump, phase_b.py, planner, apply_plan, finish), a higher or
per-case head-start limit, and a load test on the Mac mini (below). None of that is built yet.

## Non-goals
- No Merimen step written in the worker itself (the old worker steps stay only behind the switch for rollback).
- No submit to the insurer, ever.
- No change to the Mac scripts' rules for the worker's sake: a rule change goes into the repo and both run it.

## Alternatives that were not taken
| Option | Why not |
|---|---|
| Keep the rewritten worker steps | Owner 2026-11-29: they drifted from the playbook; the Mac scripts are the ones the owner trusts. |
| Queue cases to the owner's own Mac runs | Needs a person at the Mac; the website must run 24/7. |
| One batch for many cases (`PAR>1`) | A batch-level stop would stop every case in it; one case = one batch keeps stops apart. |

## Host and Chrome
- The worker runs on the **Mac mini** (since 2026-12-02), next to the owner's own Chrome on 9222.
- The worker has its **own Chrome on another port** (for example 9322). `MRM_PORT_ACCOUNTS="9322:TC0607"` maps that port to the
  Merimen account (`mac_run.py`), and `MRM_CDP` points the scripts at it (`tools/batch/mrm.py`). A port with no mapping stops the
  case as `no_account`.
- **Session file per window** (rev 2 fix): the scripts copy the window's newest session into a file before every script
  (`mrm.sync_session`). The worker's window uses `session_<acc>_<port>.txt` (for example `session_base_9322.txt`), the owner's
  9222 window keeps `session_base.txt`, so neither overwrites the other's. The file is written on the host only, never logged,
  and the planning agent may not read it (`agent.py` deny list).
- One Merimen account can be logged in from several places at once (owner 2026-12-01).
- The worker's Chrome port comes from `WORKER_ACCOUNTS` / `WORKER_ORG_ACCOUNTS` (default `default:9222`, the owner's port: the
  Mac host must set its own port there), while the scripts' `MRM_CDP` comes from `MRM_PORT_ACCOUNTS` by account name. The two must
  name the same port, or the scripts drive another window than the one the worker logs in.
- Scripts run from the rules checkout (`RULES_DIR`; unset = the website repo copy, no pull). The worker pulls it before a job
  whenever no worker script is running, and after `PULL_DUE` (2 h) a pull waits for running scripts. Each pull runs
  `tools/mrm-bot/sync.sh install` with `FORCE=1` into `~/mrm-bot`, the folder the owner's own runs use: a changed `.mjs` is replaced
  (old copy kept as `.bak`) even while an owner batch runs (open question 5). An old `reportpar.mjs` there stops the case.

## Code (all exists)
| File | Job |
|---|---|
| `worker/autopilot_worker/mac_batch.py` | builds `<WORKER_BATCH_ROOT>/<case id>/` (default `~/mrm-bot/worker_batches`): files, desk photos, `data/<PLATE>.json`, `db/names|orders|extras`, `report/rows_<P>.json` |
| `mac_run.py` | runs a script as a subprocess in its own process group, env contract below, reads back `ids.txt` and `phase_a_timing.json`, turns lines into timeline rows and stops, post-run checks |
| `mac_phase.py` | the `phase_a` / `phase_b` job steps, retries, put-backs, the host rules-pull lock |
| `mac_plan.py`, `mac_headstart.py` | the Step 2 planner (below) |
| `loop.py`, `pool.py` | claim, slots, login, re-login |

## Flow
1. **phase_a job** → `phase_a.py <batch> <PLATE>`: model pick (UNSURE → closest, flagged), create, ids, report, rates + betterment,
   narratives, documents, naming page, photos with the **model's** names (the user's renames are applied in Phase B), car-model
   report, Step 2 catalogue + draft plan (step 12), then the **Step 2 head start** (`mac_headstart.start`, at most 2 at once on the
   host, outside the host lock; a skipped one means a full plan in Phase B).
2. **phase_b job** (on 「完成」) → desk dump to `db/` → `phase_b.py <batch> <batch>/db <PLATE>` → planner → `apply_plan.py`
   (ends with `finish.py`). If the plan for the same names is already applied, only `finish.py` runs.
3. **Planner**: a headless Claude Code agent (`mac_plan.py`, `WORKER_PLANNER_CMD`, `WORKER_PLANNER_TIMEOUT` 900 s per try, up to 3
   tries with 30 s and 90 s waits on 429/5xx; Phase B may first wait up to 900 s for a running head start, so the worst case is over
   1.5 h). Tools: Read/Glob/Grep/WebSearch, `price_lookup.py`, and Write/Edit in `~/mrm-bot/s2` (acceptEdits), with a deny list on
   this case's batch files and the session files. It can write any other plate's file in `s2` (only the prompt says not to). `mac_headstart.plan` reuses the head-start
   plan, revises only changed names, or plans in full. A batch file the agent changed anyway is put back and the case stops.
   Its cost and its notes are put on the timeline with any "Claude" / "Anthropic" wording taken out (`mac_run.no_vendor`).
4. **Same estimate on a re-run** (plan #246): plans are reused by a hash of the names (`plan_made_` / `plan_applied_` /
   `plan_done_` marks); manual prices and door hinge comments are set by code (`manual_prices.py`, `hinge_cmt.py`).

## Env contract for the scripts (`mac_run._env`)
`BATCH_DIR`, `DONE_PLATES`, `PAR=1`, `MRM_ACCOUNT`, `MRM_CDP`, `MRM_WORKER=1`, `PYTHONUNBUFFERED=1`, `TEST`, `MGR`, `ADJ`; in
Phase B `NAMES_DIR` (and `PHOTOPLAN` under TEST). The worker's own secrets (`WORKER_ONLY` list, `PG*`, `DATABASE_*`) are removed.
`MRM_WORKER=1` makes a logout end the script with exit 75 (the job is put back and re-run after the re-login) instead of waiting
for a hand login, and a write script is never re-run after a logout. Timeout: 7200 s per script run (the process group is killed,
exit 124 with a `STOP:` line, a person stop, not a put-back); each `.mjs` inside has its own 900 s (`mrm.run`). Everything not on
the removed list passes to the scripts, including the agent's API credentials.

## Switches
`WORKER_MAC_SCRIPTS=on` (this path), `MERIMEN_WRITES` + `WORKER_SUBMIT` and not `MERIMEN_DRYRUN` (= live writes; dry run forces
`TEST=1`; counts only as `on`), `MERIMEN_CREATE_ONLY_CASE` (every other case runs as TEST), `WORKER_HEADSTART` (default on),
`WORKER_SLOTS` (up to 200), `ORG_CONCURRENCY`, `WORKER_ACCOUNTS`, `MRM_PORT_ACCOUNTS`, `WORKER_AGENT_MODEL` / `WORKER_AGENT_EFFORT`,
login: `EXT_CONNECT`, `MERIMEN_LOGIN`, `MERIMEN_RELOGIN`, `WORKER_KICK_HOLD`, `RELOGIN_BUSY_WAIT` (default 0).
**Never off in production** (they keep owner rules): `MANUAL_PRICES` / `LABOUR_TABLE` as set by plan #246 (same estimate on a
re-run), `FINISH` (final checks), `SPEC` (Step 2 catalogue). `WORKER_SUBMIT` only gates Merimen writes; nothing ever submits to the
insurer.
Rollback = `WORKER_MAC_SCRIPTS=off` + restart **for new cases only**: a case already part-done by the scripts keeps its marks in
its batch folder that the old steps do not read, so it must be finished with the switch on (or by hand).

## Stops
Owner rule: the worker stops only for a missing document and the user's 「完成」; anything that stops a case is shown in the UI with
the reason and the fix (stopped-case popup).
- **Missing document** → `pending_doc` naming the document (`create_spec.pending_doc`), including "no documents at all".
- **Put back, not a person stop**: logout (exit 75 / `LOGGEDOUT`, only with `EXT_CONNECT`, `MERIMEN_LOGIN` and `MERIMEN_RELOGIN`
  on; at most 3 per case in the window, and 4 logouts of an org in 3 h hold the org for 6 h), a killed or crashed script (up to 3
  tries), an unreadable stored file. 「完成」 taken back mid-run ends the run quietly; the next 「完成」 starts Phase B again.
- **Person stops that exist today beyond the owner's two** (see Open questions): a script `STOP` line not about a document
  (workshop mismatch, Lonpac, duplicate case, no model option in the family), PRICE / HINGE STOP, narratives not verified, Adjuster
  Report not saved / pink fields / rates not read back / Manager or Adjuster name missing, photo mismatch, final checks, planner
  changed control files, names changed after ticking, Step 2 not fully landed, half-done Phase B photo write, `no_account`,
  `rules_missing`, Phase B with no Merimen case, script timeout, a crash after 3 tries, 3 logouts of one case, Step 2 plan not
  written (planner failed, timed out, not installed, out of credit), Select Parts page did not load, `apply_plan.py` non-zero,
  `FINISH=0`, an old `reportpar.mjs`, the pink-box or final checks did not run. `case_mismatch` / `home_tab_write` also stop every
  later Merimen claim on the host until a restart.

## Several cases at once
- WORKER_SLOTS up to 200; on this path new cases are created side by side (PR #249), each case is a tab in the one Chrome.
- Shared host gates: a 0.5 s gap between the worker's top-level script starts (simultaneous starts logged the account out); the
  `.mjs` starts inside them are **not** spaced across cases or against the owner's own runs. A host lock so a rules pull waits for
  running scripts (held for a whole Phase B: phase_b.py + planner + apply_plan, so over 4 h worst case, and while a due pull waits,
  every new start waits). `run.lock` for closing tabs (tabs close only when no other run is alive, so under steady load they pile up).
  File locks on `extmap_b4.json`, `photoplan.json` and `model_opts_sinar.json`.
- One logout puts every running case back at once; the re-login goes ahead at once (owner 2026-12-01; `RELOGIN_BUSY_WAIT` default 0).
- Not yet measured: memory and CPU of N tabs on the Mac mini, and how many slots it holds. The 100-case goal needs a load test.

## Risks and limits
- **Same plate twice at once**: `~/mrm-bot/extmap_b4.json` (plate → Merimen case id, read by `estfill.mjs`), `photoplan.json`,
  `s2/final_plan_`, `apply_`, `cat_`, `headstart_plan_`, `man_`, `cmt_`, `tick_`, `miss_<PLATE>` and `state/rows_` / `sel_<PLATE>_*`
  are keyed by plate only, shared by all batches and by the owner's own runs. Two cases of one plate running together can write one
  case's estimate details into the **other case's Merimen case**. Only `final_plan` has a per-batch copy put back over it.
- **One hung run** can hold the rules pull, and with it every new start on the host, for over 4 h (see Several cases at once).
- **Planner write scope** covers every plate's files in `s2` and its inputs include user-typed photo names and text read from the
  documents (prompt injection path); only this case's batch files are checked and put back.
- **Customer data on disk**: each case folder keeps PDFs, photos, `up/` copies, `data/<PLATE>.json` (names, IC numbers,
  addresses) and the last 20 script logs, and `~/mrm-bot/cases_`, `report_`, `uploads_<case id>.json` hold the same details;
  nothing removes them. At 100 cases a day this grows on a Mac mini shared with the owner.
- **Mapping** (`mac_batch.data_json`) also flips lone LH/RH desk names, guesses the impact side, matches the workshop, and reads
  colour / odometer (Jev, then a second read of the odometer photo). Each can put wrong data in Merimen; only partly tested.
- **Shared `~/mrm-bot`** with the owner's own runs: `state/`, `s2/`, `photoplan.json`, `extmap_b4.json`, `cases_*.json`.

## Tests
- `worker/tests/test_mac_*.py`: a fake runner (no Merimen, no subprocess) checks lines → timeline rows, ids, stops, timing,
  put-backs; `test_mrm_session_file.py` checks the per-window session file; `test_mac_no_vendor.py` the timeline wording.
- Still to write: an end-to-end timing test per step and a load test of N cases on the Mac mini (memory, CPU, tabs, logouts).
- `TEST=1` / `MERIMEN_DRYRUN` run on one existing Merimen case, then `MERIMEN_CREATE_ONLY_CASE` for one new case watched end to end.
- Golden mapping test against a real Mac case JSON: still waiting for the owner's files.

## Open questions for the owner
1. The person stops listed above go beyond "missing document and 「完成」". Keep them as safety stops (each shown in the UI with its
   fix), or turn some into "flag and continue"?
2. ~~Re-login wait~~ decided (owner 2026-12-01 10:47 MYT): log in again at once; `RELOGIN_BUSY_WAIT` now defaults to 0.
3. How long to keep each case's files (customer documents and photos) on the Mac mini after the case is done?
4. Same plate twice at once (can write into the other case's Merimen case): hold the second case until the first ends, or key the
   files by case?
5. The worker's rules pull overwrites changed `.mjs` files in the `~/mrm-bot` folder the owner's own runs use. Give the worker its own
   `~/mrm-bot` copy, or keep one shared folder?
