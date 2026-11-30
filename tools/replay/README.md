# Replay test (owner 2026-11-30)

Past cases finished on the Mac are the answer key. The checks run offline on them, so no Merimen, no Chrome, no fake cases.

1. The Mac's Claude makes `~/Desktop/mrm-replay.zip`: the batch folders (data, report, db names), `~/mrm-bot` s2 plans + catalogues + photoplan, and `final_rows/<PLATE>.json` = `rows.mjs` read after the user's own review (read-only).
2. Unzip it anywhere and run `python3 tools/replay/replay.py <folder> [PLATE ...]`. It takes about 1 s per case.
3. Read the summary. `WRONG` lines mean the side guard took out a part the user kept. That is a bug: fix `tools/step2/side_guard.py`, add the case to `worker/tests/test_nch5773.py`, and run the replay again until it reports 0 WRONG.

What it scores: side guard right / wrong removals, extra and missed parts before and after the guard, one-row bumper sensor qty, lone-side photo name fixes, Inspected At town. Labour is not in the answer key (rows.mjs reads parts), so labour removals are only listed.
