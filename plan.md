# plan.md — Autopilotclaim project plan

**Status 2026-12-23:** §A below is the live plan (owner review of 2026-12-15, brought up to date on 2026-12-23; reports in `docs/plan-review-2026-12-15/` and
`egm-mac/resolve-2026-12-15/`). §0-§9 further down are the original hand-over plan of 2026-11-14, kept for history; where they
disagree with §A, §A wins.

## A. Where we are and what comes next (2026-12-15)

### A1. What runs today
| Part | Today | Was in the 2026-11-14 plan |
|---|---|---|
| Website | Next.js on Vercel (`autoclaim-web`, team chunhee-work), Neon Postgres, Better Auth + Resend, Turnstile; brand Autopilotclaim, autopilotclaim.com | same stack; brand open |
| Case files | Cloudflare R2, auto-deleted about 30 days after the last write (a daily job writes an open case's files again after 20 days, then every 10 days, as long as something happened in the case since the last write; otherwise they expire 30 days after that write); worker deletes a case's files on the Mac mini when the case is done (what stays there, without customer names: `egm-mac/design.md`, "Files kept and deleted"; the planner writes no transcripts since 2026-12-22) | Vercel Blob (paused 2026-12-01, free tier full) |
| Merimen browser | One Mac mini (since 2026-12-02), Chrome over CDP on the worker's own port, one Chrome profile per Merimen account | Browserbase cloud browser (dropped) |
| Merimen login | Worker logs in itself with the firm's saved, encrypted login; after a logout (a kick) it logs in again at once and keeps trying until it works: no pause, no hold, no daily limit (owner 2026-12-15); with more than one slot the firm's jobs wait until the login works; the stops left are a password Merimen rejects, a locked account and a code Merimen asks for, which wait until the user saves the login again | user logs in by hand in a live view; "no passwords stored" |
| Case work | The owner's Mac scripts (`phase_a.py` → `phase_b.py` → `apply_plan.py` → `finish.py`), see CLAUDE.md table and `egm-mac/design.md` | rewritten pipeline |
| Several cases | `WORKER_SLOTS=20` on the Mac mini (set 2026-12-05; owner 2026-12-15: keep this number) | one case at a time |
| Payments | Lemon Squeezy cards + toyyibPay FPX, credit packs (plan #12) built | provider open |
| AI cost | About US$1 to 2 per case (production database, December 2026; `egm-mac/design.md`, "Cost and proof"), under the US$2.5 target | ≈ USD 10.6 |

### A2. Stage status
- Stage 1 (foundation): done.
- Stage 2 (real case end to end through the website): done, first case NCH5773 on 2026-11-30.
- Stage 3: cost target met; "10 cases in a row, cost shown, credits deducted" not yet shown (milestone N2 below).
- Stage 4: GPU cloud worker and Malaysian browser server: dropped on 2026-12-02, when the worker moved to the Mac mini (the cloud machine used until then was paused for up to 14.5 minutes at a time, PR #239). WhatsApp intake: dropped (not used, CLAUDE.md). Chrome extension: dropped 2026-11-16.

### A3. Owner rules added since 2026-11-14 (they bind every change)
- Never submit to the insurer; a person submits in Merimen (2026-11-28).
- The case waits for the user only for a missing document, the user's 「完成」, a name Merimen's list does not have and a login Merimen rejected, each shown in the UI with reason and fix; a possible second case of the same car is looked at on our side (2026-11-29, 2026-11-30, 2026-12-15; narrowed 2026-12-22: "It all should be automatic, should never stop and ask user"; the safety stops kept on 2026-12-05 are notes now).
- Never stop at a Merimen step: do it once more, then pass, and keep a note in the case's record (2026-12-06, 2026-12-22). For the user a finished case is done and nothing else: no flag, no list (2026-12-23). What cannot be passed is our failure: tried again by itself for about 12 hours. The full table is in `egm-mac/design.md`, "What stops a case". The duplicate-case stop stays: an open Merimen case of the plate stops case creation, because Merimen cases cannot be deleted. Since 2026-12-23 it counts a case whoever made it (owner 2026-12-15); what it cannot see yet is N1.2.
- Photo naming by the on-site photo model only; the UI never mentions Claude (2026-12-01).
- Re-login at once after a logout, until it works (2026-12-01, 2026-12-11); one Merimen account can be logged in from several places.
- Same plate twice: the second case waits for the first (2026-12-05).
- Merimen terms / PDPA check: skipped by the owner (2026-12-15).
- Step 2 planner keeps web search (brief.md uses it to check a part number against the maker's part name; without it those parts become manual rows) (2026-12-15; the owner may still say otherwise).

### A4. Next milestones (owner 2026-12-15)
**N1. Safety before a second firm**
1. Each Step 2 planner run is limited to its own case. Built (`mac_plan.py`, `agent.home_deny`): it writes only in its own folder `~/mrm-bot/s2_runs/run_<name>/`. Reading is denied for the folders and files of other cases and for everything in the login user's real home except the folders the planner works with (the rules checkout, the worker's `~/mrm-bot`, the batch folders); the odometer and colour reads can open only their own folder there (2026-12-23). The worker has a HOME of its own (`~/apc-worker/home`, set in launchd), so a run cannot touch the owner's own files. Still open: that is a deny list made when the run starts, so a case folder created later is not on it; other plates' files in `~/mrm-bot/s2` are readable; a web search can carry text of a case out (the owner keeps the search, A5). To build: an allow list in its place.
1b. A start check: the worker refuses to start when its HOME is the owner's own home. Built 2026-12-22 (`__main__.py` `refuse_owner_home`).
2. Before creating a Merimen case, stop if the account's worklist already has an open case of the plate, whoever made it (owner, 2026-12-15). Built 2026-12-23 (`phase_a.py`, `creates_now`): the case stops for somebody on our side; the file `create_ok_<PLATE>` releases a new claim for the same car. A pressed Create without a case number is also a row in the database (step `create_submitted`), read for the firm's next case of the plate and for the delete rule. Still to build:
   - The same row before a run of `phase_a.py` that may create (`store.create_marks` `press()`, and `clear()` after it when no `create_next_*` exists), so that a host that breaks during the run leaves it too. `phase_a.py` then asks for it before a create.
   - Before Create the worker asks the database for the firm's other cases of the plate that have a Merimen number, and gives the answer to `phase_a.py` with its other settings. A first case that has left the worklist is known this way, and the guard no longer hangs on the files of one disk.
   - Look once, reading only, whether the full worklist (`PERSONAL=0`, `wlall.mjs`) shows the cases the personal one hides: without an Adjuster, or of another user of the firm.
   - Read the older case's at-fault plate (it stands in its worklist row) and its accident date (in the case), so that a new claim is told from a repeat without a person (playbook 02).
3. The worker pulls a pinned rules tag, not `main` (the rules checkout guard in `rules.py` that requires `main` changes with it); CI runs `worker/tests/test_mac_*.py` on every rules commit. This is a security border too: until then, whoever can write to `main` runs code on the host that holds every firm's Merimen login.
4. Each finished case keeps a small record without IC numbers or addresses (fields typed, parts, prices, totals), so a later dispute can be answered after the files are deleted.
5. A written restore recipe for the Mac mini and a daily "worker alive" alert. The recipe includes:
   - a copy of the marks in the batch folders (`create_submitted_*`, `create_next_*`, `ids.txt`): until item 2 is built, the guard against a second Merimen case for one claim lives only there;
   - what to do when the Mac mini or its login is lost: a new `MERIMEN_CRED_KEY` on the new host and on Vercel, new keys for the database and the file store, and every firm changes its Merimen password and saves the login again. To check once and write down: disk encryption is on, and who can log in to the Mac mini, to Vercel and to GitHub.
6. Worker PRs pass the replay test (`tools/replay/replay.py`) before merge.
7. The disk of the Mac mini was 93 % full on 2026-12-08. Find out what fills it, mail the operator from 90 % on (today only an admin page warns), and write a rule for what is cleaned.
8. A load test with 20 cases on the Mac mini: memory, head starts, planners in Phase B, the seconds each script waits for its start turn (`~/mrm-bot/state/script_times.tsv`), the wait for the photo model. It decides whether all planner runs share one limit and whether a second host is needed.
9. The mail settings of the worker on the Mac mini: `WORKER_ALERT_EMAIL`, `RESEND_API_KEY` and `EMAIL_FROM` (they were not set on 2026-12-19, so no mail of the worker went out). Done when one test mail arrives.
10. A "close case" button (owner, 2026-12-18): a case that is in Merimen and that nobody finishes holds its plate for ever, for every firm. The button should also end a case that repeats one somebody made by hand in Merimen (item 2 stops it). Its own plan issue first.
11. Decide about two ways that are built and switched off, so that no rule is kept twice. `APPLYALL` (`applyall.mjs`, off for everybody, the owner's Mac too): one run on a case the owner names (22322366, the test case of `CLAUDE.md`, holds a real claim since 2026-11-29); clean = it goes on and the chain of single scripts goes, not clean = it goes. `LABOUR_TABLE` (`labour_table.json` with its runner and its gate): it failed its own check (precision 0.60 where 0.65 is needed); the owner decides whether it is improved or removed.

**Candidates, not decided** (reviews of 2026-12-22 and 2026-12-23):
- One limit for all planner runs on the host. Today only head starts are limited (6); needs the numbers of item 8.
- A plan that starts beside the photo work of Phase B also when a head start exists but the photo names changed. Saves the wait in those cases.
- A read-only folder with the rules per commit, so that a pull never waits for a running script.
- A result file with codes for each script instead of printed lines.
- A mail when two or more cases have failed four times or more at the same moment: a fault of ours that hits every case (a commit, a changed Merimen page) would then be known hours before the stop mails. A login that fails is mailed after ten minutes already.
- The worker restarts itself after a pull that changed its own code. Only together with item 3: a commit that cannot start would otherwise stop every case with nobody there.
- One same-plate rule for all firms in place of two (`store.PLATE_AHEAD_SQL` inside a firm, `jobs.SAME_CAR` between firms; the website holds a copy of the second in `web/src/lib/ext/chrome-wait.ts`).
- One create procedure in `phase_a.py` for the worker and the owner's Mac.
- The kind of a stop (names, workshop, check, ours) as a value the worker writes into `cases.error`. Today the website, the Delete rule and the stop mail each read it from the sentence.
- A head start stays valid when the folders the planner reads did not change (compare their git tree ids, not the commit): a website-only merge would then cost no plan.
- Jev is asked once about the insurers and the Liberty region; today the website asks after the read and `phase_a.py` asks again.
- `MRM_PORT_ACCOUNTS` worked out from `WORKER_ACCOUNTS`, so the two cannot disagree.
- One JSON file per case for the plan marks (`plan_made_*`, `plan_applied_*`, `plan_done_*`, `plan_notconfirmed_*`, `plan_cpcat_*`), and one for what Merimen was given of the photos (`photos_plan_*`, `photos_own_*`, `photos_over_*`, `oldplan_*`).
- One record, with one way to match rows, of what a person typed on the estimate. Today quantities and comments stand in `ticked_<P>.json` and prices in `manual_prices_<P>.json`.
- `rows.mjs` returns each row's catalogue price too, so that `listprice.mjs` starts only when a price is off: one page load less per case.
- One table in `tools/batch/mrm.py` of the scripts that may be started again and of the line that proves they ran. Today `mrm.safe`, `side_guard.until` and the loop around `estfill.mjs` each decide it.
- A limit on planner runs whose plan is refused. Today only the 9 tries end them: about US$7 to 16 for one case.
- No photo step in the second run of Phase A, once Phase B has been seen to send missing photos in a real case.
- `EARLY_VEHICLE` on the website (off "until it is tested on real cases"): test it or remove it.

**N2. Prove it:** 10 real cases in a row through the website; the owner checks each in Merimen, with the case's notes from the database beside it; the database shows each case's minutes, cost and every stop or note, and each case's credit is deducted. Numbers to watch over the ten: cases that end without a stop, notes per case, minutes and AI cost per case, how often a head start is used, revised or thrown away (one thrown away costs about US$0.40; proposal: `WORKER_HEADSTART` goes off when more than half are thrown away), how often photo names change after the parts were ticked, and how often a person had changed the estimate by then (the run says `kept the … a person typed`). With these two numbers the lock of the names can be decided (`egm-mac/design.md`, "Alternatives considered"). Only the notes beside a case's last "Ready to submit" count. Once N2 has passed, the switches for older ways go (same document, "Pause and rollback").

**N3. First paying firms, self-serve from day one** (owner 2026-12-15): firms sign up, pay by card/FPX on the site and run cases on their own; we step in only when they ask or a stop needs us. Needs the checkout and a support/contact page working before the first firm. Before the second firm: a Chrome of its own for each new firm: `WORKER_CHROME_AUTO` on after its rollout, or the three settings `WORKER_ORG_ACCOUNTS`, `WORKER_ACCOUNTS` and `MRM_PORT_ACCOUNTS` and a restart of the worker. Without one its cases wait with no end.

Until N3: no new UI polish (bug fixes only).

**Targets:** 100 cases at once and 3.5 min per case stay the long-term goals; today's setting is 20 at once (not yet measured under that load). Per-case minutes go on the timeline (N2) so the real number is known.

### A5. Owner answers (2026-12-15) and what still waits
- Planner web search: kept (owner, 13:21 MYT).
- One mail to the owner for each stop only we can fix: yes, one mail per stop (owner, 13:21 MYT). Built 2026-12-22 (`alerts.py`); it goes out once the settings of N1.9 are there.
- Managed service first: no (owner, 13:21 MYT); self-serve from the first firm (N3). A product that only reads the documents (no Merimen work): not now.
- Still waiting: customer consent text before a firm's Merimen login is saved: Claude drafted it; the owner approves the text (a separate thread builds the form on the website); the customer firm gives the consent.

### A6. Sub-plans
`egm-mac/design.md` (worker runs the Mac scripts), `egm-260/design.md` (Step 2 port of the Mac scripts), `egm-178` (closest-model pick), `egm-273` (doorbell: the Mac worker sleeps until a job arrives), `egm-282` (step-1 reader accuracy), open plan issues on GitHub (label `plan`).

---

# Original hand-over plan (2026-11-14, history)

# plan.md — Build the MRM website (hand-over to a new AI agent)

Written 2026-11-14 by the agent that built the current system, for the agent that will build the website.
Read this file in full before you write any code.

---

## 0. Start here

```bash
git clone https://github.com/chunhee-work/mrm.git
cd mrm
```

Then read, in this order:
1. `CLAUDE.md` — the rules of this repo. The **Never** list applies to you too (see §8).
2. This file.
3. `playbook/00-start-and-rules.md` … `playbook/12-model-choices.md` — the full Merimen workflow, one file per step. Every rule the user gave in two months of real cases is in there. The website must follow them exactly; do not "simplify" a rule away.
4. `tools/mrm-bot/README.md` — every Merimen script and its arguments.
5. `memory/website-stage0-cloud-browser.md` — the cloud-browser test results this plan is based on.

Do **not** read `TUTORIAL.md` / `HANDOVER.md` unless you set up a new Mac for the case workflow itself.

Talk to the user (the owner) in **Simplified Chinese**, short. Merimen part/field names stay in English.

---

## 1. What exists today (the "manual" service, keep it working)

The owner runs a service for Malaysian motor-claim **adjusters** (third-party property damage, TPPD claims). Every case is keyed into **Merimen** (merimen.com.my), the industry's claims platform. By hand an adjuster needs 15–20 min per case; this system does it in ~5 min of machine time and ~1 min of the owner's time.

Pipeline, all on one Mac mini, driven by Claude Code:

| Step | What | Code |
|---|---|---|
| Intake | WhatsApp zip → case folders, RC pages | `tools/whatsapp/`, `tools/batch/intake.py`, `page_index.py` |
| 1 Read docs | RC, insurance, police reports, I-SEARCH → case data JSON | Claude (vision) + `playbook/01` |
| 2 Photo model | names every photo (ViT-B + ViT-L vote, 83.7 % top-1) | `typesafe/photo_train/predict_case.py`, `tools/batch/photos.py` |
| 照片命名台 | web page where the owner confirms/edits photo names, presses 「完成」 per case | `tools/naming-desk/` (`naming.py`, `template.html`, `names.json`) — today a claude.ai Artifact with a small db |
| Phase A | create case, Adjuster Report, rates, narratives, DOC upload, photo upload | `tools/batch/phase_a.py` → `~/mrm-bot/*.mjs` |
| Phase B | final names → relabel/reorder, Select Parts + Labour plan, apply, estimate details, checks | `tools/batch/phase_b.py`, `tools/step2/apply_plan.py`, `finish.py`, `tools/naming-desk/sync_check.py` |
| Report | car-model table + totals, Google Sheet row | `tools/batch/final_report.py`, `checkall.py` |

The Merimen scripts (`tools/mrm-bot/*.mjs`, live copy `~/mrm-bot`) are Playwright scripts that connect to a Chrome over **CDP** (`process.env.CDP`, default `http://127.0.0.1:9222`). They never log in; they read Merimen's session params (`CFID/CFTOKEN/USID/RID`) from a session file (`SESSF` env or an argument).

Photo model weights (~11 GB, not in git): private Hugging Face repo `chunhee00/mrm-photo-model`, folder `production/`. Restore with `python3 typesafe/photo_train/backup_model.py restore` after the **owner** runs `hf auth login` (never handle the token yourself).

Measured: batch 11 = 12 cases, 60 min end to end (5.0 min/case). API-equivalent AI cost in the current long Claude Code session ≈ USD 10.6/case — too high for a product (see §6).

---

## 2. What to build

A website where an adjuster company signs up, connects **its own** Merimen account, uploads a case, and gets the case fully keyed into its Merimen — the same quality as today — paying per case.

### Decisions already made by the owner
- Hosting: **Vercel** (Next.js). Database: **Neon** (Postgres). Email: **Resend**. Sign-up = email + password the user sets themselves, with email verification and password reset.
- Merimen access: **cloud browser** (Browserbase today). The adjuster logs in to Merimen **themselves** inside an embedded live view; our worker then drives that same browser with the existing scripts.
- Price idea: ~RM25–30 per case, cheaper at volume. Billing comes in Stage 3.
- The manual service (§1) keeps running; the website reuses its code, it does not replace it yet.

### Stage-0 facts (2026-11-14, already proven — do not redo, build on them)
- Browserbase session, region `ap-southeast-1` (IP: Singapore, AWS). Merimen login page loads, the owner logged in through the live view, **no extra verification**.
- `caselist.mjs` read 126 cases in 11 s; `rows.mjs` read a case in 7 s; 3 cases in parallel tabs in 7 s. **Scripts unchanged**, only `CDP=<Browserbase connectUrl>` and `SESSF=<session file>`.
- Writes on the spare case 22322366: `uploadphotos.mjs` (2 photos, 14 s, chkorder mismatch 0), relabel (11 s), `revokephotos.mjs` (11 s). Case restored.
- Logging in from the cloud did **not** sign the owner out of Merimen elsewhere.
- Test script: `tools/cloud-test/bb.mjs` (`start | ip | check | cdp | stop`; key in `~/.browserbase.env`, never printed).
- Not yet tested: Select Parts/estimate writes, DOC upload, one full case end to end through the cloud.

---

## 3. Architecture

```
 Adjuster's browser
   │  sign up / log in (email+password, Resend emails)
   ▼
 Next.js app on Vercel  ──────────────  Neon Postgres (users, orgs, cases, jobs, events, credits)
   │  uploads → Vercel Blob                      ▲
   │  "Connect Merimen" → creates a Browserbase  │ poll / claim jobs, write status + events
   │   session, embeds its live view (iframe)    │
   ▼                                             │
 Browserbase cloud Chrome  ◄── CDP ──  Worker (Node + Python; first on the owner's Mac mini)
   (adjuster's Merimen session)          runs intake → step 1 → photo model → Phase A
                                          → waits for 「完成」 → Phase B → checks → report
                                          AI: Anthropic API (key in worker env), fresh context per step
```

Why a separate worker: a case runs for minutes, needs Python, PyTorch (photo model) and the Playwright scripts. Vercel functions are for the web app only. Start the worker on the Mac mini (it already has everything); move it to a cloud container with a GPU in Stage 4.

Recommended stack (change only with a reason you write down): Next.js App Router + TypeScript, Drizzle ORM on Neon, Better Auth (email+password, verification, reset) with Resend for the emails, Vercel Blob (client uploads) for files, a `jobs` table polled by the worker (`SELECT … FOR UPDATE SKIP LOCKED`) as the queue.

Folder layout to add to this repo:
```
web/        Next.js app (Vercel project root = web/)
worker/     job runner: claims jobs from Neon, calls the existing tools/ scripts per case
```
Keep `tools/`, `playbook/`, `typesafe/` where they are; the worker imports/calls them.

---

## 4. Data model (first cut)

- `users` (auth tables from Better Auth), `organizations` (an adjuster company), `memberships` (user ↔ org, role owner/member).
- `merimen_connections` — org_id, browserbase_session_id, status (`none | waiting_login | connected | expired`), connected_at, last_check_at. The captured Merimen session params are **secret**: store encrypted (AES-GCM, key in env), keep them only while the connection is live, never log them, never send them to the browser.
- `cases` — org_id, plate, status (`uploaded | reading | naming | phase_a | waiting_user | phase_b | checking | done | failed | pending_doc`), merimen_caseid, merimen_extid, insurer, car model, total (RM), created_at, done_at, error.
- `case_files` — case_id, kind (`bundle_zip | pdf | photo`), blob_url, original name, size.
- `case_photos` — case_id, position, model_name, confidence, final_name, confirmed (the 照片命名台 data: names / orders / extras).
- `jobs` — case_id, step, state (`queued | running | done | failed`), attempts, locked_by, locked_at.
- `case_events` — case_id, at, step, message (user-visible timeline; no personal data beyond what the adjuster uploaded).
- `usage` — case_id, input/output/cache tokens, USD cost, browser minutes (cost per case is a key metric).
- `credits_ledger` — org_id, delta, reason, case_id (Stage 3).
- `audit_log` — who did what (connect Merimen, start case, delete data).

---

## 5. Stages, tasks, and how each is accepted

### Stage 1 — Foundation (target 3–5 days)
Build:
1. `web/` Next.js app deployed on Vercel (preview + production), Neon database attached, migrations in git.
2. Sign up → verification email (Resend) → set password → log in; forgot password → reset email; log out. Org created at sign-up.
3. Dashboard: case list with status. "New case": upload a zip, or PDFs + photos (Vercel Blob client upload), plate number field. Case row created with status `uploaded`, a `jobs` row queued.
4. Privacy policy + terms page placeholders (PDPA: Malaysia's Personal Data Protection Act applies — case files contain NRIC numbers, addresses, phones). Owner fills in the legal text.
Accepted when:
- A Playwright e2e test on the preview URL signs up a new user (test inbox), verifies, logs in, uploads a sample bundle, sees the case as `uploaded`.
- No secret in git (`git grep` for key prefixes is clean); all keys come from Vercel env vars set by the owner.

### Stage 2 — Merimen connection + worker running a real case (target 1–2 weeks)
Build:
1. "Connect Merimen" page: create a Browserbase session (region `ap-southeast-1`, keepAlive), open `https://www.merimen.com.my/claims/`, embed the live view, tell the user to log in. Detect login like `bb.mjs check` does (a Merimen tab whose URL has `CFID=`), capture the session params (encrypted), mark `connected`. Release the session when idle.
2. `worker/`: claims jobs, makes a per-case working directory, writes the per-case session file there, sets `CDP` and `SESSF`, and runs the existing pipeline steps for that case.
   - Today several scripts assume the cwd is `~/mrm-bot` (they read `session_base.txt` / `photoplan.json` from cwd) and `tools/batch/mrm.py` has paths under `$HOME`. Make them take a working dir / env var **without changing their behaviour for the manual service**. Run the existing checks after every change.
   - `relabel_ui.mjs` and `revokephotos.mjs` only accept a photo page with > 20 photos (heuristic to find the photo section). Replace with a check that does not depend on the photo count.
   - Steps that are owner-specific today are skipped for website cases: the Google Sheet row (Cari Makan), WhatsApp messages, the workshop-name sheet mapping. Replace with a downloadable report.
3. Case page: live status timeline from `case_events`; the 照片命名台 ported into the app (from `tools/naming-desk/template.html` + `naming.py`), with a 「完成」 button that moves the case to Phase B.
4. "Pending" handling exactly as playbook 00/01: a missing document → status `pending_doc` with the missing item named; the other cases continue.
Accepted when:
- One **real** case, chosen by the owner, runs end to end through the website on the owner's Merimen account, and the result passes the same checks as the manual flow (`checkall.py`, `sync_check.py` all OK, totals as playbook 09), and the owner confirms it in Merimen.
- The Merimen session params never appear in logs, the DB in plain text, or the browser.
- A second org cannot see or touch the first org's cases, files or Merimen connection (test it).

### Stage 3 — Cost, naming page polish, billing (target ~1 week)
1. AI cost per case **≤ USD 2.5** (today ≈ USD 10.6 in a long chat context). How: one fresh, short Anthropic API context per step per case (Claude Agent SDK or plain Messages API), give each call only the playbook file of that step + the case data; scripts do the deterministic work; prompt caching for the playbooks. Keep Opus for Step 1 (reading documents) and Step 2 (Select Parts planning) — the owner tested Sonnet/Haiku there and they missed items (`memory/step2-model-ab-test.md`). Other steps may use a cheaper model if the checks still pass.
2. Record usage per case (`usage` table) and show the owner a cost dashboard.
3. Credits: org buys a pack (e.g. 50 cases), each finished case deducts 1. Payment provider with Malaysian FPX (e.g. Billplz / ToyyibPay) — **owner decides**, do not sign up for anything yourself.
Accepted when: 10 cases in a row through the website, cost per case shown, all checks OK, credits deducted correctly.

### Stage 4 — Later (do not start without the owner)
- Worker in the cloud (container + GPU for the photo model).
- Self-hosted browser on a Malaysian server (local IP, no per-minute fee) if Browserbase cost or Singapore IP becomes a problem.
- WhatsApp Business API intake (adjusters forward the zip to a company number).
- Chrome-extension mode for clients who want the Merimen login to stay on their own PC.

---

## 6. Expected outcome (definition of done for the MVP = Stages 1–3)

- An adjuster company can, without the owner's help: sign up, verify email, set a password, connect its own Merimen in the embedded browser, upload a case, confirm photo names, and get the case fully keyed in its own Merimen (case created, Adjuster Report, rates, narratives, DOCs, photos named and ordered, Select Parts + Labour, estimate details) with a final report.
- Quality equals the manual service: every check in `tools/batch/checkall.py` and `tools/naming-desk/sync_check.py` passes; no missed parts the playbooks would have caught.
- Time: ≤ 10 min machine time per case after the user presses 「完成」; adjuster effort ≈ 1–2 min (photo-name confirmation).
- AI cost ≤ USD 2.5 per case, browser cost shown per case.
- Each company's data is isolated; Merimen session params are encrypted and short-lived; no passwords are ever stored or seen by us.
- The owner's existing manual service still works unchanged (run its checks before every merge).

---

## 7. Accounts and secrets (the owner creates them; you never see the values)

Env var names (set in Vercel / worker env by the owner):
`DATABASE_URL` (Neon), `BETTER_AUTH_SECRET`, `RESEND_API_KEY`, `EMAIL_FROM`, `BLOB_READ_WRITE_TOKEN`, `BROWSERBASE_API_KEY`, `BROWSERBASE_PROJECT_ID`, `ANTHROPIC_API_KEY`, `SESSION_ENC_KEY` (32-byte key for Merimen session params).

- When you need a key, tell the owner the variable name and where to paste it. Never ask them to paste it in chat; never print it; never commit `.env*`.
- The owner's Claude **subscription** must not power the website. The website uses an Anthropic **API key**.
- Domain / brand name: not decided yet — ask the owner before buying or configuring a domain.

---

## 8. Rules you must not break

From `CLAUDE.md` (they protect the owner's live Merimen accounts):
- Never log in to Merimen with a password, never type a password anywhere. Users log in themselves in the live view.
- Never build Merimen URLs for `dsp_docmanage` / `act_docinfo`, and never fetch files of other accounts' cases — both log the session out.
- Don't close the Chrome windows on the Mac mini: the worker's automation Chrome is on port 9322, the owner's own hand-run Chrome on 9222. (Browserbase is dropped, see the status table at the top.)
- Never pipe a script that saves into `| head` (it dies before Save).
- Never touch a case in "Pending for Approval" without the owner's OK. Never send WhatsApp messages.
- Write tests on Merimen only on the spare case **22322366** (extid 9812654; a "WRONG CASE" Lonpac case kept for reuse) and restore it afterwards — or on a real case the owner names. Never create new Merimen cases for testing (they cannot be deleted).
- No personal data (names, NRIC, addresses, phones, plates of real cases) in git, test fixtures, logs or screenshots you commit.

Working rules:
- Commit small, push often, on a branch per stage; open a PR to `main` for the owner. End commit messages with the attribution lines your harness gives you.
- After each stage: a short report to the owner in Chinese — what works (with the test that proves it), what doesn't, cost per case, what you need them to decide.
- Ask the owner only for decisions that are theirs (brand/domain, payment provider, prices, data retention period, which real case to test on). Everything technical: decide, write the reason in `web/DECISIONS.md`, continue.

---

## 9. Open questions to raise with the owner at the start

1. Brand name and domain.
2. Browserbase paid plan (free tier: 1 concurrent browser, short sessions) — needed from Stage 2.
3. Payment provider for Stage 3 (FPX).
4. Data retention: how long to keep uploaded case files (suggest 90 days, then delete; Merimen keeps the official copy).
5. Which real case to use for the Stage-2 end-to-end test.
