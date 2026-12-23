# Goldfish annotated review report: the review loop on the case workflow

**Target:** `egm-mac/design.md` (whole file) and all code the branch changed since `dde8eb2`, with its callers.
**Rule of the loop:** every round has fresh reviewers who have read nothing but the files they are given. A round is clean when it has no open
Blocker or Major. The loop ends after two clean rounds in a row; there is no limit of rounds (owner, 2026-12-22). A settled row is not opened
again without a new argument.

| Round | Date | Reviewers | Document | Code | Clean |
|---|---|---|---|---|---|
| 1 | 2026-12-22 | stages 5, 6 and 7 (6 reviewers, rev 24 and 25); code in 4 areas | 0 B, 60 M, 59 N | 0 B, 14 M, 18 N: `code_review_round1.md` | no |
| 2 | 2026-12-22 | stages 8 and 9 (4 reviewers, rev 26); code in 7 areas | 0 B, 23 M, 41 N | 0 B, 43 M, 60 N: `code_review_round2.md` | no |

The rows of rounds 1 and 2, each with its outcome, are in the reports of the stages and in the two code reports. From round 3 on they are below.
