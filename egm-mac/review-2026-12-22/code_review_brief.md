# Brief for the code reviewers

Review CODE, not a document. Repo root: `/home/user/mrm`. Read first: `CLAUDE.md`, `egm-mac/design.md` (how the system works, and "What stops a
case"), `egm-mac/review-2026-12-22/review_context.md` and the settled-decision files it names. `code_review_round1.md`,
`code_review_round2.md`, `review_round3.md` and `review_round4.md` in the same folder list what the earlier rounds found and what became of it:
check that each fix of your area holds, and do not raise a contested, declined or accepted row again without a new argument.

What to look for: wrong results in Merimen, a save that silently does not land, a wait that ends too early on a page that is not ready,
double saves or double uploads on a re-run or resume, a second Merimen case for one claim, one case touching another case's tab or files, a stop
turned into silence (nothing on the case says so), a stop that asks the firm's user for something outside the first table of "What stops a case",
a case that waits with no end and no line, a crash, a Python file that does not run on 3.9, a rule in `playbook/` the code breaks, a test that
cannot fail.
For every finding give: severity (Blocker = wrong data or lost work likely in normal use; Major = a real failure in a plausible case:
one thing goes wrong or is unusual; Nit = the rest, also a failure that needs two independent rare events in the same case), file and line in the CURRENT file, the concrete scenario (inputs / state -> wrong outcome), and the smallest fix.
Trace each finding through the real callers before reporting it. Say "not verified" where you could not. No style remarks, no guesses.
End with a list of what you checked and found sound. Return the full report as your final message. Do not write files.
