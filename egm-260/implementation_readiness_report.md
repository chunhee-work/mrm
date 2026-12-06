# Stage 9: Implementation Readiness (egm-260/design.md rev 5, DetailedRange)

The reviewers were egm-implementation-readiness and egm-codebase-details (both against implementation-readiness-standard), plus egm-style. They checked the plan against the code that had been built. The fix for each finding (rev 6 plus code) follows its arrow.

## Code bugs found and fixed
- The step 4 stop "parts not ticked after 2 tries" was said to the user as "not confirmed: press Try again without changing anything", which contradicted "tick by hand". → `mac_run.phase_b` now gives it its own hand sentence and writes no done mark. Test added.
- applyall could be `ok` while its rows read-back (rows.mjs's function) returned nothing. finish.py and checkall.py would then reuse `[]`. → `ok`=false on a row-count mismatch, and apply_plan takes no rows as not clean.
- On the applyall path, a planned CP that was not on the page did not stop the case. → applyall now gives `ok`=false, the same as the old chain's `_apply_clean`.
- A failed rows read was written as `[]` and checkall treated it as "no rows", so every check passed silently. → A failed read is never written, and checkall reads the page when the file is empty or unreadable.
- A failed rows read after a delete hid deletes that had not happened. → Every wanted delete is now printed as NOT DELETED ("the rows could not be read"), and that is a stop.
- applyall checked for a stuck Apply & Submit only after the first Save. → It now also checks after the second Save and after Next.
- Gate run 3 (rows.mjs moved away) would also break the old chain. → `APPLYALL_FORCE_FAIL=1` added.
- The lost-Save check used the first tickall's counts after a re-tick. → It now uses the last run's counts.
- Deletes were matched only on the 45-character name. → The full name (field 4) is also used.
- The start lock in /tmp followed links. → It is opened with O_NOFOLLOW and mode 0600.
- A stagger test used the live lock. → It now uses `MRM_START_LOCK` under tmp_path.

## Tests added
- `tick_readback` with fake selcheck answers (5 cases).
- `logged_in` calls `_stagger` before each node start.
- The phase_b sentence for the step 4 stop.

The 1261 passed, 82 skipped.

## Plan text
- Repo-relative paths, each marked Create, Modify or Delete.
- A build order.
- Test names given.
- The READ_ONLY wording corrected.
- The Mac source file named.
- selcheck's `n` field and FRESH as a list.

## Accepted, not changed
- No unit tests for the finish.py / checkall.py / fillprices.py reuse or for the applyall fallback. Gate runs 2 and 3 cover them before APPLYALL is turned on, and the path is off by default.
- `old_select_parts_copies` does not report a missing selcheck.mjs. `rules.refresh()` installs it with FORCE=1, and `setup.sh` checks it.
- A regulator comment that fails to save prints only "comment NOT SET". This is the existing setcmt behaviour, the same as for every other comment.
- The windscreen photo test matches only "windscreen". The photo-name rules (playbook 03) use "Windscreen".
- mac_run's "96 at once" and the design's "12" come from two different tests.
