# Review round 3 (2026-12-23): the document (rev 27) and everything the branch changed since `dde8eb2`

Twelve fresh reviewers, each alone, read-only, each with one area: four read `egm-mac/design.md`, eight read code. They read commit `178501a`. All
twelve finished. **0 Blocker, 48 Major, 114 Nit.** A few findings name the same fault from two sides; the table says which. Round 3 is not
clean.

Outcome words: **Fixed (commit)**; **Candidate** = not built, written down in `plan.md` §A4; **Declined** = a Nit that is not changed, with the
reason; **Accepted** = a limit that stays and is written down. No finding was contested.

While the round was being worked on, the owner decided two things (2026-12-23): a finished case says Done and nothing else ("never this, when done then
it's done"), and no page changes unless it is a bug. The list of notes on the finished case, the flag on its line and other changed looks were
taken out (88f57f4). Findings about that list have no object any more.

## A. Document: structure (SR3): 0 Blocker, 3 Major, 11 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| SR3-M1 | Major | The open points of the planner do not match `plan.md` N1.1 | Fixed (e02a650) |
| SR3-M2 | Major | No way out is described for "Somebody on our side looks" (also DC3-N3) | Fixed (e02a650): what the operator does, three cases |
| SR3-M3 | Major | "A newly saved login" promises a mail without its condition (also SY3-M9) | Fixed (e02a650) |
| SR3-N1..N11 | Nit | Owner decision without a link, headings, empty table cells, diagram arrows, start of Phase A, two meanings of "open", unexplained words, two mails missing, waiting text between firms, pointer to unbuilt work, Goal 4 against step 11 | Fixed (e02a650) |

## B. Document: design (DC3): 0 Blocker, 6 Major, 9 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| DC3-M1 | Major | The guard against a second Merimen case lets go after 3 days when the first create has no known result | Fixed (5735ab6): inside a firm a pressed Create holds the plate as long as that case is open here. After it is deleted or has failed: 3 days, named as a risk (e02a650) |
| DC3-M2 | Major | After a merge new scripts run under the old worker process, and no mitigation covers that time | Fixed (e02a650): a risk row, the order of a release, the `Rules:` line names the worker's older commit. A worker that restarts itself: Candidate |
| DC3-M3 | Major | The planner can read more of the host than the document says | Fixed (5735ab6): the login user's home is denied, except the folders it works with |
| DC3-M4 | Major | No risk row for the saved Merimen logins | Fixed (e02a650), and `plan.md` N1.5 |
| DC3-M5 | Major | "The planner decides prices", but code sets them | Fixed (e02a650) |
| DC3-M6 | Major | "Only … end in a note" is wrong (also SY3-M2) | Fixed (e02a650): four places are named |
| DC3-N1 | Nit | The success lines are not compared with the scripts (also SY3-M3) | Fixed (5735ab6) |
| DC3-N2..N9 | Nit | Highest cost, before/after check only in Phase B, when 4 tries are counted, a manual row a person removed, order for taking back worker code, a rules pull that fails, link to an owner decision | Fixed (e02a650) |

## C. Document: style (SY3): 0 Blocker, 9 Major, 23 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| SY3-M1 | Major | Cost per case without the number of cases and without the highest cost (also DC3-N2) | Fixed (e02a650), with the numbers of the database |
| SY3-M4 | Major | "Any other row without a photo is a note" is wrong | Fixed (e02a650) |
| SY3-M5 | Major | The form tests do not run `finish.py` | Fixed (e02a650): the sentence says so |
| SY3-M6 | Major | Speed and load read as if measured | Fixed (e02a650) |
| SY3-M7 | Major | What happens with a newly saved login | Fixed (e02a650) |
| SY3-M8 | Major | What was never seen live is not said in one place | Fixed (e02a650): "Not proven live" |
| SY3-M2, M3, M9 | Major | See DC3-M6, DC3-N1, SR3-M3 | Fixed |
| SY3-N1..N23 | Nit | Wording and exact limits | Fixed (e02a650) |

## D. Document: scope (ZO3): 0 Blocker, 8 Major, 11 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| ZO3-M1 | Major | The take-off of parts after changed names was never compared with a simple lock | Fixed (e02a650): in "Alternatives considered"; how often names change that late is counted in `plan.md` N2 and decides |
| ZO3-M2 | Major | Same plate: two rules for one sentence of the owner | Candidate; both rules are described |
| ZO3-M3 | Major | The guard against a second case reads files on one disk although the database has the facts | Accepted for this change, with a build path in `plan.md` N1.2 and the copy of the marks in N1.5 |
| ZO3-M4 | Major | A Step 2 page that does not load ends the case after one more try | Fixed (9e91a27): put back every time, up to 9 tries, never a finished case without parts |
| ZO3-M5 | Major | Two second implementations are kept switched off and neither document names them | Fixed (e02a650): named, with a decision in `plan.md` N1.11 |
| ZO3-M6 | Major | The create has two procedures and the document says there is one | Fixed (e02a650): described; one procedure is a Candidate |
| ZO3-M7 | Major | The same three questions are asked of the same outside model twice | Fixed (6b5c6ee): the wrong name in the website's table; asking once is a Candidate |
| ZO3-M8 | Major | The kind of a stop is worked out again from English words by every reader | Fixed (e02a650): said in the document, tests pin the words; a field of its own is a Candidate |
| ZO3-N1..N4 | Nit | A third port setting, any commit throws a head start away, eight small files for one state, Phase A repeats the photo step | Candidates; three of the eight files are gone (9e91a27) |
| ZO3-N5..N8, N10, N11 | Nit | Reason against files per case, facts for open question 2, switches that keep an older order, a test among the questions, the insurers' table, altitude | Fixed (e02a650) |
| ZO3-N9 | Nit | Give the second PDF of one kind its own Document Name | Declined: the name is the owner's rule (playbook 06) |

## E. Merimen page scripts (PG3): 0 Blocker, 4 Major, 3 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| PG3-M1 | Major | The Adjuster Report is not saved after the script itself repaired what Merimen refused | Fixed (d285b0a) |
| PG3-M2 | Major | A workshop Lookup whose Search failed is read as "no such workshop" | Fixed (d285b0a) |
| PG3-M3 | Major | Mac: a case made without an Adjuster is created again by the next run | Fixed (d285b0a, 6335960) |
| PG3-M4 | Major | A quantity whose Save did not land is told to nobody (also S23-M4, PH3-M2) | Fixed (8037f13): read back, once more, then `NOT SET` |
| PG3-N1 | Nit | `people()` trusts its own memory | Fixed (d285b0a) |
| PG3-N2, N3 | Nit | A second run over texts Merimen stored slightly changed; Save before the Manager and Adjuster lists are there | Fixed (735c03f) |

## F. Rules, instruction files and CI against the code (RU3): 0 Blocker, 2 Major, 12 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| RU3-M1 | Major | The release recipe writes another website case's Merimen numbers into this case | Fixed (e890b52) |
| RU3-M2 | Major | Playbook 07 describes a second tick with `add_missing.py` that no code does | Fixed (e890b52) |
| RU3-N1..N12 | Nit | Playbooks 00, 01, 02, 06, 07, `.env.example`, `tools/step1/brief.md` | Fixed (e890b52, 1c13afb) |

## G. Step 2 scripts (S23): 0 Blocker, 4 Major, 8 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| S23-M1 | Major | A row without a catalogue price can keep a neighbour's price once a manual row is added above it | Fixed (8037f13) |
| S23-M2 | Major | What a person typed is protected for one run only | Fixed (8037f13) |
| S23-M3 | Major | Rows of parts Thatcham added for the earlier plan are neither deleted nor named | Fixed (8037f13) |
| S23-M4 | Major | See PG3-M4 | Fixed (8037f13) |
| S23-N1, N2, N4..N8 | Nit | False "comment NOT SET", the record after a kept row, the wrong one of two rows of one name, a row in another group, a wrong price said once only, quantity and comment of a part left out, two faults with `APPLYALL=1` | Fixed (8037f13) |
| S23-N3 | Nit | One plate that raises ends the checks of all plates (Mac) | Fixed (6335960) |

## H. Queue, login, doorbell, start and stop (QU3): 0 Blocker, 3 Major, 6 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| QU3-M1 | Major | A Chrome that cannot be started counts as three typed logins; the user is asked to save the login again | Fixed (1c13afb) |
| QU3-M2 | Major | A firm whose Chrome does not work waits without a word and without a mail | Fixed (1c13afb): mail and the page's existing sentence after 10 minutes |
| QU3-M3 | Major | With a full disk the same stop is mailed every minute | Fixed (1c13afb) |
| QU3-N1..N6 | Nit | A first tab that does not answer, tabs of the earlier user, a space in the key, HOME check, text in `.env.example`, a refused mail without a log line | Fixed (1c13afb) |

## I. Website (W3): 0 Blocker, 2 Major, 7 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| W3-M1 | Major | The at-fault party's police report is missing and the page says "Police report" | Fixed (6b5c6ee) |
| W3-M2 | Major | An unclear Keputusan is named as another report | Fixed (6b5c6ee) |
| W3-N1, N4, N7 | Nit | An old remark after the plate was corrected, long plates, "; " inside one sentence | Fixed (6b5c6ee) |
| W3-N2 | Nit | "Nothing has been sent" for a case that is in Merimen, when the firm's details are not complete | Fixed (88f57f4) |
| W3-N3 | Nit | The admin page shows no reason for a long stop on our side | Fixed (53455ad) |
| W3-N5 | Nit | What the website itself did not do is not on the finished case | No object any more: a finished case says Done and nothing else |
| W3-N6 | Nit | A missing insurer name reads "Other document" in the timeline | Declined: a new text on the page, not a bug; the card shows the exact words |

## J. Phase A scripts, photos, last checks (BA3): 0 Blocker, 2 Major, 11 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| BA3-M1 | Major | A worklist that was not read can count as read | Fixed (6335960) |
| BA3-M2 | Major | Mac: a second `phase_b.py` run still says that no name changed | Fixed (6335960) |
| BA3-N1..N11 | Nit | When the mark of an unknown create is written, a hidden first case, car-model step with a held Chrome, a missing PDF beside a double one, an upload over its limit, a name typed between two runs, document words, Liberty note, a held Chrome read as a logout, one plate that takes the others along, marks in `reset_test_case.py` | Fixed (6335960) |

## K. How the worker runs the scripts and reads their output (PH3): 0 Blocker, 3 Major, 7 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| PH3-M1 | Major | An Estimate Details page that does not answer ends the case for good | Fixed (9e91a27) |
| PH3-M2 | Major | See PG3-M4 | Fixed (8037f13) |
| PH3-M3 | Major | Quantities, comments and the last fill of conditions get one try only | Fixed (8037f13) |
| PH3-N1..N7 | Nit | Doubts of a plan that was never applied, the last try promises another run, a manual row with one field, the last answer of a name list decides, "no colour" from a part of the photos, a restart during the colour read, a run without a record | Fixed (9e91a27) |

## L. One case across all parts (AC3): 0 Blocker, 2 Major, 6 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| AC3-M1 | Major | A right photo name can go into Merimen with the other side, nobody is told, and the user cannot keep it | Fixed (53455ad) |
| AC3-M2 | Major | The step window never ticks five of the seven Merimen steps; the admin Workflow page ticks none | Fixed (53455ad) |
| AC3-N1..N6 | Nit | Lost price note, a report title that is not ours, long stops in two rows (two places), long plates, doubts of a plan never applied | Fixed (8037f13, 9e91a27, 53455ad, 6b5c6ee) |

## Tests
Every fix has a test that fails on the code before it, where the fault can be shown by a test. The results of the full run are in
`goldfish_review_report.md`, row "Round 3".
