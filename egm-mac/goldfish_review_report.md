# Goldfish review report: egm-mac/design.md

## Round 1 (2026-12-05) — reviewers: egm-design (feature-spec-standard), egm-codebase-details (implementation-readiness-standard)
Both completed. Verdict from both: rev 1 no longer matches the code or the owner rules.

| Id | Sev | Finding | Resolution |
|---|---|---|---|
| design-1-1 / code-1-1 | 🔴 | Host + port wrong (APC Linux, 9222) | PROPOSE FIX: rev 2 "Host and Chrome" (Mac mini, own port, MRM_PORT_ACCOUNTS / MRM_CDP) |
| design-1-2 / code-1-3 | 🔴 | Worker and owner share `session_base.txt`; sync_session overwrites the other window's session | CODE FIX PR #251 (session file per port) + rev 2 text |
| design-1-3 / code-1-9 | 🔴 | Many cases at once not designed | PROPOSE FIX: rev 2 "Several cases at once"; load test → open item |
| design-1-4 / code-1-4,5 | 🔴 | Stops: doc contradicts itself and owner rule; code has many more person stops | PROPOSE FIX: full list in rev 2; ESCALATE open question 1 |
| design-1-5 | 🔴 | No Alternatives / Non-goals | PROPOSE FIX: added |
| code-1-2 / design-1-M2 | 🔴 | Planner is a Claude Code agent with head start, not one API call | PROPOSE FIX: rev 2 "Flow" 3 |
| design-1-M1 | 🟡 | Speed target 4 min worker time vs 3.5 min end to end | PROPOSE FIX: Goal updated; end-to-end measure still to add |
| design-1-M3 | 🟡 | Same estimate on re-run not described | PROPOSE FIX: Flow 4 |
| design-1-M4 / code-1-12 | 🟡 | Mapping does more than one function | PROPOSE FIX: Risks |
| design-1-M5 | 🟡 | "Odometer photo read by Claude" on the case timeline | CODE FIX PR #251 |
| design-1-M6 | 🟡 | Re-login waits up to 600 s vs "log in again at once" | ESCALATE open question 2 |
| design-1-M7 / code-1-6 | 🟡 | Rollback not one env change for cases in progress | PROPOSE FIX: Switches |
| design-1-M8 | 🟡 | "Runs repo copy only" wrong: rules pull + ~/mrm-bot sync | PROPOSE FIX: Host |
| design-1-M9 / code-1-8 | 🟡 | Account/port mapping | PROPOSE FIX: Host |
| design-1-M10 | 🟡 | Customer data on disk never removed | ESCALATE open question 3; Risks |
| code-1-1 (M1) | 🟡 | "(new)" files exist; no file list | PROPOSE FIX: Code table |
| code-1-M2,M3,M6,M10,M11 | 🟡 | Env, timeout, switches, stop/restart, Phase B args | PROPOSE FIX: Env contract, Switches, Flow |
| code-1-M7 | 🟡 | Batches read sibling folders; same plate | PROPOSE FIX: Risks; ESCALATE open question 4 |
| nits | 🟢 | N1-N9 | folded into rev 2 where they change meaning; rest recorded |

## Round 2

Reviewers: egm-design (design_critic, feature-spec-standard), egm-codebase-details (implementation-readiness-standard). Both ran. Not clean (Blockers).

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Re-login waited while jobs ran (RELOGIN_BUSY_WAIT 600 s) against owner rule "re-login immediately" | Blocker | FIX | Default is now 0; tests pin 600 only where they test the wait |
| Planner notes could show "Claude" to users | Blocker | FIX | `no_vendor()` scrubs vendor names from the planner note |
| no_account stop told nobody how to fix it | Major | FIX | Event now names MRM_PORT_ACCOUNTS and the restart |
| Design doc missed real Phase A order, switches, caps, gates, data inventory | Major | FIX | design.md rev 3 |
| Extra person stops, data retention, same-plate collision, shared ~/mrm-bot overwrite | Major | ESCALATE | Open questions Q1, Q3, Q4, Q5 for the owner |

## Round 3

Reviewers: egm-design and egm-codebase-details, both ran. Not clean (2 Blockers from codebase-details: wrong numbers in the doc; Majors).

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Org logout cap off by one, de-dup and held-org behaviour missing | Blocker | FIX | Stops section rewritten with the real caps |
| `.mjs` limit is not a flat 900 s | Blocker | FIX | Env contract lists phase_a.py's longer limits |
| Head-start limit not atomic (race to 3) | Major | FIX (code) | `mac_headstart.start` checks and records under one flock; race test |
| Head start has no control-file check | Major | FIX (doc) | Said plainly; deny list only |
| Org-cap hold vs "re-login at once" | Major | ESCALATE | Open question 7 |
| Planner can read other cases + WebSearch | Major | ESCALATE | Risk + open question 8 |
| No startup check of port mapping | Major | ESCALATE | Open question 6 |
| Planner concurrency / cost, rules-pull wait under load, output-line contract, missing alternatives | Major | FIX (doc) | Risks with mitigations, alternatives table |
| Mapping credited to wrong function; odometer agent not mentioned; intake.py not run | Major | FIX | Code table, Goal, Risks |
| Person-stop list incomplete; `case_mismatch` not on this path; Lonpac not a stop | Major/Nit | FIX | Stops list |
| Switch values / LABOUR_TABLE default; env vars not listed | Major/Nit | FIX | Switches section |
| Work left to do not a plan | Major | FIX | Marked as the next plan (own issue), not this one |
| Out-of-date code comments (`_stagger`, 10-min wait) | Nit | FIX | Comments corrected |

Owner decisions applied in this round (2026-12-05): Q1 keep safety stops; Q3 delete a case's files at once when done (`mac_phase.purge`); Q4 second case of a plate waits (`store.plate_ahead`).

## Round 4

Reviewers: egm-design and egm-codebase-details, both ran. Not clean (Blockers).

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Same-plate order used `locked_at`, which the lease renewal rewrites: two cases could both run | Blocker | FIX (code) | Host file lock per plate held for the whole Phase job (`loop._plate_lock`); the database order now only covers cases between steps; test |
| Wait failed open on a DB error | Major | FIX (code) | Fails closed (waits); test |
| `purge` removed the duplicate guard's marks: a re-uploaded claim would get a second Merimen case | Blocker | FIX (code) | `ids.txt` and create marks kept; test |
| Head start outlives Phase B's wait / the purge, can write into the next case of the plate | Major | FIX (code) | `mac_headstart.stop` on wait timeout and in `purge`; tests; lock dir created (found by the new test) |
| Logout / held-org behaviour described wrongly | Major | FIX (doc) | Stops section matches the code; open question 7 reworded |
| Purge leaves transcripts / shared plate files / deleted cases | Major | FIX (doc) | Listed as known gaps for the next PR |
| Wait has no end and no fix text | Major | FIX | Line names how to free it; risk added |
| Empty plates matched each other | Nit | FIX (code) | Empty plate never waits |
| Head-start test used the host's real live file | Nit | FIX | Test sets `WORKER_LOCK_DIR` |
| Flow numbering, create naming, lock bound, alternatives row | Nit | FIX (doc) | |
| Reused pid after a reboot counts as a head start | Nit | Accepted risk | Small effect (one fewer head start until it ends) |

## Round 5

Reviewers: egm-design and egm-codebase-details, both ran. Not clean (3 Blockers).

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| `stop()` killed only the head start, not the agent it started (own process group) | Blocker | FIX (code) | Also ends the agent groups in its running file; test with a separate agent process |
| `stop()` could kill a reused pid | Blocker | FIX (code) | Needs pid AND recorded start time; does nothing when the done file exists; no `os.kill` fallback; test |
| Doc's same-plate order broader than the SQL | Blocker | FIX (doc) | Flow 1 states the real rule and the pending_doc outcome |
| Wait crosses firms; line told one firm about another's case and gave a fix it cannot do | Major | FIX (code) + ESCALATE | Neutral line for another firm / running job; open question 9 (time limit) |
| Stale shared catalogue could feed a head start (SPEC=0, failed step) | Major | FIX (code) | Head start only on a catalogue newer than this Phase A's final names; test |
| Purge deleted the Step 2 plan guards | Major | FIX (code) | `plan_*` marks and `final_plan_` copy kept; test |
| Head start of a deleted/failed case could plan beside the next case | Major | FIX (code) | `stop_others` at Phase A / B start; test |
| Tabs pile up (also in the owner's window) | Major | FIX (doc) | Risk, next plan, load-test metric |
| Lock-file error left the job running | Nit | FIX (code) | Waits (fails closed); test |
| Kept marks described too narrowly; kept folders never removed; WORKER_LOCK_DIR must be set; planning worst case; odometer read scope; alternatives links and trade-off | Nit | FIX (doc) | |

## Round 6

Reviewers: egm-design and egm-codebase-details, both ran. Not clean (1 Blocker).

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| `PgRepo.plate_ahead` dropped the org flag: the other-firm line never showed (and a 1-letter plate raised) | Blocker | FIX (code) | Returns (plate, same org); Postgres test through the method itself |
| `stop()` read the agent list before killing the head start; an agent of a dead head start was left | Major | FIX (code) | Kill first, then read; agents also ended when the head start died (owner start time); test |
| Planner can write other plates' plans in `s2/` | Major | FIX (code) + ESCALATE | Head-start plan used only if its hash matches the done file; open question 8 widened |
| Duplicate guard only sees worklist cases; the wait makes a late second Merimen case likelier | Major | FIX (doc) + ESCALATE | Flow 1 conditional; risk; open question 10 |
| Rollback left script-path cases' files | Nit | FIX (code) | `purge` runs whatever the switch; test |
| Done-when vs next plan, `RULES_DIR` in production, 12-min de-dup only with slots, 1200 retry not on worker, `stop_others` scope, `followup_cases` statuses, "not older" | Nit | FIX (doc) | |

## Round 7

Reviewers: egm-design and egm-codebase-details, both ran. No Blockers; not clean (3 Majors).

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Output-line contract mitigation cannot work (rules pulled from `main`, patterns in the deployed worker); no rollback for a bad rules commit | Major | FIX (doc) + ESCALATE | Risk rewritten with today's rollback; open question 11 |
| One Chrome crash turns N cases into N hand checks | Major | FIX (doc) | Risk; next-plan detection; load-test scenario |
| Hash proves less than stated; done file without hash passed; check-then-copy gap | Major | FIX (code + doc) | Hash checked on the copy; no hash = not trusted; doc narrowed; test |
| Plan marks kept with no reader | Nit | FIX (doc) | Said to be defensive |
| Re-login limits vs "2 tries" | Nit | FIX (doc) | Explained |
| One worker Chrome per firm account | Nit | FIX (doc) | |
| "Never writes later" too absolute; "open" undefined | Nit | FIX (doc) | |

## Round 8

Reviewers: egm-design and egm-codebase-details, both ran. Not clean (1 Blocker: doc wording).

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| "after the hold each logout is a counted try" is wrong | Blocker | FIX (doc) | Only while the hold is on |
| Other re-login holds (24 h unclear block, orphan, streak, refusals) missing | Major | FIX (doc) | Listed; open question 7 covers them |
| Owner's own Mac run + website on one claim → second Merimen case | Major | FIX (doc) + ESCALATE | Risk; open question 10 widened |
| A skipped later head start could reuse the earlier one | Major | FIX (code) | `_start` clears snap/done first; test |
| Phase A timeline row "(reason: Claude fills)" | Major | FIX (code) | `no_vendor` on every script line; test |
| Unreadable-file give-up not listed | Major | FIX (doc) | Listed; the UI shows it with Retry (case-stop.ts "ours") |
| `.mjs` timeout path, final-names condition, put-back needs the key, ports 9222-9225, WORKER_LOCK_DIR uses, test wording, head-start alternative reason, wait line "once" | Nit | FIX (doc) | |

## Round 9

Reviewers: egm-design and egm-codebase-details, both ran. Not clean (1 Blocker: doc wording; Majors).

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| "Other re-login holds each hold the org's re-login 6 h" is wrong | Blocker | FIX (doc) | Rewritten: the loop hold stops put-backs and pauses jobs; only relogin.py's limits refuse the re-login |
| Timeline drops a run's newest lines (20 + headers > SCRIPT_ROWS 20); "each step" not met | Major | FIX (code + doc) | `_lines` keeps step headers + planner line, then the newest; 36 lines + 4 headers inside SCRIPT_ROWS 40; test |
| `no_account`, `rules_missing`, planner not installed / out of credit shown as "Try again" | Major | FIX (code + doc) | case-stop.ts sends them to "check"; pinned in case-stop.test.ts; doc maps stops to popup kinds |
| Planner loads the rules checkout's settings and CLAUDE.md | Major | FIX (code + doc) + ESCALATE | `PLANNER_DENY` (node/npx/shells/curl/`python3 -c`/Merimen scripts); Flow 4 states it; open question 11 widened |
| Earlier head start of the same case left running when a later Phase A starts one | Major | FIX (code) | `_start` ends it first (`stop`); test |
| Stop events not scrubbed of vendor wording | Nit | FIX (code) | `_with_odo` scrubs event / stale_event; test |
| `.mjs` crash put back "up to 3 times" | Nit | FIX (doc) | 2 put-backs, 3 tries |
| Wait line "once" | Nit | FIX (doc) | Written again after any other line |
| Prep line "waited for another case" includes the rules pull | Nit | FIX (code + doc) | "waited for another case or the rules update" |
| "logged out 3 times" on the 4th logout | Nit | FIX (code) | Says the real count; test |
| Create concurrency attributed to pipeline.py; `_past_create` docstring | Nit | FIX (doc + code comment) | `__main__._creates_one_at_a_time`, off on this path |
| Odometer agent reads unbounded | Nit | FIX (doc) | Added to Planner load risk |
| Test file names; `[]` file not empty; relogin.py / config.py not in code table | Nit | FIX (doc) | |

## Round 10

Reviewers: egm-design and egm-codebase-details, both ran. Not clean (1 Blocker, 1 Major).

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| A failed `~/mrm-bot` sync (`rules_missing`) and planner time-out / no plan / no final names shown as "a Merimen step failed, Try again" | Blocker / Major | FIX (code + doc) | case-stop.ts: sync failure → check; planner time-out, no plan, no final names → ours (Retry); 4 lines pinned in the test; doc updated |
| An earlier head start of the case kept running when the later one was skipped, or when Phase B had no snapshot | Major | FIX (code + doc) | `start()` ends it before any check (`_end_earlier`); `plan()` ends it when there is no snapshot; 2 tests |
| Rev 2-9 wording; side_fixes writer; deny list named in part; vendor scrub claim too broad | Nit | FIX (doc) | |
| 「完成」 taken back "ends the run" too strong | Nit | FIX (doc) | Seen before the photo work, the plan and the ticking |
| Odometer read 180 s is per try | Nit | FIX (doc) | Up to 3 tries |

## Round 11

Reviewers: egm-design and egm-codebase-details, both ran. Not clean (Majors).

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Missing Step 2 catalogue stops Phase B (doc said it only skips the head start); popup said "Merimen step, Try again" | Major | FIX (code + doc) | case-stop.ts → check; pinned; Flow 2, Switches (`SPEC=0` not a production value), popup mapping; stale-catalogue risk added |
| Popup loses the worker's "what to press" sentence (photos out of order, Select Parts not loaded, apply_plan failed) | Major | FIX (code + doc) | case-stop.ts sends them to hand (sentence shown); 3 lines pinned |
| Nobody on our side hears of a stop only we can fix | Major | ESCALATE | Gap stated in Stops; open question 12 |
| Popup mapping incomplete (script timeout, no Merimen case) | Nit | FIX (doc) | |
| Time-out not retried; "up to 3 tries" | Nit | FIX (doc) | |
| sleeping children; job log timing; head start live runs only | Nit | FIX (doc) | |

## Round 12

Reviewers: egm-design and egm-codebase-details, both ran. Not clean.

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| `model_opts_sinar.json` lock claimed but not in the code | Blocker | FIX (merge) | The branch was behind `main`: PR #250's flock in `dumpmodels_sinar.mjs` is now merged in; the doc claim holds |
| Host-wide alert mails can go to a firm's owner and name Claude; `WORKER_ALERT_EMAIL` not in the doc | Major | FIX (code + doc) | `alerts._send` scrubs vendor words for any org-owner address; test; `WORKER_ALERT_EMAIL` is a production value |
| Phase B steps not `== n` headers | Nit | FIX (doc) | "each step header of phase_a.py / apply_plan.py" |
| Odometer rows counted as 2 | Nit | FIX (doc + comment) | |
| `MRM_CDP` only when mapped; `write_batch` also writes meta.json / ids.txt | Nit | FIX (doc) | |

## Round 13

Reviewers: egm-design and egm-codebase-details, both ran. Not clean.

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Timeline claim names apply_plan.py step headers that do not exist | Blocker | FIX (doc) | "each step" met for Phase A only; Phase B keeps plate lines; showing Phase B steps is a next-plan item |
| A Phase job claimed while the org waits for re-login used a try and asked the user to log in | Major | FIX (code + doc) | `store.SESSION_WAIT`: put back 60 s, not a try, line written once, no ask; test |
| Popup "check" list incomplete (model option, unclear create, create-data codes) | Major | FIX (doc) | Listed; model option added to open question 12 |
| Planner Bash scope narrower in doc than in code; git push risk | Nit | FIX (code + doc) | `PLANNER_DENY` adds git / gh / ssh / scp; doc says any other allowed command still runs |
| apply_plan.py time-out shows "check the estimate" | Nit | FIX (doc) | |
| WORKER_LOCK_DIR alerts state; "worker-only hooks"; head-start plan copy in s2 kept | Nit | FIX (doc) | |

## Round 14

Reviewers: egm-design and egm-codebase-details, both ran. egm-codebase-details: clean (Nits only). egm-design: one Major that depended on the PRICE / HINGE STOP wording; checked: it was real. Not clean.

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| PRICE / HINGE STOP sentences fell to "Merimen step failed, Try again" | Major | FIX (code + doc) | case-stop.ts shows "… in Merimen, then press 完成 again" sentences (hand); 3 real lines pinned; popup mapping lists them |
| Session wait wording said "(automatic)" also with re-login off; trigger broader than stated | Nit | FIX (code + doc) | Neutral line "Waiting for Merimen to be logged in again on the worker"; doc says any not-connected session, rare |
| Garbled "In all" sentence; soft-stop and STOP lines on the timeline | Nit | FIX (doc) | |
| Non-goals miss Google Sheet, done notification, car-model report, playbook/10 notes | Nit | FIX (doc) | Listed as next-plan items |
| 100 cases of one firm also need `ORG_CONCURRENCY` | Nit | FIX (doc) | Production values |
| Alternatives row "head-start limit per case" read as advantages | Nit | FIX (doc) | Reworded as the trade-off |

## Round 15

Reviewers: egm-design and egm-codebase-details, both ran. egm-codebase-details: clean (2 Nits). egm-design: 1 Major. Not clean.

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Step-1 rules held in worker code do not follow a rules pull (drift from the playbook) | Major | FIX (doc) + ESCALATE | Non-goal qualified; Risk "Worker-held playbook rules"; open question 13 |
| STOP / Traceback kept "always"; fillempty line never shown | Nit | FIX (doc) | |
| `ORG_CONCURRENCY` follows `WORKER_SLOTS` when unset | Nit | FIX (doc) | |
| Logout bullet fragment; when "done" happens | Nit | FIX (doc) | |

## Round 16

Reviewers: egm-design (no Blocker / Major; one conditional) and egm-codebase-details (1 Blocker: doc wording). Not clean.

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Timeline sentence: `est` line is kept on every run (names the plate) | Blocker | FIX (doc) | Timeline sentence rewritten in terms of what `mac_run.parse` keeps, no per-script list |
| `DONE_PRESSED_AT` not set: an early 完成 could confirm a PRICE STOP | Nit / Major if confirmed | FIX (code + doc) | Phase B passes the case's 「完成」 time; env contract; test |
| finish.py's worker-only door-row delete not in the hooks or risks | Nit | FIX (doc) | |
| Stuck mail asks a firm owner to restart the worker | Nit | FIX (doc) | Gap sentence; folds into open question 12 |
| Odometer cache per process; `DONE_PLATES` upload in Phase B | Nit | FIX (doc) | |

## Round 17

Reviewers: egm-design (1 Major, contested with evidence: the learning rows are written by the website) and egm-codebase-details (clean, 2 Nits). Clean (first clean round).

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Mac path does not write the photo model's learning rows, total, Phase B minutes, logs | Major | CONTEST (learning) + FIX (doc, rest as Nit) | Checked: the website writes `photo_learning` itself on 完成 (`recordLearning`), so learning keeps flowing; Flow 3 now lists what this path writes and what it does not (next-plan items) |
| `DONE_PRESSED_AT` compares two clocks | Nit | FIX (doc) | Mac mini clock must stay synced |
| Traceback frames on the timeline; plate hold wording; `MGR`/`ADJ` pass-through | Nit | FIX (doc) | |

## Round 18

Reviewers: egm-codebase-details (clean, 3 Nits) and egm-design (1 Major, checked). Not clean: the Major was real.

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| With `DONE_PRESSED_AT` (round 16), "Try again" on a PRICE STOP never clears it (Try again keeps the old 完成 time) | Major | FIX (code + doc) | Round 16's change reverted: the worker does not set `DONE_PRESSED_AT`; test pins it; env contract says why. The round 16 early-press concern is accepted (any later Phase B confirms the page price, as plan #246 does without the variable) |
| phase_b.py timeout mid photo write is a plain Retry | Nit | FIX (doc) | On purpose: phase_b.py resumes from its marks |
| Price record and logs gone after done | Nit | FIX (doc) | |
| Head-start wait follows `WORKER_PLANNER_TIMEOUT` | Nit | FIX (doc) | |
| Gates before the Phase A claim (photo model, workshop confirm) as timing inputs; checks-step comment | Nit | Next plan | |

## Round 19

Reviewers: egm-design and egm-codebase-details, both ran. **Clean** (no Blocker or Major; Nits only).

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Learning rows: website is the only writer, failure only logged; stale web comments | Nit | FIX (doc + comment) | Next-plan item for a retry |
| Unused `pressed_at` could bring back the round-18 Major | Nit | FIX (code) | Parameter removed; `DONE_PRESSED_AT` always removed; test |
| `checks` did not purge while the org gate was closed | Nit | FIX (code + doc) | Purges first, then waits; test |
| config.py row; `--strict-mcp-config`; plate-keyed file list | Nit | FIX (doc) | |

## Round 20

Reviewers: egm-design and egm-codebase-details, both ran. **Not clean** (Majors below).

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Round 19's "purge while the gate is closed" could not run: the `checks` claim still required the gate and a connected session; a blocked login also paused `checks` | Major | FIX (code + doc) | On the Mac path the `checks` claim needs no gate or session, the pipeline purges and marks done, `pause_statements` leaves `checks` / `checking` alone; tests |
| Phase A step 12 can fail without a STOP; Phase B then plans on a missing or older `s2/cat_<PLATE>.json` | Major | FIX (code + doc) | `mac_phase._no_catalogue`: live run with `SPEC` on and no fresh catalogue is put back up to 3 tries, then stops "Step 2 catalogue not written" (ours, Retry); case-stop pattern + tests |
| Worker supervision on the Mac (crash restart, stop timeout, sleep) undocumented; code comments name a Linux unit | Major | FIX (doc + comments) | Host section: launchd `KeepAlive`, `ExitTimeOut` ≥ 130 s, no sleep / App Nap, as a roll-out requirement; config comments |
| "open" defined twice; "done" ≠ submitted; agent read scope (`~/Library`) | Nit | FIX (doc) | |

## Round 21

Reviewers: egm-design and egm-codebase-details, both ran. **Not clean** (one Major, raised by both).

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Mac `checks` still held back by org holds (`skip_orgs`, up to 25 min / 6 h), the shared-Chrome owner rule and the org running cap | Major | FIX (code + doc) | Claim exempts `checks` on the Mac path from all three; Postgres claim test |
| Mac `checks` claim also took `waiting_user` cases (old-path parked job → done unchecked) | Nit | FIX (code) | Mac branch takes only `checking`; same test |
| `SPEC` read as `== "0"` in the worker but `!= "1"` in phase_a.py | Nit | FIX (code + doc) | Worker uses `!= "1"`; doc says exactly 1 |
| Popup mapping omits Phase A's "Step 2 catalogue not written" | Nit | FIX (doc) | Listed under Retry; Phase B stop named |
| Catalogue put-back re-runs all of phase_a.py | Nit | FIX (doc) | Cost stated; step-12-only re-run is a next-plan item |

## Round 22

Reviewers: egm-design and egm-codebase-details, both ran. **Clean** (no Blocker or Major; Nits only).

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Cases parked at `waiting_user` with a paused `checks` job before round 20 are never claimed | Nit (Major if rows exist) | FIX (doc) | Roll-out check added; the production query is held for the owner's OK |
| `store.apply` `invalidate` still pauses `checks` on the Mac path (unreachable today) | Nit | FIX (code) | Shares `_paused_steps()` with `pause_statements` |
| Missing step-9 final names reported as "catalogue not written" | Nit | FIX (code + doc) | Own sentence "wrote no final photo names"; tests |
| Rev header said 2-20 | Nit | FIX (doc) | |
| Claim test does not seed a Chrome owner; a running `checks` counts toward the cap | Nit | Accepted | Short-lived; noted |

## Round 23

Reviewers: egm-design and egm-codebase-details, both ran. **Clean** (no Blocker or Major; Nits only). With round 22, two clean rounds in a row: **converged**.

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| `handle_job` blocked-login / OTP branches could still park Mac `checks` (unreachable today) | Nit | FIX (code + doc) | Left out on the Mac path; test |
| Stop wording: "wrote no final photo names" exact sentence | Nit | FIX (doc) | |
| Stop timeout text said jobs "finish"; a restart uses a try | Nit | FIX (doc) | |
| Head start runs outside the host lock (older rules possible); mtime check can accept an earlier try's files; put-back wording before the final stop | Nit | Accepted | Same case, small impact |
