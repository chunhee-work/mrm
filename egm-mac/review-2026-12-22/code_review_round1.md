# Code review round 1 (2026-12-22): everything merged since the last whole-project review (PR 340-343) and its callers

## A. Merimen page scripts (create, report, rates, narratives, naming page)
| Id | Sev | Where | Finding | Outcome |
|---|---|---|---|---|
| A1 | Major (Mac `go` path) | `createpar2_sinar.mjs` 186, 231; `phase_a.py` 110, 292, 695-706 | When Merimen does not answer, the old form's own hints are read as a refusal, so the plate is submitted again: possible second case | Fixed (d57782c) |
| A2 | Major | `narrpar.mjs` 31, 47-49 | Old narratives pass the check: only "ticked and more than 5 characters" is tested, never the text | Fixed (d57782c), seen on the fake page only |
| A3 | Major | `reportpar.mjs` 109, 115, 129 | A late city re-pick clears the postcode after it was typed; saved blank | Fixed (d57782c) |
| A4 | Major (live page not seen) | `createpar2_sinar.mjs` 57-63 | An OK button pressed once is never pressed again, though Zurich shows two boxes in a row | Fixed (d57782c), seen on the fake page only |
| A5 | Major (live page not seen) | `createpar2_sinar.mjs` 117, 141, 165, 178 | Damage Type is not checked again after the workshop re-render that can clear it (playbook 02) | Fixed (d57782c), seen on the fake page only |
| A-N1 | Nit | `narrpar.mjs` 28-29 | The "same text" check can never be true on the live page: about 4.5 s lost and a false TIMEOUT line per case | Fixed (d57782c) |
| A-N2 | Nit | `createpar2_sinar.mjs` 117 | On a hand run with `REUSE=` the workshop wait ends at once | Fixed (d57782c) |

## B. Uploads and `applyall.mjs`
| Id | Sev | Where | Finding | Outcome |
|---|---|---|---|---|
| B1 | Major | `applyall.mjs` 245, 249, 277-279; `finish.py` 84-90 | The repair pass deletes the bracketed twin of a row it has just deleted (the "exact row wins" rule is worked out again after the exact row is gone) | Fixed (2dd9870) |
| B2 | Major | `applyall.mjs` 39-50, 74-75, 223-230 | A details save slower than about 14 s puts every new manual row in twice | Contested, measured: a page function waits while a form is on its way, so a 16 s save gives no second row, also with the script as it was. The test stays |
| B3 | Major | `applyall.mjs` 42-46 | An OK box that stays up during a slow save is pressed every 350 ms, each press posts the form again | Contested, same measurement: an OK box that stays up posts the form once. The test stays |
| B4 | Major | `uploadphotos.mjs` 80, 89-91 | The next windows are sent behind a window with refused photos | Fixed (f354e6a), narrower: only photos refused at the end of a window hold the next one |
| B5 | Major | `uploadpar.mjs` 56-65, `uploadphotos.mjs` 37-40 | The upload page is used as soon as the file box exists, not when its script is ready | Fixed (f354e6a) |
| B6 | Major | `applyall.mjs` 267-289 | Misc prices (Paintwork 500.00) are written but never read back | Fixed (2dd9870) |
| B-N1..N4 | Nit | CI, `uploadpar.mjs` 28, playbook 06 / 08, `noRow` | New script tests never run in CI; count believed after 0.3 s; two playbook lines behind the code; `noRow` cut at 220 characters | Fixed: N1 by `merimen-forms.yml` (3447f65), N2 f354e6a, N3 74e3082, N4 = D-N6 |

## C. Batch orchestration
| Id | Sev | Where | Finding | Outcome |
|---|---|---|---|---|
| C-1 | Major (Mac runs only) | `mrm.py` 237-293, `phase_a.py` 448, `add_missing.py` 64 | A valid login with no session tab open waits for ever for a new login | Fixed (f354e6a) |
| C-N1 | Nit | `photos.py` 157 | The reason of a stalled upload never reaches the log; the test uses a line the script does not print | Fixed (f354e6a) |
| C-N2 | Nit | `phase_b.py` 198-229, `mac_run.py` 854 | A crash while building the draft is reported as broken photo work | Fixed (f354e6a) |
| C-N3 | Nit | `phase_b.py` 8-12, `mac_run.py` 703-705 | Two descriptions give the old order | Fixed (f354e6a) |

## D. Step 2 Python, how the worker reads it, naming desk save
| Id | Sev | Where | Finding | Outcome |
|---|---|---|---|---|
| D-M1 | Major (`APPLYALL=1` only) | `apply_plan.py` `short_repair` -> `set_cmt` | A short repair sends every plan comment again with `Name#1` = catalogue row; when the manual copy stands first on the page the two comments are swapped, and nothing says so (playbook 07 line 35) | Fixed (2dd9870) |
| D-M2 | Major | `slim_brief.py` 240-244, `mac_plan.py` 188-195, `mac_run.py` 886 | The planner now writes its doubts only into the plan file's `flags`; no code reads that key, so the person who submits never sees them | Fixed (f354e6a) |
| D-N1 | Nit | `finish.py`, `side_guard.py` (this session's own fix for B1) | Rows unreadable before a delete: the exact names were not recorded, and the helpers had no test | Fixed (2dd9870) |
| D-N2 | Nit | `finish.py` 195 | Every comment on Front Panel Upper is taken off, not only a side comment | Fixed (962b8f2) |
| D-N3 | Nit | `finish.py` 253, `side_guard.py` 215 | Plan names with a double space or a bracket are compared raw | Fixed (962b8f2) |
| D-N4 | Nit | `finish.py` 164, 215, 225 | Three warnings name no plate, so they never reach the case page | Fixed (962b8f2) |
| D-N5 | Nit (`APPLYALL=1` only) | `applyall.mjs` 264, 284 | A manual price still wrong after the repair pass is not printed | Fixed (2dd9870) |
| D-N6 | Nit (`APPLYALL=1` only) | `apply_plan.py` 235-236 | `no row for:` can be cut off in the long joined line (same as B-N4) | Fixed (2dd9870) |
| D-N7 | Nit | `naming-desk.tsx` 758-765 | Closing or reloading the tab with the name box open loses the typed text without a word | Fixed (d428589), taken out again on 2026-12-23: a new browser question is a UI change, and the owner wants none that is not a bug |
| D-N8 | Nit | `web/e2e/desk.e2e.mjs` | The new save rule has no test; line 151 still says "autosave" | Fixed (d428589) |
| D-N9 | Nit | playbook 07 lines 14, 29, 222; playbook 08 line 5; `egm-260/design.md` 565 | Docs name scripts, files and lines that are not in the code | Fixed (74e3082) |

## E. Found by the author while fixing (all fixed unless noted)
**Photos**
- Photos added after Phase A never reached Merimen; a PNG or WebP photo was never counted as uploaded (now sent as JPG).
- One photo that did not match kept every new name from being written; a cut-off upload with repeated names could not go on.
- The Step 2 draft was made twice in Phase B. A banned placeholder name of the photo model stopped Phase A.
- A photo name or added part typed in capitals with the word STOP was read as a stop of the case.

**Report, rates, create**
- Merimen's own refusal message of a report save never reached the case page.
- The rates check accepted any value that could be read (now 10 / 0 / 30).
- A case created without an Adjuster could never go on by itself. A form refused before Create was pressed ended the case.

**Step 2**
- A plan made again with another quantity for the same manual row kept the recorded quantity; a plan without manual rows left the earlier plan's prices.
- After a change of photo names the parts of the old names stayed ticked.
- Planned labour lines that Merimen does not keep, and a part left out because of a double name, were timeline lines nobody could act on.
- The findings of the last checks were one row cut at 400 characters, at most 8 lines.

**What the user sees**
- The worker's notes and the planner's doubts were not on the page of a done case. The guesses were raw English on a Chinese page.
- Failures on our side were told to the user as things to check. Several worker lines showed as raw English on the Chinese and Malay pages.
- Chinese failure texts named a button by a name it does not have; the red button on the first page cut off its words on desktop; the steps of a
  running case stood 24 px left of their headings (since PR #289).
- A stop on our side after the last try had no Delete button. A missing document was named only on the first page; two of them counted as one.

**Website and tests**
- A document read that failed on our side waited for a press of Read again; three normal reads used up the restarts of a case.
- The tests of the batch and Step 2 scripts ran in no CI job (now in the worker job).
- Six speed tests of `tools/mrm-test` failed on a busy machine: they judged by the clock. They now judge by the waits a script chose.
