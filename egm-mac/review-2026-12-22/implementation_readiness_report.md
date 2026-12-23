# Stage 9: implementation readiness test (2026-12-22)

**Target:** `egm-mac/design.md` rev 26, lines 380-485 ("Detailed Implementation Plan": 1 mails to the operator, 2 start checks). Three fresh reviewers,
each alone: readiness, technical accuracy, writing style. All three finished. **0 Blocker, 18 Major, 35 Nit**; many name the same fault.

**What became of the section:** both parts were built on the same day (9504bd2, 5d314a4), so rev 27 has no implementation plan any more. The table
says for each fault whether the program that was built has it. **BUILT WITHOUT IT** = the built program does not have the fault.
**NOT BUILT** = the part was dropped (see ZO-M3, ZO-M4 in `intermediate_zoom_out_report.md`).

| Ids (readiness R, accuracy A, style S) | Sev | Fault of the plan | Outcome |
|---|---|---|---|
| R1, A2 | Major | A stop longer than 400 characters stands in two rows, so a wrong workshop name would be mailed to the operator | BUILT WITHOUT IT: `stop_lines` puts the next row behind the first, with a test |
| R2, A1 | Major | A single `%` breaks the statement on the `tcp` transport, silently | BUILT WITHOUT IT: the pattern is a parameter; a failed read prints a line |
| R3, A7, S6 | Major | "Done when" asks for a stop on the spare case and does not say how | BUILT WITHOUT IT: done when one test mail arrives (`plan.md` N1.9) |
| R4, A12 | Major, Nit | The port check compares a number with text and would refuse every start | NOT BUILT as a refusal; the warning compares text with text |
| R5 | Major | How to read three settings of the live service without showing its secrets | NOT NEEDED for the ports; the HOME refusal names the folder to set |
| A3, S4 | Major | One mail in 24 hours silences the case it was added for | NOT BUILT |
| A4, S1, S2 | Major | The mails point to a page that shows no case id, and no reason for a retried case | BUILT WITHOUT IT: the row on the admin page shows the first 8 characters of the id; the mail names the page with the owner's own cases and the log folder |
| A5, R7 | Major, Nit | HOME that is not set | BUILT WITHOUT IT: counts as the login user's folder, with a test |
| A6, R12, S9, S20 | Major, Nit | Files the plan forgot: README, `.env.example`, `plan.md`, the design, DECISIONS | FIXED with the build |
| S3 | Major | A stop older than a day is never mailed, and the text does not say so | BUILT WITH a limit of 3 days, said in the function and in the README |
| S5 | Major | Two port checks that nobody decided | NOT BUILT |
| R6, A10, S13 | Nit | The new block has to stand after `fixed = …` | BUILT WITHOUT IT |
| R8, A11 | Nit | 200 kept keys against an unlimited list | BUILT WITH 1000 kept keys and one line per case |
| R10, A8, A9, A13, S10, S12 | Nit | Tests and pins for the copied rules | FIXED with the build: `test_alert_stops.py` compares the patterns with `case-stop.ts` |
| R11, A15, S18, S19, S21, S22 | Nit | Texts and tests of the start checks | FIXED with the build (HOME part) or NOT BUILT (ports) |
| R13, A14 | Nit | The list of mails for the README | FIXED: README, step 4 of the host set-up |
| R9, A16, A17, S7, S8, S11, S14, S15, S16, S17, S23 | Nit | Wording and wrapped code in the section | Gone with the section |
