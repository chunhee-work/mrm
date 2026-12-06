# egm-review-loop report (PR 260, design.md)

## Round 1 (rev 6 -> rev 7): not clean
Reviewers: design critic (feature-spec, lines 1-424), implementation readiness and codebase details (lines 425-end). All ran.

Fixed (code + doc):
- applyall continued to Next / details after a failed Select Parts check -> throws `selfail` before Next and after Next.
- `not_deleted` vs delrow mismatch (false NOT DELETED) -> exact-first per name, decided on the rows before the delete; test.
- NOT DELETED unreadable suffix classified "ours" on the web -> "(rows unreadable after the delete)"; three case-stop pins.
- Thatcham deletes not on the timeline -> `<P> THATCHAM DELETED (no photo): [...]`; parse test.
- Finish-only run deleted hand-added rows -> `FINISH_ONLY=1` from mac_run skips Thatcham deletes.
- Planned windscreen deleted by name test -> planned CP labels (cat_<P>.json) are kept; only-view-photo names delete nothing.
- Re-tick clicked labour again -> CP/CM-only retry file (apply_plan) and subset tick (applyall); test checks the file.
- checkall wrote failed/empty reads -> finish's read rule, no empty write, `ROWS NOT READ`.
- finish: corrupt fresh file -> page read; no extra rows read when nothing changed.
- Start lock link -> waits one full gap with a warning; test.
- Doc: browser tests skipped in CI + local no-skip gate; ROWS_STATE on default path; RULES_DIR rollout order; gate run
  command/env, STAGE=all run, worker kept stopped; contract scope vs worker Python page opens; fake Merimen coverage;
  four parts; Clean-means vs FORCE_FAIL; Phase-B-only count; slicing wording; delrow twin rule; RESULT fields; `=<full>` keys;
  _selcheck retries; done-when test list.

Settled (recorded, not re-opened):
- LABOUR NOT TICKED stays a timeline line, no flag (Alternatives row; owner stop rule).
- Worker Python page opens (login/relogin/keepalive) outside the start lock: unchanged from before, accepted risk.
- Reuse layer has no unit tests; covered by the gate run (APPLYALL off by default).
- applyall copies page code from rows.mjs / estfill.mjs: accepted while APPLYALL is off.
- Start-lock throughput cost: the owner's decision (DECISIONS.md).
- Fake Merimen does not model Thatcham dialog / paint popup / logout: documented.
- `_tick_readback` test helper slices apply_plan source: accepted (documented in the test docstring).

Local runs after the fixes: worker suite 1265 passed / 82 skipped; browser files with Chromium 20 passed (only the
FAKE_MERIMEN_SLOW case skipped); cdp, waitready, sync-playbook --check and case-stop tests pass.

## Round 2 (rev 7 -> rev 8): not clean
Reviewers: design critic, implementation readiness, codebase details. All ran. 1 Blocker + Majors.

Fixed:
- checkall flagged a planned windscreen/door (no `keep`) -> `side_guard.cp_labels(H, P)` shared by finish and checkall; hint
  text "delete it in Merimen, or add a photo of it".
- keep read from final_plan -> from `s2/apply_<P>.json` (what was ticked), else final_plan; test.
- finish-only skip of Thatcham deletes (rev 7) reversed: the hand fix itself Saves Select Parts, so Thatcham rows come back and
  checkall stopped the case every Try again. One rule on every finish run; Alternatives row records it. Owner runs consistent.
- applyall deletes now use delrow's exact-first rule.
- planned CM not on Select Parts -> stop (tick_readback + applyall); N/R absent stays a line (Alternatives row).
- det-stage fallback: contested with evidence (same as the existing re-apply over a filled estimate) + `APPLYALL_FORCE_FAIL=det`
  and gate run 5.
- gate run: clean-state runs, applyall first on a clean case, input files listed, RULES_DIR order, TC0607, logout note.
- missing selcheck.mjs / applyall.mjs -> existing check stop (both preflights); tests.
- finish's last loop wrote [] -> `save_rows`; rows-file rules moved into side_guard (`parse_rows`/`load_rows`/`save_rows`/
  `delete_left`) with named tests; DIRTY moved to Item 3b; fresh() rejects a corrupt rows file.
- THATCHAM DELETED printed after the check, only rows that are gone; logged-out total is a `why`; view-photo test fixed;
  old-chain slow test expectation fixed (labour-only miss does not re-tick).
- Nits: two details Saves, regulator replaces whole comment + NOT SET not a stop (documented), §6 step 5 wording, start count,
  refresh() description, PROMPT cite, header comment, Item 6 test names, _apply_clean note, web check status.

Local after fixes: worker suite 1269 passed / 82 skipped; browser files with Chromium incl. FAKE_MERIMEN_SLOW: 25 passed.

## Round 3 (rev 8 -> rev 9): not clean
Reviewers: design critic, implementation readiness, codebase details. All ran. 2 Blockers (same B1 from two reviewers) + Majors.

Fixed:
- B1 hand-tick loop (a misc not on Select Parts, or a box Merimen always takes off, never clears by Try again): the same names a
  second time get the "twice in a row" hand fix + done mark (`plan_handtick_<P>.txt`); the first sentence names the misc case;
  test of the second time. (Round 2's CM-gone stop kept; the loop it opened is closed here.)
- B2 rollout setup.sh without HOME (would overwrite the owner's ~/mrm-bot): `HOME=~/apc-worker/home` (+ RULES_DIR), with a file check.
- Select Parts failure after a Save: no fallback Saves any more. applyall stops at once on Apply & Submit still showing, sets
  `RESULT.stop` (parts-not-ticked line or "applyall Select Parts not confirmed"), apply_plan nostops. `APPLYALL_FORCE_FAIL=sel`
  + gate run 7. Alternatives row.
- Gate run: exact hinge / QPO / photo choice so the hinge rule and the Thatcham deletes both run; logout recovery; 9322 Chrome
  must be up; HINGE CMT + one RESULT per log in "Clean means".
- Start-lock fallback now a per-user home-folder lock (pwd), not a bare sleep; another user's lock file is not used; test.
- fresh_<P>.json drops `(readonly)` empty conditions.
- Goal names the finish/checkall `one()` wiring exception honestly (rules unit-tested in side_guard; gate run 3).
- Playbook 07 stale worker-only delete bullet replaced; read-back line says part / misc / misc not on page; 08 fallback wording.
- Nits: apply_plan `_rows`/end write and fillprices use parse_rows/load_rows/save_rows; fresh() uses load_rows; pins use the
  exact STOP text; manual rows in `keep`; flock wording; READ_ONLY order note; sel_mine mention; manifest path; finish read
  timing wording; gate-order sentence.

Contested:
- "safe() re-runs applyall on the owner path": applyall runs through `run()`, never `safe()` (apply_plan `_applyall_run`). Doc says so.

## Round 4 (rev 9 -> rev 10): not clean
Reviewers: design critic, implementation readiness, codebase details. All ran. Blocker + Majors.

Fixed:
- Round 3's contest was wrong: apply_plan's own `run` helper wraps `safe()`. applyall now goes through `mrm.run` directly.
- CM / CP not on Select Parts is no Try-again stop any more (Try again cannot add it): `_apply_clean` fails the landing on the
  `planned but not on the page` line holding a CP / CM, on both paths -> "did not fully land" (hand fix, final checks). Test.
- applyall: an exception after the Select Parts Save and before Next is confirmed is a stop (no fallback that presses Apply &
  Submit again); `selSaved` / `nextOk`; a gone CM is no longer in the re-tick list.
- checkall: `(readonly)` rows out of EMPTY COND; 900 s boundary `>=` like finish.py.
- delrow exact-first browser test (exact "Door Striker" next to its bracketed twin); applyall delete with a bracketed twin in
  the fake-Merimen test.
- First hand-tick sentence adds "press Save and each Apply & Submit"; pins updated. Playbook 07: THATCHAM DELETED line is the report.
- Doc: mrm.run, return values, ht mark = photo-names hash, checkall closure, labour re-click after a hand tick accepted (one
  click per line, reported again), `readback_lines` / step 3 / step 4 wording.

## Round 5 (rev 10 -> rev 11): not clean
Reviewers: design critic, implementation readiness, codebase details. All ran. 2 Majors (doc only; code matched), Nits.

Fixed:
- §7 `ok` list still listed "planned CP / CM not on Select Parts" as a stop: removed (it is the printed line + `_apply_clean`).
- Item 6 now lists the `_apply_clean` gone-line change and its test.
- Nits: test lists complete (delrow exact-first, applyall delete twin); verification record rev 10; stop order (Apply & Submit
  showing wins) and `APPLYALL_FORCE_FAIL=1` documented; ht mark reset by a put-back run documented (same as nn_mark, accepted);
  gate run names `N Front Pillar Outer LH`; the "(a misc not on Select Parts ...)" advice removed from the stop text and the
  worker sentence (that case is never this stop); applyall: a Select Parts page that does not load after the Save is a `why`,
  not "everything not on the page".

Settled (added): ht mark reset by a put-back run (accepted, like nn_mark).

## Round 6 (rev 11 -> rev 12): not clean
Reviewers: design critic, implementation readiness, codebase details. All ran. 1 Major (design critic), Nits; the two plan
reviewers found no Blocker / Major.

Fixed:
- Major: playbook 07 still said a planned misc not on Select Parts is a Try-again STOP; now: a box on the page still off = the
  hand-tick STOP; a planned part / misc not on Select Parts = "did not fully land", added by hand, final checks only. §8 says so.
- The worker's first-time sentence still had "(a misc that is not on Select Parts ...)" (split string missed in round 5): removed;
  now equals the pinned sentence. Stray comma in §6 quote fixed.
- Nits: Goals list the fallback and `stop` path as gate-run covered; `names_for` photoplan.json fallback; gate-run env order
  (BATCH_DIR before HOME, `$HOME` paths); run 7 STOP line is a prefix check; HINGE CMT only in runs 1, 3-6; README changes named;
  applyall read-back guards `childNodes[0]` in two more spots; verification record rev 12 (1272 passed / 82 skipped).

## Round 7 (rev 12 -> rev 13): not clean
Reviewers: design critic, implementation readiness, codebase details. All ran. 2 Majors (doc only), Nits.

Fixed:
- Major: Rollout mitigation "restart before the rules-repo push" was wrong (new preflight would stop every case without
  selcheck.mjs in the rules checkout): only "keep the worker stopped until both are updated"; step 2's file check moved after the
  RULES_DIR install.
- Major: Item 8 still told the playbook to call a planned misc not on Select Parts a STOP: reworded to the §8 / playbook rule.
- Nits: Goals CI-skip list has the delrow twin test; cp_labels manual rows are pre-guard (keep only); Item 6 clauses that need
  Item 7 moved to Item 7; Item 7 lists the `one()` applyall call and FRESH to finish; applyall sets `selSaved` before the Save
  click; case-stop pin carries the full STOP text; phase_b: a `ticked 0|0|0|0` with a "planned but not on the page" line is not
  the "page did not load" retry (test).

## Round 8 (rev 13 -> rev 14): not clean
2 Majors: Thatcham N labour for deleted rows stays (documented + timeline line asks to untick; owner later rejected hand steps,
see rework); APPLYALL=1 applyall.mjs (missing) check untested (tests added, `_old` drops APPLYALL). Nits fixed: §8 wording,
run 7 line, gate-run paths / 9322 session, fillprices item placement, no-RESULT fallback accepted, mark-reset wording.

Loop paused 2026-12-06 13:05 MYT: owner rejected the 25-min queue and every hand step in Merimen ("all automated"). Rework
(per-account start lock, automatic fallbacks instead of hand steps) comes before the next round.

## Round 9 (rev 15, the "all automatic" rework, commit 311e74c): not clean
Reviewers: design critic (1-659), implementation readiness + codebase details (660-end). All ran. 1 Blocker, Majors, Nits.

Fixed (rev 16, commit 3bc5bcd):
- Blocker: auto manual rows were named after the catalogue code (`LT0095 [All] ...` -> "LT0095"): name now from `side_guard.label`
  then the bracket cut; tests with prefixed labels; a part with no catalogue name is an `AUTO MANUAL ROW NOT ADDED` line.
- Major: misc turned into part rows (made-up group, stripped name, no misc price): a misc is never a manual row any more
  (playbook 08 "only lines Merimen lists"); `MISC NOT TICKED` line; playbook 07 tyre line points to the ADD? final check.
- Major: MANUAL_PRICES off left auto rows with no price silently: a PRICE STOP line per auto row.
- Major: old chain stopped on "all CPs off" while applyall made manual rows: one lost-Save rule (nothing ticked at all).
- Major: double-billing risk and auto rows on the default path added to Risks; gate run gets a CP not on the page.
- Major: lock keyed on the MRM_ACCOUNT label: stated (one label per login), Risks row, Alternatives row.
- Doc: §1 contract per account; Alternatives rows (machine-wide lock rejected by the owner, misc row, auto rows vs hand tick,
  untick, delete retry, lost-Save rule); §7 always two stages, RESULT fields, ok list; gate run 4 relabelled; Item 1 fallback
  name; Item 3 retry condition; Item 6 / 7 text; `_tickall` tuple; helper slice order; dead `_apply_clean` branch kept and
  labelled as an old-copy guard.
- Nits: untick read-back unreadable = STOP (both paths); automan kept across the det-stage fallback (`P['_auto']`); stale
  applyall comments.

Local runs: worker suite 1280 passed / 82 skipped; browser files with Chromium + FAKE_MERIMEN_SLOW 34 passed; cdp, waitready,
case-stop pass; sync-playbook --check OK.

## Round 10 (rev 16): not clean
Reviewers: design critic, implementation readiness, codebase details. All ran. 1 Blocker, Majors, Nits.

Fixed (rev 17), together with the owner's 14:40 rule ("never stop at a step ... try for 1 time only, if can't then just pass"):
- Blocker: NOT DELETED was still a hand stop: now a note on the ready event (§9).
- Major: the remaining Step 2 hand-step sentences (Try again, not confirmed twice, did not fully land, final checks): §9 put the
  job back once by itself, then pass with notes; finish.py runs on the pass; PRICE / HINGE STOP stay (money).
- Major: automan written only with auto rows: now also with gone CPs (landing count).
- Major: applyall lost-Save rule counted parts not on the page: counts only boxes on the page, like the old chain.
- Major: a part billed twice on a re-apply: `prev_auto` keeps the earlier auto rows and does not tick those parts again (plan hash).
- Major: gate catalogue entry with a made-up group: a real group with a part number that does not exist.
- Major: rows added after a priced det stage were not priced: `_priced` reset.
- Nits: lost-Save rule after the untick Save (both paths); applyall re-tick Save checked; label with no code keeps its first word;
  revision list; file list / test names.

Local runs: worker suite 1285 passed / 82 skipped; browser files with Chromium + FAKE_MERIMEN_SLOW 38 passed; case-stop,
waitready, sync-playbook --check pass.

## Round 11 (rev 17): not clean
Reviewers: design critic, implementation readiness, codebase details. All ran. 0 Blockers, Majors, Nits.

Fixed (rev 18):
- Major: final checks skipped when a soft line was there (now read whenever the run went through; all become notes).
- Major: notes lost on a put-back / hard stop (plan_notes_<P>.json per names, NOTE timeline lines, notes after a stop sentence).
- Major: CP not in catalogue wrote the done mark (no longer).
- Major: applyall fallback re-ticked auto-row parts (taken out of apply_<P>.json first); cp_labels keeps auto rows.
- Major: gate label "GATE" lost its name (GT001 code); automan removed between gate runs; run 2 expectation.
- Major: NOT DELETED still called a stop in §8 / playbook 07 line 196 (note).
- Major: §9.5 list incomplete / exit code claim wrong (full list).
- Nits: put-back wording for an unloaded page; mark semantics; EVENT_MAX cut; "only STOPs left"; labour_to_untick naming;
  CLAUDE.md Stops row; build order Item 9; case-stop pins kept on purpose; pass finish.py settle risk; price_manual wording;
  skipped parts not in automan items; THATCHAM LABOUR STILL TICKED / MISC NOT TICKED / NOT ADDED are notes; soft lines in words;
  FINISH=0 never fails a put-back.

Local runs: worker suite 1290 passed / 82 skipped; browser files (Chromium, FAKE_MERIMEN_SLOW) pass; case-stop, sync-playbook pass.

## Round 12 (rev 18): not clean
Reviewers: design critic, implementation readiness, codebase details. All ran. 0 Blockers, 6 Majors, many Nits.

Fixed (rev 19):
- Major: notes after a stop sentence could change the website's stop kind (case-stop.ts reads the words): notes no longer go on
  a stop event (timeline + next ready event).
- Major: finish-derived notes came back on every clean finish-only run and never cleared: only apply-stage notes
  (`mac_run._APPLY_NOTE`) carry over.
- Major: a part whose manual copy the plan has was dropped silently when its CP did not stick: printed `AUTO MANUAL ROW NOT ADDED
  (the plan already has a manual copy row ...)`, not an auto-row item.
- Major: Thatcham untick against playbook 07's "untick does not stick": cited; `UNTICK_THATCHAM` switch; an untick Save not
  confirmed with the ticks still there is a note; gate rule turns it off if it never sticks.
- Major: "two accounts at once" gate step had no safe command: read-only `mrm.py` login check per account, env and pass rule.
- Nits: CP not in catalogue wording (finish.py still runs); not-confirmed mark wording; cp_labels checks the plan file hash;
  untick run with nothing to untick saves nothing; test placement and tickall.mjs in the file list; CLAUDE.md Stops row and
  playbook 07 stop list complete; finish.py failure names its cause; parse's script-name precedence; again + hard stop is not
  put back; prev_auto hash includes the photo names; plan_notes kept after done; redundant condition; lost-Save wording;
  RESULT-line claim; §4 rationale; Alternatives pointers to web/DECISIONS.md.
- Also (owner's screenshot): setup.sh lists the owner's own non-repo scripts with Mac paths as a NOTE, not a FIX.

Local runs: worker suite 1299 passed / 82 skipped; browser files (Chromium, FAKE_MERIMEN_SLOW) 44 passed; case-stop,
sync-playbook --check pass.

## Round 13 (rev 19): not clean
Reviewers: design critic, implementation readiness, codebase details. All ran. 0 Blockers, 2 Majors (one raised by all three).

Fixed (rev 20):
- Major: a not-confirmed run with a PRICE / HINGE STOP fell into "did not fully land" and wrote the done mark, so Try again ran
  only finish.py: own branch now (no done mark, no note); test asserts it.
- Major: untick Save not confirmed was a note on the old chain (gonext then Saved again, against PR 251) but a stop on applyall:
  a STOP on both paths; Alternatives, Risks, playbook 07 and DECISIONS updated.
- Nits: two parts of one name are not a "manual copy"; `_hash` takes the names sorted; NOT DELETED wording when the rows were
  unreadable; a cause with hand words in "finish.py ended with code" stated.

Local runs: worker suite 1300 passed / 82 skipped; sync-playbook --check passes.

## Round 14 (rev 20): not clean
Reviewers: design critic, implementation readiness, codebase details. All ran. 0 Blockers; 1 Major (design critic); the other
two reviewers found no Blocker or Major.

Fixed (rev 21):
- Major: with `UNTICK_THATCHAM` off nothing told the person about Thatcham's leftover N labour (checkall's DOOR? reads part rows):
  both paths print `THATCHAM LABOUR STILL TICKED (untick off)`, a note; test added.
- Nits: second-time not-confirmed + money stop (pass wins, stated); unloaded branch not taken with a money stop; empty UNTICKED
  line not printed; gate run 7 fix line exempt; two-account check "normally" opens no page; Alternatives pointer; Item 3 adds
  `MacRun.notes`; garbled sentence; "no new stop sentence" corrected; verification refreshed.
- Not fixed (recorded): the §9 requeue counting against the job's try budget (pipeline code out of scope; a person's Try again
  then is the second time, which passes, matching "try for 1 time only"); applyall's unchecked untick Save button (nothing saved,
  STILL TICKED note); NOT ADDED may show twice after a det fallback; guard()-dropped manual rows in the landing check (older).

Local runs: worker suite 1301 passed / 82 skipped; browser tick_check / thatcham / saved rows 43 passed; sync-playbook passes.

## Round 15 (rev 21): not clean
Reviewers: design critic (3 Majors), implementation readiness (1 Major), codebase details (Nits only). All ran.

Fixed (rev 22):
- Major: Save / Next buttons but no part box (n = 0) turned every planned part into a manual row: a "Select Parts did not load"
  STOP on both read-backs (as applyall).
- Major: `CP not in catalogue` repeated on every Try again (the same plan): the plan is dropped and made again, the first time
  by itself (`plan_cpcat_<P>`).
- Major: auto rows named against playbook 07 ("Quarter Liner", never "Quarter Panel Liner"): `_playbook_name`.
- Major: parts the untick Save dropped were never checked: both paths make them manual rows.
- Nits: unloaded mark not written with a money stop; AUTO MANUAL ROWS is a note; notes de-duplicated; empty UNTICKED line on
  applyall; FORCE_FAIL=1 moved; untick label forms stated; stale comments.
- Not fixed (recorded): new-stop pin for "finish.py ended with code" (settled); Item 6 mentions applyall bullets built in Item 7;
  duplicate listings; first-tick-line-only landing count in a slow-page case; STILL TICKED wording when the untick found no box.

Local runs: worker suite 1306 passed / 82 skipped; browser files with Chromium + FAKE_MERIMEN_SLOW 49 passed; sync-playbook passes.

## Round 16 (rev 22): not clean
Reviewers: design critic (2 Majors), implementation readiness (1 Major), codebase details (1 Major, same as IR). All ran.

Fixed (rev 23):
- Major: the CP-not-in-catalogue re-plan got the same head-start plan back: `headstart_snap_<P>.json` is removed too, so a full
  plan is made.
- Major: prev_auto's line on a re-run was not a note: now `AUTO MANUAL ROWS (of the earlier run, ...)`.
- Major: a re-tick before the lost-Save check hid a lost first Save: the rule runs on the first read-back too (both paths).
- Nits: requeue event names its cause (`again_why`); qty / cmt looked up before the rename; marks kept after done; note lists;
  gate-run rule for an unconfirmed untick Save; untick-dropped labour / misc not reported (accepted).
- Not fixed (recorded): unloaded + money stop falls to "did not fully land" (near unreachable).

Local runs: worker suite 1309 passed / 82 skipped; browser files with Chromium + FAKE_MERIMEN_SLOW 50 passed; case-stop passes.

## Round 17 (rev 23): CLEAN (first of two)
Reviewers: design critic, implementation readiness, codebase details. All ran; no Blocker, no Major.

Nits fixed (rev 24):
- The re-tick runs only on a loaded Select Parts (buttons and a part box), so a page with no part box is a STOP with no extra
  Save (apply_plan and applyall); test `test_no_retick_save_on_a_page_with_no_part_box`.
- Gate run 2 quotes the exact `AUTO MANUAL ROWS (of the earlier run, kept, not ticked again)` text.
- Constraints and CLAUDE.md: "same instant" is per Merimen account.
- DECISIONS: CP not in catalogue is re-planned once by itself.
- `plan_cpcat_<P>` is never cleared (stated); Item 6 tests name their files; bullet order.
- Not fixed (recorded): the landing count reads only the first tickall line (a re-tick that ticks the rest still reads as not
  landed; tickall waits for the page, so near unreachable).

## Round 18 (rev 24): not clean (one Major)
Reviewers: design critic (1 Major), implementation readiness (Nits), codebase details (Nits). All ran.

Fixed (rev 25):
- Major: the gate run's made-up test part "Gate Test Bracket" has no reference price, so manual_prices gives it a PRICE STOP in
  every run and "Clean means" could never pass. Now the test part must be a real part name with a reference price for the car,
  checked with `price_lookup.py ref` before run 1 (the plan's own manual row too); §6 step 5 says an unpriced auto row is a
  PRICE STOP, not a note.
- Nits: the two-account gate step checks the start lock only (stated in the design and DECISIONS); a missing `n` counts as
  loaded for both first-read guards; the `n` = 0 STOP covers a misc-only plan (test added); §9.1 trigger wording; §9.5 money-stop
  exception; verification counts.
- Not fixed (recorded): Item 3 / Item 9 in-between build state (one PR, never shipped apart); applyall.mjs header comment.

Local runs: worker suite 1311 passed / 82 skipped.

## Round 19 (rev 25): not clean (three Majors)
Reviewers: design critic (2 Majors), codebase details (1 Major), implementation readiness (Nits). All ran.

Fixed (rev 26):
- Major: the n = 0 STOP after the untick Save still looked only at CPs: now CPs or misc, as the first read-back (test added).
- Major: a `price_lookup.py ref` hit (OTHER TIER) is no proof the test part gets a price: the gate now runs a dry
  `manual_prices.price_row` and needs `'stop': None`.
- Major: that check must read the same price data as the runs: run from the step-2 checkout with the gate's HOME.
- Nits: guard() side/end for gate names; hinge row needs LH; the plan's manual row needs a price for run 4; untick third outcome
  and rerun under the decided setting; mrm.py login sync before "Before"; reset list (no plan_* marks); clean-means scope for run
  2 / run 7; worker Step 2 switches copied; `_name` needs `[GROUP]`; copy rule wording; test for CP-not-in-catalogue + money stop.

Local runs: worker suite 1313 passed / 82 skipped (see commit).

## Round 20 (rev 26): not clean (one Major)
Reviewers: design critic (1 Major), implementation readiness (Nits), codebase details (Nits). All ran. The code-side reviewers
found no Blocker / Major; the Major was in the gate-run instructions.

Fixed (rev 27):
- Major: the gate's input files did not add the plate to `photoplan.json`, so finish.py's full photo check would print a hand-check
  line in every run: the entry is merged (never overwritten) and removed in "After".
- Nits: applyall's untick checks its Save button; an unread page after the untick reports no UNTICKED / STILL TICKED list; the
  stage logs are cleared between runs; no hand script on TC0607 during the gate; §9.1 STOP wording; the rev 21-26 mac_run bullets
  build with Item 9; Risks entry for put-backs after a time-out (older behaviour).
- Not fixed (recorded): `_selcheck` / `parse_rows` sleep once more after the last try; MISC NOT TICKED / AUTO MANUAL ROWS lines
  printed before a later STOP; requeue event's `Phase B:` prefix; labour-only plans on an n = 0 page (old chain).

## Round 21 (rev 27): not clean (one Blocker, two Majors, all the same bug)
Reviewers: design critic (Major), implementation readiness (Blocker + Major), codebase details (Blocker). All ran.

Fixed (rev 28):
- Blocker: the rev 27 edit put applyall's `R.untick` / `R.untickLeft` behind a `//`, so RESULT never carried the untick result,
  no THATCHAM LABOUR line reached apply_plan / mac_run, and gate run 1 would have been misread. Now on their own code line.
- Major: tests for it: the assignment is code (source check), `sel_lines` prints both plate lines, mac_run makes STILL TICKED a note.
- Nits: no empty UNTICKED line in applyall's log; run 4 states the empty-price assumption and what a fallback means; the rev 27
  bullet moved under Item 7; verification header.
- Not fixed (recorded): applyall's re-tick checks `st.n` not `btns` (a missing Save becomes a `why`, which stops); FORCE_FAIL=det
  position wording; `_apply_clean` checks plan manual rows guard() dropped (older behaviour).

## Round 22 (rev 28): not clean (two Majors)
Reviewers: implementation readiness (1 Major), design critic (1 Major), codebase details (Nits only). All ran.

Fixed (rev 29):
- Major: two parts of one cut name (Bumper Clips [FRT] / [RR]) became one auto row and the second part was silently off the
  estimate: now two rows (the second keeps its bracket words) or, with the same words, one row with both quantities; tests.
- Major: gate run 4's fallback clause contradicted "Clean means" and could not be met (the old chain adds the row the same way):
  now an empty-price refusal is recorded, not counted, and the owner is told MANUAL_PRICES=0 cannot add auto rows.
- Nits: comment-check test strips any `//`; applyall reports no untick result after a lost Save; UNTICK_THATCHAM any case; state/
  location and sel_ files cleared between gate runs; second-account label must be fixed or `a…`; test placement note.
- Not fixed (recorded): `_apply_clean` comment wording; finish.py failure cause can name an apply-stage stop on the pass.

## Round 23 (rev 29): not clean (rev 29's same-name rule)
Reviewers: implementation readiness (4 Majors), codebase details (1 Blocker, 3 Majors), design critic (1 Major). All ran. Every
Blocker / Major was about rev 29's rule for two parts of one cut name (rename / qty merge): per call not per run (silent drop
across calls), qty to the wrong row, merged qty overwritten by plan qty keys and FIXED, renamed rows losing their reference price.

Fixed (rev 30): the rename / merge is gone. A part whose cut name is already an auto row of this run (this call, an earlier
call, or prev_auto's earlier run) is a `dups` item: `AUTO MANUAL ROW NOT ADDED (same name as another auto row ...)`, a note on the
ready event, and no auto item (a re-apply ticks it again). Parts that are auto items already are not passed again. Tests for one
call, an earlier auto row, and auto_manual's note; UNTICK_THATCHAM in any case; DECISIONS updated.

## Round 24 (rev 30): not clean (one Major); design critic and implementation readiness clean
Fixed (rev 31):
- Major: an auto row that did not land gave `missing_after_apply`'s `PRICE STOP ... Add it in Merimen` (a hand step, against the
  owner's rule): both calls now get only the plan's own manual rows (`_plan_manual`); the landing check's "did not fully land" note
  covers auto rows. Test added.
- Nits: AUTO MANUAL ROWS lists only parts that became rows; "row name" wording; dup note wording; test uses tmp_path; Item 9
  cross-reference for the CP-not-in-catalogue branch.
- Not fixed (recorded): copies / dups passed again in the fallback call can give two NOT ADDED lines with different lists;
  requeue counting against RETRY_TRIES not stated; long parenthesised rev tags; RESULT notTicked not refreshed after the untick.

## Round 25 (rev 31): CLEAN (first of two)
Reviewers: design critic, implementation readiness, codebase details. All ran; no Blocker, no Major.

Nits fixed (rev 32): gate input file shapes (final_ / extras_); CLAUDE.md "CP not in catalogue (planned again once by itself
first)"; applyall runs twice per case, one tab per stage, and the file per stage; a sel-stage error before the Save falls back;
fallback Save count; Item 6 rev 26 / 31 bullets untangled (applyall call site lands with Item 7; KEEP_AFTER_DONE file named);
helper-cut list names untick_on; MacRun.notes comes with Item 3.
Not fixed (recorded): applyall re-tick checks st.n not btns (settled round 21); STILL TICKED wording when the untick found no box.

## Round 26 (rev 32): CLEAN (second in a row): the loop has converged
Reviewers: design critic, implementation readiness, codebase details. All ran; no Blocker, no Major.

Nits fixed (rev 33): stale comments (mac_run `_apply_clean`, tick_readback docstring, tick_check `n`); lost-Save count wording
in Item 6; "created 0600"; verification stamp.
Not fixed (recorded): revision-log style of Items 6-7; Alternatives rows citing the owner's quotes via DECISIONS.md; windscreen
view-photo test; §6 step 4 example wording; incomplete "no RESULT line" list; `P['_hash']` wording in one bullet; side_guard
not named in Item 6's file list; hinge-comment sentence wider than the code.
