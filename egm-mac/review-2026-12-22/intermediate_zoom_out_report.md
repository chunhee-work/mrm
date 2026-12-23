# Stage 8: intermediate zoom-out review (2026-12-22)

**Target:** `egm-mac/design.md` rev 26, the whole file (485 lines), with the reports of stages 5 to 7. One fresh reviewer: simplest solution, no early
detail, reuse. Finished. **0 Blocker, 5 Major, 6 Nit.** Line numbers are those of rev 26. Outcome words as in `critic_report.md`;
**DECLINED** = a Nit that is not changed.

## Findings
| Id | Sev | Lines | Finding | Outcome |
|---|---|---|---|---|
| ZO-M1 | Major | 395-416, 429-435, 455-458 | The plan for the stop mail types the website's rule "is this case stopped" a second time; reading the stop line is enough | FIXED (code): `store.stop_lines` reads the newest stop line of a case whose step is given up; the pattern is the website's own and a test compares the two; which stops the user mends is said once, in `mac_phase.py` |
| ZO-M2 | Major | 347-348, 353-356, 359-360, 388-390, 461-462 | The alarms are silent because the mail settings are missing on the host, and no plan item says who sets them | PLANNED: `plan.md` N1.9, done when one test mail arrives. The owner is told in the final reply |
| ZO-M3 | Major | 466, 473-478, 480-481, 483 | The two port refusals at start are decided by nobody and stop every firm for a fault of one | FIXED (code): only the HOME refusal is built; a port the scripts do not know is a warning at start |
| ZO-M4 | Major | 348, 382, 387-388, 417-427, 438-445 | The mail about retried cases fires on one bad case and is then silent for a day; it is not decided either | FIXED (doc): not built; a candidate in `plan.md` §A4, on two or more cases at the same moment |
| ZO-M5 | Major | 1-378 | One rule stands in up to six places | FIXED (doc) in rev 27: one home for each of the rules named (same plate, second Merimen case, what the planner reaches, rules pull, transcripts); three host rows are one; the two host risks are one; 485 lines became 380 |
| ZO-N1 | Nit | 81-82 | "Numbers to watch" are watched by nobody | FIXED (doc): moved to `plan.md` N2, with how often a head start is used |
| ZO-N2 | Nit | 5-7 | The header is a change log | FIXED (doc) |
| ZO-N3 | Nit | 129, 147, 151, 242-243, 247, 281 | Code values in a design | FIXED (doc) |
| ZO-N4 | Nit | 392-393, 466-467 | The two planned phases do not name the documents they make wrong | FIXED (doc): both are built, their section is gone and the risk rows are updated |
| ZO-N5 | Nit | 224 | The colour row is wider than the code | FIXED (doc): "the photo reader gave no answer". The two later tries stay: the reader is an outside service that is busy at times, and a try later reaches it again |
| ZO-N6 | Nit | 143, 72 | Step 11 works for a file the website does not use | DECLINED: playbook 09 asks for the car-model report of every case, and the file is what the operator reads on the host |

## Which earlier additions stay
The reviewer went through what stages 5 to 7 had added. Kept: the word list, the Phase A table, the tables of "What stops a case", cost and
acceptance test, the automatic Chrome, the doorbell, the second-firm row, why the old switch is no rollback, the accepted limits. Removed or
merged in rev 27: numbers to watch, the three host alternatives, the disk row, the transcripts row, the limit of guesses.
