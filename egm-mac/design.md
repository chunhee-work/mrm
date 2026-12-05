# Website worker runs the Mac batch scripts (rev 2, 2026-12-05)

Rev 1 (2026-11-29) was the plan; the code was built from it and has moved on (Mac mini host, several cases at once, head-start
planner). Rev 2 describes what the code does now, from the egm review of 2026-12-05 (`egm-mac/goldfish_review_report.md`).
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
- Scripts run from the rules checkout (`RULES_DIR`), pulled by the worker (`PULL_DUE`, every 2 h, between scripts); the `.mjs`
  files run from `~/mrm-bot`, kept in step with `tools/mrm-bot/sync.sh install` (an old `reportpar.mjs` there stops the case).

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
   narratives, documents, photos with the desk names, naming page, car-model report, then the **Step 2 head start**
   (`mac_headstart.start`).
2. **phase_b job** (on 「完成」) → desk dump to `db/` → `phase_b.py <batch> <batch>/db <PLATE>` → planner → `apply_plan.py`
   (ends with `finish.py`). If the plan for the same names is already applied, only `finish.py` runs.
3. **Planner**: a headless Claude Code agent (`mac_plan.py`, `WORKER_PLANNER_CMD`, `WORKER_PLANNER_TIMEOUT` 900 s), tools limited
   to Read/Glob/Grep/WebSearch and `price_lookup.py`, a write-deny list on the batch files. `mac_headstart.plan` reuses the head-start
   plan, revises only changed names, or plans in full. A batch file the agent changed anyway is put back and the case stops.
   Its cost is put on the timeline.
4. **Same estimate on a re-run** (plan #246): plans are reused by a hash of the names (`plan_made_` / `plan_applied_` /
   `plan_done_` marks); manual prices and door hinge comments are set by code (`manual_prices.py`, `hinge_cmt.py`).

## Env contract for the scripts (`mac_run._env`)
`BATCH_DIR`, `DONE_PLATES`, `PAR=1`, `MRM_ACCOUNT`, `MRM_CDP`, `MRM_WORKER=1`, `PYTHONUNBUFFERED=1`, `TEST`, `MGR`, `ADJ`; in
Phase B `NAMES_DIR` (and `PHOTOPLAN` under TEST). The worker's own secrets (`WORKER_ONLY` list, `PG*`, `DATABASE_*`) are removed.
`MRM_WORKER=1` makes a logout end the script with exit 75 (the job is put back and re-run after the re-login) instead of waiting
for a hand login, and a write script is never re-run after a logout. Timeout: 7200 s per script run (the process group is killed,
exit 124 with a `STOP:` line); the planner has its own 900 s.

## Switches
`WORKER_MAC_SCRIPTS=on` (this path), `MERIMEN_WRITES` + `WORKER_SUBMIT` and not `MERIMEN_DRYRUN` (= live writes; dry run forces
`TEST=1`), `MERIMEN_CREATE_ONLY_CASE` (every other case runs as TEST), `WORKER_HEADSTART` (default on), `WORKER_SLOTS` (up to 200).
Rollback = `WORKER_MAC_SCRIPTS=off` + restart **for new cases only**: a case already part-done by the scripts keeps its marks in
its batch folder that the old steps do not read, so it must be finished with the switch on (or by hand).

## Stops
Owner rule: the worker stops only for a missing document and the user's 「完成」; anything that stops a case is shown in the UI with
the reason and the fix (stopped-case popup).
- **Missing document** → `pending_doc` naming the document (`create_spec.pending_doc`), including "no documents at all".
- **Put back, not a person stop**: logout (exit 75 / `LOGGEDOUT`), a killed or crashed script (up to 3 tries), an unreadable stored file.
- **Person stops that exist today beyond the owner's two** (see Open questions): a script `STOP` line not about a document
  (workshop mismatch, Lonpac, duplicate case, no model option in the family), PRICE / HINGE STOP, narratives not verified, Adjuster
  Report not saved / pink fields / rates not read back / Manager or Adjuster name missing, photo mismatch, final checks, planner
  changed control files, names changed after ticking, Step 2 not fully landed, half-done Phase B photo write, `no_account`,
  `rules_missing`, Phase B with no Merimen case, 「完成」 taken back mid-run.

## Several cases at once
- WORKER_SLOTS up to 200; on this path new cases are created side by side (PR #249), each case is a tab in the one Chrome.
- Shared host gates: a 0.5 s gap between script starts (simultaneous starts logged the account out), a host lock so a rules pull
  waits for running scripts, `run.lock` for closing tabs, file locks on `photoplan.json`, `extmap_b4.json` and
  `model_opts_sinar.json`.
- One logout puts every running case back at once; the re-login then waits up to `RELOGIN_BUSY_WAIT` (600 s) for running jobs.
- Not yet measured: memory and CPU of N tabs on the Mac mini, and how many slots it holds. The 100-case goal needs a load test.

## Risks and limits
- **Same plate twice at once**: `~/mrm-bot/s2/final_plan_<PLATE>.json`, `s2/apply_<PLATE>.json` and `state/rows_<PLATE>_now.json`
  are keyed by plate only, shared by all batches and by the owner's own runs. Two cases of one plate running together can mix plans.
- **One hung script** can hold the rules pull, and with it every new start, for up to 2 h (the 7200 s timeout).
- **Customer data on disk**: each case folder keeps PDFs, photos, `data/<PLATE>.json` (names, IC numbers, addresses) and the last
  20 script logs; nothing removes them. At 100 cases a day this grows on a Mac mini shared with the owner.
- **Mapping** (`mac_batch.data_json`) also flips lone LH/RH desk names, guesses the impact side, matches the workshop, and reads
  colour / odometer (Jev, then a second read of the odometer photo). Each can put wrong data in Merimen; only partly tested.
- **Shared `~/mrm-bot`** with the owner's own runs: `state/`, `s2/`, `photoplan.json`, `extmap_b4.json`, `cases_*.json`.

## Tests
- Each script run with a fake `~/mrm-bot` (HOME set to a temp folder, stub `.mjs` printing recorded output): lines → timeline rows,
  ids, stops, timing (`worker/tests/test_mac_*.py`).
- `TEST=1` / `MERIMEN_DRYRUN` run on one existing Merimen case, then `MERIMEN_CREATE_ONLY_CASE` for one new case watched end to end.
- Golden mapping test against a real Mac case JSON: still waiting for the owner's files.

## Open questions for the owner
1. The person stops listed above go beyond "missing document and 「完成」". Keep them as safety stops (each shown in the UI with its
   fix), or turn some into "flag and continue"?
2. Re-login after a logout waits up to 10 minutes while cases are running. The rule says log in again at once. Shorten the wait?
3. How long to keep each case's files (customer documents and photos) on the Mac mini after the case is done?
4. Same plate twice at once: hold the second case until the first ends, or key the plan files by case?
