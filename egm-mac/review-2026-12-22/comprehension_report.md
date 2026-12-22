# Stage 6: comprehension test (2026-12-22)

**Target:** `egm-mac/design.md` rev 24 (feature range 1-104, detailed range 105-405), read alone. Reviewer: comprehension (completed). 0 Blocker, 12 Major, 9 Nit.

## What this proposes

A website worker on a Mac mini processes motor insurance claim cases by running the owner's existing Mac batch scripts, not its own rewritten steps. It builds one batch folder per case from website data and runs `phase_a.py`, which creates the case, report, rates, narratives, documents and photos. After the user presses 「完成」 it runs `phase_b.py`, an AI planner, `apply_plan.py` and `finish.py`. It stops at "Ready to submit in Merimen by hand" and never submits. Rev 24 removes almost every limit on automatic re-login after a logout: it retries about every 5 s until it works, except when typing the password again could lock the account or the saved login is unusable. The targets are 3.5 minutes per case and 100 cases at once, and the document says neither is reachable as built. Several decisions are recorded but not built: own folder per planner run, pinned rules tag with CI, wider duplicate check, mail per stop.

## How the existing system works, per this document

The worker runs up to 20 cases at once, one tab per case, in one Chrome per firm account. It runs scripts from a rules checkout that it pulls from `main`. It reads the scripts' output lines to decide between timeline row, put-back and person stop. Phase A may start the parts plan early as a detached "head start" (at most 6 per host). Phase B reuses that plan, revises it, or plans in full. A plate lock and a wait keep two cases of one plate apart, because many files are named by plate only. A logout puts the case back, marks the firm for re-login and pauses that firm's Merimen jobs. When a case is done, most of its files are deleted at once.

**Confidence:** every section could be paraphrased, so no Blocker. Unsure: the exact re-login rules (C1-C3), whether this path is live (C5), which Phase A step number is which (C7).

## Findings
| Id | Sev | Lines | Finding |
|---|---|---|---|
| C1 | Major | 11-14 | When the re-login mark ends: "only when a re-login works", then "also goes" for an unusable saved login, which then "waits the same way" |
| C2 | Major | 254, 293, 385, 14 | What stops a re-login is listed three different ways; retry timing 60 s or 5 s unclear |
| C3 | Major | 7-14, 250-251 | "No waits any more", but a put-back wait of 30 s to 15 min is still described |
| C4 | Major | 23, 254, 385 | Open question 7 is both open and closed |
| C5 | Major | 37, 73, 86, 102, 190-192, 294 | Never says whether this path is live |
| C6 | Major | 85-86, 96-102, 384 | Refers to a roll-out checklist that does not exist |
| C7 | Major | 131-147, 220, 340 | Phase A step numbers have no key |
| C8 | Major | whole file | Core terms never defined: Merimen, Phase A / B, step 1 / Step 2, 「完成」, Jev, org / firm / account, desk dump, catalogue, draft plan |
| C9 | Major | 206-209, 260, 274 | PRICE STOP and HINGE STOP never explained |
| C10 | Major | 210-211 | "Re-run after the re-login" against "a write script is never re-run after a logout" |
| C11 | Major | 99, 245, 254-257, 271 | Try counts inconsistent; no table of event, counted or not, limit, result |
| C12 | Major | 188-202 | The finished-case item is unreadable |
| C13-C21 | Nit | 1, 7-14, 192, 31, 213, 158-185, 259, 380, 329 | Stale header, broken grammar, references without a location, env names without meaning, unexplained "1200 retry", dense planner item, stale pointer, same-plate summary too simple, who logs in after a Chrome crash |
