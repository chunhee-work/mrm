# Stage 7: critic review (2026-12-22)

**Target:** `egm-mac/design.md` rev 25, lines 1-334 (the feature range). Three fresh reviewers, each alone: structure, design, writing style.
Line numbers are those of rev 25. All three finished. **0 Blocker, 37 Major, 42 Nit.** Several Majors name the same sentence; the table says which.

Outcome words: **FIXED (doc)** = rev 26 or the named document. **FIXED (code)** = the program was changed so that the sentence is true.
**PLANNED** = an item with its place in the plan. No finding was contested.

## Structure (`feature-spec-standard`): 0 Blocker, 6 Major, 7 Nit

| Id | Sev | Lines | Finding | Outcome |
|---|---|---|---|---|
| ST-M1 | Major | 302 | "Kept as a candidate (`plan.md` §A4)": §A4 has no such item | FIXED (doc): `plan.md` §A4 has a list of candidates |
| ST-M2 | Major | 9-10, 288 | The worker README does not hold all switches, and its host set-up does not say to clone the rules checkout and set `RULES_DIR` | FIXED (doc): README, first section; the design says "main switches" |
| ST-M3 | Major | 72-81, 91-102, 20 | Nothing says who creates the jobs; the diagram has no arrow from the website to the database; `intake` is missing | FIXED (doc) |
| ST-M4 | Major | 319 | The risk "customer data stays on the host" has no mitigation | FIXED (code): the planner writes no transcript any more; the older ones and the files named by plate are described |
| ST-M5 | Major | 317, 318 | Two mitigations are mails that the host could not send on 2026-12-19 | FIXED (doc): the condition stands in both rows and under the table |
| ST-M6 | Major | 255-256, 310 | "Found before Create is pressed" has no condition, row 310 has one | FIXED (doc) |
| ST-N1 | Nit | 265-279 | The code map leaves out the login files and five files named in the text | FIXED (doc) |
| ST-N2 | Nit | 112, 120, 121 | Empty or incomplete cells in the Phase A table | FIXED (doc) |
| ST-N3 | Nit | 325-333 | `plan.md` still refers to old question numbers | FIXED (doc) |
| ST-N4 | Nit | 26, 111, 330 | "Step 1" has two meanings | FIXED (doc) |
| ST-N5 | Nit | 13-33 | "Try" is too narrow; spare case, operator, worklist and slot are not defined | FIXED (doc) |
| ST-N6 | Nit | 309 | The case list only marks a case, it does not show the notes | FIXED (doc) |
| ST-N7 | Nit | 78 | One line of the diagram is two spaces off | FIXED (doc): diagram drawn again |

## Design (`feature-spec-standard`): 0 Blocker, 14 Major, 14 Nit

| Id | Sev | Lines | Finding | Outcome |
|---|---|---|---|---|
| DE-M1 | Major | 118, 195, 55 | A document that does not arrive in Merimen leaves no note, although the design says so | FIXED (code): `phase_a.py` ends step 8 with one line per case, `mac_run.py` makes it a note, the website has it in three languages |
| DE-M2 | Major | 312, 151 | "An unknown failure is a put-back, never done" holds only for an exit code other than 0; not every line pattern is tested against the script's own text | FIXED (doc) for the sentence; FIXED (code) for the tests: `worker/tests/test_script_texts.py` compares every pattern with the scripts' source |
| DE-M3 | Major | 115, 195 | A report that was not saved is a put-back, not a note | FIXED (doc) |
| DE-M4 | Major | 227-228, 286-287, 312 | A revert is not live "at the next job" on a busy host | FIXED (doc): revert and restart the worker; the delay without a restart is stated |
| DE-M5 | Major | 187, 221-225 | A firm without a Chrome waits with no end; it does not get 9 tries and a stop | FIXED (doc), with a risk row for a second firm |
| DE-M6 | Major | 317, 318 | As ST-M5 | FIXED (doc) |
| DE-M7 | Major | 163-172, 233-234, 53 | Three more things wait for the user: a first login check without a clear answer, a file that cannot be used, no login or details saved yet | FIXED (code) for the first: tried again by itself, 3 times over about 21 minutes. FIXED (doc) for the table |
| DE-M8 | Major | 253-254, 327-328 | A case that stopped goes on holding its plate; the rule for another firm's car is a different one | FIXED (doc), also in open question 1 |
| DE-M9 | Major | 113, 255-256, 310, 316, 56 | The guard against a second Merimen case lives only on the Mac mini's disk | FIXED (doc) and PLANNED: the batch folders are part of the restore recipe (`plan.md` N1.5) |
| DE-M10 | Major | 301, 311, 312, 187 | A fault that hits every case is silent for about 12 hours | FIXED (doc) and PLANNED: one mail a day while jobs are being retried (Detailed Implementation Plan, phase 1) |
| DE-M11 | Major | 258-263, 319 | As ST-M4; the owner's rule is that customer files leave the Mac mini when the case is done | FIXED (code) |
| DE-M12 | Major | 48-66 | No cost, no acceptance test, no numbers to watch | FIXED (doc): "Cost and proof" |
| DE-M13 | Major | 290-303, 315, 316 | The choice of one Mac mini is not among the alternatives | FIXED (doc): three rows |
| DE-M14 | Major | 305-320 | The full-disk risk, accepted on 2026-12-15, is missing | FIXED (doc) and PLANNED (`plan.md` N1.7) |
| DE-N1 | Nit | 302 | As ST-M1 | FIXED (doc) |
| DE-N2 | Nit | 111 | As SY-M14 | FIXED (doc) |
| DE-N3 | Nit | 116, 120, 124 | Which steps are repeated, and how, is not exact | FIXED (doc) |
| DE-N4 | Nit | 127, 201 | At most 6 guesses and 10 doubts are listed | FIXED (doc) |
| DE-N5 | Nit | 183-191 | Two rows are missing (colour, a Chrome that goes away); "another create is running" cannot happen here | FIXED (doc) |
| DE-N6 | Nit | 261-262 | Folders of deleted cases go within about two hours, not one | FIXED (doc) |
| DE-N7 | Nit | 133-134 | A head start is not used when the rules changed since | FIXED (doc) |
| DE-N8 | Nit | 241-242 | The planner's tool list leaves out Write and Edit; the price script is one allowed shell command | FIXED (doc) |
| DE-N9 | Nit | 190 | Later document reads start only when somebody opens the website | FIXED (doc): accepted limits |
| DE-N10 | Nit | 315 | The load test is no plan item | FIXED (doc): `plan.md` N1.8 |
| DE-N11 | Nit | 294 | The owner's rejection needs a link | FIXED (doc): the pull request that carried it out |
| DE-N12 | Nit | 322 | As SY-M16 | FIXED (doc) |
| DE-N13 | Nit | 244-245, 303, 313 | A search query is a way out of the host for text the planner has read | FIXED (doc) |
| DE-N14 | Nit | 131-132 | As SY-M12 | FIXED (doc) |

## Style: 0 Blocker, 17 Major, 21 Nit

| Id | Sev | Lines | Finding | Outcome |
|---|---|---|---|---|
| SY-M1 | Major | 235-236 | At a stop signal the scripts are ended at once; the 80 s are for the jobs' outcome | FIXED (doc) |
| SY-M2 | Major | 89, 227-228, 286-287, 312 | As DE-M4 | FIXED (doc) |
| SY-M3 | Major | 118, 195, 55 | As DE-M1 | FIXED (code) |
| SY-M4 | Major | 115, 195, 187 | As DE-M3 | FIXED (doc) |
| SY-M5 | Major | 254 | As DE-M8 | FIXED (doc) |
| SY-M6 | Major | 255-256 | As ST-M6 | FIXED (doc) |
| SY-M7 | Major | 317, 318, 327 | As ST-M5 | FIXED (doc) |
| SY-M8 | Major | 313, 244-245 | The planner can start one script, the price lookup | FIXED (doc) |
| SY-M9 | Major | 309, 214 | What the finished case's page and the case list show is described too widely | FIXED (doc) |
| SY-M10 | Major | 312 | As DE-M2 | FIXED (doc) |
| SY-M11 | Major | 137, 142 | What `finish.py` deletes and changes is described wrongly; a person's row is not left alone by it | FIXED (doc) |
| SY-M12 | Major | 131-132 | The photo repair of Phase B is proven on fake pages only | FIXED (doc) |
| SY-M13 | Major | 287-288, 320 | The reason why `WORKER_MAC_SCRIPTS=off` is no rollback stands nowhere | FIXED (doc) |
| SY-M14 | Major | 111 | The car model step does not "always go on" | FIXED (doc) |
| SY-M15 | Major | 319 | As ST-M4 | FIXED (code) |
| SY-M16 | Major | 322 | An accepted limit is described wrongly | FIXED (doc) |
| SY-M17 | Major | 221, 251, 297 | A case uses several tabs, and "less memory" was not measured | FIXED (doc) |
| SY-N1 | Nit | 5-6, 51 | "Without a person deciding anything" is too wide | FIXED (doc) |
| SY-N2 | Nit | 215 | "A list never mixes two runs" contradicts line 213 | FIXED (doc) |
| SY-N3 | Nit | 116, 120, 124 | As DE-N3 | FIXED (doc) |
| SY-N4 | Nit | 191 | As DE-N5 | FIXED (doc) |
| SY-N5 | Nit | 87, 152 | Report, rates and texts are saved again on every run | FIXED (doc) |
| SY-N6 | Nit | 58-59 | "Does not reach them today" was not measured | FIXED (doc) |
| SY-N7 | Nit | 260-262 | The list of kept files is not complete | FIXED (doc) |
| SY-N8 | Nit | 302 | As ST-M1 | FIXED (doc) |
| SY-N9 | Nit | 200 | As DE-N4 | FIXED (doc) |
| SY-N10 | Nit | 31, 181 | Try and look are not exact | FIXED (doc) |
| SY-N11 | Nit | 112, 113, 121, 122 | As ST-N2 | FIXED (doc) |
| SY-N12 | Nit | 146-147 | A photo upload has a longer limit than 40 minutes | FIXED (doc) |
| SY-N13 | Nit | 151 | As DE-M2, tests | FIXED (code) |
| SY-N14 | Nit | 154 | "The owner's own runs behave as before" says nothing | FIXED (doc): dropped |
| SY-N15 | Nit | 176 | "Calm" is a judgement | FIXED (doc) |
| SY-N16 | Nit | 298 | "Something that is rare" has no evidence | FIXED (doc) |
| SY-N17 | Nit | 161 | Rule 2 is hard to read | FIXED (doc) |
| SY-N18 | Nit | 219-220 | `~` has two meanings | FIXED (doc) |
| SY-N19 | Nit | 327 | "Let go" has two meanings | FIXED (doc) |
| SY-N20 | Nit | 41, 43, 294, 313 | Figurative wording | FIXED (doc) |
| SY-N21 | Nit | 13-33 | Mark, slot, timeline and betterment are not defined | FIXED (doc) |

## Changes to the program that came out of this stage

- `2a04c9b`: the documents note; the planner keeps no transcript.
- `f009690`: the first check of a saved Merimen login is tried again by itself.
- `ae22829`: `worker/tests/test_script_texts.py`.
