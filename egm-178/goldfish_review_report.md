# Review report: plan #178 against the current code (2026-12-05)

The plan text is kept as reviewed (owner 2026-11-29); fixes go to the code.

## Round 1
Reviewers: egm-design and egm-codebase-details, both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Mac path: `insurer_unknown` / `client_insurance` / `liberty_branch` were person stops, not `pending_doc` (§3) | Major | FIX (code) | `mac_phase._spec_stop` asks `pending_doc` for every code; test |
| Mac path: Jev down (`colour_unknown`) was a person stop, not a retry (§3) | Major | FIX (code) | Put back up to 3 tries; test |
| Mac path: guesses never reached the case line (Risks) | Major | FIX (code) | "Guessed: …" lines from data/<PLATE>.json notes, inside the timeline rows; test |
| Mac path: history prior never used; UNSURE took the RC-only winner (§1, playbook 12 rule 9) | Major | FIX (code) | phase_a.py loads model_choice_stats.json on the worker and takes `closest`; prints "also close: …" |
| PR B scoring terms not in `score()` | Nit | Recorded | Status as the plan's "Today" says |
| Per-step seconds / car-model line on the Mac path | Nit | Recorded | egm-mac next-plan item |

## Round 2
Reviewers: egm-design and egm-codebase-details, both ran. **Not clean** (one Major).

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Colour / impact guesses were the first cut by the 6-line cap | Major | FIX (code) | Colour, impact, model, Liberty first; last line counts the rest; test |
| "closest match … also close" line cut from the timeline | Nit | FIX (code) | Kept like step headers; wrong-family options left out of "also close" |
| Colour stop said nothing useful (fell to "a step in Merimen") | Nit | FIX (code) | Sentence with the fix ("add a clear photo of the whole car, then press Try again"), shown as a hand note; test |
| `missing_data` on the Mac path untested | Nit | FIX (test) | |
| "No Merimen model option" stop gives the user nothing to press | Nit | OWNER | The plan keeps this stop; egm-mac open question 12 |

## Round 3
Reviewers: egm-design and egm-codebase-details, both ran. **Clean** (Nits only).

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| `colour_final` dropped by `_extras`: two useless retries | Nit | FIX (code) | Carried through; stops at once; test |
| "N more" line named the wrong kind; odometer / Inspected At notes cut | Nit | FIX (code) | Plain "N more"; those notes first |
| Event cut applied to the detail only | Nit | FIX (code) | |
| Jev not set on the host gives the photo sentence | Nit | Accepted | Jev is set in production (egm-mac) |

## Round 4
Reviewers: egm-design and egm-codebase-details, both ran. **Clean** (Nits only). With round 3, two clean rounds in a row: **converged**.

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| Jev outage after 3 tries got the "add a photo" sentence | Nit | FIX (code) | Own sentence "photo reader gave no answer, press Retry" (ours) |
| jev_colour docstring out of date | Nit | FIX (doc) | |
| `_colour_final` module state; "no overview photo" wording; Liberty state fallback | Nit | Accepted | Safe (one job per case), more lenient than the plan |
