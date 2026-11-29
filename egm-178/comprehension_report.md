# Stage 6 — Comprehension Test: plan #178 (design.md, revision 1)

Reviewer: egm-comprehension (no document standard) — completed. Both ranges could be paraphrased; no Blocker.

## Paraphrase: what this proposes
FeatureRange: the worker stops for a person only for a missing document or the user's 「完成」; other gaps are guessed and recorded; an unsure model takes the closest option; fields fixed after save are never guessed; two PRs (A: stop policy, closest model, car-model line, timing, playbook; B: playbook 12 scoring rules + golden corpus).
DetailedRange: closest pick + 0–3 history prior + green/shorter tie-break + model_note; make aliases; ~10 new scoring terms; stop codes → fallback or pending_doc; car-model segment and "(N s)" per step; playbook/docstring updates; worker-only rollout.

## Paraphrase: how the existing system works
UNSURE / < 12 → model_unsure stop; impact/colour/insurer/liberty/make stops; missing_data/client_insurance end as failed; guesses via Spec.warnings, cityGuessed, white_model; only create timed. Colour from Jev at ≥ 0.6; loop._not_merimen; batch copy of pick_model.

## Findings → revision 2
| id | sev | finding | fix |
|---|---|---|---|
| C-1 | 🟡 | "ONLY" contradicts kept safety stops | Goal now names both kinds: questions (only doc + 完成) vs. irreversible guards (kept). |
| C-2 | 🟡 | prior ordering circular, scale undefined | Defined: pick() scores, detects UNSURE, re-ranks with prior = 3 × count / family max; score scale given. |
| C-3 | 🟡 | RC vs history basis | Defined: history only when the prior changed the winner. |
| C-4 | 🟡 | green / white undefined | Glossary. |
| C-5 | 🟡 | family gate | Stated: no floor except wrong family. |
| C-6 | 🟡 | magnitudes | Points listed for PR B terms. |
| C-7 | 🟡 | impact today / desk order | Explained. |
| C-8 | 🟡 | cityGuessed naming | Explained (existing name, holds all report guesses today). |
| C-9 | 🟡 | undefined terms | Glossary added. |
| C-10 | 🟡 | Liberty | Explained. |
| C-11..18 | 🟢 | shorthand, rules 10/12/17, two copies, ✗ rows, Malay terms, copy step, timing format, order | Addressed in text. |
