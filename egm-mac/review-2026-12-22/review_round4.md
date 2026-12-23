# Review round 4 (2026-12-23): the document (rev 28) and everything the branch changed since `dde8eb2`

Twelve fresh reviewers, each alone, read-only, each with one area: four read `egm-mac/design.md`, eight read code. They read commit `26c4010`. All
twelve finished. **0 Blocker, 43 Major, 92 Nit.** Some findings name the same fault from two sides; the table says which. Round 4 is not clean.

Outcome words: **Fixed (commit)**; **Candidate** = not built, written down in `plan.md` §A4; **Declined** = a Nit that is not changed, with the
reason; **Accepted** = a limit that stays and is written down. No finding was contested.

34 of the 43 Majors are about sentences of the document, 9 about code. The document was rewritten as rev 29: each rule stands once, exact numbers
are left to the code, and mails, switches and the same-plate cases have a table each.

## A. Document: structure (SR4): 0 Blocker, 5 Major, 11 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| SR4-M1 | Major | "The website shows them" also for the notes, against the owner's decision (also SY4-M8) | Fixed (68be312) |
| SR4-M2 | Major | One row of "Alternatives considered" gives only the owner's words (also DC4-N1) | Fixed (68be312): the reason and the commit |
| SR4-M3 | Major | "No catalogue" stands for two things with two outcomes: the page did not load, and the model has none | Fixed (68be312) |
| SR4-M4 | Major | Eight switches without a value; `off` changes nothing for some (also SY4-M11, DC4-N3) | Fixed (c32ff79): all eight take the same words, and the worker says at its start which are set and warns of an unknown value; a table with what comes back (68be312) |
| SR4-M5 | Major | A read that gave up waits for its user, which the goals and the rules exclude | Fixed (68be312): named as the one exception |
| SR4-N1..N11 | Nit | "Failed" not explained, mails that read as if in force, Goal 4 against step 11, the diagram, unexplained words, two names for one thing, two rows that overlap, outline, a blank line, the batch scripts, mails to a firm | Fixed (68be312) |

## B. Document: design (DC4): 0 Blocker, 12 Major, 10 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| DC4-M1 | Major | A case can end Done with an estimate that has no part (also ST4-M4, SY4-M1) | Fixed (ea653b9): see ST4-M4 |
| DC4-M2 | Major | A case can end Done with no document in Merimen | Fixed (88e1bea): the step is done once more, the job is put back twice, the note says what happened. Still never a stop (owner, 2026-12-14) |
| DC4-M3 | Major | The list of places where a broken script becomes a note is not complete (also SY4-M2) | Fixed (68be312): said without a count |
| DC4-M4 | Major | Nobody learns of a re-login that never works | Fixed (d4046ee): a mail to the operator and the existing line "we are fixing the worker" after ten minutes. The retry without a limit stays (owner, 2026-12-15) |
| DC4-M5 | Major | The worker sees an older open case of the plate and creates another | Fixed (8460c62): nothing is created while a case of the plate is open, whoever made it (owner, 2026-12-15) |
| DC4-M6 | Major | The load row leaves out two serial stages and the slowest measured step | Fixed (68be312), with two more numbers for the load test in `plan.md` N1.8 |
| DC4-M7 | Major | "Not proven live" leaves out three known items (also SY4-M3) | Fixed (68be312) |
| DC4-M8 | Major | More data goes to Jev than the document says (also SY4-M9, ZO4-N7) | Fixed (68be312): a table of what goes to an outside service |
| DC4-M9 | Major | GitHub is the widest way to the Merimen logins and is not named | Fixed (68be312), with `plan.md` N1.3 and N1.5 |
| DC4-M10 | Major | The highest planner cost has no limit, and it is not the highest | Fixed (68be312): said with its size. A limit on refused plans: Candidate |
| DC4-M11 | Major | After a fault that hits every case nothing starts the stopped cases again | Fixed (0b641eb): `python -m autopilot_worker.again` |
| DC4-M12 | Major | No alternative is given for how the worker gets into Merimen | Fixed (68be312) |
| DC4-N1..N10 | Nit | See SR4-M2; a put-back writes notes; switch values; how often a create is sent; the settings of a second firm; open question 1; how long uploaded files stay; the condition of the mails; a case the worklist does not show; an outage of an outside service | Fixed (68be312); N2 also in the code (73d30a9), N3 (c32ff79) |

## C. Document: style (SY4): 0 Blocker, 14 Major, 18 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| SY4-M4 | Major | "The operator watches the first live case of each": nothing says when one happened | Fixed (68be312): the words to look for in `case_events` |
| SY4-M5 | Major | The cost per case holds for one way only | Fixed (68be312), also in `plan.md` §A1 |
| SY4-M6 | Major | "One operator mail per stop" without its condition | Fixed (68be312): the table "Mails" |
| SY4-M7 | Major | The notes are written twice, so a count of the lines counts too many | Fixed (68be312), also in `plan.md` N2 |
| SY4-M10 | Major | "The worker's own secrets are removed first": two keys stay | Fixed (68be312). The two keys of the AI services stay on purpose; a test pins it |
| SY4-M12 | Major | The rule for two cases of one plate depends on "failed", which is not defined | Fixed (68be312) |
| SY4-M13 | Major | "A price nobody found is 0.00" is given as the way a person sees it | Fixed (68be312) |
| SY4-M14 | Major | What is checked before and after a plan is applied | Fixed (68be312) |
| SY4-M1, M2, M3, M8, M9, M11 | Major | See DC4-M1, DC4-M3, DC4-M7, SR4-M1, DC4-M8, SR4-M4 | Fixed |
| SY4-N1..N18 | Nit | Wording, exact limits, repetition | Fixed (68be312) |

## D. Document: scope (ZO4): 0 Blocker, 3 Major, 10 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| ZO4-M1 | Major | Parts taken off after changed names: facts for the decision are missing, and the simplest way is not compared | Fixed (68be312): when it can happen, the size today, the third way as a row of its own. What decides is counted in `plan.md` N2 |
| ZO4-M2 | Major | Our own code cuts a long stop into two rows, and three readers join them again | Fixed (73d30a9): a stop is one row, however long; the three joins are gone |
| ZO4-M3 | Major | "Create was pressed" is read from English sentences in a second program although the database has a mark for it | Fixed (73d30a9): the worker writes the mark, both programs read it |
| ZO4-N1, N2, N6, N7, N9, N10 | Nit | A note the code does not write; two meanings of "holds the plate"; repetition; what goes to Jev; who uses `applyall.mjs`; what the count of head starts decides | Fixed (68be312) |
| ZO4-N3, N4, N5, N8 | Nit | Four files for what Merimen was given of the photos; two records of what a person typed; two scripts that put back the same prices; the general "once more" in the module for side rules | Candidates |

## E. Rules and documents against the code (RU4): 0 Blocker, 0 Major, 7 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| RU4-N1..N7 | Nit | Playbook 06 tells people to press 「完成」 again where the page refuses it; playbook 07 on a lost Save, on Thatcham's labour for the windscreen and on one car model; the owner's decisions of 2026-12-23 not in the binding list; a forbidden address in three memory files; the README on Step 2 | Fixed (68be312) |

## F. Website (W4): 0 Blocker, 0 Major, 6 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| W4-N1 | Nit | A missing police report can still get the wrong owner's name | Fixed (0a5befc) |
| W4-N2 | Nit | Two steps are ticked although the worker noted that they are not complete (also AC4-N1) | Fixed (0a5befc) |
| W4-N3 | Nit | The case page says something else than the list about a waiting case | Fixed (0a5befc) |
| W4-N4 | Nit | Only the Chinese lines tell the user to look at the document | Fixed (0a5befc) |
| W4-N5 | Nit | Admin page: a case that only fails again and again stays "working" | Fixed (0a5befc) |
| W4-N6 | Nit | Photos never get their second name (only with a switch that is off) | Fixed (0a5befc) |

## G. The scripts that fill Merimen's pages (PG4): 0 Blocker, 1 Major, 4 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| PG4-M1 | Major | A cut between the two Saves of `addparts.mjs` turns the moved prices into the right ones, and nobody is told (also ST4-M2) | Fixed (b3c2706, ea653b9): the script writes down the prices before its first Save, and the next run puts them back before anything reads them |
| PG4-N1 | Nit | Two rows of one name side by side can swap their prices | Fixed (b3c2706) |
| PG4-N2 | Nit | The small writers save an estimate page that is not filled yet | Fixed (b3c2706) |
| PG4-N3 | Nit | A manual row that is not created gives its values to the last standing row | Fixed (b3c2706) |
| PG4-N4 | Nit | After a refused report save only part of the form is put back | Fixed (b3c2706) |

## H. How the worker runs the scripts and reads them (PH4): 0 Blocker, 2 Major, 5 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| PH4-M1 | Major | A plan file without a part list counts as a plan, and the case ends Done with no part on the estimate | Fixed (73d30a9) |
| PH4-M2 | Major | The fix of ST-M10 is not in the code: parts of the earlier photo names stay and nothing says so (also ST4-N7, ZO4-N1) | The sentence was taken out of the document (68be312), nothing was built. It concerns only a case that was ticked by the version before the record existed. The production database has none that can still change: only 4 finished cases ever ran Phase B, and the names of a finished case are locked |
| PH4-N1 | Nit | One planned labour label that is not on the page cancels the put-back of a page that was not ready | Fixed (ea653b9) |
| PH4-N2 | Nit | On a Mac the closed folders have a second path that no rule names | Fixed (73d30a9) |
| PH4-N3 | Nit | Runs that did not finish write notes too (also DC4-N2) | Fixed (73d30a9) |
| PH4-N4 | Nit | Each put-back of Step 2 writes up to 36 script lines | Fixed (73d30a9): 8 |
| PH4-N5 | Nit | The done mark is written before the plan it stands for | Fixed (73d30a9) |

## I. Batch and photo scripts (BA4): 0 Blocker, 0 Major, 8 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| BA4-N1 | Nit | Photos are sent again while an upload over its time limit may still be running | Fixed (177cc1c): the script closes its own page before its limit; the photos of an upload that had to be killed are sent by no later run |
| BA4-N2..N4, N7, N8 | Nit | The owner's own runs with several plates: wrong names compared, one plate's failure ends the others, a "check by hand" that goes on, an old copy of a script that is not noticed | Fixed (177cc1c) |
| BA4-N5 | Nit | An unreadable create mark counts as "never submitted" (also AC4-M1) | Fixed (177cc1c) |
| BA4-N6 | Nit | An empty report file stops the case for good | Fixed (177cc1c) |

## J. Step 2 scripts (ST4): 0 Blocker, 4 Major, 7 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| ST4-M1 | Major | A Save on Select Parts that kept nothing is not recognised when something was ticked before the run | Fixed (ea653b9): the whole plan is ticked once more; when again nothing stayed, the job is put back |
| ST4-M2 | Major | The prices to put back live only in one process (rest of S23-M1) | Fixed: see PG4-M1 |
| ST4-M3 | Major | "Once more" covers a script without a result line, not a Save that did not land (rest of PH3-M3) | Fixed (ea653b9): quantities, comments, paint, misc prices and catalogue prices are read after the Save and written a second time |
| ST4-M4 | Major | An estimate without its parts can be finished | Fixed (ea653b9): the rows are read after every Next. A ticked part without a row: Next once more. No row of any ticked part: put back |
| ST4-N1..N6 | Nit | What a person typed is noted too late or not known later; a row left because a person changed it keeps the planned row away; a pair comment by plain name; steps of `add_missing.py` that fail without a word; a false note | Fixed (ea653b9) |
| ST4-N7 | Nit | See PH4-M2 | See PH4-M2 |

## K. One case across all parts (AC4): 0 Blocker, 1 Major, 2 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| AC4-M1 | Major | An unreadable create mark counts as "never submitted" (also BA4-N5) | Fixed (177cc1c): beside a pressed Create it holds the case for our side |
| AC4-N1 | Nit | See W4-N2 | Fixed (0a5befc) |
| AC4-N2 | Nit | After a corrected login the pages still say that the case waits for the login while its step runs | Fixed (3c3ad80) |

## L. Queue, tries, login, doorbell, mails, start and stop (QU4): 0 Blocker, 1 Major, 4 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| QU4-M1 | Major | A firm without a working Chrome before its first accepted login reads "Working..." without end | Fixed (496fad8) |
| QU4-N1 | Nit | A later hang of a firm's Chrome can go without a mail | Fixed (496fad8) |
| QU4-N2 | Nit | The stop mail can list a case that runs again or is done | Fixed (73d30a9) |
| QU4-N3 | Nit | A firm whose Chrome hangs still holds back another firm's case of the same car | Fixed (496fad8) |
| QU4-N4 | Nit | A test that cannot fail guards the sleeping database | Fixed (496fad8) |

## M. Found by us while fixing
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| OWN4-1 | Major | The name of a part on the estimate was worked out wrongly from its label on Select Parts when the label has a bracket or reads "- as above -". So the rule of round 2 that a wanted part is never deleted (ST-M4) did not hold on real labels. Found by reading the 217 submitted estimates in `tools/mrm-bot/labour_all.json` and the real rows in `tools/merimen-part-prices-data.md` | Fixed (3d12d62): one function for all scripts, tested on real labels |
| OWN4-2 | Major | A row of the worklist that is new since the mark was taken as this batch's case although Create was never pressed | Fixed (8460c62) |
| OWN4-3 | Major | A quiet worker: when nobody could take a waiting job for more than 30 minutes (Merimen down at night), the worker slept until the next ring or its daily look | Fixed (5778044): it looks again after 30 minutes, after 1 more hour, then every 2 hours |
| OWN4-4 | Nit | A ring that the file store did not take was lost | Fixed (5778044): the website's next query makes up for it |

## Tests
Every code fix has at least one test that fails on the code before it; each was run on the old state. What a test cannot show (texts, order of
writing) is not listed as tested. The results of the full run are in `goldfish_review_report.md`, row "4".
