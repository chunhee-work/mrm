Status: resolved (owner 2026-12-15: all recommendations accepted; slots stay 20; terms/PDPA check skipped; items 2, 5, 6, 16 explained, awaiting answer)

# Goldfish Annotated Review Report

**Target:** `plan.md` (`full file`, written 2026-11-14)
**Findings source:** (1) drift check of plan.md against `main` (df1760b), CLAUDE.md, `web/DECISIONS.md` and the owner's saved decisions (2026-12-15); (2) LLM council of 2026-12-15 on the whole project plan (5 advisors + 5 anonymous peer reviews); (3) the open items of `egm-mac/resolve-2026-12-15/goldfish_review_report.md`.

## Escalated (need the owner's decision)

### [Issue 1] [`council: all 5`] - Severity: Blocker
*   **Affected Scope:** §2 "What to build", §6 "Expected outcome", whole document
*   **Discrepancy Description:** plan.md is a build plan for self-serve multi-tenant SaaS. What exists is the owner's Mac scripts on one Mac mini behind a website. No stage after Stage 2 is shown as proven; Stage 3's gate ("10 cases in a row, cost shown, credits deducted") is not known to be met; no paying firm is recorded.
*   **Rationale:** The next milestone decides the next month of work. All five advisors put "10 clean cases in a row + 1 paying firm" ahead of speed, concurrency and UI.
*   ***AI Suggestion:*** ESCALATE
*   ***Justification:*** Business priority is the owner's call; facts on customers and payments are outside the repo.
*   ***Proposed Edit:*** New §5 "Now": Milestone N1 = safety fixes (Issues 2-4), N2 = Stage 3 test (10 real cases in a row via the website, owner checks each in Merimen, time + RM per case + every stop recorded), N3 = one outside firm on a pilot. UI polish frozen until N3, except fixes.

### [Issue 2] [`council: all 5`; egm-mac Q5/Q8] - Severity: Blocker
*   **Affected Scope:** §6 "Each company's data is isolated"
*   **Discrepancy Description:** The worker shares the plate-keyed `~/mrm-bot` with the owner's own manual runs; the Step 2 planner can read/write other cases and search the web. One case's details can land in another firm's claim (PDPA breach).
*   ***AI Suggestion:*** ESCALATE (recommend: yes)
*   ***Proposed Edit:*** Worker gets its own `~/mrm-bot`; each run its own folder; planner web search off. Required before the first outside firm.

### [Issue 3] [`council: 5 of 5`; egm-mac Q10] - Severity: Major
*   **Affected Scope:** §6 quality, owner rule "never stop at a Merimen step" (2026-12-06)
*   **Discrepancy Description:** A second Merimen case for one claim is possible; Merimen cases cannot be deleted. Contrarian: "never stop" must not cover steps that cannot be undone (case creation).
*   ***AI Suggestion:*** ESCALATE (recommend: stop when the account's worklist already has an open case of the plate, whoever made it; keep "try once, then pass" for everything else)

### [Issue 4] [`council: 4 of 5`; egm-mac Q11] - Severity: Major
*   **Discrepancy Description:** Rules commits to `main` reach the 24/7 worker within ~2 h with no review.
*   ***AI Suggestion:*** ESCALATE (recommend: worker pulls a pinned tag; CI runs the worker's output-line tests on every rules commit)

### [Issue 5] [`council: 4 of 5`] - Severity: Major
*   **Affected Scope:** §6 "no passwords are ever stored or seen by us", §8 "Never log in to Merimen with a password"
*   **Discrepancy Description:** Reversed by the owner (worker logs in with the user's saved, encrypted login; 2026-12-11 "always auto login until success"). For outside firms this is a PDPA and Merimen terms-of-use question; endless retries of a wrong password could lock a customer's Merimen account.
*   ***AI Suggestion:*** ESCALATE
*   ***Justification:*** Owner decision stands (relogin.py still refuses a password Merimen rejected). Council asks for: written consent from the customer firm (the holder of the Merimen account whose login is saved) + a way to remove a saved login before outside firms. Owner 2026-12-15: skip the Merimen terms / PDPA check.
*   ***Proposed Edit:*** Rewrite §6/§8 to the owner's decision and list the customer firm's consent as a pre-pilot task (no terms/PDPA check, owner 2026-12-15).

### [Issue 6] [`council: all 5`] - Severity: Major
*   **Affected Scope:** §6 time target (10 min after 「完成」) vs owner targets 3.5 min end to end and 100 at once (2026-12-02 / 12-05)
*   **Discrepancy Description:** Neither is measured; egm-mac/design.md says they are not reachable as built. Test cases are forbidden, so load can only be tried on spare case 22322366.
*   ***AI Suggestion:*** ESCALATE (recommend: keep 100 / 3.5 min as the long-term goal; for now measure per-case time on the timeline and set `WORKER_SLOTS` from a 5/10/20 load test)

### [Issue 7] [`council: Expansionist + First Principles`] - Severity: Major
*   **Discrepancy Description:** Sell the working pipeline as a managed service first (firms send cases, owner reviews), and a doc-only product (bundle → case sheet + named photos, no Merimen login) at a lower price; invoice the pilot by hand before card/FPX checkout.
*   ***AI Suggestion:*** ESCALATE (business choice; recorded as options)

## Fixes (plan.md out of date)

### [Issue 8] [`drift`] - Severity: Major
*   **Scope:** §2 decisions, §3 architecture, Stage 2 item 1, Stage 4
*   **Description:** Browserbase cloud browser and "user logs in in the live view" were dropped. Worker = one Mac mini, Chrome over CDP on its own port, runs the owner's Mac scripts (owner 2026-11-29), Step 2 planner = headless agent. Files in Cloudflare R2 (Vercel Blob paused 2026-12-01).
*   ***AI Suggestion:*** PROPOSE FIX — rewrite §2/§3 to today's architecture with a pointer to the CLAUDE.md workflow table and egm-mac/design.md.

### [Issue 9] [`drift`] - Severity: Major
*   **Scope:** §9 open questions
*   **Description:** All five are decided: brand Autopilotclaim / autopilotclaim.com; Browserbase not used; payments Lemon Squeezy cards + toyyibPay FPX (plan #12); files deleted when a case is done and R2 after 30 days; first real case NCH5773 (2026-11-30).
*   ***AI Suggestion:*** PROPOSE FIX — mark each decided with date.

### [Issue 10] [`drift`] - Severity: Major
*   **Scope:** §5 stages
*   **Description:** No status per stage. Stage 1 done; Stage 2 done (NCH5773 end to end, owner checked); Stage 3 cost target met (≈RM4.4 ≈ USD 1 per case vs ≤ USD 2.5), "10 in a row" not shown.
*   ***AI Suggestion:*** PROPOSE FIX — add a status line per stage.

### [Issue 11] [`drift`] - Severity: Major
*   **Scope:** new section
*   **Description:** Owner rules added after 2026-11-14 are not in the plan: never auto-submit; stops only for a missing document and 「完成」 plus the kept safety stops; never stop at a Merimen step (try once, then pass, note on "Ready"); photo naming by the on-site model only, never mention Claude; every stop shown in the UI with reason and fix; delete case files when done.
*   ***AI Suggestion:*** PROPOSE FIX — add "Owner rules since 2026-11-14" with dates.

### [Issue 12] [`drift`] - Severity: Nit
*   **Description:** Stage 4 lists WhatsApp intake and Chrome-extension mode; CLAUDE.md says WhatsApp intake is not used, extension was dropped 2026-11-16. Repo is `chunhee-work/mrm`, plan says `chunhee00/mrm`. Sub-plans (egm-mac, egm-260, egm-178, egm-273, egm-282, plan issues) not indexed.
*   ***AI Suggestion:*** PROPOSE FIX

### [Issue 13] [`council: Executor`] - Severity: Nit
*   **Description:** Mac mini disk 93% (2026-12-08) and Neon free compute running out (~2026-12-18) are not tracked anywhere in the plan.
*   ***AI Suggestion:*** PROPOSE FIX — "Running costs and limits" line pointing to /admin/platforms.

## Added from the council's peer reviews (blind spots)

### [Issue 14] [`peer reviews: 4 of 5`] - Severity: Major
*   **Description:** One Mac mini (shared with the owner's own runs) is a single point of failure: no backup, restore or failover plan.
*   ***AI Suggestion:*** ESCALATE (recommend: a written restore recipe + daily heartbeat alert before the pilot)

### [Issue 15] [`peer reviews: 2 of 5`] - Severity: Major
*   **Description:** Deleting case files when done (owner 2026-12-05) also deletes the proof of what the worker read and typed if an insurer disputes a claim later.
*   ***AI Suggestion:*** ESCALATE (recommend: keep a small per-case record without IC numbers/addresses: fields typed, parts, prices, totals)

### [Issue 16] [`peer reviews: 2 of 5`] - Severity: Major
*   **Description:** No safe test place (test cases forbidden, one spare case). A replay test exists (`tools/replay/replay.py`, 2026-11-30) but is not a gate on worker changes.
*   ***AI Suggestion:*** PROPOSE FIX — name the replay test as the gate for worker PRs in the plan.

### [Issue 17] [`peer review`] - Severity: Nit
*   **Description:** "Retry login could clash with the adjuster's own session."
*   ***AI Suggestion:*** CONTEST
*   ***Justification:*** Owner confirmed 2026-12-01 that one Merimen account can be logged in from several places at once (`egm-mac/owner_rules_context.md`).
