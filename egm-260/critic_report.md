# Stage 7: Critic Review (egm-260/design.md rev 3, FeatureRange 1-184)

The reviewers were egm-design and egm-structural (both against feature-spec-standard) and egm-style. This was a single pass (uninterrupted). What changed in rev 4 and in the code is listed after each finding.

## egm-design
1. **Blocker**: there was no Alternatives Considered section. → Added, with 9 decisions.
2. **Major**: separate start-lock files per HOME let the worker (9322) and the owner (9222), both on TC0607, start at once. → **Code**: one lock, `/tmp/mrm-start-<uid>` (`MRM_START_LOCK`).
3. **Major**: the 2 starts/s ceiling conflicts with the 3.5 min target, and flock is not FIFO. → Stated in Risks as the owner's trade-off.
4. **Major**: Rollout was wrong. RULES_DIR is the owner's separate rules repo. An old mac_run under new scripts lets NOT DELETED pass silently. The pull happens only when the host lock allows it. → Rollout section with the order stop → pull → restart.
5. **Major**: items 1-6 go live with no live run. → The gate starts with a default-path run.
6. **Major**: `thatcham_extra`'s door test was stricter than `guard()`'s and could delete a door the plan kept. → **Code**: it now uses the same `door_pos` / `side` test, plus a test.
7. **Major**: tickall was re-run on labour-only misses. → **Code**: re-tick only on CP/CM misses, in both apply_plan and applyall.
8. **Major**: applyall lacked PR 251's guarantees. → **Code**: `ok`=false on no Save, Apply & Submit still showing, lost Save, and Next not reaching dsp_details. At most 3 presses.
9. **Major**: `gone` behaves differently on the two paths. → Stated in §6.
10. **Major**: the gate did not cover what it gates. → The gate plan contents, a fallback run, the meaning of "deletes nothing", and how APPLYALL is kept to the test job are now stated.
11. **Major**: "the owner's own script" did not hold. → The changes from the Mac copy are listed. The owner decision is stated as pending.
12-17. **Nits**: auto Chromes, a time target, the qty/comment check when the row is absent, price_manual running twice (**code**: once per case), delrow deleting every match, and a stale usage line in the header (**code**: fixed). All addressed.

## egm-structural
1. **Blocker**: no Alternatives section. → Added.
2. **Major**: an owner attribution had no link. → Now stated as pending, with reasons given as trade-offs.
3. **Major**: the Goal section mixed content. → Split into Goals & Non-Goals (Goal, Non-Goals, Constraints). The rollout gate moved to Rollout.
4. **Major**: the throughput risk sat inside Design. → Moved to Risks.
5. **Major**: Risks had no mitigations, no security bullet and no failure modes. → Rewritten as Risks & Mitigations.
6. **Major**: the old chain was listed two ways. → One list in Terms.
7. **Major**: the §6 closing paragraph sat inside a bullet. → Fixed.
8-12. **Nits**: rev label, undefined terms, problem↔item links, wrapping, and links. All addressed.

## egm-style
1-9. **Major**: rev label, three meanings of "Mac", the chain naming, undefined identifiers, the two overlapping STOP rules (now one ordered list), "same code" overstated, an unsupported safety claim (calibrated), the staleness window (now "up to 15 min"), and the buried contract. All addressed.
10-25. **Nits**: all addressed. The FORCE=1 need is explained in Risks and Rollout.
