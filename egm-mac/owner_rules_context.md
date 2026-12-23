# Owner rules that bind the website worker (context for reviewers, 2026-12-05, updated 2026-12-23)

**Newest rule first (owner 2026-12-22 19:52 MYT): "It all should be automatic, should never stop and ask user".** It wins over every
older line below that keeps a stop, in particular "keep the worker's safety-check stops" (2026-12-05). What still waits for the
user, and why, is the section "What stops a case" in `egm-mac/design.md`.

**Two more (owner 2026-12-23 10:13 MYT):** "never this, when done then it's done": a finished case says Done and nothing else; what the worker
left open stays in the case's record for us and is not shown. "i dont want u to change any UI, unless it's bug": review and repair work
changes a page only where the page says something untrue or is broken.

Taken from the project's saved owner decisions. Each line is a rule the design must not break.

- The worker does a case by calling the existing Mac batch scripts only: intake → phase_a → phase_b → apply_plan → finish
  (`tools/batch/*.py`, `tools/step2/*.py`, `tools/mrm-bot/*.mjs`). No rewritten Merimen workflow (2026-11-29).
- The repo's `playbook/` is the law for every Merimen step; a worker change is checked against it first (2026-11-29).
- The worker never submits a case to the insurer. A person submits in Merimen (2026-11-28).
- Merimen login is automatic 24/7: worker code (never the agent) logs in with saved credentials, only when a job needs
  Merimen, at most 2 tries, then stop and notify. After being kicked out, log in again at once (2026-12-01).
  **Superseded 2026-12-11 and 2026-12-15 (owner):** after a kick, log in again at once and keep trying until it works: no cooldown,
  no pause or hold, no daily cap, no block after an unclear answer. A logout no longer stops a case, except with re-login off or
  not set up (a logout then counts as a try, and the last of 9 counted tries stops the case, on our side). The one stop left (owner chose it 2026-12-15): a password
  Merimen rejects (or a locked account, or a code prompt) is not typed again until the user saves the login again; the owner is mailed
  once for it (`relogin.finish`, `relogin.MAIL_KINDS`).
  See `egm-mac/design.md`, "Host, Chrome and login".
  One Merimen account can be logged in from several places at once (2026-12-01).
- The worker stops a case only for a missing document and the user's 「完成」 on the naming page. An UNSURE car model takes
  the closest option, flagged, and continues (2026-11-29).
- Anything that stops the worker finishing a case must be shown to the user in the UI, with the reason and how to fix it;
  never fail or skip silently (2026-11-30). A step the worker had to leave on a case it did finish is not shown (2026-12-23, see the top).
- Photo naming is done by the on-site photo model (DINOv2); the UI never mentions Claude or that there are two models (2026-12-01).
- Concurrency goal: 100 cases at once (2026-12-05). PR #245 / #249 removed the fixed cap of 8, create cases side by side,
  several tabs in one Chrome, one Merimen account.
- The worker host is now the Mac mini (since 2026-12-02), on its own Chrome port next to the owner's 9222 (PR #239).
- Speed target: 3.5 minutes per case end to end (2026-12-02).
- Estimate prices must come out the same on a re-run of the same case (fixed manual prices, plan #246).
- Build review decisions (owner in the review thread, 2026-12-05 19:54 MYT): keep the worker's safety-check stops (each shown in
  the UI with reason and fix; **replaced 2026-12-22, see the top**); re-login at once after being kicked, also with cases running; delete a case's customer files on the
  Mac mini at once when the case is done; same plate running twice: the second waits until the first is finished.
