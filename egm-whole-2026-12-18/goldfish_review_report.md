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

## Round 2

10 fresh reviewers (same areas). Not clean: 0 Blocker left after fixes, 1 Blocker and about 25 Major found; 8 of them were round-1 fixes that were wrong or half done.

### Round-1 fixes that had to be corrected

| R1 # | What was wrong | Now |
|---|---|---|
| 26 | Blocker: the plan gate counted only the workflow's own account, but the Grok review is posted from the owner's account: every plan PR would have stayed red | Reviews count from the workflow or a trusted account; a stranger's spend marker no longer pauses Dots; a test for the gate was added and runs in CI |
| 12 | Giving the try back to an orphan job removed the "fails on the third try" limit: a job that kills the worker would loop for ever | The try stays counted after a restart; it is given back only when a claim's answer was lost (nothing ran), and that case is now taken back at once |
| 13 | The second send of a result could land twice (the "still ours?" question itself failed, or the first send was still in flight) | Never sent again without a clear "still ours"; every second send starts with a row-locking ownership check, so two sends cannot both land |
| 16 | Taking a stuck login check again typed the same password every 10 minutes (account lock risk) | Never typed again: after 15 minutes it becomes the "no clear answer" stop and the user saves the login again |
| 19 | `setup.sh` did not refuse the wrong folder | It stops with the right command when run under the login user's own HOME on the worker host |
| 4 | The upload check still guessed when the first list read failed | Read again before every file; an unreadable list waits the fixed time and reports the file as unconfirmed |
| 5 | Experience years used today's year, not the accident date | Full years of age on the accident date, as the worker's own report builder |
| 7 | The door rule also took the zone from "Quarter Pillar" and "Door Back" photos, removing rear parts that had a photo | Only door and front / centre pillar photos are side photos |
| 8 | A row the person deleted came back with its stop; the twin row kept the old price | The deleted row is not added again; the twin takes the settled price |
| 3 | Three training scripts still used the forbidden download | One deleted, two refuse to run; README and playbook corrected |
| 21 | The "may already exist" message was wiped by a page reload when offline; a 502 (nothing made) was treated the same | No reload; 502 keeps the plain retry |
| 23 | Naming desk still said "being named" when the vehicle changed and the model was away (flag off in production) | Fixed in the shared rule |
| 24 | The daily payment recheck said "all fine" when toyyibPay did not answer | A missing answer counts as failed; newest orders first |
| 25 | The Platforms page never received the "expired" flag | Passed through; text says the credit has ended |
| 26 | The newly added CI database test failed every day between 08:00 and 09:00 MYT | Seed rows are seconds old |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 28 | Major | An unreadable estimate page marked every open price stop as "removed", so the case went to Ready with an unconfirmed price | FIX: an empty read settles nothing, stops are shown again |
| 29 | Major | Phase A ignored a failed naming step (same as R1 #6 in Phase B) | FIX: stops |
| 30 | Major | A "CP not in catalogue" stop still ran the finishing fixes on that estimate; a CP value without "@" crashed the whole run | FIX |
| 31 | Major | A false "code box" on a logged-in page blocked the firm | FIX: only visible, exactly named inputs count; a logged-in page wins |
| 32 | Major | A `Name#2` quantity was never checked after the save | FIX: the n-th row is compared |
| 33 | Major | One big open case blocked the nightly file keeper for every later case, so their files would expire while open | FIX: a case that ran out of time goes last and goes on from where it stopped |
| 34 | Major | Adding a missing file: a lost answer showed "not saved" for ever | FIX: "no longer waiting" refreshes the row |
| 35 | Major | Worker and website switches failed silently on a mistyped or missing value | FIX: the worker prints every switch at start with warnings; the admin Health page names a missing cron secret, login key and the three switches that must be on |
| 36 | Major | Documents told the next engineer false things (worker README, root README, plan.md port) | FIX: "production today" section and corrections |
| 37 | Major | Reader-schema check in CI could switch itself off on main | FIX: required on main |
| 38 | Minor | Tab closer could close a login page being typed into; temp settings file name clashed between slots; a database hiccup after a good read came back as "read failed"; tests that could not fail for their fix | FIX |

### Settled in round 2, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S11 | Major | Tab closer keeps the first Merimen tab, which may be the old one after a re-login | ESCALATE: tab order must be seen on the live Chrome; only the login-page protection was added |
| S12 | Major | The worker's own old Merimen steps (`merimen_*.py`, photo page by "more than 20 rows", strict-rerun rule) | ACCEPT: not the live path (`WORKER_MAC_SCRIPTS=on`); documented as not a safe rollback |
| S13 | Major | CI has no lint step (no lint script exists) | ACCEPT: adding a linter is a new dependency and a large unrelated diff |
| S14 | Major | Fix-loop PRs carry no `Plan:` line | ACCEPT: the Codex fix loop is switched off (owner 2026-12-11) |
| S15 | Nit | Dead OTP route and states; `add_missing.py` needs the owner's own `caselist.mjs`; admin count details; migration journal; cron for the unused remote-browser sweep; other Nits listed by the reviewers | ACCEPT: no user-visible fault |

## Round 3

Ten fresh reviewers (8 code areas, design, zoom-out). Result: NOT clean. No Blocker; 19 Major, fixed below.

### Earlier fixes that had to be corrected

| # | Finding | Resolution |
|---|---|---|
| 12 (again) | The "claim answer lost" take-back also took restart orphans and jobs whose result could not be written, and gave their try back | Only a row locked during that very claim is taken back; run on the engine in a test |
| 16 (again) | A login check whose database answer was lost typed nothing, yet 15 minutes later the firm got the "no clear answer" stop | A mark is written before anything may be typed; a stale check without it is simply asked again. A result that arrives after the login was saved again pauses and writes nothing |
| 31 (again) | The new code-box test missed camelCase field names (`txtOTP`, `sleTAC`); notice text on a logged-in page could still block | Names are split at camelCase; a logged-in page wins before any text test |
| 33 (again) | The file keeper resumed by position, so a changed file list skipped a file; a killed run left no mark | Resumes after the last PATH done, marks after each batch late in the run |
| 34 (again) | "No longer waiting" closed the popup before the message was read | Message stays, row refreshes |
| 35 (again) | Start-up switch report left out `MERIMEN_DRYRUN`, `WORKER_LOGIN_ONLY`, `WORKER_CHROME_AUTO`, `STEP2_AI` | Added; the worker refuses to start on a mistyped value of the two hold-back switches |
| R1 new-case | A platform 502 (function died) was read as "nothing was made", so a retry could make a second, charged case | Only our own 502 with the body `store` means that |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 39 | Major (security) | The Step 2 planner could open another firm's case folder on the Mac mini, and its last line is shown on the caller's case page | FIX (partial): every other case folder and case file present at start is denied by name, plus the login user's hidden home files. See S16 |
| 40 | Major | A worker restart (every deploy) used a try of each running Phase job; a third try became a stop for a person; a planner killed by the restart became "plan not written" | FIX: put back with the try given back |
| 41 | Major | "Plan beside the photos" planned from the draft of the model's names, not the final names | FIX: the draft is made again on the final names first |
| 42 | Major | Case folders of deleted cases stayed on the Mac mini for ever | FIX: hourly sweep purges folders of deleted, done or gone cases |
| 43 | Major | Plan gate went green when its switch variable was missing or mistyped; `Plan: #N` accepted any old resolved issue | FIX: fails closed; the issue must be open and carry the plan label |
| 44 | Major | A photo name replaced by the rules kept the dropped name's confidence, so nobody was asked to confirm it | FIX: capped below "sure" |
| 45 | Major | "Door Back ..." photos counted as side impact; a tight `KIA/CERATO` gave a wrong make | FIX |
| 46 | Major | A catalogue twin row kept its first price after the person settled a different price on its manual copy row | FIX: settled before the price fill; the twin is written with the settled price in its own forced write. See S17 |
| 47 | Major | `applyall.mjs` could print the session in an error line; `relabel` / `reorder` printed "saved" with no Save button; `chkorder` read a logged-out page as "0 photos" | FIX |
| 48 | Major | Admin cost page showed an ended credit as available | FIX |
| 49 | Minor | Puchong postcodes read as Petaling Jaya; a photo job's "worker error" overwrote the case's stop reason; tests that could not fail (`and`/`or` order) | FIX |

### Settled in round 3, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S16 | Major | Rest of #39: a case folder made while a planner runs is not in its deny list, and web search could carry text out | ESCALATE: web search is the owner's choice (2026-12-15); a full fix needs the planner's read access limited to its own case by allow rules, which must be tried on the Mac mini's Claude Code first |
| S17 | Major | #46 changes a live Merimen write (`setprices.mjs` with FORCE for the twin) | Needs a live test on spare case 22322366 before it is trusted, with S1-S3 |
| S18 | Nit | Stop texts say "press 完成 again" where only Try again (or Undo + 完成) starts a new Phase B | ACCEPT: the stop popup's button is Try again; texts are matched by `case-stop.ts` |
| S19 | Nit | Other Nits listed by the reviewers (labour regex order, dead name-map rules, health port on all interfaces, heartbeat throttle, relogin tab on time-out, launchd plist not in the repo, `run_job` load outside the retry, CI `--if-present`, Strix skipped on fork PRs) | ACCEPT: no user-visible fault on the live path |

## Round 4

Ten fresh reviewers. Not clean: 17 Major findings (8 of them half fixes of earlier rounds). All fixed except S20.

### Earlier fixes that had to be corrected

| # | What was wrong with the fix | Corrected |
|---|---|---|
| 46 (again) | The forced twin-price write also overwrote a price a person typed on a twin that was not settled | Only twins whose manual copy row is settled, applied and equal in money are forced (`settled_twins`) |
| 35 (again) | `MERIMEN_DRYRUN="on "` passed the refusal and then counted as OFF | The raw value is compared; test added |
| 16 (again) | A login check where nothing was typed (wrong key, not the login page) and whose put-back could not be written became the "no clear answer" stop | The typing mark is written at the moment of typing; an unwritten put-back is written first on the next pass |
| 40 (again) | A job waiting for the head-start planner or the host lock when the worker stops still lost a try | Those waits end on stop and the job is given back as `worker_restart` |
| 39 (again) | The deny list named every kept folder for ever | Only folders that still hold case files |
| 42 (again) | The sweep purged a folder when the database simply did not return its id | Only with a non-empty answer and a folder untouched for 7 days; skipped in login-only mode |
| 33 (again) | The file keeper marked nothing before its first batch | Marks before the first batch and after each |
| 34 (again) | The "moved" message was lost when the card disappeared | Home and the case page keep and show it |
| 48 (again) | Credit windows: the grant window could start before the 30 days asked from the API; overage before the Console reading was counted twice | Own window for the credit; overage before the reading is left out; tests |
| 47 (again) | `chkorder` still printed "photos 0" for any page without the list | No count line unless the list page is there; Phase B's second read is "not read", never 0 |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 50 | Major | A rejected password or a lock shown outside the message boxes read as "unknown", so the same password was typed again every few seconds | FIX: every visible message box is read, plus the page text for a rejection or a lock only (the loose phrases stay out) |
| 51 | Major | `followup_cases` read the jobs by case status a second time: a case that changed in between was judged with no jobs and got a stray Phase A / B job | FIX: jobs are read by the ids just read; `enqueue` inserts only while the case is still where the step belongs |
| 52 | Major | `listdocs_pdf.mjs` printed 0 for a list that did not load (every PDF uploaded again) | FIX: -1 / LOGGEDOUT |
| 53 | Major | `cmtread`, `emptycond`, `selstate`, `miscread` printed "nothing there" for a page that did not load; `finish.py` then wrote its comments over the page's | FIX: NOTLOADED; `finish.py` reads once more, then writes no pair / hinge comment and says so |
| 54 | Major | The worklist was read 60 rows deep | FIX: 500, with a TRUNCATED line on stderr at the cap |
| 55 | Major | Labour type from a model text: ADVANCE read as a van, "D/C 4 DR" as a saloon | FIX: whole words, pick-up first |
| 56 | Major | Badge brand from "KIA/CERATO" or "MERCEDES BENZ" was wrong (worker and website) | FIX |
| 57 | Major | The colour photo could be "Interior View" or a number plate | FIX: a whole-car name first |
| 58 | Minor | Phase B stop when `chkorder` printed no line; `apply_plan` with a plan missing CP/N/R; precedent line with a plate; `models.json` written in place; a banned name with no alternative kept its score; `_fresh_draft` passed the worker's keys to the rules script; start line for `WORKER_CHROME_AUTO` | FIX |

### Settled in round 4, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S20 | Major | Playbook 06 says the Phase B "redrop" heal runs on the website since 2026-12-18; the code keeps it Mac only (`not WORKER`) | ESCALATE: turning it on changes a live upload path and needs a test on spare case 22322366 first; the playbook text is the owner's |
| S21 | Nit | Not changed this round: the take-back window also matches a lease just renewed; `finish_verify` mails when its UPDATE changed nothing; a same-plate wait keeps Neon awake; `fetch_bytes` has no hard deadline; old settings files of the planner; OTP mail text; stale relogin tests and a docstring; `setup.sh` hides a failed install; a rules pull can wait behind a hung script; `dry_done` re-queue with DRYRUN on; json files of deleted cases outside the batch folder; `retryPhotoModel` vs a running job's write; two plate normalisations; the files route debit before its UPDATE (same shape as S10); platforms page after the grant's end; naming-desk and profile-card items; toyyibPay list parse; `.env.example` names | ACCEPT for now: none loses data or writes to Merimen wrongly; listed for a later pass |

## Round 5

Ten fresh reviewers. Result: NOT clean (18 Major, no Blocker). All 18 fixed.

### Earlier fixes that had to be corrected

| # | Finding | Fix |
|---|---|---|
| 34 (again) | The "moved" message stayed after the next successful send | Cleared on the next send (home and case page) |
| 20 (again) | "Read again" after a failed read had no held intake job: Phase A could start before the photos were named | `scanCase` adds a held intake job when none is queued |
| 33 (again) | File keeper: a case last touched before day 20 was "idle" at its first write and lost its files 20 days after its last activity; one file that outlasts the function blocked its case for ever | The first write looks back 20 days; after 3 runs stuck at the same spot the batch is done one file at a time, marked before each |
| 16 (again) | A failed write of a release was only remembered on the second failure; the first job apply had no owner guard | Remembered from the first failure; every apply is guarded by the worker id |
| 46 (again) | `settled_twins` forced the twin price on every run | Once per settled price (`twin_forced`) |
| 52, 53 (again) | `selcat2` wrote an empty catalogue file for a page that did not load; `chklogin` read a blank page as logged in; `chklogin_passive` read the oldest tab | LOGGEDOUT / NOTLOADED, no file; newest `lastlogon` tab |
| 55 (again) | Labour type: "SUV 4 DR" read as a saloon | Pick-up / SUV words before door counts |
| 56 (again) | `badgeFix` and the model word did not split on "/" | Split on spaces and "/" |
| 58 (again) | `apply_plan` filled the missing CP/N/R lists after `pair_rule` used them | Filled first |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 59 | Major | Document list unread twice: nothing was uploaded and nothing said so (owner 2026-12-14 allows going on, but the documents then never reach Merimen) | FIX: uploaded once when this batch has not sent them yet (marker written before the upload) |
| 60 | Major | `setqty` / `applyall` matched a row by prefix: "Door" also hit "Door Handle" | FIX: exact name first, prefix only when no exact row |
| 61 | Major | mrm-bot scripts left their tab open after a crash (tabs pile up in the automation Chrome) | FIX: the page is closed on an uncaught error in 18 scripts |
| 62 | Major | A hinge stop came back on every run after the person typed the side in Merimen | FIX: rows that already hold a typed Upper/Lower + LH/RH comment are kept, no stop |
| 63 | Major | A plate with "/" or ".." was used in file paths on the Mac | FIX: `build` stops with "missing data: plate" unless the plate is letters and digits |
| 64 | Major | The Strix "deep" job ran on every label event and showed as a skipped check on each PR | FIX: own workflow, only on the label |
| 65 | Major | A Phase B that started by itself after a PRICE STOP (完成 pressed again during the run, or a Phase B queued by Phase A on a 完成 since taken back) confirmed the price with nobody having looked | FIX: the scripts get the time a person last asked (完成 or Try again); a stop shown after it is not confirmed. Phase A moves to Phase B only while 完成 still stands |
| 66 | Minor | New-case form said "could not create" when only the answer was unreadable; plates with spaces or dashes; `checkall` read an unread page as "no comments"; `slim_brief` tmp name shared by threads; `_others_deny` skipped a folder it could not list; relogin scripts got the worker's whole environment; the login watch missed a second message box | FIX |

### Settled in round 5, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S22 | Nit | Accepted: migration 0019 has no re-run guard; some tests cannot fail; three "list loaded" tests and the make alias table exist twice (worker and website); five readers of on/off switches; `wl` TRUNCATED is only on stderr; dead branch in `phase_b.py`; stale README / `.env` example lines; a rename racing Phase B's last write; Try again on a Phase B job while the case is at `phase_a`; `pending_doc` read again through the API without new files; a photo-model error written into the case on its last try; cases stay "your turn" after a login pause is lifted; `refuse_mistyped_safety` is not the first line of `main` | KEEP: none loses data or stops a case; each is cosmetic, a short window, or cleanup outside this review's fixes |

### Checks after the round-5 fixes

Worker pytest, node tests (59), `tools/step2` tests (14), playbook sync check, web typecheck and web tests (511 + 42 + 122 + scripts): all pass.

## Round 6

Ten fresh reviewers (from here on with the newer model the owner chose). Result: NOT clean (14 Major, no Blocker). All fixed or settled.

### Earlier fixes that had to be corrected

| # | Finding | Fix |
|---|---|---|
| 46 (again) | The "forced once" mark of a settled twin was lost on every full apply and never set when the plain write filled the twin | Kept by `apply`; set after a plain write of the settled price |
| 59 (again) | The blind upload on an unread document list went against the owner's rule (2026-12-14) and could upload a second time when the case holds PDFs from another batch folder | Reverted: read once more, then go on without uploading, as the owner decided |
| 64 (again) | Any other label cancelled a running deep scan | Each label has its own concurrency group; a skipped `deep` beside the real one is accepted |
| 65 (again) | The stop time was the moment the row was priced, so a 完成 pressed later in the same run still confirmed it; a row missing before anybody saw the stop was recorded as removed by the person | The stop is stamped when the run that shows it ends; a missing row stays a stop when the press came before it |
| 61 (again) | The crash hook printed the whole stack (with the Merimen address and session); upload, model-list and report tabs were still left open | One line, address removed; those tabs and the upload popup are closed |
| 60 (again) | `setqty` ignored `Name#n` keys and said nothing for a key with no row | Counts rows like `applyall`; prints `NOT SET <key>` |
| 63 (again) | Stripping the plate in one place only gave one case two plate keys and let `../..` through again | One cleaning for all parts; a plate that is not letters and digits stops with its own message (not "pending RC") |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 67 | Major | A plate outside the old Mac pattern (4+ letters, 5 digits) crashed Phase A on every try | FIX: plates given on the command line are loaded by name |
| 68 | Major | Accident postcode taken from a party in another town or state (shared state name or street word) | FIX: state and common street words ignored; a party in another state never counts |
| 69 | Major | A reference price could be another part's ("Radiator" took "Radiator Hose Upper") | FIX: only position words may be extra; otherwise the next tier |
| 70 | Minor | Login check: a blank page twice read as a logout (now read once more); the first message box counted while hidden; the retry time compared as local time; an unknown screenshot gave 500; the hinge qty guard left after #60 | FIX |

### Settled in round 6, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S23 | Nit | Accepted: the Mac clock and the database clock are compared for a price stop (both kept in sync by the OS); the money indexes are not in the build gate (cannot see production from here: owner to confirm 0011 and 0020 are applied); a skipped `deep` check beside the real one; Home does not refresh by itself while only naming; uploads, billing and login-card polling details; admin page text and estimates; slow-step log lines; plate wait and lost-claim take-back retries; `labour_all.json` holding plate keys (owner to decide) | KEEP: none changes money or a case's result in a likely path |

## Round 7

Ten fresh reviewers. Result: NOT clean (16 Major, no Blocker). All fixed.

### Earlier fixes that had to be corrected

| # | Finding | Fix |
|---|---|---|
| 65 (again) | The price-stop time was never stamped: `parse()` rewrites the PRICE STOP line before the stamp looked for it | Stamped from the parsed result (`applied.hard`) |
| 46 (again) | A price write counted as landed when the output only lacked "LOGGEDOUT"/"Error" | `landed()` reads setprices' VERIFY line back, for plain and forced writes |
| 60 (again) | The hinge quantity guard missed a bracket-free part name | Guard matches the name with or without the bracket |
| 70 (again, passive check) | The passive login check called a failed or hung read a logout (so the second read never ran, and a hang crashed the script) | Only a login / time-out page is LOGGEDOUT; anything else NOTLOADED; 20 s fetch limit; a timeout is "not read" |
| 61 (again) | The upload popup was closed while a slow upload was still running | An unconfirmed popup is closed only after its uploads end (max 240 s) |
| r5 selcat2 | The "not loaded" test on Select Parts stopped every case whose model has no catalogue | Loaded = any CP/CL/CLR/CM box or Next/Save, as selstate |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 71 | Major | "Read again" charged a case that was never charged (made while charging was off) | FIX: a retry charges only a case with a debit, or one never read (as scanCase counts paid) |
| 72 | Major | One transient worker crash, then a later stop of the same job row, made a worked case deletable with a refund | FIX: the "Worker error" line is written only when the job is given up, as RECLAIM_SQL |
| 73 | Major | A due rules pull waited without limit for one hung script and held every other case of the host back | FIX: the pull waits 10 min at most, then runs on the current commit and is tried again after another PULL_DUE |
| 74 | Major | Failed-save screenshots (names, NRIC, addresses) stayed on the Mac mini for ever | FIX: `purge` removes `rep_/creg_<PLATE>.png` |
| 75 | Major | The build gate did not know table `login_authorisations` (0024) | FIX: added to `NEED_TABLES` |
| 76 | Major | Leaving the photo page during an upload lost it silently; a rename that threw left the photo busy; a "saved" answer with no photo counted as saved | FIX: leave warning while uploading, 完成 waits for uploads, busy reset in finally, no-photo answer = not saved |
| 77 | Major | A plan issue edited or closed after a PR never re-ran plan-gate; plan-review could not re-run it | FIX: plan-gate listens to issue edits/close/unlabel; plan-review re-runs the gate of PRs naming the issue |
| 78 | Minor | `strix-deep` sender check, `setqty` crash hook, workshop Lookup popup left open, token route 500 on a bad body, no test for the unknown-shot 404, `plate_unusable` shown as Try again | FIX |

### Settled in round 7, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S24 | Nit | Accepted: credit pre-check vs split by zip size (no money lost); the pending-order cap can be passed by parallel clicks (each order is its own bill, credited once); `emptycond` "not read" wording; hand-run scripts (`setmodel`, `branchopts`, `wslookup`, `untick`) tab/exit nits; `listphotos`/`esttotal` listed but unused; the plate-wait `repo.apply` nit | ACCEPTED |

## Round 8

Ten fresh reviewers. Result: NOT clean (12 Major, no Blocker). All fixed.

### Earlier fixes that had to be corrected

| # | Finding | Fix |
|---|---|---|
| 46 (again) | `landed()` accepted a twin when ANY row of that text showed the price; the manual copy row often has the same text and already holds it | Every row of that text must show the price |
| 76 (again) | The upload guard was one flag per case: a second desk's upload ending cleared it while the first still ran; Undo took a 200 with a lost answer as saved and crashed | A count per case; Undo with a lost answer says it failed, reloads, still sends the queued pick |
| 61 (again) | The upload popup drain could push a run past phase_a's 2400 s limit (a crash stop) | One drain budget per run; phase_a treats a run that ran over as "unconfirmed" |
| 74 (again) | The planner could read other cases' failed-save screenshots | `rep_*.png` / `creg_*.png` denied to the planner |
| 77 (again) | A plan edited after its reviews still passed the gate; the `edited` trigger did nothing | The gate reads the plan's last edit time and wants reviews and «Reviews resolved» after it; `edited` trigger dropped |
| 12 (again) | A job that kills the worker process was put back after every restart, for ever | The restart take-back fails a row on its third counted try, with the crash line |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 79 | Major | The case page never showed a worker stop ("Nothing for you to do now", or a price stop sent to the photo desk) | FIX: a stopped case goes to the first page, where its sentence and fix button are |
| 80 | Major | `finish.py` ignored a crash of `fillprices.py` (prices not written, nothing said) | FIX: exit code read; a "PRICES NOT WRITTEN" note on the ready event |
| 81 | Major | The payment recheck asked the newest orders first and could miss an old paid order on all three nights, answering 200 | FIX: oldest first; a run cut short answers 500 |
| 82 | Minor | `createpar2` popup on a throw, admin flow route cached check, token route array body, a settle test that could not fail | FIX |

### Settled in round 8, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S25 | Nit | Accepted: two plate-cleaning rules (every writer stores A-Z0-9 only); Try again gives one automatic retry instead of two; the screenshot sweep is keyed by plate; one DB error in the follow-up loop ends that pass; admin "stuck" count and other admin display nits; schema.ts behind hand-written migrations; CI minute spam by comments; Liberty region from a street name; hand-run script nits (setcond, rcshot, pricegrab, revokephotos, relogin.example, miscfix, labour_predict, learning); `CREDITS_ENFORCE` not on Health; "Replace files"+"Read again" pressed together; keep-open batch by bytes | ACCEPTED |

## Round 9

Ten fresh reviewers. Result: NOT clean (13 Major, no Blocker). All fixed.

### Earlier fixes that had to be corrected

| # | Finding | Fix |
|---|---|---|
| 79 (again) | The case table still showed a stopped or crashed case as "Working…" and kept refreshing; the redirect lost which case | The line says the stop (or "something went wrong on our side"); redirect to `/dashboard?open=<id>` |
| 80 (again) | A logout inside fillprices (exit 75) was taken as fine: the case reached "Ready to submit" unpriced; a time-out left setprices running | Exit 75 ends finish.py with LOGGEDOUT (the job is put back); fillprices runs in its own process group, killed on time-out |
| 61 (again) | After an upload time-out the second try could send the same PDF twice; an unconfirmed file left the row count stale, so the next file was "confirmed" by it and its popup cut off | No second try after a time-out; the count is read again after an unconfirmed file; the confirm wait shares the run budget |
| 77 (again) | Dropping the `edited` trigger left a PR green after its plan was edited | `edited` back: the gate wants reviews after the last edit |
| 81 (again) | The payment recheck's 60 slots could all go to old unpaid bills, with a 200 answer | One row more is read; more pending than 60 answers 500 |
| 12 (again) | Jobs cut off by a deploy counted as tries and failed with the crash line on the third deploy | The slots stop gives cut-off jobs back with the try not counted |
| 72 (again) | A photo-model crash left a worked case deletable with a refund | A photo-model crash is mended once 完成 was pressed or Phase A ran |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 83 | Major | A photo import that clashed with a desk upload lost the rest of its photos and did not take 完成 back | FIX: on a clash the desk's rows are read again and the photo retried; 完成 is taken back whenever a photo was added |
| 84 | Major | The Myvi "Tailgate, not Boot Lid" rule never ran on the worker (its data file is not in git) | FIX: committed `body_families.json` (no customer data) read first |
| 85 | Major | Two playbook lines still told people to use dsp_getfile, which CLAUDE.md and 00 forbid | FIX: struck through with the reason; copies synced |
| 86 | Minor | Undo with a lost answer sent the queued pick on a stale version; the photo-model email named Claude; the planner beside the photos started after phase_b.py had ended; tests for the PRICES NOT WRITTEN note and the body table | FIX |

### Settled in round 9, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S26 | Nit | Accepted: PLATE_AHEAD vs SAME_CAR on a failed case with a Merimen case (within one org); stuck mail keyed by job id / long photo run; keepalive child env; settings dir in /tmp; systemd unit is the old host's; Pending-for-Approval check before finish writes (needs a person acting out of order); retry limit / time budgets in two places; uploadphotos UNFINISHED line; hand-run scripts (deldocs_ui, editpol); paste tick; fixCaseData change list; admin nits (hard-test /admin, platforms time zone, wipe-user window, to-do text); keep-open/purge 200 on a cut run; credentials consent count; toyyibPay host in live mode; discard vs import; seal round-trip test; smoke login bot check; CI re-run `|| true`, title edits, 4WD token, loop-ui switch, Dots spend cap | ACCEPTED |

## Round 10

Ten fresh reviewers. Result: NOT clean (11 Major, no Blocker). All fixed.

### Earlier fixes that had to be corrected

| # | Finding | Fix |
|---|---|---|
| 72 (again) | The photo-model crash rule still let a case already made in Merimen (Phase A stopped, or 完成 taken back) be deleted with a refund | Mended once the case has a Merimen id, a Create was pressed with no "nothing made" answer, or a Phase A/B job was made after the crash; never by `photos_done_at` |
| 80 (again) | fillprices in its own process group escaped the worker's stop: two saves could hit one estimate after a deploy | Back in the worker's group; on its own time-out its children are killed, then it |
| 61 (again) | uploadpar past its 2200 s limit still started new uploads and closed them 3 s later; phase_a did not know and sent again | No new upload past the limit; RANOVER makes phase_a skip the second try |
| 79 (again) | The case table said "Working…" for cases waiting for the workshop Confirm or a login | Same order as the first page: Confirm the workshop, then "Waiting…" |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 87 | Major | A rules change threw away the person's settled price answers (typed price, row removed in Merimen): the deleted row came back, the price was asked again | FIX: settled answers of the same case are kept; only other values are priced again |
| 88 | Major | A logout while reading the worklist became a person stop with a wrong instruction | FIX: wl.mjs prints LOGGEDOUT (re-login and read again) |
| 89 | Major | An upload chunk the form showed short was skipped and the next chunk uploaded past the gap | FIX: an aborted chunk is read again and resumed like a cut upload |
| 90 | Major | The plan gate stayed green after a later Grok/Dots review that was not clean | FIX: a new review comment re-runs the gate |
| 91 | Major | The Dots monthly cap stopped counting after 1,000 comments in a month | FIX: a full read counts as the cap reached (fail closed) |
| 92 | Major | Playbook 00 still said "max 2 login tries" against the owner's no-limit rule | FIX: struck through, pointing at 06; copies synced |
| 93 | Major | A fillprices crash passed with only a note, no second try | FIX: tried once more (rows read afresh), then the note (owner 2026-12-06 rule), recorded in DECISIONS.md |
| 94 | Minor | Stop sentence rule copied in two pages; give-back on stop untested and unbounded; `attempts` unbound in a queued outcome; empty chkorder / vmodel output crashed Phase A; photo register with a lost body said "failed"; `?open=` stayed in the address; README 9222 line, .env.example lines; body-family test now checks the wiring | FIX |

### Settled in round 10, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S27 | Nit | Accepted: hung job given back uncounted on each deploy; give-back racing a finishing outcome (scripts may run twice, S9); dead OTP hold branches; recheck-payments pages only 60 (500 alerts); third import clash throws; queued/cancelled later job blocks delete; read-again 20 s false "could not start"; dead NeedCard branch; import leftover copies (30-day purge); planner tests; doomed planner join; photo_stage with tampered; save-time OTP email text; slim_brief lock; brief.md hinge clause; photos.py upload time-out; rc_api unbound err; setqty/emptycond guards; uploadpar crash hook; relabel exit code; dumpmodels logout; listprice usage line; backfill-qc; platforms credit time zone; wipe email in URL (the lookup is a GET by design); Anthropic truncated reading; CI key exposure to same-repo writers; run re-run by branch name; heading regex; guessed city from street; fix-loop token (switched off) | ACCEPTED |

## Round 11

Ten fresh reviewers. Result: NOT clean (1 Blocker, 9 Major). All fixed or escalated.

### Earlier fixes that had to be corrected

| # | Finding | Fix |
|---|---|---|
| 72 (again) | On the production Mac path no "Create pressed" event is ever written, so the delete guard and pop-up warning never fired | The worker writes "Create was pressed … a Merimen case may exist" when phase_a.py left its mark with no id back; the website also reads phase_a.py's own "may exist / not created again" stop lines (MAY_EXIST), tested on both sides |
| 89 (again) | An aborted FIRST photo chunk stopped the case ("reads 0 after an upload ran"); a crashed chunk still read as success | A first chunk that sent nothing trusts two agreeing reads of 0; a crash or an unread upload state prints ABORT batch, so the chunk is resumed |
| 61 (again) | RANOVER was missed when the file cut at the limit was the plate's last | Said after any unconfirmed file closed at the limit |
| 79 (again) | The case table's order still differed from the first page's | The same order as the first page (failed read, documents, stop with a fix, workshop, photos, other stops, our failure, worker state) |
| 94 (again) | A lost register answer said "Nothing was added" | "No answer came back for N photos: the list shows the ones that arrived", and the line is refreshed |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 95 | Blocker | A file dropped on an open case window quietly started a new, charged case | FIX: while a case window is open the page-wide drop is off |
| 96 | Major | The Step 2 planner could write another case's plan or catalogue in the shared plan folder | FIX: each run writes in its own private folder; every file of the shared folder is denied; the plan is moved into place after the run (REVISE edits a copy) |
| 97 | Minor | SIGSTOP before the time-out kill of fillprices; hinge comments kept over a rules change; a re-upload round stops on a short form; car-model report rows kept when vmodel prints nothing; Platforms page shows the live bought credit and warns under US$5; `?open=` removed after Next patches history; plan-gate re-run reads an indented Plan line; honest Dots pause text; give-back budget leaves room for one call; rules-change test; held intake row made when the hold update failed | FIX |

### Settled in round 11, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S28 | Major | An open case that is never finished (a stop no one fixes, a withdrawn claim) blocks every other firm's case of the same car for ever: there is no "close case" and no time-out | ESCALATED to the owner (product decision: a "close case" button, or release after N quiet days) |
| S29 | Nit | Accepted: planner-beside progress tick; head start pid reuse; half-written draft read; duplicate account name in MRM_PORT_ACCOUNTS; give-back racing an outcome; pool wait_idle naming; text-only relogin test; Dots paused by 1,000 public comments (fails closed); `/review` prefix; 30-day re-run limit; jev colour cache; credit pre-check on same-size zips; keep-open count; large file buffering; checkout host fallback; toyyibPay response shapes comment (to be checked with a real sandbox reply); old-case Phase B; desk reorder/add-part lost body; billing failed/expired banner; admin cost nits (monthly after the grant, analytics paging, users list counts, doorbell comment, row keys, wipe NaN); purge of plate-keyed screenshots; hand-run script nits (build_report workshop, pricegrab2, tickparts/delrow_price/dedup hooks) | ACCEPTED |

## Round 12

Ten fresh reviewers. Result: NOT clean (0 Blocker, 9 Major). All fixed or escalated.

### Earlier fixes that had to be corrected

| # | Finding | Fix |
|---|---|---|
| 89 (again) | "ABORT batch" now also meant a crash or an unread state AFTER Start upload, so a first chunk could be uploaded twice; a crash before the script's handler still counted as a done chunk | Only "ABORT batch (nothing sent)" (form short or crash before any Start upload in that call) trusts two reads of 0; the crash hook is registered first; a chunk is done only when the script's closing "docs now" line came out. Tested (nothing sent / crashed / state not read / form short / no closing line) |
| 96 (again) | The deny rule `s2/*` could cover the run's own folder inside s2 (gitignore matching), so every planner run could end "wrote no plan"; the brief's REVISE text still named the s2 file | The private folder moved beside s2 (`s2_runs/`); the copy of the live plan is dated before the run; the prompt names the run's own plan file |
| 72 (again) | The "Create was pressed" line was written when only the form had been filled (no Next); MAY_EXIST matched the sibling case's stop and info lines and never cleared | The line needs phase_a.py's `create_next_` mark; MAY_EXIST matches only this case's own sentences, and a later `create_cleared` clears it. Tested (sibling, cleared) |
| 97 (again) | Low bought credit only showed inside the cost note | The Anthropic tile gets a warning and turns red under US$5. Tested |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 98 | Major | setcmt.mjs called AddCmmt on rows that already had a comment box (manual copies), the Mac b19 blank-comment failure | FIX: the existing box is used, AddCmmt only when there is none |
| 99 | Major | An idle open case could lose its files ~24 days after its last activity | FIX: after the first write a case is written again when it had any activity after its last write, so files last 30+ days after the last activity |
| 100 | Major | CI passed with a broken phase_a.py (tests skip on import errors) and never parsed the Merimen scripts | FIX: CI compiles tools/batch and tools/step2, runs `node --check` on every .mjs, and the three phase_a fixtures fail instead of skipping under CI; a missing web/package.json fails CI |
| 101 | Minor | Case table put "checking" before a Chrome wait; a 5xx on photo register said "failed"; the intake hold is tried twice before a held row is added; three readers crashed on a cell with no text node; text-only logout after the upload; DECISIONS.md give-back budget | FIX |

### Settled in round 12, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S30 | Major | A PR can edit its own `plan-gate.yml` / `ci.yml` and turn the required checks green | ESCALATED to the owner: needs a repository rule (CODEOWNERS on `.github/**` with required owner review, or required workflows) that only the owner can set; moving the gate to `pull_request_target` changes how its re-runs are found and was not done blind |
| S31 | Nit | Accepted: give-back margin vs DB time-out (fits under the supervisor limit today); restart not counted as "resumed" (old in-worker path only); keepalive comment; download threads at stop; test_slots env dependence; Platforms expired-grant meter colour and pending spend; purchasedAsOf day split; truncated analytics; wipe audit row on a late-file error; RANOVER per plate; chklogin error page; listprice usage line; two simultaneous new cases both refused; refused-case blobs left for the 30-day rule; step drop-down cache; sub-folder split; import place on save error; refresh during desk upload; desk window reopening; stand-alone desk drop; reset-password lost answer; Grok review authorship; gate re-run while running; NaN photo row; retired fix-loop checks; checkall HINGE regex; add_missing raw rows; sandbox case id in two hand-run scripts | ACCEPTED |

## Round 13

Ten fresh reviewers. Result: NOT clean (0 Blocker, 7 Major). All fixed.

### Earlier fixes that had to be corrected

| # | Finding | Fix |
|---|---|---|
| 89 (again) | An upload still running after the script's 900 s wait was closed and counted as done; the one-photo re-upload's 600 s limit killed the script mid-wait (tab left open, photos.py crashed) and did not need the closing line | "ABORT batch (upload not finished)" when uploads are still listed, no next group behind an unconfirmed one; re-upload limit 1200 s (also Phase B), a time-out is a stopped re-upload, and the closing line is required there too |
| 97 (again) | A slow Anthropic answer dropped the kept credit reading, so the low-credit warning vanished; with no reading after 23 Dec the tile still counted the ended free credit | The page falls back to the kept copy (up to 1 h); with no reading the grant's end (from the config, 00:00 UTC) makes the whole month paid, the free meter goes, and the tile asks to check the bought balance. Tested |
| 100 (again) | CI still never compiled the photo-model script and skipped the naming test on an import error | predict_case, zones, build_priors, name_rules, name_map and naming.py are compiled; the naming fixture fails under CI |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 102 | Major | A lot or house number in an address with no postcode was taken as the postcode (wrong city/state, a false "from the postcode" note, a party's lot number as the accident postcode) | FIX: only the last 5-digit group followed by town/state words, and only when its state agrees. Tested |
| 103 | Major | A case already past 完成 and paused for a Merimen login showed "your turn to name the photos" and stopped refreshing | FIX: waiting_user is the user's turn only before 完成, and the page keeps a slow refresh in waiting_user |
| 104 | Major | A loose file in the parent folder merged two car folders into one charged case | FIX: the loose file goes in the unnamed group (reported), the cars stay separate. Tested |
| 105 | Minor | Planner run folder removed after every run; prompt names a real path; a test wrote outside its temp folder; a test pins the backdated plan copy; keep-open test pins "activity after the last write"; release procedure for a "Next pressed" case on the Mac path (remove both marks AND add create_cleared); README slot limit and port; applyall comment reader guard; dead condition in upload.ts | FIX |

### Settled in round 13, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S32 | Nit | Accepted: wait lines for chrome_wait/create_busy each minute (auto Chrome off in production); downloads before the session check; 404 retries; doorbell keeps Neon awake for non-claimable queued jobs; bare int() errors in config; manual_price.py is old-path only; agent settings folder owner check (per-user temp on the Mac); Jev rows in the Users AI cost; Jev `in` check; migrate.ts without a transaction (hand-run with the owner's OK); read-try count over the case's life; Replace files + Read again in the same instant; zip-split lock by size; discard of another tab's in-flight upload; import name order on early returns; unreachable branches in case-detail / view; LOGGEDOUT first chunk resume; intake.py legacy imports; rc_api page index; manual-prices test name; apply_plan CP value without "@"; plan-gate `labeled`/`reopened` issue events; PICKUP_RE 4WD/DC; NaN guard (S31); stale mac_headstart comments and its second backdating; give-back retries in the pipeline's gate race | ACCEPTED |

## Round 14

Ten fresh reviewers. Result: NOT clean (0 Blocker, 9 Major). All fixed.

### Earlier fixes that had to be corrected

| # | Finding | Fix |
|---|---|---|
| 102 (again) | The address-postcode rule still took "LOT PT 12345", "HS(D) 23456", "12345 KG BUKIT" as postcodes, dropped a real KL-block postcode written with "SELANGOR", and the Liberty branch still read any 5-digit group in the place (a lot number in Kemaman gave "Northern") | Title words (PT, PTD, HS(D), GERAN, PLOT, …) before the number and street words after it refuse it; KL, Selangor and Putrajaya count as one area; the Liberty branch uses the same rule. Tested |
| 104 (again) | Two car folders beside a loose file were still sent as ONE case when the drop was re-sent with the button; a wrapper folder (X/X/CAR1, X/X/CAR2) was one case; a loose document in a car folder with two document sub-folders split it | A loose document makes that folder the case; loose photos are looked through and the form refuses to send cars beside loose files (new wording in three languages); a lone wrapper folder is looked through only when a split follows. Tested |
| 103 (again) | A waiting_user page polled every 30 s with no end (the naming turn and every stop), keeping Neon awake; after 完成 it said "creating the case" | It polls only once 完成 is pressed; the line says the Phase B step then |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 106 | Major | The same-plate wait wrote its put-back without the "still ours" guard and without the resend on a lost answer | FIX: through apply_outcome like every outcome. Tested |
| 107 | Major | A failing Step 2 draft (step2_plan.py) in Phase A/B left the previous draft in place as if made on these names; CI never compiled step2_plan.py / partmatch.py | FIX: the old tick/miss files are removed and a NOTE line printed; both compiled in CI |
| 108 | Major | The Mac estimate filler set Grille Front = Broken (owner correction FB438: Cut); the worker port already had it | FIX: the rule in estfill (and so fillempty/applyall), playbook 08 list updated |
| 109 | Major | A Paint Manufacturer popup that never opened left the paint unset with no word (playbook 08: first on the check-before-submit list) | FIX: "PAINT NOT SET" line, shown as a note on the "Ready to submit" event |
| 110 | Minor | worker_restart read as a possible logout; keepalive crash when node is missing; Phase B re-upload time-out crash and no "docs now" check; upload time-out crash in photos.py; naming.py build crash on a row with no name; the NEEDS A NAME stop line cut off past 400 characters; a second open Phase B could be queued; listprice usage line; dead Anthropic constants; stale CI / DECISIONS comments | FIX |

### Settled in round 14, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S33 | Major | The "spare case 22322366" named in CLAUDE.md for Merimen tests is a real claim (TAP9700); the scripts use sandbox 21499064 | ESCALATED to the owner: which case is allowed for tests; the instructions are the owner's to change |
| S34 | Nit | Accepted: a `failed` case with a Merimen case does not hold the plate for the same firm (a deliberate, tested rule; the close-case button follows); pwset calls PWEdit directly instead of clicking the Miscellaneous tab (needs a live Merimen test; now reported when it fails); checkout bookkeeping after a created bill; plan-review concurrency from a stranger's comment; price_lookup exit code; tight make text; Rear Lamp inner/outer; LOGGEDOUT in selcheck/gonext/tickall; crash hook in relabel/reorder; killed re-upload tab; same-name manual rows on re-apply; setqty #n prefix keys; mac_plan folder made before the try; head-start s2_runs location; MANUAL_PRICES strip; cost-report and credit-route nits; save_consent order; email throw in production | ACCEPTED |

## Round 15

Ten fresh reviewers. Result: NOT clean (0 Blocker, 5 Major, all corrections of round-14 fixes). All fixed.

### Earlier fixes that had to be corrected

| # | Finding | Fix |
|---|---|---|
| 104 (again) | Round 14's rules still made one case of two cars when a loose file sat beside a wrapper folder or a loose PDF beside two car folders, and the amber note said "remove" while Upload still made one case | When the folders cannot tell which car a file belongs to, the drop is refused with one clear sentence (move the files into a car folder, or upload one car at a time); a loose file left on a wrapper level stays behind in the unnamed group; the note and the refusal use the same rule. Tested |
| 109 (again) | "PAINT NOT SET" judged only the popup's own answer ("man=?" passed, a lost Save passed); pwset crashed when the custom box was missing | Judged from the page after the reload (manufacturer read and custom = "anything"); pwset returns "noCustom". Note path tested |
| 110 (again) | The upload time-out fix covered only the first of the two upload calls; a killed upload was resumed while its popup might still send | Both calls caught; a run over its limit is never resumed ("NOT re-sent, run again"); the Phase B re-upload also refuses an "ABORT batch" run |
| 102 (again) | The HS(D)/HS(M) title rule never matched (no word boundary after ")") and its test passed for another reason; BATU/KG towns and long state names after the postcode were refused; the KL/Selangor rule was in one place only | Rule fixed and tested on a clean tail; a known town right after the number is accepted; state words are not counted; the same area rule in the city guess and the accident-postcode pick |
| 107 (again) | No draft on an early "no catalogue" return; the planner saw an empty draft as real; the failure note went nowhere | Old draft removed there too; the brief says "DRAFT: none"; "draft plan failed" is a note on the ready event |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 111 | Minor | A paused Phase B and the follow-up path were not counted by the one-open-Phase-B guard; the plate-wait test did not check the guard; keepalive printed "timeout" for a missing node; a test docstring moved; a failed naming.py build was silent; checkall crashed on a missing Select Parts file; download names with ' ( ) * | FIX |

### Settled in round 15, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S35 | Nit | Accepted: a case page kept open during a blocked Merimen login refreshes every 30 s; Neon CU estimate without NEON_API_KEY; bought-credit figure lag between Cost and Platforms; credit null with no spend; keptOrgSpend test; cost-report fallback creditDays; Jev ledger await in the race; wipe revoked_by; credit-route same-size zip; bundle zip read without a cap; smoke log-in without the bot check; toyyibPay test reading; desk final_name re-ruled when the model gave none; APPLYALL paint (flag off); labour_predict own case (hand-run); add_missing (hand-run); cond() order for a spare-wheel retainer bracket; test_side_guard.py not in CI; agent hook on unreadable input (deny list still applies) | ACCEPTED |

## Round 16

Ten fresh reviewers. Result: NOT clean (0 Blocker, 5 Major). All fixed.

### Earlier fixes that had to be corrected

| # | Finding | Fix |
|---|---|---|
| 104 (again) | Round 15 refused the everyday one-car upload "a PDF plus a Photos folder" | The form refuses only when two or more car folders sit beside loose files; one folder plus loose files stays one case. Tested |
| 103 (again) | After 完成, a login the user must fix (rejected password, locked account) showed "the system logs in again by itself" and "nothing for you to do" under the red login banner | The step line says the login needs the user and the "nothing to do" line is hidden while the login banner shows |
| 102 (again) | Round 15's KL/Selangor rule in the city guess took a town named in a road ("Jalan Klang Lama" in KL gave Klang; "Jalan Kuala Lumpur-Ipoh, Rawang" gave Kuala Lumpur); "68100 BATU CAVES" (a town not in the table) was still refused | The city keeps its exact state again (the area rule only accepts the postcode); a number whose own state agrees with the state read is kept after a BATU/KG town. Tested |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 112 | Major | The Mac-script installer copied every entry of tools/mrm-bot with `cp`; a stray folder (a `__pycache__`) made it fail and stopped every Phase job; CI never syntax-checked it | Files only; CI runs `bash -n` on it and the Mac setup script. Checked with a folder present |
| 113 | Minor | Naming build failure note without the plate (never reached the case); planner brief showed an empty draft beside "DRAFT: none"; `_fresh_draft` left an old draft on failure; the enqueue moved a case to phase_b over a paused Phase B; keepalive got the worker's own keys; README create-lock line; payments mode "Live"/"live "; tests for the new notes | FIX |

### Settled in round 16, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S36 | Nit | Accepted: 完成 take-back answer not checked after a failed slow save; folder dropped on the desk; precedent index without a lock; fillprices import side effects in tests; test_side_guard dead row; Phase A draft note not carried to Phase B; beside-planner joined after a stop; dead pause/hold branches (S15); price `cache_creation` fallback; jev dead `??`; wipe back link scope; plan-gate on deleted comments; badge rename not normalised; fix_city key; Lemon Squeezy webhook while disabled; id length on four routes; seal test strength | ACCEPTED |

Late round-16 report (Merimen scripts): 2 more Major, fixed in the same commit.

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 109 (again) | Major | PAINT NOT SET was skipped whenever the first page load had no paint editor, even when the reloaded page showed the paint unset; a popup that failed on a re-run gave a false note | Judged only from the page after the reload (paint editor present, manufacturer read, custom = "anything") |
| 114 | Major | A details page that did not load was reported as "filled" (every read null-guarded), so misc prices and paint were never written and estfill was never run again | estfill prints NOTLOADED / LOGGEDOUT and saves nothing; apply_plan then runs it once more; the code-only condition rules are now listed in playbook 08 |

## Round 17

10 fresh reviewers (8 code areas, design, zoom-out). Not clean: 7 Major, all fixed below.

### Earlier fixes corrected

| # | Finding | Fix |
|---|---|---|
| 104 (again) | Round 16 let one car folder holding a PDF plus a loose PDF of another car go through as one charged case | One rule `mixedRefused` (case-groups.ts) used by the send, the drop hand-off and the warning: refused when two or more folders sit beside loose files, or one folder with a document sits beside a loose document; a Photos folder plus a loose PDF stays one case. Tested |
| 112 (again) | `bash -n a b` parses only `a`: the Mac setup script was never syntax-checked | One `bash -n` per file |
| 102 (again) | Round 16's "state agrees" branch let "24123 KG BUKIT BESAR" (Terengganu) pass as a postcode | A street word right after the number is a lot number, state or not; BATU counts only before a name ("BATU CAVES"). Tested |
| 109 (again) | The reload after the details Save that did not load printed no PAINT NOT SET and no LOGGEDOUT | estfill checks that page too: NOTLOADED / LOGGEDOUT, exit 1, apply_plan runs it once more; a Session Timeout page counts as logged out |
| 103 (again) | The step line said "enter the login again" when the details were incomplete or a phone code was asked | Same key as the login banner (`pf.needTitle`, else `loginLine`) |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 115 | Major | A plan quantity matching no row (`NOT SET <key>` from setqty) was silent: wrong quantity, no note | apply_plan prints `<P> QTY NOT SET <key>`; QTY NOT SET, comment NOT SET and ESTIMATE DETAILS NOT SET are notes on the ready event (carried over a finish-only run). Tested |
| 116 | Major | reportpar's red-box filler picked the first option of an empty required dropdown (labour type, city, state) and the report showed ✅ | Still saved (owner: never stop at a Merimen step), but `<P> REPORT FIELD GUESSED: <field>` is printed and becomes a note on the case |
| 117 | Major | The create submit run pressed Next even when its own workshop Lookup found nothing | Refused with `: ERR workshop not selected on the submit form, Next not pressed` before the create mark |
| 118 | Major | A second firm with no Chrome of its own waits for ever in silence (login check put back as shared_chrome / no_account) | WORKER_ALERT_EMAIL is mailed once per org; the real fix (WORKER_CHROME_AUTO rollout, plan #254) is for the owner. Tested |
| 119 | Minor | platforms-live read PAYMENTS_MODE raw; draft-plan failure notes kept a broken tail; `_fresh_draft` could delete a newer draft; head start could plan from an old catalogue file; toyyibPay used only the first success row; brief.md price order; roof lining rule missing from playbook 08; alerts file handle; test fuse not reset; dead `photosTodo`; MRM_PORT_ACCOUNTS missing from .env.example; rollback command without HOME | Fixed as described |

### Settled in round 17, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S37 | Nit | Accepted: apply-path phase_b status over a paused Phase B (display only); enqueue guard test; sync.sh collect leak pattern and npm install (hand-run); model swaps with an empty vehicle (tests pin today's naming); waiting_user with 0 photos; case-credit races (S10); Phase B put back after 完成 undone (ms window, scripts are re-runnable); selcheck/tickall/gonext LOGGEDOUT words; narrpar saves twice; applyall paint check (flag off); worker-beat pagination; LEASE_SEC duplicated; agent retry sleep vs STOPPING; settings file pile-up; relogin int cast; the postcode rules should later be frozen behind a table of real addresses | ACCEPTED |

## Round 18

10 fresh reviewers. Not clean: 1 Blocker and 8 Major, all fixed below.

### Earlier fixes corrected

| # | Finding | Fix |
|---|---|---|
| 113 (again) | Blocker: the round-17 "draft plan failed" lines used a same-quote f-string, a SyntaxError on Python before 3.12: on the Mac mini every Phase A and Phase B would have stopped | Single quotes inside; CI now compiles every production Python file on Python 3.9 too (checked here with 3.9.25) |
| 116 (again) | REPORT FIELD GUESSED never reached the ready event; a re-run found the field filled and lost the guess; only labour type / city / state were told | Phase A keeps the guesses in phase_a_notes_<P>.json (kept after done, never shrunk) and shows them on its event; Phase B adds them to the ready event; every guessed dropdown is told. Tested over two runs |
| 115 (again) | A setqty that never ran (page not loaded, crash) set no quantity and said nothing; ESTIMATE DETAILS NOT SET also fired after a good Save | Every planned quantity is told as QTY NOT SET when setqty printed no `set` line; the details note only on "estimate details page did not load". apply_plan's comment note is tagged `APPLY comment NOT SET` so finish.py's own comment lines are not carried over |
| 118 (again) | The no-Chrome mail fired on one blip, was never cleared, and stayed off silently without WORKER_ALERT_EMAIL | Filed after 3 put-backs in a row, cleared once the org's login check passes (kept across restarts until then), start-up warning when WORKER_ALERT_EMAIL is empty, test state reset |
| 104 (again) | A loose photo beside a wrapper folder of two cars (All/A + All/B + x.jpg) went out as one charged case with no press | Refused too: the named group's own files splitting into cars counts as several. Tested |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 120 | Major | reportpar matched dropdown text as a regex: "Pulau Pinang (Island)" never matched, so every Penang party got the first state and city | Exact text first, then the pattern, then the escaped pattern |
| 121 | Major | listprice not run, or catalogue prices still off after its Save, reached the ready event silently (only in the summary) | finish.py prints `<P> CATALOGUE PRICES STILL OFF / NOT CHECKED`, both notes |
| 122 | Major | "Badge follows the car" turned a correct Inokom HYUNDAI, Naza KIA / PEUGEOT or BMW MINI logo into INOKOM / NAZA / BMW (playbook 11: the logo on the car) | Rebadge makes keep their badge; "BMW MINI" is the MINI brand; same on the website side. Tested both sides |
| 123 | Minor | toyyibPay row that pays this order's amount is preferred | Fixed |

### Settled in round 18, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S38 | Nit | Accepted: Jev month spend not on the Platforms tile; wipe held-list race; jev ledger await; flow placement after 完成; `_fresh_draft` keeps a partial draft written in its own failed run and has no file test (phase_b drafts again); head-start snapshot before popen; schema check on fork PRs; fillprices ignores price_lookup exit; NaN guard in predict_case; rule renames without the confidence cap; step-9 rules with conf 1.0; leave warning on a missing-document upload; drop on the standalone desk; stopped case desk redirect; zip credit pre-check by size; read-again hold double failure; login banner sub-line after 完成; logout words in cmtread/emptycond/selstate/miscread/selcat2; estfill crash path; finish.py's own qty writes; three copies of the draft-failed text | ACCEPTED |

## Round 19

10 fresh reviewers. Not clean: 5 Major, all fixed below. No Blocker.

### Earlier fixes corrected

| # | Finding | Fix |
|---|---|---|
| 104 (again) | A wrapper folder of two cars dropped beside another car folder (CFE4197/ + Batch2/{JMS1491,ABC1234}/) went up as one charged case of two cars | Any named group whose own files split into cars is refused, loose files or not. Tested both layouts, and the one-car-with-sub-folders case |
| 115 (again) | A setcmt run that died (page not loaded, crash) set none of the plan's comments and said nothing | Every planned comment is told as `APPLY comment NOT SET … (setcmt did not run)` when setcmt printed no VERIFY line |
| 118 (again) | A failed holder check (a DB blip) was reported as shared_chrome, so three blips mailed "no Chrome of its own" | The failed check is its own reason, holder_unknown, which never files NO_CHROME. Tested |
| 122 (again) | The web side's unsure mark for a bare logo on an Inokom / Naza had no effect ("Grille Badge (INOKOM)" is not a Merimen name) | The dead line is removed; the test pins that the LOGO name stays for the user |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 124 | Major | agent_guard.py (the planner's PreToolUse hook) crashed at import on Python 3.9, so its env/key/cookie block was silently off | `from __future__ import annotations`; CI runs the hook on 3.9 and checks it blocks (exit 2); the 3.9 compile list now covers every production file; setup.sh checks the worker Python is 3.10+ (numpy 2.2 needs it) |
| 125 | Major | A case waiting for its own user's workshop Confirm held another firm's case of the same car with no end (same-car rule 4) | Rule 4 asks the claim's workshop gate of the earlier case; the website copy and the no-workshops fallback follow. Tested on the real schema |
| 126 | Minor | A photo-model crash after a Phase A stop took that stop's place on the case line (wrong button, Details save no longer re-ran it) | The stop line never comes from a photo_model event |
| 127 | Minor | No startup line when RESEND_API_KEY or EMAIL_FROM is missing (every mail fails quietly) | Start-up warning. Tested |
| 128 | Minor | Taking 完成 back was refused while photos upload; the photo window reopened by itself after the user closed it; listprice treated a 0.00 list price as a real price; toyyibPay fix #123 had no test that could fail | Only a send waits for the upload; the window opens by itself once; a 0.00 list price is left alone; one toyyibPay test |
| 129 | Minor | Phase A guesses came before the Step 2 notes; a TEST run (writes off) stored guesses; a finish.py listprice crash left the plate clean; slim_brief could crash on a file removed mid-sort | Order fixed; guesses kept only when writes are on; DIRTY set; mtime read safely |

### Settled in round 19, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S39 | Nit | Accepted: phase_a_notes never shrunk (a guess fixed by hand still shows until the case ends: safer to over-tell); old untagged "comment NOT SET" plan notes lost once at deploy; REBADGE / BMW MINI hand-copied in Python and TS (two lines each, tested both sides); scan-case success path waits for the photo import and its budget starts in scanCase (recovered by the held intake job); step drop-down ticks cached per status; full-page desk has no file drop; untick.mjs double press (hand-run reset only); Anthropic monthly figure after grant expiry; no apply_plan / finish print tests; repeat_check dead compare; strix-summary run.json; price_lookup fam() case; worker_restart waits 60 s |

## Round 20

10 fresh reviewers. Not clean: 1 Blocker and 6 Major, all fixed below.

### Earlier fixes corrected

| # | Finding | Fix |
|---|---|---|
| 104 (again) | Blocker: Upload sent one case per folder before asking the refusal, so a wrapper of two cars beside another car folder still went up as one charged case of two cars | `sendPlan` asks the refusal first, then one case per folder; Upload uses it. Tested through the same decision |
| 104 (again) | One car folder with police/ and rc/ inside went up as two charged cases | Folders found by looking inside ONE dropped folder are cars only when the ones with documents are named by plate; the message now says so in all three languages. Folders dropped side by side stay the user's own split |
| 115 (again) | A setcmt Save that did not land still counted as written (VERIFY was only checked to exist); finish.py never looked at VERIFY | `cmt_verify.missing` compares the plan's comments with the page read back after Save; apply_plan and finish.py turn a missing one into a `comment NOT SET … (not on the page after Save)` note; no duplicate notes. Tested |
| 118 (again) | A failed login list read (others_on_port) was still reported as shared_chrome; the "3 in a row" counted any reason | Both are holder_unknown; NO_CHROME needs 3 put-backs of the same reason in a row. Tested |
| 125 (again) | A firm waiting for a Chrome of its own (another firm owns it, or none is mapped) still held another firm's case of the same car; the no-workshops fallbacks broke | Rule 4 skips a firm whose session waits with shared_chrome / no_account; `chrome_work` and `same_car_waits` use the no-workshops form before migration 0019; website copy follows. Tested on the real schema |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 130 | Major | The car model and insurer branch were set after fixed waits; a slow list left the model blank or wrong and the log said it was set | The select waits up to 20 s for its option and reports 0 when it is missing; the branch is tried again; the submit never presses Next when the model on the form is not the planned one (an ERR create note, the case is not made) |
| 131 | Major | A second manual copy of one name (WUH1984 Door Striker Rear LH + Rear RH) was never added, and the check after apply could not see it | addparts and `missing_after_apply` count per name. Tested |
| 132 | Major | finish.py's Front Panel Upper side-comment removal used a key setcmt never matches, and said "taken off" anyway | Full-text key; what did not change is told as a note |
| 133 | Minor | The naming.py STOP line printed a Python list; sync_check.py was not compiled in CI; cmt_verify is 3.9-safe | Fixed |

### Settled in round 20, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S40 | Nit | Accepted: worker writes a badge name outside the list for a bare logo (the desk asks the user to confirm any name not in the list); photo-model crash still writes the case error (the case line no longer reads it as the stop, #126); Phase B self-retry text after the last try; setup.sh CDP_PORT default; same-car SQL kept in two copies (pinned word for word by a test); hand-run script nits (dumpmodels, branchopts, wslookup, setmodel, showlogin, editpol, untick); createpar2 loose regex on the Mac only; files-route credit race on a refunded zip (S10); split-marks name equal to size; purge scan cost; admin credit tiles with no spend in 30 days; wipe refusal test; check-schema hint text; smoke comment; jev/claim_cost/fix-loop docstrings; naming.py extras opened several times; mac_run comment placement; note-order and writes=False tests; sweep_batches listing; dead r18 line in mixedRefused (kept as a guard) |

## Round 21

10 fresh reviewers. Not clean: 9 Major (some found by two reviewers), all fixed below.

### Earlier fixes corrected

| # | Finding | Fix |
|---|---|---|
| 104 (again) | One car folder named by its plate (CFE4197/Police, Claim, Photos) was refused as "several cars" | A single plate-named top folder whose document folders are not plates is one car and goes up as one case; the form's "several cases" label and the drop hand-off follow the same decision. Tested |
| 115 (again) | cmt_verify matched loosely (a prefix row or any side counted as set); a reload that did not load gave an empty VERIFY, which counted a planned take-off as gone | Exact row names first, `#n` picks the n-th row, side-only acceptance only where setcmt rewrites the comment; setcmt prints `VERIFY NOTLOADED` when the reload shows no estimate and every planned comment then counts as not landed. Tested |
| 118 (again) | A verified firm held as shared_chrome was never mailed | After 10 minutes held it is filed for the NO_CHROME mail; cleared once the firm runs. Tested |
| 132 (again) | A door hinge comment not on the page after Save was only a note, and the "taken off" summary could be empty | A missing hinge comment is a HINGE STOP and its catalogue record is dropped; the summary is printed only when something was taken off |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 134 | Major | A kept Phase A answer overrode the colour and odometer read later from the photos | The case data's colour / odometer win over a kept answer. Tested |
| 135 | Major | dumpmodels waited a fixed 3 s for the model list; a slow load or a logged-out page stored an empty (or placeholder) list for that make for good | Waits up to 20 s for a real option; a list that never loads prints NOTLOADED / LOGGEDOUT and is left out of the merge, which keeps only lists with a real option |
| 136 | Major | One git status timeout or a failed sync.sh install stopped every Phase A/B that started then for good, with no Try again | Those two put the job back (normal tries); a rules-checkout stop now has Try again on the website. Tested both sides |
| 137 | Minor | Photo imports could report done out of order; fillempty guessed "Bent" for a row with no PDS/PTDS; fix-loop workflow put the PR number straight in the shell; agent_guard comment | Imports settle in order; fillempty reads the row's own cell and skips a row with no name; PR passed through env; comment fixed |

### Settled in round 21, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S41 | Nit | Accepted: applyall.mjs per-name count (APPLYALL off in production); dedup_rows PPN fallback (hand-run); credit pre-check and authorisation catch wording; /admin hard test, creditLeft 120 days, cost page time budget, flow.ts comments; plan-gate reuse, sync.sh stale files, 3.9 CI step premise; worker node starts outside the 0.5 s lock (different accounts); no_chrome fallback tests and rule-4 extra coverage; test_mac_run assertion wording |

## Round 22

10 fresh reviewers. Not clean: 9 Major (several found by two or three reviewers), all fixed below.

### Earlier fixes corrected

| # | Finding | Fix |
|---|---|---|
| 104 (again) | A plate folder with its photos (or a PDF) loose beside Police/ and Claim/, or papers in KP1/ KP2/ / "RC 1/", was refused or split into charged cases | Files loose in the plate folder itself are that car's; inside a plate folder only a plate with 3+ digits is another car (the zip rule). Tested |
| 115 / 132 (again) | A reload that did not load after a good Save became a HINGE STOP for every door hinge comment; `#n` keys were checked against the wrong row (a boxless row ahead shifted the count) | setcmt reloads twice and prints VERIFYK: each key read back from the very row it wrote, with the write's own counting. A page not read back is "comment not checked" (a note), never a stop or "taken off". Tested |
| 118 (again) | The shared_chrome mail was never cleared once the firm had its Chrome (mailed again every minute); a break in the hold did not restart the 10 minutes | Seen live clears NO_CHROME too; a 5-minute break starts the count again; mail wording fits both paths. Tested through alerts.check |
| 135 (again) | Phase A treated a placeholder-only stored list as present, and a list that did not load still ended as "pick it by hand" | Phase A uses the same "real option" test as the merge, dumps twice, and a list still not loaded stops as "did not load" with Try again; a missing make prints NOOPTION |
| 136 (again) | A failed sync left the next 2 h of jobs on old scripts (the pull timer was already set); any non-zero git status counted as passing | A rules failure makes the next job due again; only a timeout / no start is transient. Tested |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 138 | Major | A "check" stop the owner fixes on the host or the account (no worker Chrome, tool not installed, credit or usage limit) could never run again and held the same car's other cases | Same sentence, now with Try again. Stops that need a look in Merimen first (a case may exist) stay without. Tested |
| 139 | Major | fillprices copied a manual row's unconfirmed PRICE STOP value onto the other side's catalogue row as "other side in this case" | Only catalogue rows give an other-side price. Tested |
| 140 | Major | A photo named by hand (no model name) was rewritten by name_decisions ("Exhaust Silencer" → "Rear Exhaust Pipe") with no word | It is recorded as the user's name, which naming.py keeps. Tested |
| 141 | Minor | fillempty and the desk's 完成 take-back did not check that their request worked | Checked |

### Settled in round 22, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S42 | Nit | Accepted: rules-checkout lines kept "ours" with Try again (after the owner fixes the host the user needs a way to restart without the database); addparts VERIFY line (nothing parses it); wipe refusal on a dead worker's job (safe side); files-route double submit on a refunded case (no money lost, S10); upload token counted twice near the cap; checks-job crash deletable case and test-run Phase B status (production writes on, worker restarts take back); sync.sh npm install on package.json change; Front Panel Upper rule with no vehicle (matches the model); 3.9 compile list for hand-run mrm-bot .py; add_missing hand-run fillprices folder; take-off on a row the page never showed; finish.py hinge tests beyond cmt_verify |

## Round 23

10 fresh reviewers. Not clean: 7 Major (several found by two or three reviewers), all half fixes of round 22, fixed below.

### Earlier fixes corrected

| # | Finding | Fix |
|---|---|---|
| 115 / 132 (again) | "Not read back" also covered setcmt dying before it wrote anything, so a missing door hinge comment reached Ready with only a note; Front Panel Upper got two contradicting notes; a plain key's read-back checked only its first row | Only an explicit `VERIFY NOTLOADED` is "not checked"; no VERIFY line is "not written" again (HINGE STOP for hinge keys). VERIFYK lists every row a key wrote and each must show it; one note per key. Tested |
| 118 (again) | The mailed mark outlives a restart, so an org seen live after the fix was never cleared and a later loss was not mailed; the 5-minute break was shorter than the doorbell's idle pass gap | Seen live always clears; the break is above the 30-minute idle pass. Tested |
| 135 (again) | A make Merimen does not list ended as "did not load" with a Try again that can never work; a page with no make list printed NOOPTION | phase_a reads NOOPTION and leaves those makes to the "pick it by hand" stop; only a real missing make prints NOOPTION |
| 136 (again) | The pull timer was reset on lasting rules faults too, stalling a busy host | Reset only for a passing failure |
| 138 (again) | A check stop with Try again still said "nothing for you to press" | Its own sentence in all three languages ("press Try again once we have told you it is fixed"). Tested |
| 140 (again) | The lone-side flip still rewrote a hand-named photo (the other place that decides who named it) | Same rule in both places. Tested |
| 104 (again) | Inside a plate folder, W88/ and VCE12/ (two short plates) went up as one case | Only numbered paper folders (KP1, RC 1, IC2, PR1) are papers; other plate names stay cars. Tested |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 142 | Minor | A large photo-model job was mailed as "stuck for 15 minutes" (it never ticks); the purge's decoded compare skipped added-files folders; a stale DECISIONS line said stops have no button; CI did not parse .github/*.sh or scripts/*.mjs; the retired fix loop took a skipped check as a pass; a hand-run test server could read outside its folder | Fixed |

### Settled in round 23, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S43 | Nit | Accepted: a Phase B running while 完成 is taken back can be put back as queued (it waits harmlessly until the next 完成); a put-back that runs out shows the generic "Stopped after N tries" line (Try again works; cause in the case error); dead login_result / cred_blocked branches (S15/S27/S36); Phase A gate-not-ready race requeue counts a try; desk take-back failure message wording; admin switch drops query params, authorisations/errors lists unfiltered, todo lines stale, price table twice, db.test over-long id assert; strix block-prod/paths-ignore comments |

## Round 24

10 fresh reviewers (9 resumed after the weekly usage limit). Not clean: 5 Major, fixed below.

### Earlier fixes corrected

| # | Finding | Fix |
|---|---|---|
| 104 (again) | The round-23 paper-folder list made P1/ P2/, TP1/ TP2/ or JPJ1/ inside one plate folder two or three charged cases, while the same layout as a zip was one case | Back to the zip rule (a sub-folder is another car only when plate-like with 3+ digits), so a drop and a zip agree. Tested (P1/P2, TP1/TP2, W88/VCE12 one case; two real plates two) |
| 142 (again) | Photo-model jobs were dropped from the stuck mail entirely; a hang in the weights download or a file lock (no time limit) blocked all photo naming on the host with no mail | Photo jobs mail after their own 60-minute limit. Tested both sides |
| 118 (again) | The hold's break was fixed at 1900 s while the doorbell idle gap is settable | The break follows the gap in use. Tested |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 143 | Major | The keepalive's "Continue Session" check sat in a template literal, so `\s` became `s` and the button never matched: Merimen sessions timed out instead of being kept alive | `\\s`; the expression is exported and run in a test against a visible and a hidden button |
| 144 | Major | Two identical door hinge rows with a two-entry same-side bracket ([LH Upper,LH Lower]) were both saved as "Upper LH" by setcmt's bracket rewrite, and the side-only read-back passed it | The bracket only rewrites when it names exactly one Upper/Lower for that side |
| 145 | Major | A hinge pair where only #1 landed (HINGE STOP dropped the record) passed silently on the next 完成 with one row commentless | Fewer comments than rows is not the person's answer: the group is written again. Tested |
| 146 | Minor | 68100 (Batu Caves) gave the city Ampang; .env.example described WORKER_ALERT_EMAIL wrongly; a make list that filled late printed NOOPTION (a "pick by hand" stop with no Try again); setqty counted a row with no quantity box as set | Fixed |

### Settled in round 24, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S44 | Nit | Accepted: wipe late-file race with a case created mid-wipe (admin-run, seconds); home page refresh while a case is stopped; billing banner for an order older than the newest 30; reset-link 5xx with JSON reads as expired; toyyibPay test/live host chosen at recheck (only if the mode is switched with orders pending); failed re-read after Phase A refunds (owner money policy, escalated); paused Phase A not counted in open_steps (no path today); a mailed no-Chrome mark kept for a firm never seen live; restart test of the nochrome state file; unreachable `_rows` branch in cmt_verify; Dots spend race across two issues; JEV RC page count on error (JEV_PAGES off); setqty `#n` counting matches setcmt's plain keys; listprice has no NOTLOADED line; narrpar dead `isTL` |

## Round 25

10 fresh reviewers. Not clean: 3 Major (one a half fix of round 24), fixed below.

### Earlier fixes corrected

| # | Finding | Fix |
|---|---|---|
| 145 (again) | The hinge group counted rows left at qty 0, so since round 24 a typed answer on the real row was overwritten and the qty-0 row got half of the pair | Qty-0 rows are not in the group (as checkall and side_guard); keys keep each row's own place for setcmt. Tested |
| 104 (again) | A plate folder holding one third-party plate folder, or files of its own beside plate folders, was refused as a drop but one case as a zip | Exactly the zip rule: own loose files make it that car; otherwise two or more different real inner plates. Tested |
| 144 (again) | "[LH Upper & Lower]" still rewrote both rows to Upper | The bracket part naming the side must hold exactly one Upper/Lower |
| 142 (again) | The photo stuck mail said "15 minutes" and fired at 60 for a healthy 450-photo run | 90 minutes, and the mail states the limit used |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 147 | Major | createpar2 wrote the claimant's insurer and policy while the fields were still disabled (TPOWN ticked later, after the model pick redraws the form), against playbook 02, and nothing checked them before Next | TPOWN first, both fields set again after the model and cover; Next is not pressed when they do not hold the values |
| 148 | Major | Insurer, branch, claim type, initial estimate and policy cover results were ignored before Next (the branch and initial estimate cannot be changed after) | Each is checked; a field not set stops before Next with its name ("ERR … not set on the submit form, Next not pressed") |
| 149 | Minor | fillprices printed nothing and exited 0 when rows.mjs gave no rows (no note); hinge_cmt.py in the price-rules hash re-priced open cases; setqty NOT SET keys with a comma were cut; a mistyped WORKER_HEADSTART kept the paid planner on (now in the start-up report); smoke.mjs ran nothing from a path with a space; checkout's error path could throw; stale comments (folder rule, keepalive, postcode, claim_cost); open file handles in mac_run; a 68100/68000 city test | Fixed |

### Settled in round 25, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S45 | Nit | Accepted: PLATE_AHEAD vs failed case (S26/S34, again); keepalive output not logged and its 10 s kill (the r24 fix makes it click; a longer kill would hold the tick); session_live audit row twice on a replay; head-start pid reuse (S29); keep-open ignores desk-only work; 401 for a session whose org cannot be made; split route org-wide id check; reset-token GET kept for an hour; step list cache per status; 120 s per-try photo upload on slow links; credit pre-check error says "upload failed"; Strix DNS egress; plan gate body-only edits; sync.sh spaces; the authorisations page "not set up" text; check-schema column list; flow.ts comment places; SMOKE_EMAIL copy; narrpar slot 550 not unticked; phase_a step 11 before `_ids_ok.txt` on a first run (prints "not read"); late-job log twice; the shared-Chrome mail machinery is large for one host (to be replaced by a start-up check if touched again) |

## Round 26

10 fresh reviewers. Not clean: 5 Major (four on the round-25 create checks and hinge rule), fixed below, one escalated.

### Earlier fixes corrected

| # | Finding | Fix |
|---|---|---|
| 147/148 (again) | A refusal before Next (nothing sent) stopped the case at once with no retry; the create mark kept its old "before" list, so a case of the plate made later (by hand, or the next claim) could be taken over as this batch's; after a Handling Insurer retry the stop quoted try 1's reason; the initial-estimate and cover lists were read once with no wait; New Policy was not checked; the policy number went into the FILL log | A plate refused before Next is submitted once more at once; when its last try still refused before Next, its marks go; the stop gives the last try's reason; the two lists are polled 10 s; New Policy joins the checks; TPOWN is logged and the policy number is left out. Tested |
| 144 (again) | hinge_cmt read "[LH Upper & Lower]" as "LH Upper" and wrote "Upper LH" for a part covering both hinges | A bracket part with one side and both positions is no entry: the count rule decides (pair comment for one row). Tested |
| 142 (again) | The photo stuck mail body quoted the 15-minute / 2-hour limits | Its own sentence (model limit, the download has none: restart) ; the test checks the subject |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 150 | Major | With more than one slot and the doorbell off (the default and the rollback), no keep-alive thread ran, and the per-pass keep skipped every org with a step running: a busy org's session was logged out mid-run | The keep-alive thread always runs; busy orgs are kept too (the click only hits a visible "Continue Session" button) |
| 151 | Minor | keep-open could write a short download back over the only copy; the start-up line copied the WORKER_HEADSTART reader; CI did not syntax-check web/scripts | Fixed |

### Escalated, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| E1 | Major | Playbook 02: "re-open the form to verify" after the create. Nothing reads the saved claimant insurance back | A new read-back step needs a live Merimen test (spare case only); escalated to the owner with S33 (the spare case is a real claim). The fields are now set in the playbook's order and checked before Next |

### Settled in round 26, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S46 | Nit | Accepted: labour_table files in the price-rules hash (labour prices); the hash changes once at this deploy; drop rule counts zip groups like PDFs (no differing case found); photo limit fixed at 90 min (about 700 photos); checks in the submit run only (a dry-run ERR would stop without a retry); ddlbInjury / Settlement Type / chkCOVERNOTE / TPOWN double-click need the live form; reportpar phone numbers in a failed-save line; MANUAL_PRICES / WORKER_PLAN_BESIDE_PHOTOS / WORKER_SLIM readers without strip; relogin tab left open when the 70 s deadline fires inside open() or the output is unreadable; authorisation double-sign on a lost answer; retryModel double click; Ctrl+Z dropped while saving; NeedCard dead branch; workshop upsert after a delete; late claim held for the lease; R2 404 retried; needs_pg skips without CI raise; claim_cost seed guard; smoke.mjs symlink path; admin isMarked fail-open; platforms monthly overage and busy count; labour round-24→25 window (never ran in production); fillprices / apply_plan parse tests |

## Round 27

10 fresh reviewers. Not clean: 3 Major (one found by five reviewers), all fixed below.

### Earlier fixes corrected

| # | Finding | Fix |
|---|---|---|
| 147/148 (again) | After the at-once resubmit, try 1's "ERR … Next not pressed" line (nothing sent) still counted as "may have saved": a Handling Insurer refusal on try 2 was never retried, the marks of a create Merimen refused stayed, the stop quoted try 1's reason and said "a case may exist", and Try again stopped for good ("remove create_submitted") | One rule (`err_maybe_sent`): a refusal before Next never counts as sent. The Handling Insurer retry runs and counts the resubmit as a try; a refused create drops its marks; a later answer clears the older note; the resubmit's raw ERR line is no longer printed as a stop. Playbook 02 states the one retry. Tested both orders |

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 152 | Major | A document or photo download cut off part-way (IncompleteRead, an HTTPException) was not retried: three blips failed the case with "Worker error" | The download retry catches it too |
| 153 | Major | Near the 300-photo cap a whole 40-photo chunk was refused and its files deleted, while a later smaller chunk went in: the opening photos of a batch were lost | The photos that fit go in in file order; only the ones past the cap are refused, named and removed. Tested |
| 154 | Minor | A duplicate's clean-up could delete another stored photo's small copy (IMG_1.jpeg / IMG_1.jpg); finish.py's hinge-only record was read as "other case"; the photo mail gave the wrong model limit; dead keep-alive code; stale keep-alive docs; the busy-org keep-alive and the mail body had no test; hard-test filter did nothing; photo rules comment said "names with Claude" | Fixed and tested |

### Settled in round 27, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S47 | Nit | Accepted: more createpar2 pre-Next checks (time, date, damage type, loss text, TMI class) need the live form (E1/S33); chklogin fallback OK on an error page; hand-run grabsess / relogin.example file mode; estfill re-apply overwrites a hand-corrected damage condition (owner rule: the plan is applied as planned); billing banner after 2 min; Anthropic cost_report fallback 30 days (production uses analytics); plan-gate start-of-comment / rerun-in-progress / Strix run file / dropped queued review (S27, same-repo writers only); keep-alive keeps a dead port when the doorbell is off (node run only); planner beside photos ignores a withdrawn 完成 (cost only); head-start tests use the default lock dir (dead pids dropped); CREDITS_ENFORCE switch-on window (CREDITS_ENFORCE is off, escalated with it); store short-read test |

## Round 28

10 fresh reviewers. Not clean: 1 Major, fixed below. Nine reviewers found no Blocker or Major.

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 155 | Major | The Damage Condition rules read the whole row text, so a word in the [bracket] that only says where the part sits decided the condition: `Rear Panel Upper [Below Rear Lamp]` got Cracked (lamp) instead of Bent, `Bumper Rear Section RH [Below Rear Lamp]` Cracked instead of Broken | The rules match the part name without its bracket (the owner's DBB1830 ruling, made general), in estfill.mjs (production, also used by fillempty), merimen_estimate.py and merimen_step2.py; playbook 08 says so. Tested |
| 156 | Minor | The Handling Insurer retry's answer did not clear try 1's note; the stop said "retried N times, 20 s apart" when n counts tries; a full case returned a bare "limit" and skipped a retry's stored photos; the download retry caught every HTTPException (now IncompleteRead only); a duplicate keep-alive closure; the wipe page did not say the login authorisation ends; test-bundle-photos kept VERCEL_BLOB_STORE_ID; Strix high findings relied only on the exit code; untested r27 fixes (cut-off download, hinge-only record) | Fixed and tested |

### Settled in round 28, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S48 | Nit | Accepted: one create retry loop instead of three (design drift, behaviour right); checkall hinge checks count qty-0 rows (a soft note only); one unreadable photo fails model naming for the case (sharp filters first); loop-ui webhook secret (loop off, S27); keep-alive thread start has no unit test (the sync_sessions half is tested); json.load(open()) left in mac_run / mac_phase; a signal kill named "worker restarted"; relogin_fetch shared `seen` (one caller); fetch_bytes old path not retried; plate lock folder error worded as busy; popup left open after a non-selecting workshop click (dry run stops); parallel tabs in multi-plate Mac runs (production runs one plate); hand-run read scripts; retry of a lost answer reports cut photos as "upload"; one failure reason shown per batch; stopped case's photos page shows the desk; case-fixes changes not logged; keep-open with an old Vercel token; replaced files' blobs kept until purge; timestamp columns rely on the UTC session zone; hard-test fakeUser id; migrate.ts file names in SQL |

## Round 29

10 fresh reviewers (Sonnet). Not clean: 1 Major fixed, 1 Major escalated to the owner.

### New findings fixed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| 157 | Major | The admin white-out deleted the saved Merimen login first and ended the signed authorisation after it, swallowing a failure of that second step: a database blip left an active authorisation with no login, so the firm could save a new login without signing again | The authorisation is ended first, in the same step; only a missing table is ignored (as the credentials DELETE route does); a failure stops the wipe. Tested (the row ends, another firm's stays) |
| 158 | Minor | No test ran the production `cond()` in estfill.mjs; the Grille Front rule stripped the bracket twice; the login-only loop passed `_keep` not `keep_fn`; DECISIONS.md lacked the rounds 11-29 choices | A node test runs the real function; the rest fixed |

### Escalated, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| E2 | Major | `price_lookup.py ref` returns `v[len(v)//2]`: for an even number of reference rows that is the UPPER middle value, not the median the log line and plan #246 say (2 rows RM20 / RM400 give RM400). It pushes manual prices up on about half of all lookups | Changing it moves real estimate prices, and the owner's confirmed prices (for example Mazda 3 Rear Wheelhouse RH RM1,356.58) were set against today's behaviour. The owner decides: true median, or keep "upper middle" and say so in the log line and docstring |

### Settled in round 29, not changed

| # | Sev | Finding | Resolution |
|---|---|---|---|
| S49 | Nit | Accepted: `4WD` in the pick-up words (a 4WD saloon becomes Tailgate, naming runs on the website photo model, the owner sees the names); alternatives list repeats the row's own name on the Mac naming.py path; Dependabot PRs skip the Strix scan; the post-submit watch ends early on a static error box (needs Merimen's real page); photo bytes held in memory per job; traceback wording; keep-alive visits ports one by one; fixed-position Continue button; rename / merimen_caseid COALESCE / recheck window 72 h / OTP double row / rewritePhoto race / profile block on a database error / credentials save order (all need a rare race or a second failure); dead `cap_reached` branch; downloads before the session check; stop_scripts then give-back drops the interrupted event text; uploadpar prints no LOGGEDOUT (phase_a reads the list next); env example names; DECISIONS gaps |

## Round 30 (10 Sonnet reviewers)

Fixed:
- #159 (Major) `finish.py`: a Bumper Clips / Cowl Grille Clips / lone side-less sensor row left at qty 0 was reset to 15 / 9 / 2 on every 完成 (about RM150 extra). Rows at qty 0 are now left alone, as checkall.py already accepts them.
- #160 (Major) `MERIMEN_CREATE_ONLY_CASE` left in the worker env would run every other case as TEST with no stop. The start-up lines now warn when it is set; `.env.example` names it as "do not set".
- #161 (Nit) a `MERIMEN_RELOGIN=on` with `MERIMEN_LOGIN` not on now warns at start-up.
- #162 (Nit) `side_guard.parse_rows` survives a Node warning with a "[" before the JSON.
- #163 (Nit) `closetabs.mjs` prints host + path + fuseaction only, never the query string.

Escalated to the owner (not counted): E3 `tools/merimen-part-prices-data.md` carries real claim plates in a public repo (7,173 headings); the fix is a hash or running number instead of the plate plus a history-rewrite decision.

Settled (S50): the other Nits (Python 3.10 `fromisoformat`, pre-work DbError counts a try, stuck-mail wording, health `chrome: True`, debitCase last-credit burst, check stops without a button, stale `cases.error`, four Damage Condition copies, Claude naming fallback code, `RELOGIN_BUSY_WAIT`, price_lookup first candidate path, `rc_api` / `intake` legacy scripts).
Reviewers with no Blocker or Major: worker-merimen, mrm-bot, web-api, web-pages, web-admin-db, rules-ci, worker-core, design.

## Round 31 (so far)

- #164 (Major) round-30 fix #159 was half done: `setqty.mjs` with a name-wide key (`{"Bumper Clips":"15"}`) still raised a sibling row left at qty 0. It now skips a row at qty 0 when the key has no `#n` and the new value is not 0.
- #165 (Nit) `side_guard.parse_rows` tries every `[` line, newest first.
- Settled (S50, not changed): delete `MERIMEN_CREATE_ONLY_CASE` entirely (warning kept), stale `ev.w.logoutStop` text, platforms-live failure cache 15 min, migrate.ts re-run guard.
- #166 (Nit) checkall NO PRICE / HINGE ignore qty-0 rows; test path made absolute.
- Round 31 result: ten reviewers; the only Major (#164) was the qty-0 half-fix, fixed in setqty.mjs. #166 checkall qty-0 notes. Settled (S51): debitCase last-credit burst, files route does not start the read, intake requeue wording, profile-card password cleared, billing banner after 2 min, mac_headstart `_alive` waitpid, LeaseKeeper heartbeat count, test isolation nits, hand-run script nits, CI node --check coverage.

## Round 32

All ten reviewers: no Blocker or Major (first clean round). Change: `.gitignore` now ignores every `session_*.txt`. Settled (S52): setqty qty-0 skip is silent, setqty has no node test, whitespace-only MERIMEN_CREATE_ONLY_CASE, payment-duplicate alerts, parse() substring plate, dead `hold` branch, postcode range table, Penang island default, comment-triggered plan-gate runs, strix_runs on PR, model-swap conf, doorbell float, loop/keep nits, test nits, flag-off code maintenance cost (owner call).

## Round 33

All ten reviewers again: no Blocker or Major. Rounds 32 and 33 are two clean rounds in a row, so the loop stops here. Remaining Nits are listed as settled S53 (no code change): strix-pick-key curl `000000`, strix-block-prod unguarded docker check, report_spec body-type regex, agent.py beat thread try/finally, heartbeat write count, doorbell health side effect, toyyibPay unit test, keep-open sameSpot count, otp double insert, ANTHROPIC_API_KEY in script env deny list, narrpar/disclabourpar missing-plate guard.
