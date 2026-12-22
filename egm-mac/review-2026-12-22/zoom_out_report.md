# Stage 5: initial zoom out review (2026-12-22)

**Target:** `egm-mac/design.md` rev 24, full file. Reviewers: zoom-out (completed), inventive-catalyst (completed). 0 Blocker.

## Zoom-out
| Id | Sev | Lines | Finding | Asked for |
|---|---|---|---|---|
| Z1 | Major | 1-23, 116-202, 237-279, 376-405 | Change log and code commentary instead of a design; rules repeated and "this paragraph wins" layers | 100-150 lines, each rule once, history out |
| Z2 | Major | 171-173, 313-317, 346, 381-387; plan.md A4 | Says the planner can write any plate's file in `s2`; `mac_plan.py` already gives each run its own folder and denies other cases | List only what is left |
| Z3 | Major | 72-86, 105-114, 158-179 | Automatic Chrome per firm, the doorbell and the short planner prompt are missing | One short paragraph each |
| Z4 | Major | 284, 338, 325, 98, 276, 347, 85 | Seven risks are listed as open though the code closed or narrowed them | Delete or narrow |
| Z5 | Major | 148-157, 237-279 | "Try once, then pass with a note" is missing from Flow and Stops | Four outcomes: wait for the user, put back, note, stop |
| Z6 | Major | 53, 64, 219, 234 | The switch back to the old worker steps writes with outdated rules | Rollback = pause or last good commit; removal is an owner decision |
| Z7 | Major | 249-252, 290-293 | A case put back after a logout waits 30 s to 15 min even after the login works again | One mechanism, or clear the wait on a good login |
| N1-N5 | Nit | 190, 268, 195, 321, 376 | Old roll-out steps, a removed stop, incomplete kept-file list, CI gap smaller than said, decided questions still "open" | Clean up |

## Inventive catalyst
| Id | Sev | Lines | False compromise | Proposed |
|---|---|---|---|---|
| I1 | Major | 148-150, 159, 177 | A case with a head start plans AFTER the photo work when names changed; a case without one plans BESIDE it | Run the planner beside the photo work in both cases |
| I2 | Major | 70, 147, 179, 330 | Head-start limit drops work instead of queueing it, and Phase B planners are not counted | One host-wide gate with two priorities |
| I3 | Major | 87-95, 68, 48, 285, 306 | Fresh rules cost a drain of the host and throw away finished plans | A read-only folder per rules commit |
| I4 | Major | 319-324, 395 | Stop or pass is decided from printed wording | A result file per script run with codes |
| I5-I7 | Nit | 287, 342, table | Tab cleanup waits for an idle host; a failed catalogue re-runs Phase A; removed limits still described | Tab owner list; re-run step 12 only; refresh |
