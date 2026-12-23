# Consolidated review report (2026-12-22 / 23): the case workflow

**Target:** `egm-mac/design.md`, the design of the whole case workflow (upload, document read, Phase A, photo names, Phase B, "Ready to submit by
hand"). Reviewed as rev 24 (stages 5, 6), rev 25 (stage 7) and rev 26 (stages 8, 9). The document is now rev 27.
**Mode:** uninterrupted, stages 5 to 9. All ten reviewers finished.

| Stage | Report | Blocker | Major | Nit |
|---|---|---|---|---|
| 5 Zoom-out, false compromises | `zoom_out_report.md` | 0 | 11 | 8 |
| 6 Comprehension | `comprehension_report.md` | 0 | 12 | 9 |
| 7 Critic (design, structure, style) | `critic_report.md` | 0 | 37 | 42 |
| 8 Second zoom-out | `intermediate_zoom_out_report.md` | 0 | 5 | 6 |
| 9 Implementation readiness | `implementation_readiness_report.md` | 0 | 18 | 35 |

The code under the design was reviewed beside it: `code_review_round1.md`, `code_review_round2.md`. The rounds that follow are in
`goldfish_review_report.md`.

## Tasks, by priority

🔴 **Blocker:** none.

🟡 **Major**

| Task | What was wrong | What was done |
|---|---|---|
| T1. What stops a case | The design named stops that no longer exist and left out others; a missing document, an unsaved report and a first login check without an answer were described wrongly. The owner's rule of 2026-12-22 ("automatic, never stop and ask the user") was not in it | The section "What stops a case" with four tables. Code: a missing document is a note, the login check is tried again by itself, every pattern of the worker is compared with the scripts' own texts |
| T2. The operator hears nothing | The mails named as safety nets could not be sent; a stop only we can fix reached nobody | Code: one mail per stop on our side. `plan.md` N1.9: three settings on the host, done when one test mail arrives. A mail for a fault that hits every case is a candidate |
| T3. A design that could not be read | Change log, rules said in up to six places, 21 unexplained terms, code values | Written again: 405 lines of notes became a design with a word list; rev 27 says each rule once (380 lines) |
| T4. Missing parts | Automatic Chrome per firm, doorbell, short planner prompt, who creates the jobs | Described, each once |
| T5. Second Merimen case for one claim | The guard's limits were not said; it lives on one disk; a stopped case holds its plate | Described, one risk row each; the marks are part of the restore recipe (`plan.md` N1.5) |
| T6. One host | A second firm, the full disk and the choice of one Mac mini were not discussed; a wrong HOME setting would write into the owner's own files | Rows in "Alternatives" and "Risks"; `plan.md` N1.7, N1.8. Code: the worker does not start with the owner's HOME |
| T7. What the planner can reach | Said too wide in one place, too narrow in another; its transcripts stayed on the host | "The planner" says what is allowed and what is left open. Code: no transcript is written |
| T8. Rollback | The old switch was called a rollback although its rules are out of date | Rollback = pause, or revert and restart |
| T9. Waiting longer than needed | A case waited up to 15 minutes after the login worked again | Code: a good login clears the wait |
| T10. Cost and proof | No cost, no acceptance test | "Cost and proof"; the numbers to watch are in `plan.md` N2 |
| T11. Not proven live | Photo repair and take-off of parts were described as proven | Said in the text and in the pull request |

🟢 **Nit:** 100 rows of wording, cell contents, terms and references; applied, except three that were declined: I5 (a list
of tab owners) and I6 (repeat only the catalogue step) save minutes in a rare case and add a second way to do the same thing; ZO-N6, because
playbook 09 asks for the car-model report of every case.

**Kept as candidates in `plan.md` §A4, not decided:** the plan beside the photo work also after changed names (I1), one limit for all planner runs
(I2), a read-only folder per rules commit (I3), a result file with codes (I4), a mail about a fault that hits every case (ZO-M4).

## Traceability

| Task | Stage 5 | Stage 6 | Stage 7 | Stage 8 | Stage 9 |
|---|---|---|---|---|---|
| T1 | Z4, Z5, N2 | C9, C11 | DE-M1, M2, M3, M7, N3-N5; ST-N6; SY-M3, M4, M9-M11, M14, N1-N4, N9-N11, N13, N15-N17 | ZO-N5 | |
| T2 | | | ST-M5; DE-M6, M10; SY-M7 | ZO-M1, M2, M4 | R1-R3, R6-R8, R10, R13; A1-A4, A6, A8-A11, A13, A14, A17; S1-S4, S6, S8-S13 |
| T3 | Z1, N1, N5, I7 | C6, C8, C10, C12, C13-C21 | ST-N1-N5, N7; DE-N2, N12; SY-N14, N18-N21 | ZO-M5, N1-N3 | S7, S11, S14-S17, S23; A16; R9 |
| T4 | Z3, N3, N4 | C5, C7 | ST-M2, M3; DE-N7, N9; SY-N5 | | |
| T5 | | C20 | ST-M6; DE-M8, M9; SY-M5, M6 | | |
| T6 | | C21 | DE-M5, M13, M14, N6, N10, N11; SY-M17, N7, N12 | ZO-M3 | R4, R5, R11, R12; A5, A7, A12, A15; S5, S18-S22 |
| T7 | Z2, I2 | | ST-M4; DE-M11, N8, N13; SY-M8, M15 | | |
| T8 | Z6 | | DE-M4; SY-M1, M2, M13 | | |
| T9 | Z7 | C1-C4 | | | |
| T10 | | | DE-M12; SY-N6 | ZO-N1 | |
| T11 | | | DE-N14; SY-M12, M16 | ZO-N4 | |
| Candidates | I1-I4 | | ST-M1; DE-N1; SY-N8 | ZO-M4 | |
| Declined | I5, I6 | | | ZO-N6 | |
