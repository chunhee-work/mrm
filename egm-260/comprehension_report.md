# Stage 6: Comprehension Test (egm-260/design.md rev 2)

Reviewer: egm-comprehension. It read the target only, with no document standard. FeatureRange is lines 1-140 and DetailedRange is lines 141-162.

## PARAPHRASE: FEATURE RANGE (lines 1-140)
**What this proposes.** On 2026-12-06 the owner ran the Mac batch scripts by hand and fixed them in private copies. This PR ports eight of those fixes into the repo the website worker runs. It merges them with existing repo work (PR 251, PR 255, per-account Chrome) and does not overwrite it.
1. Every Node script launch goes through mrm.py, which spaces launches at least 0.5 s apart across the whole host.
2. A saved manual row is recognised by its PPN<i> field as well as its PDS<i> field, so it is not added twice.
3. delrow.mjs retries a name match with the [bracket] suffix removed. finish.py raises a case stop for any wanted delete still on the page.
4. Door and windscreen rows that Thatcham adds by itself are deleted on every run when no matching photo exists.
5. The Front/Rear end in a Door Regulator Motor comment is corrected from the row's bracket.
6. After tickall, a read-only selcheck.mjs checks the ticks. It retries tickall once and stops the case if part (CP) or misc (CM) boxes are still off.
7. A one-tab applyall.mjs is added behind APPLYALL=1, off by default. If it does not finish clean, the old chain takes over. If it does finish clean, finish and checkall reuse its read-back instead of reopening pages.
8. The playbook gains the matching rules.

APPLYALL stays off until two clean live runs on the spare case.

**How the existing system works, per this document.** The worker runs many cases in parallel. For each case, Python drivers (apply_plan.py, finish.py, checkall.py) start Node scripts that operate Merimen pages in an automation Chrome. The old chain is about nine scripts, each opening its own page. Scripts print lines such as `STOP ...`, and mac_run.parse turns them into case stops that the user sees in the web UI. A plan per case lists ticks (CP/N/R/CM), deletes, quantities, comments and manual rows. Thatcham's "Apply & Submit" adds parts by itself. Before this PR:
- doors were deleted only on the worker;
- mrm.py had no start spacing;
- nobody saw it when Merimen dropped a tick after Save.

## PARAPHRASE: DETAILED RANGE (lines 141-162)
**What this proposes.** A per-item list of the files and functions changed on branch claude/project-thread-z52ma7, with the test for each.
- Item 1: `_stagger` with an exclusive flock on ~/mrm-bot/state/last_start, called from run(), logged_in() and wait_login().
- Item 6: selcheck.mjs replaces selstate as the post-tickall read-back. selstate stays for checkall.
- Item 7: applyall touches apply_plan, finish, checkall, fillprices, _apply_clean and setup.sh. It is tested against a fake HTTPS Merimen with real Chromium.

**How the existing system works, per this document.** Paths only: Node page scripts are in tools/mrm-bot/, mrm.py in tools/batch/, tick logic in tools/step2/, and tests in worker/tests/. Playbook copies are synced by a script and checked in CI.

## Findings
No Blockers.

Major:
1. It never says who runs what where (Mac, Mac mini, worker, the owner's runs, ~/mrm-bot). Claims in §1 and §4 depend on it.
2. Merimen, Thatcham and Apply & Submit are not defined.
3. CL and CLR are not defined, and N vs R is not explained.
4. PR 251's STOP / "at" contract is not explained.
5. Phase A and Phase B are not defined.
6. 「完成」 is not explained.
7. The hinge rule is not defined.
8. The consequence of the throughput ceiling is not stated. 100 × 25-30 starts is about 20-25 min of start queue.
9. The script names in §1 do not map to the functions in the plan.
10. READ_ONLY is not explained.
11. What happens to `gone` items is not stated.
12. The rollout gate's "clean" and the restore steps are not defined.
13. The conflict between the owner rule and applyall is not resolved for the reader.
14. The items left out are given no reasons.
15. It is not said which tests cover the .mjs changes.

Nits 16-30: START_GAP vs GAP; the clock-jump mechanism; the `nostop` name; the lost-Save wording; an example for "kept N/R"; field ids; FRESH/DIRTY/REUSE/ROWS_STATE as sets vs env; sel mine vs now; TC0607 and plate; run.lock, MRM_CDP and RULES_DIR roles; PR 255 summary; `one()` used before it is introduced; tick_readback parameters; FAKE_MERIMEN_SLOW; 8 items vs 7 problems.
