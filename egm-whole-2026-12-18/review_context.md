# Whole-project review 2026-12-18: context for reviewers

Target: the code of this repository (website `web/`, worker `worker/`, Merimen scripts `tools/`, rules `typesafe/`, CI `.github/`, `scripts/`). This is a CODE review, not a document review. Report real defects: wrong results, crashes, races, security holes, data loss, money errors, silent failures, tests that cannot fail, CI gaps. Give file path + line, the failing scenario (inputs/state -> wrong outcome), and severity (Blocker / Major / Nit). Verify each finding by reading the code around it; do not report guesses. Style, naming, refactors and "could be simpler" are Nits at most.

Read first: `CLAUDE.md`, `web/DECISIONS.md`, `plan.md`, `egm-260/design.md` section 9 (stop list).

## Decisions of the owner: settled, do not report them as defects
- The worker never submits to the insurer; a person submits in Merimen.
- The worker runs the existing Mac batch scripts (`tools/batch`, `tools/mrm-bot`) and must not be rewritten.
- A failed Merimen step is retried once, then passed with a note; the stops are only those listed in `CLAUDE.md`.
- Unsure car model: pick the closest and continue, flagged.
- Merimen re-login: at once, no pauses, no caps; only a rejected password / locked account / captcha stops until the user saves the login again.
- One Merimen account may be logged in at several places at once. One Chrome per Merimen account.
- WORKER_SLOTS=20. Same plate twice: the second waits for the first.
- Customer files on the Mac mini are deleted once the case is done. Case files in R2 are deleted after 30 days.
- Photo naming uses the on-site model only; the UI must not mention Claude or a second model.
- Sign-up needs no admin approval. No managed service.
- The planner keeps web search.
- Repository is public for now: no personal data, secrets or `session_base.txt` in git.
- UI polish is frozen; only bugs count.
- `TUTORIAL.md`, `HANDOVER.md`, `JEV-HANDOFF.md`, WhatsApp intake, `autorun.py`, Google Sheet paste are legacy Mac material and out of scope.
- Claim rules in `playbook/` are law: a difference between code and playbook is a defect in the code, unless the playbook part is listed in CLAUDE.md as "not used here".
