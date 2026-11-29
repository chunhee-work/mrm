# Stage 5 — Initial Zoom Out Review: plan #178 (design.md, revision 0)

Reviewers: egm-zoom-out (zoom-out-standard) — completed; egm-inventive-catalyst (REVIEW) — completed.

## Zoom-out findings
| id | sev | scope | finding | resolution in revision 1 |
|---|---|---|---|---|
| ZO-1 | 🔴 | §3 liberty_branch | Liberty `HQ` fallback is known to fail (create_spec.py comment, VDV9302): swaps a clear stop for a Merimen form error. | Postcode → state → existing `liberty_region()`, then police station; none → `pending_doc` "police report (accident place)". No HQ. |
| ZO-2 | 🟡 | §1 make, §3 insurer | difflib on insurer/make guesses an irreversible create field; contradicts the Lonpac reasoning. | difflib removed. Insurer: add missing aliases to `INSURERS`; no hit → `pending_doc`. Make: rule 7 alias table only. Rule stated: a field that cannot be changed after save is never guessed. |
| ZO-3 | 🟡 | flags | New `flags` channel duplicates `Spec.warnings`, `cityGuessed`, `white_model`; in-memory totals lost on requeue. | No new channel: create guesses go to `Spec.warnings` / `CreateReport` notes, report guesses to `cityGuessed`; each step writes its own line, so a requeue loses nothing. |
| ZO-4 | 🟡 | goal | Policy change not carried into playbook 00 / 04 / 12 rule 9 or docstrings. | Playbook 00, 04, 12 and docstrings listed as deliverables. |
| ZO-5 | 🟡 | impact | "anything else → side" misread; front/rear tie as side is wrong. | Police-report impact words first; tie between non-zero directions → the direction of the first damage photo in the desk order; side only when all scores are 0. |
| ZO-6 | 🟡 | scope | Four independent changes bundled; rules need a golden regression corpus. | Split: PR A = §1, §3, §4; PR B = §2 with a golden corpus from playbook 12 tables + model_choice_stats option lists. |
| ZO-7 | 🟡 | two pick_model copies | Hand sync grows. | CI test: `score`/`pick` function sources identical in both copies (ast), stats file byte-identical. |
| ZO-8 | 🟢 | missing_data → RC | Playbook 12 rule 13 / 00: no RC → insurance schedule first. | Field → document map tries the insurance-schedule model before `pending RC`; loop.py `missing ` branch checked. |
| ZO-9 | 🟢 | colour no-photo branch | Dead branch (first photo fallback). | Dropped. |
| ZO-10 | 🟢 | closest field | `top` already sorted. | `top` carries `v`; `_pick_model` takes `top[0]` when its score > -99. |
| ZO-11 | 🟢 | timing | `time.monotonic()` + `minutes` already in create_step. | Same pattern per step; one line per step. |

## Inventive catalyst findings
| id | sev | scope | false compromise | resolution |
|---|---|---|---|---|
| IC-1 | 🟡 | flags passive | Guess-and-flag with nothing that makes a person read it; the 「完成」 wait could be the checkpoint. | Accepted as a follow-up (needs a web change on the naming page; this plan says no web change). Revision 1 puts every guess in the case's Check line, which the naming desk already shows on the case page. Recorded as accepted risk. |
| IC-2 | 🟡 | insurer difflib | Irreversible field guessed. | Same as ZO-2. |
| IC-3 | 🟡 | closest = raw score | History ignored exactly where it helps. | When UNSURE: add an adjuster-choice prior (0–3 points, normalised count) only among options that pass hard rules (bracket-in, transmission, cab); reason records `closest match (RC)` or `(history)`. |
| IC-4 | 🟢 | two copies | Same as ZO-7. | CI test. |
| IC-5 | 🟢 | rules interact | Golden corpus. | Same as ZO-6. |

No false compromise left open beyond IC-1 (accepted, follow-up).
