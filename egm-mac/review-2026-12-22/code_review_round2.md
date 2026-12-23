# Code review round 2 (2026-12-22): everything the branch changed since `dde8eb2` and its callers

Seven fresh reviewers, each alone, read-only, each with one area. All seven finished. **0 Blocker, 43 Major, 60 Nit.** A few findings name the
same fault from two sides; the table says which.

Outcome words: **Fixed (commit)**; **Declined** = a Nit or a part of a row that is not changed, with the reason; **Accepted** = a limit that stays
and is written down in `review_context.md`. No finding was contested.

## A. Rules, instruction files and CI against the code: 0 Blocker, 3 Major, 11 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| RU-M1 | Major | Playbook 07 still tells the website worker that a person takes off old ticks by hand | Fixed (910b5b5) |
| RU-M2 | Major | Playbooks 00 and 06 say the user is asked about a possible second case | Fixed (910b5b5) |
| RU-M3 | Major | The written way to release a held-back case does not start it again | Fixed (910b5b5): the README has the statement that puts the job back |
| RU-N1..N8 | Nit | Unknown hinge side, unsaved report, create refusals, missing documents, old worker path in playbook 06, "planned but not on the page", "never touched", README lines | Fixed (910b5b5) |
| RU-N9 | Nit | What `PRICE CHECK` means differs between the texts | Fixed (5507e55) |
| RU-N10 | Nit | A change of the naming page does not start the form tests | Fixed (910b5b5) |
| RU-N11 | Nit | `APPLYALL` is listed among switches that are on | Fixed (910b5b5) |

## B. Website: 0 Blocker, 2 Major, 5 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| WE-M1 | Major | What the document read doubts ("Please check …", "Jev check: …") is not on the finished case's list | Fixed (590160d) |
| WE-M2 | Major | A case that waits for another case of its plate shows "processing" for ever | Fixed (590160d) |
| WE-N1 | Nit | A stop that asks for nothing looks like an error | Fixed (590160d) |
| WE-N2 | Nit | English script lines on a Chinese or Malay case page | Fixed (590160d): titles for every sentence of the website, the batch scripts' own lines left out |
| WE-N3 | Nit | The case page does not say "trying again by itself" | Fixed (590160d) |
| WE-N4 | Nit | When the photo model fails, the text does not say that the user can name the photos | Fixed (590160d) |
| WE-N5 | Nit | The banner says nothing was sent although the case is in Merimen | Fixed (590160d) |

## C. How the worker runs the scripts and reads their output: 0 Blocker, 4 Major, 12 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| PH-M1 | Major | Names changed, that apply interrupted, names changed back: the parts are not put right and the case says they were | Fixed (d148489) |
| PH-M2 | Major | A Manager / Adjuster list that loads slowly is read as "no such name" and stops the case for the user | Fixed (ec5ac90) |
| PH-M3 | Major | A slow workshop Lookup is read as "workshop not matched" | Fixed (84ea2fc) |
| PH-M4 | Major | A price from 1 to 4 reference rows is never said | Fixed (5507e55) |
| PH-N1 | Nit | A broken `checkall.py` is silent when the other check has findings | Fixed (d148489, ca3b34d) |
| PH-N2 | Nit | Labour Merimen did not keep is lost when only the last checks run again | Fixed (d148489) |
| PH-N3 | Nit | `ADD?` findings are written twice | Fixed (d148489) |
| PH-N4 | Nit | A saved report is called "not saved" after the second run | Fixed (ec5ac90) |
| PH-N5 | Nit | The second colour reader is not asked again | Fixed (d148489) |
| PH-N6 | Nit | An unclear create late in a job's life is not looked for again (also BA-N4) | Fixed (d148489) |
| PH-N7 | Nit | The last try promises another run | Fixed (d148489) |
| PH-N8, N9 | Nit | Two sources of a false "did not fully land" note | Fixed (d148489) |
| PH-N10 | Nit | The script-text test accepts words from a comment | Fixed (e72d19a) |
| PH-N11 | Nit | A forced price that does not land is silent | Fixed (ca3b34d) |
| PH-N12 | Nit | The last check reads three pages only once | Fixed (ca3b34d) |

## D. Queue, login, doorbell, start and stop: 0 Blocker, 4 Major, 1 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| QU-M1 | Major | A firm with its own fixed Chrome never gets its first login check | Fixed (5d314a4) |
| QU-M2 | Major | A new login is put back with no end when the first Merimen tab shows no login form, and nobody is told | Fixed (5d314a4): a tab of its own, a mail after 10 minutes |
| QU-M3 | Major | A login saved for another Merimen account passes on the earlier account's session | Fixed (5d314a4): the user last logged in is kept as a keyed hash |
| QU-M4 | Major | At night the worker logs in again and sleeps without taking the case | Fixed (5d314a4) |
| QU-N1 | Nit | One job that cannot be taken hides the wake time of the others | Fixed (5d314a4) |

## E. Step 2 scripts (parts, labour, prices): 0 Blocker, 11 Major, 17 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| ST-M1 | Major | The same plan once more unticks what Thatcham added | Fixed (1ec2add) |
| ST-M2 | Major | An untick that did not land is neither tried again nor said (also PA-M5) | Fixed (1ec2add) |
| ST-M3 | Major | Manual rows of one name: the wrong one stays | Fixed (1ec2add) |
| ST-M4 | Major | A plan made again deletes the bracketed row it wants | Fixed (1c05fa0); one test expected the old deletion and was changed |
| ST-M5 | Major | A standing manual row gets a new price in the record only | Fixed (5507e55) |
| ST-M6 | Major | What a person typed on the worker's own rows is lost at a new plan | Fixed (1ec2add quantity and comment, 5507e55 price). (c), a price typed on a catalogue row without a price: Declined, the catalogue price is the rule for catalogue rows (playbook 08) and the case was never seen |
| ST-M7 | Major | The Estimate Details page never loads, yet the case ends ready for good | Fixed (d148489) |
| ST-M8 | Major | A plan file that is not valid JSON fails nine times | Fixed (d148489) |
| ST-M9 | Major | A bumper sensor row planned at 3 or 4 is set to 2 | Fixed (1c05fa0) |
| ST-M10 | Major | A case ticked before the record existed: nothing is taken off, the timeline says it was | Fixed (d148489): a note. The note went away again with 9e91a27 and is not needed (round 4, PH4-M2): no case that can still change was ever ticked by the old version |
| ST-M11 | Major | The quantity 2 `finish.py` gave one row stays when the other side comes | Fixed (1c05fa0) |
| ST-N1, N4 | Nit | False or missing lines about manual rows | Fixed (d148489) |
| ST-N2, N5, N7..N13 | Nit | Record, take-off and labels: rare wrong lines or rows | Fixed (1ec2add, 1c05fa0, 5507e55) |
| ST-N3 | Nit | A manual row's comment lands on its catalogue twin | Fixed (1c05fa0) |
| ST-N6 | Nit | One plate that breaks keeps the others from `finish.py` | Fixed (db4d1ca) |
| ST-N14, N15 | Nit | What Thatcham adds in the round of Next is not read back; rows unreadable before the take-off | Accepted |
| ST-N16 | Nit | As RU-M1 | Fixed (910b5b5) |
| ST-N17 | Nit | The only end-to-end test of `apply_plan.py` never runs in CI | Fixed (db4d1ca) |

## F. Merimen page scripts and the fake pages: 0 Blocker, 6 Major, 5 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| PA-M1 | Major | A document can go up with the wrong type and no name and is counted | Fixed (e72d19a) |
| PA-M2 | Major | A cut-off photo upload is given up when names repeat | Fixed (e72d19a). (d), two photos of one name of which one is missing: Accepted, never guessed |
| PA-M3 | Major | As PH-M2 and PH-M3 | Fixed (ec5ac90, 84ea2fc) |
| PA-M4 | Major | A city list later than 4 s ends in a wrong or empty city | Fixed (ec5ac90) |
| PA-M5 | Major | As ST-M2 | Fixed (1ec2add) |
| PA-M6 | Major | The second of two messages in one box is never answered (live page not seen) | Fixed (84ea2fc), on the fake page only |
| PA-N1..N3 | Nit | A text drawn after its box; no lower limit in the speed checks; a Start button that stays disabled | Fixed (e72d19a) |
| PA-N4, N5 | Nit | As RU-N10 and RU-M1 | Fixed (910b5b5) |

## G. Phase A scripts and the photo half of Phase B: 0 Blocker, 13 Major, 9 Nit
| Id | Sev | Finding | Outcome |
|---|---|---|---|
| BA-M1 | Major | A slow or logged-out page is shown to the user as "workshop not found" (also PH-M3) | Fixed (84ea2fc) |
| BA-M2 | Major | Photos without a name when Phase A runs never get the names typed later | Fixed (e72d19a) |
| BA-M3 | Major | Two quick reads of "0 photos" throw away what Phase A sent | Fixed (e72d19a) |
| BA-M4 | Major | PDFs get the wrong document name, and the wrong PDF is sent again | Fixed (e72d19a) |
| BA-M5 | Major | One read of "0 documents" sends all PDFs a second time | Fixed (e72d19a) |
| BA-M6 | Major | The warning about a wrong insurer or branch reaches nobody | Fixed (e72d19a) |
| BA-M7 | Major | An account with an empty worklist can never create a case | Fixed (84ea2fc); how an empty worklist looks live is not proven |
| BA-M8 | Major | The create's numbers are used without a check that they belong to the plate | Fixed (84ea2fc) |
| BA-M9 | Major | The new "going on" line is read by the worker as a stop | Fixed (84ea2fc) |
| BA-M10 | Major (Mac runs) | A create with an unknown result is sent again by the next run | Fixed (84ea2fc) |
| BA-M11..M13 | Major (Mac runs) | A second run says no name changed; a moved batch folder gets every photo twice; a test run's names stay | Fixed (e72d19a) |
| BA-N1..N3, N8, N9 | Nit | Another website case without its numbers; a guess kept in the record; the upload's time limit; three patterns without a test; a relative path | Fixed (84ea2fc, e72d19a) |
| BA-N4 | Nit | As PH-N6 | Fixed (d148489) |
| BA-N5 | Nit | A case without an Adjuster and without a second number is tried nine times | Declined: without the second number the case cannot be opened, so a name the user corrects would not start it again; our side has to look at it. With both numbers the run goes on and says which name Merimen lacks |
| BA-N6 | Nit | Photos a person renamed by hand to the final names are not recognised | Declined (the reviewer calls it optional): the check is right, only the later record is weaker |
| BA-N7 | Nit | The parallel limit of 5 on the owner's Mac | Declined: speed only, the owner's own setting |

## Found by this session while fixing, not by a reviewer
- A new connection to the shared Chrome waits until every tab has Merimen's answer and gives up after 30 s (measured): such a script is started
  again (84ea2fc).
- The line that an unsure car model was the closest one was a raw script line; it is a note now (590160d).
- One of this session's own database tests failed about once in five runs because it took the time per row; it takes it once now (590160d).
