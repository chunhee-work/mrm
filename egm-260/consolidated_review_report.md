# Consolidated review: PR 260 (Mac live-test port)

The review ran uninterrupted: Stages 5 → 6 → 7 → 8 → 9, each with Goldfish reviewers in a fresh context. Each stage's findings were fixed before the next stage started. The reports are in `egm-260/`.

| Stage | Report | Blockers | Majors | What changed |
|---|---|---|---|---|
| 5 Zoom out | zoom_out_report.md | 1 | 12 | applyall landing check, PRESS_AS, CM as a stop, login starts staggered, second delete removed |
| 6 Comprehension | comprehension_report.md | 0 | 15 | terms, where things run |
| 7 Critic | critic_report.md | 2 | 20 | one shared start lock, the same door test as guard(), re-tick only CP/CM, applyall keeps the PR 251 guarantees, prices set once, Alternatives, Risks & Mitigations, Rollout |
| 8 Zoom out again | intermediate_zoom_out_report.md | 0 | 4 | no second rows read, fixc keeps only the regulator branch, DECISIONS.md entry |
| 9 Readiness | implementation_readiness_report.md | 0 | 13 | 11 code fixes (listed in that report), 7 tests, the file plan |

## Open (for the owner)
- 🟡 **Start-lock throughput.** One lock for the whole Mac mini means at most 2 starts a second. With 100 cases at once on the old chain, that is up to about 20-25 min of waiting for start slots. This is recorded in `web/DECISIONS.md`. The owner's OK is needed.
- 🟡 **Rollout order.** Stop the worker, pull, run `FORCE=1 setup.sh`, then restart. If RULES_DIR points to the owner's rules repo, these changes must be there too.
- 🟢 **APPLYALL stays off** until a clean gate run on 22322366 and the owner's decision on the old chain.

## Traceability
Each stage report lists, after each finding, the change that resolved it. Findings that were accepted without a change are listed under "Accepted" in Stages 8 and 9.
