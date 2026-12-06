# Stage 8: Intermediate Zoom Out (egm-260/design.md rev 4)

Reviewer: egm-zoom-out (zoom-out-standard). It audited the comprehension and critic additions against zoom_out_report.md.

Status of the Stage 5 findings:
- 1, 6, 7, 10, 11 and 12: fixed.
- 2, 3, 8 and 9: accepted, and now recorded.
- 4: fixed; `_gap` is kept on purpose.
- 5: stated.

Findings and what rev 5 did:
- **M1 (Major)**: finish.py re-read rows a second time for DIRTY cases, a leftover of the removed second delete. → **Code**: only a missing rows file is read again. The design text is fixed.
- **M2 (Major)**: ROWS_STATE applies on every path, but the design said it was APPLYALL only. The cross-HOME lock claim also depends on the owner's mrm.py. → The design and DECISIONS.md now state ROWS_STATE on every path, and the precondition for the owner's runs is stated.
- **M3 (Major)**: §7 is growing for a path that is off; the suggestion was to drop REUSE/DIRTY until measured. → Not done. PROMPT.md item 7 asks for FRESH reuse in finish.py and checkall.py (ROWS_STATE, REUSE). Kept and recorded as accepted. The gate run measures it.
- **M4 (Major)**: the conflict with the owner's target ships at merge with no recorded acceptance. → A DECISIONS.md entry is added, the owner's OK is asked before merge, and Rollout step 5 measures the queue wait.
- **N1**: no DECISIONS.md entry. → Added and listed in the plan.
- **N2**: `_gap` duplicates `_stagger`, and the evidence numbers (96 vs 12) disagree. → Kept. `_gap` predates this PR and is used by the worker tests. Both numbers come from different tests (the 50-user load test vs the Mac test).
- **N3**: the `fixc` hinge branch differs from the old chain. → **Code**: removed.
- **N4**: the `ok` list was incomplete. → Completed.
- **N5**: code-level detail in Risks. → Cut to one line.
