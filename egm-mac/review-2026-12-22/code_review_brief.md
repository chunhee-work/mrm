# Brief for the code reviewers

Review CODE, not a document. Repo root: `/home/user/mrm`. Read first: `CLAUDE.md`, `egm-mac/review-2026-12-22/review_context.md` and the
settled-decision files it names, and `egm-260/design.md` section 9 (which conditions stop a case and which are only noted).

What to look for: wrong results in Merimen, a save that silently does not land, a wait that ends too early on a page that is not ready,
double saves or double uploads on a re-run or resume, one case touching another case's tab or files, a stop turned into silence, a crash,
Python 3.9 incompatibility, a rule in `playbook/` the code breaks, a test that cannot fail.
For every finding give: severity (Blocker = wrong data / lost work likely in normal use; Major = real failure in a plausible case; Nit = the rest),
file and line in the CURRENT file, the concrete scenario (inputs / state -> wrong outcome), and the smallest fix.
Trace each finding through the real callers before reporting it. Say "not verified" where you could not. No style remarks, no guesses.
End with a list of what you checked and found sound. Return the full report as your final message.
