---
name: batch-timing-log
description: Measured wall-clock time per Merimen batch (minutes per case) to compare workflow speed-ups
metadata:
  type: project
---
Baseline for "how much faster" questions (user 2026-11-12 asks for minutes saved and %).
- Batch 9 (2026-11-04, Sinar, 8 cases): 63 min end to end -> 7.9 min/case.
- Batch 10 (2026-11-11, 2 cases): blocked by a missing insurer name; not comparable.
- Batch 11 (2026-11-12, Sinar, 12 cases): 60 min of working time (02:07 resume after the Mac logout -> 03:07 UTC all done, sheet rows 892-903) -> 5.0 min/case (-37%). Lost ~25 min to fixable mistakes: out-of-order upload hand fixes (TCG9645, VGL7278), window->regulator name bug (TCP2136), closetabs killing a parallel run (TCH1133/VGL7278 re-apply, VMX9916 false low total). All four fixed in code 2026-11-12 -> target next batch ~3.5-4 min/case.
- Batch 13 (2026-11-29, Sinar, 12 cases done by us; DCD4004 + NCH5773 by the website worker, TDC9237 pending): Phase A start -> last sheet row 22:39 -> 23:17 = 38 min -> 3.1 min/case; with intake + RC read + photo model + step-1 reading (12:06-12:26, before a logout + 10 h pause) ~58 min -> 4.8 min/case. User naming ran in parallel (all 完成 by 22:58). Lost ~6 min: wrong part-number suffix in a plan (apply_plan now checks CP vs catalogue), finish.py crash on an empty rows read (retries now), Lonpac spare case (createpar2 REUSE). Next: start step-1 reading and Phase A in one go (no gap) -> target 3.5 min/case end to end.
  - b13 per case (finish time after Phase A start 22:39, user wait not counted): PPT5678/TDA3796 19.5 min · VBD9393/VHC8905/VHT7701 22.7 · QAT110/WLP3140 23.4 · TBD8129/TCT5203 27.4 · TAP9700 29.4 (Lonpac spare case) · WVF4608/WVN5368 33.3. Machine time: pre-work 19.7 + Phase A->sheet 37.5 = 57.2 min / 12 = 4.8 min/case. Bottleneck: applies queued in groups of 2-3 (~3.5 min each) -> run more applies in parallel next time.
**How to apply:** after each batch add a line (cases, minutes, min/case, what slowed it). ⭐ User 2026-11-29: track it DURING every batch, not only at the end: log each step's start/end in `<batch>/timeline.tsv`, keep `<batch>/mistakes.md` (mistake · minutes lost · fix), and fix each mistake in the script/playbook in the same batch so the next batch is faster. Related: [[jev-in-workflow]].
