# Goldfish review: whole project (2026-12-18)

Scope: the whole repository (website `web/`, worker `worker/`, Merimen scripts `tools/`, rules `typesafe/`, CI and scripts).
Reviewers per round: 8 × codebase-details (one per area), 1 × design, 1 × zoom-out. Fresh context every round.
Context given to every reviewer: `review_context.md` (what the product does + the owner's settled decisions).

Resolution key: **FIX** = changed in this branch, **ACCEPT** = settled, stays as it is (reason given), **ESCALATE** = needs something this session cannot do (reason given). Settled rows are not reopened in later rounds.

## Round 1

### Fixed

| # | Sev | Area | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocker | Merimen scripts | relabel / reorder closed every other tab in the shared Chrome when they ended, so one case could kill another case's page | FIX: each script closes only the tabs it opened; the photo page is matched by the expected row count |
| 2 | Major | Merimen scripts | revoke photos / delete documents counted an error as "removed" | FIX: only an error after the Remove click counts; anything else is reported as skipped |
| 3 | Major | Merimen scripts | `fetchfull.mjs` used the forbidden file download | FIX: script removed |
| 4 | Major | Merimen scripts | the upload check read "list not loaded" as "0 files", so a slow page looked like a missing upload | FIX: "not loaded" is its own answer, the wait goes on |
| 5 | Major | Report | experience years and the IC century were fixed to one year | FIX: use today's year |
| 6 | Major | Phase B | a failed naming step was ignored and the run went on with old names | FIX: stop with a clear line |
| 7 | Major | Step 2 | a door photo let a front / rear END line through the side check | FIX: door photos are not end photos |
| 8 | Major | Step 2 | a price the person had settled was asked again on the next run | FIX: settled price is reused |
| 9 | Major | Step 2 | the "already submitted" check could read an old case list | FIX: old list deleted first; missing list stops the step |
| 10 | Major | Worker | a page that did not load plus a PRICE STOP could still set the "done" mark | FIX: no done mark in that case |
| 11 | Major | Worker | photo names were overwritten by a local variable before the fix list was built | FIX: variable renamed |
| 12 | Major | Worker | a job left "running" by a worker that restarted stayed locked until the lease ran out | FIX: on start the worker takes back its own orphan jobs |
| 13 | Major | Worker | a database hiccup while saving a job's result lost the result | FIX: retried while the job is still ours |
| 14 | Major | Worker | a second photo-model job could start beside a running one | FIX: not claimed while one runs |
| 15 | Major | Worker | pausing moved cases that had no phase job; a late photo job could reset a failed / waiting case | FIX: both guarded in SQL |
| 16 | Major | Worker | a login check stuck in "checking" was never taken again | FIX: retaken after 10 minutes |
| 17 | Major | Worker | an OTP page was reported as a wrong password | FIX: own stop with its own message |
| 18 | Major | Worker | `WORKER_MAC_SCRIPTS=On` / `1` silently meant "off" | FIX: accepted; the start line says which path runs |
| 19 | Major | Worker setup | `setup.sh` with the normal HOME overwrites the owner's own folder | FIX: refuses unless forced, prints the right command |
| 20 | Major | Website | the worker could take the intake job before the photos were in | FIX: intake held 6 minutes while the scan runs |
| 21 | Major | Website | a lost answer on "create case" let the user create the case twice | FIX: form cleared, message shown, list refreshed |
| 22 | Major | Website | a failed photo upload was listed as a stray photo | FIX: only real answers count |
| 23 | Major | Website | the naming desk asked for names on photos that need none | FIX: one shared rule for the count, the jump and 完成 |
| 24 | Major | Billing | a payment whose callback was lost stayed "pending" for ever | FIX: daily recheck of pending orders (≤ 72 h); the billing page always shows the order it came back with |
| 25 | Major | Admin | an expired credit was counted as money left; cost comparison used one account | FIX: expired = 0 left; all accounts |
| 26 | Major | CI | plan review trusted any comment that looked like a review; the admin DB tests and one rules test never ran in CI | FIX: only the review bot counts; tests added to CI |
| 27 | Minor | Docs | example settings files missed the names production uses; README listed the removed script | FIX |

### Settled, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S1 | Major | Old save scripts without a read-back (`setqty`, `delrow`, `delrow_price`, `dedup`, `dedup_rows`, `tickparts`, `untick`, `labourfill`, `miscfix`) and `apply_plan`'s first-catalogue-row assumption | ESCALATE: a read-back must be tried on the real Merimen page (spare case 22322366); not possible from the cloud. `finish.py` + the final checks read the result today |
| S2 | Major | `finish.py` has no re-tick for check (A); `checkall` has no quantity checks (Grille Clips 9, hinges 2) | ESCALATE: same reason as S1 |
| S3 | Major | CP 5-character prefix auto-fix has no label to check against | ESCALATE: same reason as S1 |
| S4 | Major | The wait after a logout grows to 15 minutes | ACCEPT: owner's rule 2026-12-11 / 2026-12-15 covers the re-login itself (already immediate); this is the job's own retry wait and the tests pin it |
| S5 | Major | Quiet mode (doorbell) delays a re-login until the 10-minute wake | ACCEPT: deliberate, keeps the database asleep (owner 2026-12-08) |
| S6 | Major | Rules / scripts can change under a running worker | ACCEPT: plan item N1.3 (pinned rules tag), already decided by the owner 2026-12-15 |
| S7 | Major | Phase B can be queued without a Phase A job | ACCEPT: old cases rely on it; a test pins it |
| S8 | Minor | Default Chrome port 9222 | ACCEPT: start-up warning added; port is set on the machine |
| S9 | Minor | A worker restart in the middle of a script leaves a half-done Merimen step | ACCEPT: the next run starts the phase again; scripts are written to be run twice |
| S10 | Nit | Admin rate limit by forwarded address, admin logout when the check fails, credit race, callback rate limit, split lock, 25 MB text limit, spend window 30 days, dead helper scripts, hard-coded path in `grabsess`, `labourfill` shell call | ACCEPT: small, no user-visible fault found |

### Checks after the round-1 fixes

| Check | Result |
|---|---|
| Worker tests | 1474 pass, 1 skipped |
| Script tests | 40 + 12 pass |
| Website type check | pass |
| Website tests (with a local database) | 509 pass, 0 fail |
| Admin database tests | 15 pass |
| Rules sync check | ok |
