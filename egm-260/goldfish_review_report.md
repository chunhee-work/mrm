# egm-review-loop report (PR 260, design.md)

## Round 1 (rev 6 -> rev 7): not clean
Reviewers: design critic (feature-spec, lines 1-424), implementation readiness and codebase details (lines 425-end). All ran.

Fixed (code + doc):
- applyall continued to Next / details after a failed Select Parts check -> throws `selfail` before Next and after Next.
- `not_deleted` vs delrow mismatch (false NOT DELETED) -> exact-first per name, decided on the rows before the delete; test.
- NOT DELETED unreadable suffix classified "ours" on the web -> "(rows unreadable after the delete)"; three case-stop pins.
- Thatcham deletes not on the timeline -> `<P> THATCHAM DELETED (no photo): [...]`; parse test.
- Finish-only run deleted hand-added rows -> `FINISH_ONLY=1` from mac_run skips Thatcham deletes.
- Planned windscreen deleted by name test -> planned CP labels (cat_<P>.json) are kept; only-view-photo names delete nothing.
- Re-tick clicked labour again -> CP/CM-only retry file (apply_plan) and subset tick (applyall); test checks the file.
- checkall wrote failed/empty reads -> finish's read rule, no empty write, `ROWS NOT READ`.
- finish: corrupt fresh file -> page read; no extra rows read when nothing changed.
- Start lock link -> waits one full gap with a warning; test.
- Doc: browser tests skipped in CI + local no-skip gate; ROWS_STATE on default path; RULES_DIR rollout order; gate run
  command/env, STAGE=all run, worker kept stopped; contract scope vs worker Python page opens; fake Merimen coverage;
  four parts; Clean-means vs FORCE_FAIL; Phase-B-only count; slicing wording; delrow twin rule; RESULT fields; `=<full>` keys;
  _selcheck retries; done-when test list.

Settled (recorded, not re-opened):
- LABOUR NOT TICKED stays a timeline line, no flag (Alternatives row; owner stop rule).
- Worker Python page opens (login/relogin/keepalive) outside the start lock: unchanged from before, accepted risk.
- Reuse layer has no unit tests; covered by the gate run (APPLYALL off by default).
- applyall copies page code from rows.mjs / estfill.mjs: accepted while APPLYALL is off.
- Start-lock throughput cost: the owner's decision (DECISIONS.md).
- Fake Merimen does not model Thatcham dialog / paint popup / logout: documented.
- `_tick_readback` test helper slices apply_plan source: accepted (documented in the test docstring).

Local runs after the fixes: worker suite 1265 passed / 82 skipped; browser files with Chromium 20 passed (only the
FAKE_MERIMEN_SLOW case skipped); cdp, waitready, sync-playbook --check and case-stop tests pass.
