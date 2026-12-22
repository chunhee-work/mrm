# Workflow review 2026-12-22: context for reviewers
Settled owner decisions: `egm-whole-2026-12-18/review_context.md` and `egm-mac/owner_rules_context.md`. They are not findings.
Rows settled in `egm-whole-2026-12-18/goldfish_review_report.md` (S1-S53, E1-E3) stay settled.
Later owner decisions:
- 2026-12-19: part-price reference on an even count = the upper-middle value (keep). Real plates in `tools/merimen-part-prices-data.md` are accepted.
- 2026-12-20: naming desk saves a name with Enter or when the box is left; no timed auto-save. Front Pillar Inner = Broken.
- **2026-12-22: "It all should be automatic, should never stop and ask user".** It replaces the 2026-12-05 line "keep the worker's safety-check
  stops". Still valid beside it: what the worker could not do is shown on the case, never skipped silently (2026-11-30). The rule as built:
  `egm-mac/design.md`, "What stops a case".
- 2026-12-15: planner keeps web search; one mail to the operator per stop that only we can fix (still to build); slots stay 20.
- A read-only re-open check after case create and a "close case" button for a blocked plate are separate plans, not built yet.
Host: macOS, the worker's Python is 3.10 or newer (`setup.sh` checks it; CI also compiles the production Python files on 3.9). The database, the
live host's switch values and Merimen itself cannot be seen by reviewers.

Accepted with the change of 2026-12-22, not findings (each is written down where the code is):
- A wrong price, a door side no photo shows, a part code the catalogue does not have, photos still short, a finding of the last checks: a note on
  the finished case, not a stop. A person submits in Merimen.
- A script that hangs for its full 2 hours can use up to 9 tries. The firm's first member gets the "stuck" mail after 15 minutes.
- A photo that is short and has the same name as another one is never guessed; a photo a person deleted by hand in Merimen is sent again at the
  next 「完成」; what a person unticked by hand comes back when a new plan has it.
- A run cut off between the Select Parts save and its read-back does not know what Merimen added by itself in that save.
- With no page of the website open, only the document reads inside the upload's own request run; the others start when a page is opened.
- The content of planner doubts and guesses stays English on a Chinese page; the heading is translated.
- The first case page of a done case made before this change shows only the line of guesses.

Measured, so not to be raised again without a new measurement: in Chromium a page function waits while a form is on its way (a pending
main-frame navigation), so a script can neither give up nor press OK again in that time. The tests that show it are in `tools/mrm-test`.
