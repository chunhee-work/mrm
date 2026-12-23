# Goldfish annotated review report: the review loop on the case workflow

**Target:** `egm-mac/design.md` (whole file) and all code the branch changed since `dde8eb2`, with its callers.
**Rule of the loop:** every round has fresh reviewers who have read nothing but the files they are given. A round is clean when it has no open
Blocker or Major. The loop ends after two clean rounds in a row; there is no limit of rounds (owner, 2026-12-22). A settled row is not opened
again without a new argument.

| Round | Date | Reviewers | Document | Code | Clean |
|---|---|---|---|---|---|
| 1 | 2026-12-22 | stages 5, 6 and 7 (6 reviewers, rev 24 and 25); code in 4 areas | 0 B, 60 M, 59 N | 0 B, 14 M, 18 N: `code_review_round1.md` | no |
| 2 | 2026-12-22 | stages 8 and 9 (4 reviewers, rev 26); code in 7 areas | 0 B, 23 M, 41 N | 0 B, 43 M, 60 N: `code_review_round2.md` | no |
| 3 | 2026-12-23 | 4 reviewers on the document (rev 27); code in 8 areas | 0 B, 26 M, 54 N | 0 B, 22 M, 60 N: `review_round3.md` | no |
| 4 | 2026-12-23 | 4 reviewers on the document (rev 28); code in 8 areas | 0 B, 34 M, 49 N | 0 B, 9 M, 43 N: `review_round4.md` | no |

The rows of rounds 1 and 2, each with its outcome, are in the reports of the stages and in the two code reports. From round 3 on every round has one
report, `review_round<N>.md`, for the document and the code together.

**Severity of a code finding, made exact before round 4** (`code_review_brief.md`): a Major is a real failure in a plausible case, where one thing goes
wrong or is unusual. A failure that needs two independent rare events in the same case is a Nit. Until round 3 the reviewers decided this
themselves and some such rows were counted as Major. Valid Nits are fixed as before.

**Severity of a finding about the document, made exact before round 5.** The reviewers' own instructions name Blocker, Major and Nit without saying
what they mean, so each reviewer drew the line elsewhere (3 to 14 Majors from the four reviewers of round 4 on one text). From round 5 on every
prompt says it:
- **Blocker:** somebody who builds or operates the system from the document would likely cause wrong data or lost work in normal use.
- **Major:** a statement that is wrong against the code or an owner decision; a contradiction inside the document; a missing fact without which a
  reader cannot judge a decision the document makes, or cannot carry out an operator step it describes.
- **Nit:** the rest: wording, order, repetition, length, one more fact one would like, a term the context makes clear, something that could be
  simpler later.

Every valid Nit is still fixed, as with the code.

## Full test runs
After the fixes of a round every suite runs once on the commit that the next round reads.

| After round | Commit | Website | Worker | Batch and Step 2 scripts | Fake Merimen pages |
|---|---|---|---|---|---|
| 3 | e02a650 | 734 passed (560 in `src`, 129 with a database, 45 payments), types clean, 3 script checks passed | 1,760 passed, 3 skipped; `cdp.mjs` 44 passed | 344 passed | 250 passed |
