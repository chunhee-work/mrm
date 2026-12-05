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
