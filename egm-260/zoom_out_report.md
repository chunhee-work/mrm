# Stage 5: Initial Zoom Out Review (egm-260/design.md rev 1)

Reviewers: egm-zoom-out (zoom-out-standard), egm-inventive-catalyst (Mode: REVIEW). Both ran against the design and the code at HEAD.

## egm-zoom-out
1. **Blocker, §7**: `mac_run._apply_clean` (mac_run.py 581-604) needs a `<P> tick ... ticked p|n|r|m` line, an `est ... PDC filled=` line and a `fillempty ... empty left 0` line. An `ok` applyall run prints none of them, so the worker would report every clean applyall case as "Step 2 did not fully land". Fix: cut §7 from this PR, or define how `_apply_clean` judges an applyall run, with a mac_run test.
2. **Major, §7**: applyall.mjs is a second Merimen workflow next to the old chain. The owner rule (2026-11-29) is no rewritten workflow. Every page rule now lives in two places, and the PPN fix already had to go into three copies. Fix: ship 1-6 and 8 now. applyall goes in its own PR after the 22322366 live run, with an owner decision in DECISIONS.md.
3. **Major, §7**: the FRESH/DIRTY/REUSE/ROWS_STATE cache spreads across 4 scripts, has no measured saving, and has a correctness cost. Fix: drop it, or keep only ROWS_STATE.
4. **Major, §1**: there are two start-gap mechanisms. `mac_run._gap` uses its own lock file, and its docstring says "mrm.py has no stagger". `logged_in()` / `wait_login()` start chklogin / ensuretab without going through `run()`. Fix: keep one stagger and route those starts through it.
5. **Major, §1**: a host-wide 0.5 s gap allows at most 2 starts/s. That is a ceiling against the 100-case target, and the design does not state it. Per-account or per-host is undecided.
6. **Major, §6**: the design says CM still off is a STOP. The code (`tick_check`, applyall) prints CM as "LABOUR NOT TICKED" and does not stop.
7. **Major, §4**: the worker-only delete after checkall repeats `one()`'s delete. Fix: remove it, since `one()` plus the NOT DELETED stop covers it.
8. **Major, §7**: applyall slices rows.mjs and estfill.mjs as source text. Fix: a shared ES module, or no applyall in this PR.
9. **Nit**: the regulator rule exists in both Python and JS (applyall `fixc`).
10. **Nit**: selcheck and selstate overlap, and the design does not say why both stay.
11. **Nit**: "Done when" mixes the PR's done criteria with the rollout gate.
12. **Nit**: the Mac sources are not in the repo, and §1 gives mechanics instead of the contract.

## egm-inventive-catalyst
1. **Major**: the start gap guards node starts, but applyall makes many requests per start. The single host-wide lock also queues accounts behind each other. Proposal: per-account pacer plus pacing of navigations and saves.
2. **Major**: the rules are duplicated in JS (fixc, state/LAB, source slicing). Proposal: shared module, two stages always, and Python computes comments and deletes.
3. **Major**: the reuse means a hand edit is never seen, not merely "seen late", because the final check reads the stored file too. Fix: a cheap token check (total and row count), or correct the Risks text.
4. **Nit**: the Thatcham double-press fix is available now (`PRESS_AS`, `clickOks` from waitready.mjs).
5. **Nit**: the Rollout text is wrong. With RULES_DIR set, `rules._refresh` already runs `sync.sh install` with FORCE=1. Without it, nothing syncs.

"No false compromise detected" does not apply: five were found.
