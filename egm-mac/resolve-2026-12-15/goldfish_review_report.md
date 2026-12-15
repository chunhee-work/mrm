Status: resolved (owner 2026-12-15: all recommendations accepted; slots stay 20; terms/PDPA check skipped; items 2, 5, 6, 16 explained, awaiting answer)

# Goldfish Annotated Review Report

**Target:** `egm-mac/design.md` (`full file`, rev 22, 2026-12-05)
**Findings source:** (1) drift check of rev 22 against `main` at df1760b (2026-12-15); (2) LLM council of 2026-12-15 (5 advisors + 5 anonymous peer reviews).

## Escalated (need the owner's decision)

### [Issue 1] [`council: all 5 advisors`] - Severity: Major
*   **Affected Scope:** [Lines 268-330](../design.md#L268-L330) (Risks and limits), Open questions 5 and 8
*   **Discrepancy Description:** The worker shares `~/mrm-bot` (plate-keyed files) with the owner's own Mac runs, and the Step 2 planner can read/write other cases' folders and has WebSearch. Q5 and Q8 are one fix.
*   **Rationale:** One case's estimate details can land in another real Merimen claim; the planner is a data-leak / prompt-injection path.
*   ***AI Suggestion:*** ESCALATE
*   ***Justification:*** Valid; the fix changes how the owner's own Mac runs share files, which is the owner's call (open questions 5, 8).
*   ***Proposed Edit:*** Recommended answer: yes to both as one change: worker gets its own `~/mrm-bot`, each planner run gets its own folder (result copied into `s2/`), WebSearch off. Then mark Q5/Q8 decided.

### [Issue 2] [`council: 4 of 5`] - Severity: Major
*   **Affected Scope:** Risks "Script output contract and bad rules commits", Open question 11
*   **Discrepancy Description:** A rules commit to `main` (including one an AI session pushed) reaches the 24/7 worker within ~2 h with no review; a reworded STOP line passes silently.
*   **Rationale:** Breaks the owner rule "never fail or skip silently".
*   ***AI Suggestion:*** ESCALATE
*   ***Proposed Edit:*** Recommended answer: worker pulls a pinned tag, and CI runs `worker/tests/test_mac_*.py` on every rules commit.

### [Issue 3] [`council: 4 of 5`] - Severity: Major
*   **Affected Scope:** Risks "Duplicate Merimen case …", Open question 10
*   **Discrepancy Description:** A second Merimen case for one claim is possible (long same-plate wait; owner's Mac run + website on one claim).
*   ***AI Suggestion:*** ESCALATE
*   ***Justification:*** Needs a change to phase_a.py's guard (owner's script) and is a stop, which the 2026-12-06 "try once, then pass" rule would otherwise turn into a pass.
*   ***Proposed Edit:*** Recommended answer: stop whenever the account's worklist already has an open case of the plate, whoever made it.

### [Issue 4] [`council: 3 of 5`] - Severity: Major
*   **Affected Scope:** Stops "Gap", Open question 12
*   **Discrepancy Description:** A stop only we can fix leaves the case waiting with nothing the user can press, and nobody is told.
*   ***AI Suggestion:*** ESCALATE
*   ***Proposed Edit:*** Recommended answer: mail the owner once per such case (no operator page yet).

### [Issue 5] [`council: all 5`] - Severity: Major
*   **Affected Scope:** [Lines 7-33](../design.md#L7-L33) (Goal), Tests
*   **Discrepancy Description:** Targets 3.5 min/case and 100 cases at once are unmeasured and, by the doc's own words, not reachable as built. A create load test is impossible because CLAUDE.md forbids test cases (only spare case 22322366).
*   ***AI Suggestion:*** ESCALATE (target is the owner's) + PROPOSE FIX (Tests text)
*   ***Proposed Edit:*** Recommended: keep 100 as the long-term goal but run with `WORKER_SLOTS` 3-5 until a load test on 22322366 (`TEST=1` / `MERIMEN_DRYRUN`, 5/10/20 tabs: memory, CPU, tabs, crash) gives a real cap; restate the speed goal as "cases per day + 95% of cases under X min", measured on the timeline.

### [Issue 6] [`council peer reviews: 4 of 5`] - Severity: Major
*   **Affected Scope:** Non-goals / Risks (new)
*   **Discrepancy Description:** Selling per case to other firms raises Merimen terms-of-use (bot use, whose account) and Malaysia PDPA (IC numbers, addresses sent to an outside AI service) questions. Not in the plan.
*   ***AI Suggestion:*** ESCALATE
*   ***Justification:*** Facts outside the repo (contracts, consent wording). `channel memory legal-and-merimen-name.md` covered only the website name.
*   ***Proposed Edit:*** Add a Risk line "Legal: Merimen terms and PDPA consent not checked for per-case selling"; owner decides whether to get advice before charging.

## Fixes (doc out of date vs code on main)

### [Issue 7] [`drift check`] - Severity: Major
*   **Affected Scope:** [Lines 213-225](../design.md#L213-L225) (Stops), [Line 235](../design.md#L235), [Lines 262-265](../design.md#L262-L265)
*   **Discrepancy Description:** Rev 22 says the 4th logout of one case stops it and that the owner's "at most 2 tries, then stop and notify" holds. Since PR #301 (2026-12-11, `loop.session_lost_outcome`) a logout is always put back with a longer wait each time, never a case stop (owner: "always auto login until success").
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Proposed Edit:*** Replace the logout cap text with PR #301's behaviour; drop "the 4th logout of one case" from the person-stop list; replace line 265's "so the owner's … holds" with "owner 2026-12-11 supersedes the 2-tries rule: logouts never stop a case; relogin.py's own refusals (rejected password, unclear answers, try ceilings) still hold the org". Narrow Q7 to those remaining holds.

### [Issue 8] [`drift check`] - Severity: Major
*   **Affected Scope:** Stops ("Person stops that exist today …", popup rules)
*   **Discrepancy Description:** Rev 22 predates the owner's 2026-12-06 rule ("try once, then pass"; never tell the user to fix things by hand in Merimen). Several listed person stops are now notes on the "Ready to submit" event (Select Parts not loaded/confirmed after one re-run, Step 2 not fully landed, final checks), per `egm-260/design.md` §9 and CLAUDE.md.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Proposed Edit:*** Point the Stops section at `egm-260/design.md` §9 as the one list; move those items to a "Notes (not stops)" line; keep PRICE/HINGE STOP, CP not in catalogue, crashes, non-zero exit, FINISH=0, pre-tick checks, photo names changed, Phase B photo work as stops.

### [Issue 9] [`drift check`] - Severity: Major
*   **Affected Scope:** [Lines 28-32](../design.md#L28-L32) (Goal), [Line 115](../design.md#L115) (Flow)
*   **Discrepancy Description:** Head-start cap is 6 since 2026-12-11 (`mac_headstart.LIVE_MAX`, PR #310), Phase A runs on two lanes (PR #309), planning runs beside Phase B's photo work when there is no head start (PR #310), colour/odometer answers are kept per case (PR #311). Rev 22 still says 2 and describes the old order.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Proposed Edit:*** Update the numbers and the Flow step; keep "targets not measured".

### [Issue 10] [`council: Executor`] - Severity: Nit
*   **Affected Scope:** Risks
*   **Discrepancy Description:** Mac mini disk was 93% full (2026-12-08); a full disk breaks Chrome and every script.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Proposed Edit:*** Add a Risk line with a disk check in the load test.

### [Issue 11] [`council peer review`] - Severity: Nit
*   **Discrepancy Description:** Agent transcripts under `~/.claude/projects/` keep customer data.
*   ***AI Suggestion:*** DECLINE
*   ***Justification:*** Already stated in Risks "Customer data on disk" as a known gap for the next PR.

### [Issue 12] [`drift check`] - Severity: Nit
*   **Discrepancy Description:** Header says rev 22, 2026-12-05.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Proposed Edit:*** "rev 23, 2026-12-15" with one line on what changed.
