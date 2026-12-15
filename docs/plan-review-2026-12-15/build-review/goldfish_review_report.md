Status: round 1 resolved

# Goldfish Annotated Review Report — PR 329 build (round 1)

**Target:** `plan.md` section A and `egm-mac/design.md` rev 23 (the lines PR 329 changed)
Reviewers: egm-codebase-details (completed), egm-comprehension (completed). Round 1 is not clean (Blocker/Major found).

| Id | Severity | Finding | Decision | Fix |
|---|---|---|---|---|
| codebase-1-1 / comprehension-1-2 | Blocker | Q7 still says 5 logouts hold the org for 6 h, but PR #301 removed that hold (loop.py "only for the log; no cap") | PROPOSE FIX | Q7 rewritten: only the 6 h re-login hold is left |
| comprehension-1-1 | Major | "Put back" text kept the old org-hold sentences after "no longer holds the org" | PROPOSE FIX | Old org-hold sentences removed; re-login hold named as the one exception |
| codebase-1-2 / comprehension-1-11 | Major | Holds live in loop.py, not relogin.py; list of holds incomplete (held_force_timeout, held_relogin_*) | PROPOSE FIX | Text names loop.py `RELOGIN_HELD`/`_hold` and lists all three triggers |
| comprehension-1-3 / comprehension-1-4 | Major | "Logouts never stop a case" unconditional, but re-login off and a held org still give a counted try / stop | PROPOSE FIX | Header and Several-cases text qualified; popup line reworded |
| codebase-1-3 / comprehension-1-5 | Major | Q5 decision placed on flow item 5; own `~/mrm-bot` already exists (`~/apc-worker/home/mrm-bot`) | PROPOSE FIX | Moved to Open question 5, marked partly built; plan N1.1 reworded |
| comprehension-1-6 | Major | Alternatives row still says "2 per host"; "None of that is built" ignores 2 → 6 | PROPOSE FIX | Row and sentence updated |
| comprehension-1-7 | Major | Duplicate-case stop called a new exception though phase_a.py already stops; which list it belongs to unclear | PROPOSE FIX | plan A3 and Q10 say it is a kept safety stop, widened to cases anyone made |
| comprehension-1-8 | Major | Decided items listed under "Waiting for the owner" | PROPOSE FIX | A5 split into "decided, to confirm" and "still open" |
| codebase-1-4 | Nit | R2 30-day delete skips open cases | PROPOSE FIX | Added "(open cases' files are kept by a daily job)" |
| codebase-1-5 | Nit | Logout wait growth has a 15 min ceiling | PROPOSE FIX | Added "30 s, doubling, at most 15 min" |
| comprehension-1-9 | Nit | Goal 100 / slots 200 without pointer to 20 | DECLINE | Several-cases section states 20 two lines below; plan A4 reconciles |
| comprehension-1-10 | Nit | Rev header PR #310 wording; "rev 2-22" | PROPOSE FIX | Header reworded |
| comprehension-1-12 | Nit | egm-178/273/282 undefined | PROPOSE FIX | One-line description in plan A6 |
| (outside scope) | — | loop.py comments still mention ORG_CAP and 48 tries | DECLINE | Code comment, not this doc PR |
