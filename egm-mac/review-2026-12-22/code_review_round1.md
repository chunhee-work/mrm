# Code review round 1 (2026-12-22): everything merged since the last whole-project review (PR 340-343) and its callers

## A. Merimen page scripts (create, report, rates, narratives, naming page)
| Id | Sev | Where | Finding |
|---|---|---|---|
| A1 | Major (Mac `go` path) | `createpar2_sinar.mjs` 186, 231; `phase_a.py` 110, 292, 695-706 | When Merimen does not answer, the old form's own hints are read as a refusal, so the plate is submitted again: possible second case |
| A2 | Major | `narrpar.mjs` 31, 47-49 | Old narratives pass the check: only "ticked and more than 5 characters" is tested, never the text |
| A3 | Major | `reportpar.mjs` 109, 115, 129 | A late city re-pick clears the postcode after it was typed; saved blank |
| A4 | Major (live page not seen) | `createpar2_sinar.mjs` 57-63 | An OK button pressed once is never pressed again, though Zurich shows two boxes in a row |
| A5 | Major (live page not seen) | `createpar2_sinar.mjs` 117, 141, 165, 178 | Damage Type is not checked again after the workshop re-render that can clear it (playbook 02) |
| A-N1 | Nit | `narrpar.mjs` 28-29 | The "same text" check can never be true on the live page: about 4.5 s lost and a false TIMEOUT line per case |
| A-N2 | Nit | `createpar2_sinar.mjs` 117 | On a hand run with `REUSE=` the workshop wait ends at once |

## B. Uploads and `applyall.mjs`
| Id | Sev | Where | Finding |
|---|---|---|---|
| B1 | Major | `applyall.mjs` 245, 249, 277-279; `finish.py` 84-90 | The repair pass deletes the bracketed twin of a row it has just deleted (the "exact row wins" rule is worked out again after the exact row is gone) |
| B2 | Major | `applyall.mjs` 39-50, 74-75, 223-230 | A details save slower than about 14 s puts every new manual row in twice |
| B3 | Major | `applyall.mjs` 42-46 | An OK box that stays up during a slow save is pressed every 350 ms, each press posts the form again |
| B4 | Major | `uploadphotos.mjs` 80, 89-91 | The next windows are sent behind a window with refused photos |
| B5 | Major | `uploadpar.mjs` 56-65, `uploadphotos.mjs` 37-40 | The upload page is used as soon as the file box exists, not when its script is ready |
| B6 | Major | `applyall.mjs` 267-289 | Misc prices (Paintwork 500.00) are written but never read back |
| B-N1..N4 | Nit | CI, `uploadpar.mjs` 28, playbook 06 / 08, `noRow` | New script tests never run in CI; count believed after 0.3 s; two playbook lines behind the code; `noRow` cut at 220 characters |

## C. Batch orchestration
| Id | Sev | Where | Finding |
|---|---|---|---|
| C-1 | Major (Mac runs only) | `mrm.py` 237-293, `phase_a.py` 448, `add_missing.py` 64 | A valid login with no session tab open waits for ever for a new login |
| C-N1 | Nit | `photos.py` 157 | The reason of a stalled upload never reaches the log; the test uses a line the script does not print |
| C-N2 | Nit | `phase_b.py` 198-229, `mac_run.py` 854 | A crash while building the draft is reported as broken photo work |
| C-N3 | Nit | `phase_b.py` 8-12, `mac_run.py` 703-705 | Two descriptions give the old order |

## D. Step 2 Python, how the worker reads it, naming desk save
| Id | Sev | Where | Finding |
|---|---|---|---|
| D-M1 | Major (`APPLYALL=1` only) | `apply_plan.py` `short_repair` -> `set_cmt` | A short repair sends every plan comment again with `Name#1` = catalogue row; when the manual copy stands first on the page the two comments are swapped, and nothing says so (playbook 07 line 35) |
| D-M2 | Major | `slim_brief.py` 240-244, `mac_plan.py` 188-195, `mac_run.py` 886 | The planner now writes its doubts only into the plan file's `flags`; no code reads that key, so the person who submits never sees them |
| D-N1 | Nit | `finish.py`, `side_guard.py` (this session's own fix for B1) | Rows unreadable before a delete: the exact names were not recorded, and the helpers had no test |
| D-N2 | Nit | `finish.py` 195 | Every comment on Front Panel Upper is taken off, not only a side comment |
| D-N3 | Nit | `finish.py` 253, `side_guard.py` 215 | Plan names with a double space or a bracket are compared raw |
| D-N4 | Nit | `finish.py` 164, 215, 225 | Three warnings name no plate, so they never reach the case page |
| D-N5 | Nit (`APPLYALL=1` only) | `applyall.mjs` 264, 284 | A manual price still wrong after the repair pass is not printed |
| D-N6 | Nit (`APPLYALL=1` only) | `apply_plan.py` 235-236 | `no row for:` can be cut off in the long joined line (same as B-N4) |
| D-N7 | Nit | `naming-desk.tsx` 758-765 | Closing or reloading the tab with the name box open loses the typed text without a word |
| D-N8 | Nit | `web/e2e/desk.e2e.mjs` | The new save rule has no test; line 151 still says "autosave" |
| D-N9 | Nit | playbook 07 lines 14, 29, 222; playbook 08 line 5; `egm-260/design.md` 565 | Docs name scripts, files and lines that are not in the code |
