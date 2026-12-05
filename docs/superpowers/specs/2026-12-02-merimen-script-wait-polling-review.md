# Review report: Merimen script ready-polling (2026-12-05)

## Round 1
Reviewers: egm-design and egm-codebase-details, both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| disclabourpar polled for field presence on dsp_details (RC race: values still empty) before typing rates and Save | Major | FIX (code) | Fixed 3800 / 2800 ms waits back, as estfill / addparts |
| A late Thatcham "Apply & Submit" could be missed after the shorter wait in gonext | Major | FIX (code) | Waits up to the old 4 / 6 s from the click for it |
| Post-Save OK poll ran out silently | Major / Nit | FIX (code) | `WAIT TIMEOUT` line; reload VERIFY shows the result |
| Rates read-back never checked (playbook 05) | Major | FIX (code) | phase_a step 6 re-sets once, then stops on the worker |
| gonext crashed with no Next button | Nit | FIX (code) | STOP line, exit 1 |
| Design out of date (helpers, kept waits, networkidle, unmigrated scripts) | Nit | FIX (doc) | "As built" section |

## Round 2
Reviewers: egm-design and egm-codebase-details, both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Rates check missed a plate with no read-back line (script crash) and could list a plate twice (WAIT TIMEOUT line) | Major | FIX (code) | Every plate needs a good line; list from `ok`, no duplicates |
| gonext pressed Next ("Save & Edit Estimates", a save) once its cell existed, with no RC evidence | Major | FIX (code) | Original fixed 5 s wait back before Next |
| No ⚠️ on the owner's runs; WAIT TIMEOUT not shown by step 6 | Nit | FIX (code) | Both printed |
| No Alternatives / Risks; goal said keep OK loops; worst case slower | Nit | FIX (doc) | |

## Round 3
Reviewers: egm-design (clean) and egm-codebase-details (one Major), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| gonext's STOP / exit 1 ignored by apply_plan.py: the case went on writing on a page Next never reached | Major | FIX (code) | apply_plan prints the STOP for the plate and returns; the worker stops the case on it |
| Worst case per save understated; Labour-tab ceiling; second rates run not a precedent; no speed numbers | Nit | FIX (doc) | |
| WAIT TIMEOUT / VERIFY lines dropped by apply_plan; second-run timeout lines; rates STOP ends the whole batch (worker runs one case per batch) | Nit | Accepted | |

## Round 4
Reviewers: egm-design (one Major) and egm-codebase-details (one Blocker, one Major), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| After a gonext STOP apply_plan.py still ran finish.py (writes) on the plate | Blocker | FIX (code) | Stopped plates left out of finish.py |
| Worker showed the generic "did not fully land" stop and wrote the done mark | Major | FIX (code) | Own sentence first, no done mark (applies again); test |
| Next that never left dsp_selection passed silently | Major | FIX (code) | STOP after twice the old wait when no Apply & Submit shows |
| LRPRATE / 4th-dialog silent; no speed numbers | Nit | Accepted | Read-back covers rates |

## Round 5
Reviewers: egm-design and egm-codebase-details, both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| False "Next did not reach" STOP after only 8 s on a slow save | Major | FIX (code) | Waits up to 30 s for the page to leave or an Apply & Submit to show; sentence says "not confirmed" |
| Next back on dsp_selection at the end passed silently | Major | FIX (code) | Final fuseaction checked; Apply & Submit still showing after 3 presses is a STOP |
| A gonext crash passed the gate | Major | FIX (code) | gonext catches its own errors as STOP; apply_plan treats no `at` line as STOP; test |
| Worst-case figure; rates stop not pinned; re-apply not tested | Nit | FIX | Doc, case-stop test, phase_b test |

## Round 6
Reviewers: egm-design (one Major) and egm-codebase-details (clean), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| A slow Apply & Submit (> ~8 s) was pressed again in flight, then a false STOP | Major | FIX (code + doc) | Waits up to 30 s for a new page or the button gone; never pressed again while its save runs |
| Late Apply & Submit after a slow Next had no window left | Nit | FIX (code) | At least 1.5 s after the page arrived |
| Ending on an error / login / `act_` page passed | Nit | FIX (code) | STOP for `act_` or no fuseaction |
| No-op wait; comment; pre-connect errors wording | Nit | FIX | |
| Logout between selstate and gonext reads as "no Next" | Nit | Accepted | Pressing 完成 again recovers |

## Round 7
Reviewers: egm-design (one Major) and egm-codebase-details (one Major), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Worker missed the new "Apply & Submit did not finish" STOP: generic stop + done mark | Major | FIX (code) | Any `<PLATE> STOP:` except "CP not in catalogue" is "not confirmed"; test reads every STOP text from gonext.mjs and apply_plan.py |
| Back-to-back Thatcham dialogs gave a false 30 s STOP (done check looked for any Apply & Submit) | Major | FIX (code + doc) | Pressed button marked; done when that button is gone/hidden or a new page loaded; another one is the next press |
| Dialog hidden on click while its form posts read as done early | Nit | FIX (code) | Up to 2 s for a navigation to start, then up to 30 s to load |
| Next check passed on an Apply & Submit already showing | Nit | FIX (code) | Buttons showing before Next are marked and do not count |
| URL-unchanged reload then next dialog | Nit | FIX | Same marking fixes it; reuse-in-place risk added to doc |

## Round 8
Reviewers: egm-design (2 Major) and egm-codebase-details (2 Major), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Hidden-dialog wait: 2 s timeout covered the whole navigation (round-7 fix failed) | Major | FIX (code) | Two steps: 2 s for the main frame to navigate, then up to 30 s to load; STOP if it never loads |
| Marked every Apply & Submit before Next, also hidden ones | Major | FIX (code) | Only visible ones are marked |
| tickall.mjs pressed Apply & Submit again in flight; not in the doc | Major | FIX (code + doc) | Same pressed-button tracking; doc section; the 3.5 s / 8 s waits kept on purpose (tab closes next) |
| Non-goal "not touching apply_plan.py" broken; no changed-files list | Major | FIX (doc) | Goal change recorded; files list |
| STOP-text test misread the catch-all | Nit | FIX (test) | Quote-aware extraction; asserts "gonext.mjs failed:" |
| "still showing after 3 presses" after 1 press | Nit | FIX (code) | Real count |
| waitready comment; old "no slower" lines; wording; Apply & Submit ≠ insurer submit | Nit | FIX (doc/comment) | |
| clickOks / networkidle speed claims | Nit | FIX (doc) | Speed note |
| Negative match on `<PLATE> STOP:` | Nit | Accepted | finish.py / manual_prices print `HINGE STOP` / `PRICE STOP`; doc says so |
| safe() claim unverified | Nit | Checked | mrm.py safe() returns the output, never raises |

## Round 9
Reviewers: egm-design (1 Major) and egm-codebase-details (clean, 5 Nits), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| tickall's Apply & Submit time-out was silent; gonext passed it as `data-mrm-old` | Major | FIX (code + doc) | apply_plan turns tickall's `WAIT TIMEOUT Apply & Submit` into a `<PLATE> STOP:` (NO_NEXT, no gonext, no finish.py); test pins it |
| tickall lacked the 2 s + 30 s navigation step | Nit | FIX (code) | Ported |
| Speed goal not reconciled; sandbox gate not recorded | Nit | FIX (doc) | Goal change (speed); sandbox run with a Thatcham dialog is a gate before real cases |
| Ceiling wording; clickOks reason backwards; networkidle list; `at` then STOP; pollUntilNavigated unused | Nit | FIX (doc) | |

## Round 10
Reviewers: egm-design (2 Major) and egm-codebase-details (1 Blocker, 1 Major), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| `framenavigated` fires at commit, not at the POST: hidden-dialog step did not work (round-8 fix failed) | Blocker | FIX (code + doc) | `navWatch` listens for the main frame's navigation request from before the click; `navSettled` waits for it to end and load |
| tickall crash / swallowed error went on to gonext silently | Major | FIX (code) | tickall try/catch → one STOP; apply_plan stops the plate on a tickall STOP or no `at` line |
| No test plan | Major | FIX (tests + doc) | waitready.test.mjs (8 fake-page tests, in CI); test plan section with the sandbox run's checks |
| tickall's other kept waits / OK loop not described | Nit | FIX (doc) | |
| Builder section still open | Nit | FIX (doc) | Closed for batch 1; later batches need a plan |
| waitForResponse not in alternatives | Nit | FIX (doc) | |
| Stale mac_run comment | Nit | FIX | |
| Mac-only `safe()` re-run on "reading 'value'" | Nit | Accepted | Owner's Mac path, outside this design; worker unaffected |

## Round 11
Reviewers: egm-design (4 Major) and egm-codebase-details (2 Major), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| navSettled took a failed / no-new-document navigation as settled | Major | FIX (code + tests) | Old document marked in navWatch; settled only when a new document loaded and the request did not fail; tests for 204, failed, redirect |
| tickall: no Save button was not a STOP | Major | FIX (code) | STOP |
| tickall's Save could pass with a late Thatcham dialog | Major | FIX (code) | apply_plan reads back with selstate: a kind of box found/ticked but none ticked now is a STOP |
| "Press 完成 again" could loop on a cause that repeats | Major | FIX (code + test) | Second "not confirmed" for the same names → hand stop naming the STOP, done mark |
| Re-apply of the saves never tried; fake tests overstated | Major | FIX (doc) | Sandbox: forced re-apply, no doubled rows; test plan says the helpers only |
| Sandbox gate not enforced in code | Major | CONTEST | An env switch would keep the old double-press / silent-crash code as default; the gate is the worker restart's first step (doc) |
| Redirect race; timing comment; XHR/iframe save risk; repeated line; files list | Nit | FIX | |

## Round 12
Reviewers: egm-design (2 Major) and egm-codebase-details (1 Major), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| First "not confirmed" sentence named the wrong save, no reason | Major | FIX (code + tests) | Sentence quotes the STOP line; case-stop rows for a tickall and a gonext STOP |
| Second "not confirmed" did not say the whole estimate is left to the user | Major | FIX (code + doc) | Sentence lists Select Parts ticks + Apply & Submit and manual rows, conditions, misc, paint, qty, comments |
| STOP-text test missed the double-quoted selstate STOP | Major | FIX (test) | Regex reads both quote kinds; asserts the read-back text |
| Worst-case time; "in a row"; read-back limit; files entry; networkidle note; `act_` redirect; twice sentence could read as `ours` | Nit | FIX | Mark removed by any other outcome; "not confirmed twice" in the `hand` pattern; doc |

## Round 13
Reviewers: egm-design (clean, 5 Nits) and egm-codebase-details (1 Major), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| tickall passed an Apply & Submit still showing after its presses; doc called it fail-safe | Major | FIX (code + doc) | STOP "Apply & Submit still showing after N presses", as gonext's cause 5 |
| tickall `at undefined` passes | Nit | Doc | Its end page is not recorded by any RC log, so printed not checked; read-back follows |
| Old "nothing reads that save back"; selstate cost; sandbox must tick all four kinds; plan for the hand fix; flow summary | Nit | FIX (doc) | |
| addparts in OK-loop line; settle near ceiling; mark removal wording | Nit | FIX (doc) | |

## Round 14
Reviewers: egm-design (1 Major) and egm-codebase-details (clean, 4 Nits), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| The twice sentence could lose "press 完成 again" to the 400-character cap | Major | FIX (code + test) | Fix text first, "Cause: <STOP>" last in both sentences; test with a 150-character cause |
| gonext output not logged | Nit | FIX (code) | gonext_<P>.log |
| Read-back example; selstate failure blamed the Save; PR mapping; CP-not-in-catalogue note; mark wording | Nit | FIX (code + doc) | Own STOP "selstate.mjs gave no result" |
| Popup classifier not run on every STOP text | Nit | FIX (test) | Web test reads every STOP text and checks `hand` + retry |
| Stale comments (apply_plan, waitready) | Nit | FIX | |

## Round 15
Reviewers: egm-design (3 Major) and egm-codebase-details (2 Major), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Round-14 web test failed `tsc` (classifyStop needs a step) | Major | FIX (test) | Step passed; `tsc --noEmit` clean |
| Sandbox gate asked for `thatcham 1` that gonext never printed, and a read-back line that is not in apply_<P>.log | Major | FIX (code + doc) | gonext prints `thatcham <n>` per press; gate checks sel_<P>_mine.json and the case log |
| Twice sentence left out labour N/R and misc ticks | Major | FIX (code + doc + tests) | "tick the parts, labour N/R and misc" |
| Heading PRs; "each press" wording | Nit | FIX (doc) | |

## Round 16
Reviewers: egm-design (clean, 3 Nits) and egm-codebase-details (clean, 2 Nits), both ran. **Clean (1st).**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Read-back blamed the Save for a page that did not load | Nit | FIX (code + doc) | No Next / Save button in selstate's read-back is its own STOP |
| "Cause repeats" overstated; batch scope lines out of date; 3.0 s for gap 1000 | Nit | FIX (doc) | |
| Mark clean-up untested | Nit | FIX (test) | Crash in between clears the mark |

## Round 17
Reviewers: egm-design (2 Major) and egm-codebase-details (clean, 2 Nits), both ran. **Not clean** (the clean count restarts).

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| tickall saw a late Thatcham dialog but stopped instead of pressing it | Major | FIX (code + doc) | Second scan after the 8 s wait presses it the same way (at most 3 presses in all); unsourced "11–13 s" figure removed |
| Owner's own runs: Select Parts STOP gave no fix and skipped finish.py silently | Major | FIX (code + doc) | apply_plan prints the fix line under each such STOP when not under the worker |
| "VERIFY" wording for disclabourpar; late-dialog risk not in Risks | Nit | FIX (doc) | |
| CP "found" vs CL/CLR/CM "clicked"; pollUntil timeout-only test | Nit | Accepted | The Limit sentence covers the effect; the flicker test runs out its timeout |

## Round 18
Reviewers: egm-design (clean, 4 Nits) and egm-codebase-details (1 Blocker), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| tickall's in-page press used the script's `pressed` variable: ReferenceError on every Thatcham dialog (round-17 fix failed) | Blocker | FIX (code + test) | One shared in-page `PRESS_AS(n)` in waitready.mjs for gonext and tickall; test runs it from its source text in a separate context |
| tickall unguarded evaluates during a Save reload; gonext end-page deny list | Nit | FIX (doc, Risks) | |
| Doc hard to read cold; speed figures' source | Nit | Accepted | The "Flow of one case" bullet is the short read; the figures are the owner's thread notes |

## Round 19
Reviewers: egm-design (clean, 6 Nits) and egm-codebase-details (clean, 3 Nits), both ran. **Clean (1st).**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Other callers of gonext / tickall | Nit | FIX (code + doc) | add_missing.py reads the STOP / `at` contract and stops the plate with its fix; Callers bullet |
| Logout on the STOP path; `act_` redirect after Next; PR mapping; tickall goal change; 2 s grace in speed note; mac_run comment | Nit | FIX (doc/comment) | |
| Rates check has no hand route if PD never reads 10 | Nit | Accepted | Playbook 05 fixes these rates for every case; no RC shows another value; revisit if the stop is ever seen |
| `thatcham 0` / `next 0` lines | Nit | Accepted | Log noise only |

## Round 20
Reviewers: egm-design (clean, 4 Nits) and egm-codebase-details (1 Major, 2 Nits), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| add_missing.py's fix line leaves out the steps it skips (Next, manual rows, prices, empty PDC fill) | Major | FIX (code + doc) | The line names the ticks, Apply & Submit, Next, each manual row by name, fillprices APPLY and fillempty; Callers bullet |
| gonext's last Apply & Submit check reads a page error as "not showing" | Nit | FIX (code) | An evaluate error there is a STOP, as in tickall |
| extmap_b4.json writer named as naming.py | Nit | FIX (doc) | It is apply_plan.py `_merge_ext` |
| "8 s wait before closing the tab" out of date | Nit | FIX (doc + comment) | It is the wait after the first scan, before the second scan, the checks and the tab close |
| Non-goal "merged only after sandbox" vs gate; owner runs | Nit | FIX (doc) | Non-goal points to the gate; the owner's `~/mrm-bot` is updated from main only after the sandbox run |
| add_missing has no selstate read-back | Nit | FIX (doc) | Said in Callers, with the reason |
| Helpers labour_table / side_guard / manual_prices not checked for `<PLATE> STOP:` | Limitation | Checked | grep: none of them prints that pattern |

## Round 21
Reviewers: egm-design (clean, 3 Nits) and egm-codebase-details (1 Major, 1 Nit), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Playbook 07 tells a hand run of tickall then gonext with no STOP / `at` rule | Major | FIX (playbook + doc) | Playbook 07 line (no gonext after a tickall STOP, re-run apply_plan, then by hand + finish.py); copies synced; Callers and Files changed |
| Owner's fix line leaves out finish.py after a hand fix | Nit | FIX (code + doc) | "then run finish.py for <P>" (the second literal is now an f-string too) |
| `plan_notconfirmed_<P>.txt` stays after the twice → hand stop | Nit | FIX (code + doc) | Removed when the done mark is written |
| `PRESS_AS` may click a wrapping cell | Nit | FIX (doc) | Risks: old matcher, checked by the sandbox run, fails as a STOP |

## Round 22
Reviewers: egm-design (1 Major, 2 Nits) and egm-codebase-details (clean, 4 Nits), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Worker and owner share `~/mrm-bot` node scripts: the sandbox gate as written tests old code or mixes old and new | Major | FIX (code + doc) | Real order in Sandbox gate (pause, install from #251, restart, sandbox, then real cases; roll back on fail); worker `old_select_parts_copies` and apply_plan.py stop on copies without `PRESS_AS` (check stop with the install fix); tests |
| Round-21 mark removal has no test | Nit | FIX (test + doc) | `test_not_confirmed_twice_removes_the_mark` |
| "the next 完成 clears the mark" after a logout overstated | Nit | FIX (doc) | Cleared only when apply_plan.py runs; fail-safe |
| Playbook hand fix assumes final_plan + BATCH_DIR | Nit | FIX (playbook) | Says so; otherwise tickall then gonext again with the same tick.json |
| Files changed lacks playbook copy paths | Nit | FIX (doc) | Three paths listed |
| pollUntilNavigated may be picked up later without the old-document mark | Nit | FIX (doc) | One clause |
| Long sentences at lines 115-124 | Nit | Accepted | Readability settled in round 18 |

## Round 23
Reviewers: egm-design (1 Major, 3 Nits) and egm-codebase-details (3 Majors, 3 Nits), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Gate leaves out the worker's own rules refresh (pull main + FORCE sync.sh before every job) | Major | FIX (doc) | Gate rewritten from rules.py: #251 reaches the worker only through main; stop worker, merge, sandbox-only start, then real cases |
| Rollback of `~/mrm-bot` alone meets a stop whose fix reinstalls the failed code | Major | FIX (doc) | Rollback = revert #251 on main; the refresh moves Python and `~/mrm-bot` back together |
| add_missing.py has no old-copy check | Major | FIX (code + doc) | Shared `mrm.old_select_parts_copies()` called by apply_plan.py and add_missing.py before anything is ticked |
| FORCE=1 replaces any differing live file | Nit | FIX (doc + fix text) | Same as every worker refresh; fix text says `sync.sh diff` / `collect` first |
| STOP-text tests picked up the old-copy line | Nit | FIX (code) | The line now starts `OLD COPIES:`, not `STOP:` |
| Who acts on the worker's old-copy stop | Nit | FIX (code + doc) | It says the rules refresh should have installed them: check sync.sh on the Mac mini, then press 完成 |

## Round 24
Reviewers: egm-design (1 Major, 1 Nit) and egm-codebase-details (2 Majors, 2 Nits), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| The refresh delivers only `tools/` and `~/mrm-bot`; mac_run.py and case-stop.ts come by other paths | Major | FIX (doc) | Gate names three paths: rules refresh, worker install + restart, Vercel deploy; same for rollback |
| Gate can pass on old code (RULES_DIR unset, pull failed) | Major | FIX (doc) | The run counts only when the timeline `Rules: <sha>` shows the merge commit, no "not set" / "pull failed" |
| Two copies of the old-copy list | Nit | FIX (test + doc) | test_mrm_old_copies checks they match |
| Old-copy paths in the scripts untested | Nit | FIX (test) | mrm helper and apply_plan exit 3 tested |

## Round 25
Reviewers: egm-design (1 Major, 2 Nits) and egm-codebase-details (1 Major, 1 Nit), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Rollback has no safe order: a running #251 worker flags the reverted copies; the owner's OLD COPIES fix undoes the revert | Major | FIX (doc) | Rollback in 4 numbered steps (stop worker first, revert + Vercel, worker install + `Rules:` check, owner pulls and ignores OLD COPIES until then); trigger = any failed Test plan check |
| No check that the worker process runs the merge commit | Nit | FIX (doc) | `git -C <worker install> rev-parse HEAD` equals the merge commit |
| Owner's real runs and real queued jobs can use new scripts before the gate passes | Nit | FIX (doc) | Start only when no other Phase B job is queued (one SELECT); after that the new code is the safer default (as round 11) |

## Round 26
Reviewers: egm-design (clean, 3 Nits) and egm-codebase-details (1 Major, 3 Nits), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Queue check cannot be met while the worker is stopped; no query, no action | Major | FIX (doc) | Exact SELECT; 0 → start then queue the sandbox; not 0 → start anyway (new code as the safer default, round 11), Phase A and owner runs included |
| Worker commit "must equal" vs Rules "or later"; install not named | Nit | FIX (doc) | Same commit for both, merge commit or a descendant (`merge-base --is-ancestor`); the Mac mini thread's checkout |
| PR #251 said to hold rounds 6–19 only | Nit | FIX (doc) | Rounds 6–26, all in #251, so a revert removes them together |
| Phase A during the gate | Nit | FIX (doc) | Covered by the same rule; rates check fails safe |
| Sandbox job must run with writes on | Nit | FIX (doc) | Timeline shows apply_plan.py ran, not "TEST:" |
| Hand fix leaves out Save and Next | Nit | FIX (code + playbook + doc) | Worker sentence, owner fix line and playbook 07 name Save, each Apply & Submit and Next |
| Speed stated twice | Nit | Accepted | Readability settled in round 18 |

## Round 27
Reviewers: egm-design (clean, 1 Nit) and egm-codebase-details (1 Blocker, 1 Major, 5 Nits), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| "Refresh before EVERY job" is not what `_HostLock` does | Blocker | FIX (doc) | Pull only when no other script runs or 2 h passed; else "not pulled"; the first job after a start always pulls |
| Sandbox re-run takes the done branch (marks kept) or needs a re-openable status | Major | FIX (doc) | Preparation step: status `waiting_user` / `phase_b`, delete the three marks; "only the final checks" or "TEST:" sends the operator back |
| Queue count misses `running` / `paused` rows | Nit | FIX (doc) | `state IN ('queued','running','paused')` |
| Sandbox case id not exact | Nit | FIX (doc) | Sub-select on `merimen_caseid = '21499064'` |
| Full vs short sha | Nit | FIX (doc) | `rev-parse --short=12` |
| How to turn test mode off | Nit | FIX (doc) | `MERIMEN_DRYRUN` not on, `MERIMEN_CREATE_ONLY_CASE` unset or the sandbox id |
| add_missing hand fix leaves out Save | Nit | FIX (code + doc) | "press Save and each Apply & Submit" |

## Round 28
Reviewers: egm-design (1 Major, 2 Nits) and egm-codebase-details (2 Blockers, 2 Majors, 5 Nits), both ran. **Not clean.**

The gate procedure kept drawing findings piece by piece, so it is now one numbered "Sandbox runbook" (11 steps) that replaces the order in the gate bullet and the sandbox Test plan bullet.

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| "Same commit either way" is false on a "not pulled" job | Blocker | FIX (doc + rules.py docstring) | Same commit only on a pulled job; a "not pulled" job uses what `~/mrm-bot` holds |
| `plan_notconfirmed` does not outlive the purge | Blocker | FIX (doc) | Runbook step 4 names which marks outlive it |
| Preparation cannot give a first apply (kept plan, boxes already ticked) | Major | FIX (doc) | Step 4: untick and Save in Merimen, clear estimate items, delete plan_made + final_plan too |
| Second 完成 / forced re-apply queue nothing on a done case | Major | FIX (doc) | Steps 9-10 re-open first (exact UPDATE, owner OK), name the expected timeline line |
| Test-mode wording; TEST fix points to the wrong step | Nit | FIX (doc) | `<ID>` is the full cases.id; TEST → step 3 settings |
| Sub-select fragile | Nit | FIX (doc) | `NOT IN` |
| Default batch folder | Nit | FIX (doc) | `~/mrm-bot/worker_batches` |
| Stale "before every job" in rules.py and the worker's stop | Nit | FIX (code) | Docstring; stop names RULES_DIR too |
| `running` rows requeue only after the lease | Nit | FIX (doc) | Step 5 |
| Source named as rules.py | Nit | FIX (doc) | `mac_phase._HostLock` for when, `rules.refresh` for what |

## Round 29
Reviewers: egm-design (clean, 4 Nits) and egm-codebase-details (2 Majors, 8 Nits), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| 完成 cannot queue a Phase B while `photos_done_at` is set | Major | FIX (doc) | Steps 6, 9, 10: press 取消完成 then 完成 |
| Pass depends on what the planner picks; no Thatcham part forces a rollback | Major | FIX (doc) | Step 8: inconclusive → prepare again with a Thatcham-drawing photo (playbook 07) and a misc item, no rollback; rollback only on a real failure |
| `plan_unloaded` kept too | Nit | FIX (doc) | Step 4 deletes it |
| Rows can only go to qty 0 | Nit | FIX (doc) | Step 4 uses delrow (qty 0); step 10 checks qty |
| `WORKER_MAC_SCRIPTS=on` missing | Nit | FIX (doc) | Step 3; step 7 names the fix |
| "Or let it finish" reads as an alternative | Nit | FIX (doc) | Stop the process before the merge |
| Step 7 no action on sha mismatch; proof line | Nit | FIX (doc) | Update + restart; the `tick ['ticked …']` line |
| Deleted duplicate case | Nit | FIX (doc) | `deleted_at IS NULL` |
| Files changed lacks rules.py | Nit | FIX (doc) | Listed |
| Old-copy stop wording | Nit | FIX (doc) | Matches the code |
| Non-goal says the run must pass before real cases | Nit | FIX (doc) | Matches step 5 |
| "exits 3 before anything runs" | Nit | FIX (doc) | "before anything is ticked" |

## Round 30
Reviewers: egm-design (2 Majors, 2 Nits) and egm-codebase-details (1 Blocker, 2 Majors, 2 Nits), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Website locks 完成 / 取消完成 / names while a checks job exists (also `done`) | Blocker | FIX (doc) | "Re-open" = wait for `done`, cancel the case's checks jobs, set `waiting_user` (owner OK) |
| qty-0 rows are skipped by addparts: manual rows not tested on the first apply | Major (x2) | FIX (doc) | Step 4 says so; step 8 checks qty > 0 for plan CP parts and Thatcham items in rows_<P>_now.json |
| Worker's old-copy stop says "press 完成 again", which queues nothing | Major | FIX (code + doc) | "press 取消完成 and 完成 again" |
| Post-rollback state not chosen | Major | FIX (doc) | Accepted risk: #244 / #250 as before this review, until a fixed PR passes the runbook |
| Step 7 proof line can drop off the timeline | Nit | FIX (doc) | apply_<P>.log `ticked` line |
| delrow call not given | Nit | FIX (doc) | Command and where the descriptions come from |
| finish.py may hide a doubled Door Rear | Nit | FIX (doc) | A new Door Rear delete on the re-apply counts as doubled |

## Round 31
Reviewers: egm-design (2 Majors, 1 Nit) and egm-codebase-details (3 Majors, 2 Nits), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Step 8's Thatcham qty check fails on the Door Rear that finish.py zeroes | Major (x2) | FIX (doc) | CP parts by qty (cat_<P>.json for descriptions); Thatcham by `thatcham <n>` + Select Parts; finish.py-zeroed rows exempt |
| Re-open waits for `done`, which a stopped case never reaches; "a STOP" undefined | Major (x2) | FIX (doc) | Re-open also when stopped with no checks job (取消完成 then 完成); failure defined; other stops fixed and rerun, no rollback |
| "Not confirmed" sentences say "press 完成 again", which queues nothing | Major / Nit | FIX (code + tests + doc) | "press Try again" (retryStopped re-queues the same Phase B job); hand pattern and test rows |
| Door Rear note points at the wrong log; condition cannot fire | Nit | FIX (doc) | `<batch>/logs/*_B_apply_plan.py.log`, count entries vs step 8 |
| Two round ranges for #251 | Nit | FIX (doc) | Rounds 6–31 in both places |

## Round 32
Reviewers: egm-design (1 Major, 3 Nits) and egm-codebase-details (3 Majors, 4 Nits), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Steps 8 / 10 read a log the purge deletes; finish.py truncates delrow's list | Major (x2) | FIX (doc) | Count Door Rear rows, any qty, in state/rows_<P>_now.json (not purged), recorded at step 8 |
| Risks still say "pressing 完成 again recovers" | Major / Nit | FIX (doc) | Try again; also "next 完成" wording at two places |
| Stopped-case re-open misses `done` checks jobs | Major | FIX (doc) | Same state set as CHECKS_QUEUED; else the UPDATE first |
| gonext.mjs comment says 完成 again | Nit | FIX (comment) | Try again |
| Try again limit | Nit | FIX (doc) | 4 per case per hour |
| Failure definition includes "CP not in catalogue" | Nit | FIX (doc) | Excluded |
| Older sentences say "完成 again" | Nit | FIX (doc) | Step 11: press Try again (or 取消完成 then 完成) |

## Round 33
Reviewers: egm-design (clean, 2 Nits) and egm-codebase-details (2 Majors, 3 Nits), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Crash / exit code of apply_plan.py not a failure; reruns unlimited | Major | FIX (doc) | Added to the failure list; a non-failure stop that repeats goes to the owner |
| "addparts skips a qty-0 row" not backed by the code (saved manual rows may lose their input) | Major | FIX (doc) | Stated as an open question older than #251; recorded at steps 8 / 10, not a failure of this batch; Risks text corrected |
| rows file can be `[]` | Nit | FIX (doc) | Count only from a non-empty file with `FULL CHECK <P>: ran` |
| "Door Rear rows" match rule | Nit | FIX (doc) | Field 4, `^Door Rear (LH|RH)\b` |
| Try again cap during the runbook | Nit | FIX (doc) | Then 取消完成 then 完成 |
| Constraints say one Chrome profile; delrow call ignores the worker port | Nit | FIX (doc) | Worker may have its own port; delrow with its CDP and session file |
| Plan CP part left ticked by step 4 | Nit | FIX (doc) | Checked by its tick, like Thatcham items |

## Round 34
Reviewers: egm-design (clean, 3 Nits) and egm-codebase-details (clean, 4 Nits), both ran. **Clean (1st).**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| "Sandbox is the first job" overstated (lines 32, 170) | Nit | FIX (doc) | Queued right after the restart; real jobs may run first (step 5) |
| delrow descriptions: which field; check the deleted list | Nit | FIX (doc) | Index 4 (full name); `deleted rows` must name every row |
| Inconclusive rule names no log | Nit | FIX (doc) | apply_<P>.log and gonext_<P>.log |
| "field 4" ambiguous | Nit | FIX (doc) | index 4, 0-based |
| Hand delrow skips sync_session; per-account file name | Nit | FIX (doc) | Run mrm.py first; the account's file + `_<port>` |
| Constraints cite only mrm.py | Nit | FIX (doc) | mac_run.py for the port, mrm.py for the file |

## Round 35
Reviewers: egm-design (clean, 3 Nits) and egm-codebase-details (1 Major, 5 Nits), both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Step 8: a press only in gonext is neither pass nor inconclusive; inconclusive loop has no end | Major | FIX (doc) | Pass needs a press in either log (the other path covered by fake-page tests); after 2 inconclusive runs the owner decides |
| Session file name reads as `session_base.txt_9322.txt` | Nit (x2) | FIX (doc) | `session_base_9322.txt` form, in Constraints and step 4 |
| Repeated text in Constraints | Nit | FIX (doc) | One mention |
| FORCE=1 keeps `.bak` | Nit | FIX (doc) | Said |
| mrm.py path | Nit | FIX (doc) | `$RULES_DIR/tools/batch/mrm.py` |
| Round range | Nit | FIX (doc) | 6–32 |
| CP label to row match | Nit | FIX (doc) | Strip as apply_plan `nm`, compare with index 4 |
| Step 9 "nothing changes" | Nit | FIX (doc) | No row added, no qty raised; finish.py fixes may run |

## Round 36

Reviewers: egm-design (clean, no findings), egm-codebase-details (not clean). Round not clean.

| Id | Sev | Finding | Resolution |
|---|---|---|---|
| codebase-36-1 | 🔴 | Step 8 said a press in only one log passes because the other script's press path is "covered by the fake-page tests"; waitready.test.mjs covers only the shared helpers | PROPOSE FIX, applied: pass needs a press in each log; a press in only one log is inconclusive; after 2 such runs the owner decides whether the untested path is an accepted risk |
| codebase-36-2 | 🟡 | Steps 8 and 11 checked "CP, CL, CLR, CM in the plan" and "every plan CP part": final_plan uses N/R, and apply_plan changes the plan (pair rule, side guard, labour table) | PROPOSE FIX, applied: read kinds and CP parts from `~/mrm-bot/s2/apply_<P>.json` (written after those changes, as mac_run already does for CP); mapping `CP`→CP, `N`→CL, `R`→CLR, `CM`→CM against sel_<P>_mine.json; a side-guard-removed part is not expected |

## Round 37

Reviewers: egm-design (clean, no findings), egm-codebase-details (clean, no findings). Round clean (1st in a row after round 36's fixes).

## Round 38

Reviewers: egm-design (clean, 2 nits), egm-codebase-details (clean, 1 nit). Round clean (2nd in a row): **converged**.

| Id | Sev | Finding | Resolution |
|---|---|---|---|
| codebase-38-1 | 🟢 | OK-loop goal change says "VERIFY line"; disclabourpar prints PD / SP / L | Fixed |
| design-38-1 | 🟢 | Step 5 lets real jobs run on #251 but step 11 does not say what their failures mean | Fixed: a step-11 failure on a real job in that window also means rollback |
| design-38-2 | 🟢 | Is selstate's `btns` older than #251? | Fixed: yes (main since #191); noted at the read-back |
