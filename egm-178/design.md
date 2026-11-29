# Plan #178: worker stop policy and closest-model pick

Revision 4 (answers to the egm Stage 5–8 reports in `egm-178/`).

## Glossary
- **Worker**: the Python program (`worker/autopilot_worker`) that drives Merimen for cases made on app.autopilotclaim.com. **Merimen**: the insurers' claims website where the case is created and the report, photos and estimate are entered. **Bundle**: the PDF of a case's documents. **RC**: the vehicle registration certificate. **JPJ SEARCH**: the road-transport search page that names the at-fault car's insurer and policy. **Insurance schedule**: the policy page of the bundle.
- **Naming page**: the website's photo naming desk; the user names photos there and presses 「完成」 (done) per case. **Phase A / Phase B**: worker work before / after 「完成」; Step 2 = Select Parts + Labour in Phase B.
- **Playbook**: the owner's rule files `playbook/00-…` to `playbook/12-…` in this repo. **Jev**: the AI helper the worker asks about photos.
- **Green / white option**: Merimen model options with class `clsMTRModelLevel1` (has parts and prices) / without it (no price data).
- **Timeline**: the case's event lines on the website (`case_events`); the "create line", "report line" and "step line" are the one line each step writes there. **`pending_doc`**: the case state "waiting for a document", which the user fixes by uploading it; `failed` waits for a person.
- **Requeue / put-back**: the job is tried again later without using up a try. **`extras`**: per-case values read from photos (colour, odometer, impact) passed to the report.
- **Score scale** (`pick_model.score`, see the code for every weight): wrong family = -99; a clear pick (status OK) needs ≥ 12 and ≥ 2 points above the runner-up; family match alone is +10. Tiers used below: small ±2, normal ±4, big ±8.

## Problem
Every stop that waits for a person costs the batch minutes (the owner's Mac workflow reaches 5.0 min per case; target 3.5–4). Today the website worker stops for a person on six codes that are not a missing document (listed under "Today"), and an unsure car model is the most common of them.

## Goal
Bring the worker in line with the owner's speed doc (SPEED-PROMPT.md, Mac workflow, target 3.5–4 min per case), with the owner's change to its §1.7 (2026-11-29): **the worker waits for the user only for (a) a missing document file and (b) the user's 「完成」 on the naming page.** It halts for a person only at guards against something that cannot be undone, such as a duplicate-case warning, a page for another case, an unclear create, Lonpac and account setup (Change §3). An UNSURE car-model variant is not a stop: take the closest option and say so on the case. 

Success: on the next 10 cases no case waits for a person on the six codes; every step line shows its seconds.

One limit follows from the owner's earlier rules (playbook 00 "Never fabricate values"; the Lonpac rule in playbook 02): a field that cannot be changed after the Merimen case is saved (the insurer, the claim type, the at-fault policy) is never guessed. When the bundle does not give it, the case is pending the document that holds it.

## Owned by other work (the project thread fixing case DCD4004)
- PR #174 (https://github.com/chunhee-work/mrm/pull/174): photo resume without duplicates, odometer from the photo, Insured address from the police report, Inspected At.
- Plan #175 (https://github.com/chunhee-work/mrm/issues/175): discount 10 % / special 0 % / four labour rates 30, betterment read, 5 narratives.
This plan does not edit `merimen_report.py`, the odometer / address / Inspected At code in `report_spec.py`, or the #175 modules. PR A's `report_spec.py` part lands only after #174 merges (both touch that file); its create-side part touches no #174 file. Narrative slot 500 (#175) names the same impact the report uses: both call one helper, `report_spec.resolve_impact(case_data, photo_names, extras)`, computed fresh each time, so the same inputs give the same side and nothing is stored. It reads the same police / loss-description keys as `step2_run.impact_of` first; Step 2 keeps its own front/rear word test for labour rules (Phase B is unchanged).

## Today (main at 18bc987)
- `merimen_create._pick_model`: `pick_model.pick` status `UNSURE` (or no candidate ≥ 12) → `model_unsure` problem → the create stops for a person.
- Stops for a person that are not a missing document: `impact_unknown`, `colour_unknown` (report_spec), `insurer_unknown`, `liberty_branch`, `make_not_found`, `model_unsure` (create). `missing_data` and `client_insurance` are missing-document cases but end as `waiting_user` with error `missing_data` / `client_insurance`, not `pending_doc`; `loop._not_merimen` checks `missing ` (with a space), so a logout can turn them into a put-back.
- Guesses are already reported through three fields: `Spec.warnings` (create, joined into the create line by `create_step`), `cityGuessed` (report_spec, joined into the report line) and `CreateReport.white_model`.
- `pick_model.py` covers playbook 12 rules 1 (registration bracket), 2 (transmission), 3 (cab), 4/5 partly (base trim), 14 (special editions), engine size and green. Not covered: 1b used-import year-made bracket, 6 trim-word table, 7 make aliases, 8 duplicate spelling, 11/19 chassis/model codes, 15 drive, 16 grey-import code, 18 chassis-code generation, 20 exact trim words, 21 hybrid/diesel, 22 CKD vs CBU.
- `create_step` already times the create with `time.monotonic()` (`DriveResult.minutes`). Nothing else is timed. No playbook 09 car-model line.

## Delivery: two PRs
Flow: bundle data → `create_spec.build_spec` (stops become pending documents or warnings) → `pick_model.pick` (score, then the history prior when unsure) → `_pick_model` (closest) → create line with warnings, car-model line and seconds; then `report_spec.build_report` (`resolve_impact`, colour) → report line.
- **PR A** (sections 1, 3, 4, 5): the stop policy, closest model, car-model line, step timing, playbook text.
- **PR B** (section 2): the playbook 12 rules in `pick_model`, behind a golden regression corpus. PR A works without PR B; PR B only makes the closest pick better.

## Change (worker only, no migration, no new switch, no web change)

### 1. Model: closest instead of stop (PR A)
- `pick()` adds the option value to each `top` entry and returns `closest` = the best option of the right family. There is no score floor: any option of the right family can be taken, however low; only wrong-family options (-99) never are. `_pick_model` selects `closest` even when `status` is `UNSURE` or the score is below 12.
- Inside `pick()`, in one call: score every option; when the result is UNSURE, add a history prior and rank again. Prior = 3 × (times adjusters chose this exact option) ÷ (times they chose the family's most-chosen option), from `model_choice_stats.json` (7,239 past cases, key `MAKE|FAMILY`). So 0–3 points, at most the size of one transmission match: it decides between close options, it cannot lift a wrong option over a clear one. Options with `date-out`, `trans-out` or `cab-out` get no prior. The stats file is bundled into `worker/autopilot_worker/playbook/` by `scripts/sync-playbook.mjs` (source `tools/batch/model_choice_stats.json`).
- Tie-break on equal totals: green option, then the shorter text (rule 8).
- `basis` = `history` when the prior changed the winner, else `RC`. The pick is said once on the create line, in the car-model segment (§4): `closest match (RC|history); also close: <next two>` plus `⚠️ no price data` for a white option. In a dry run (no case made) `CreateReport.model_note` is joined into the line instead. `model_unsure` is no longer a problem; `model_not_found` (no option of the family) still is.
- `make_not_found`: the RC make first goes through the rule 7 alias table (`BMW / MINI` → MINI, `MERCEDES BENZ` → MERCEDES-BENZ, the Inokom / Naza rebadges of playbook 11). Still not in Merimen's make list → stays a stop: there is nothing to choose. No fuzzy matching.

### 2. Playbook 12 rules into `pick_model.score` (PR B)
Inputs added to the case dict from `case_data.client_vehicle`: `chassis` (chassis_no), `status_asal`, `assembly` (assembly_type), `fuel` when present. Each rule is one scoring term (points: small = ±2, normal = ±4, big = +8 / -8, on the scale in the glossary):
- 1b used import (`status_asal` = RC "original status"; IMPORT TERPAKAI = used import): the bracket must contain the year made, not the registration date (normal).
- 5 base-trim table rows as a small plus when the RC has no trim word.
- 6 / 20 trim-word table as `RC word → Merimen word` synonyms (same +5 as today's trim match); a wrong-grade word listed in rule 20 is a normal minus.
- 11 / 16 / 18 / 19 chassis and model codes: a code token from the RC model text or the chassis prefix (`W205`, `WDD205`, `TFS87`, `WU410R`, `AGH30W`, `GK5`) found letter for letter in the option is a big plus; a different code of the same series is a big minus. Chassis prefix → generation pairs from the rule 18 table.
- 15 drive (normal ±): `2WD` / `4WD` / `AWD` / `4X4` on the RC must match the option when the option names one.
- 21 fuel: hybrid / HEV and diesel must match (normal ±).
- 22 assembly: PEMASANGAN TEMPATAN (= locally assembled) prefers CKD (small +) options for BMW and Mercedes.
- Rules 9, 10, 12, 13 and 17 are not scoring rules (a how-to, a reading rule, mistake lists covered by the bracket term, the no-RC fallback in section 3); nothing to add.
- `tools/batch/pick_model.py` is the Mac copy the owner's batch scripts run; the worker cannot import it. The same change goes into it. A CI test checks that `score` and `pick` have identical source in both copies (compared with `ast`) and that both stats files are byte-identical.
- Golden corpus test: the RC → chosen-option rows of playbook 12 (rows marked ✗ = a past adjuster's wrong choice, left out) and the rule examples, each run against the option list of its family from `model_choice_stats.json`. The rows that pass with PR A's `pick_model.py` are listed in the test file as the baseline (if PR A is reverted, PR B is reverted with it); each must still pass and the count may only go up.

### 3. The other stops (PR A)
| Code today | New behaviour |
|---|---|
| `missing_data`, `client_insurance` | `pending_doc` naming the document that holds the field: chassis / model / NRIC / owner → `RC` (the model first falls back to the insurance schedule's model, playbook 12 rule 13); accident date / time / police number → `police report`; at-fault policy, insurer, dates, owner/driver → `<AT-FAULT PLATE> JPJ SEARCH`; at-fault plate → `police report`; code `client_insurance` → `claimant insurance policy`. Event `<PLATE> pending <doc>` (playbook 00 copy line). One table, tested. |
| `insurer_unknown` | the insurer text is checked against `INSURERS`; two aliases are added (Mitsui Sumitomo → MSIG, Berjaya General → Berjaya Sompo). No hit → `pending_doc` "<AT-FAULT PLATE> insurer name". Never a fuzzy or policy-prefix guess (playbook 00, and the insurer cannot be changed after save). |
| `liberty_branch` | Liberty claims go to one of five regional branches in Merimen, chosen from where the accident happened. New: accident postcode → state (`my_postcode`) → `liberty_region()`; else the police station name → `liberty_region()`; else `pending_doc` "police report (accident place)". Never HQ (case VDV9302: Merimen refused the create with HQ). Said in `Spec.warnings` when it came from the postcode or station. |
| `impact_unknown` (report_spec) | today `impact_of` counts the photo names per direction (front / rear / side) and stops when none scores or two tie. New: the police report's impact words if present; else, when two directions tie with non-zero counts, the direction of the first damage photo in the naming-desk order (the order the user sees); `side` only when every count is 0. Computed by `resolve_impact` (not stored); said in `cityGuessed` (an existing list that already holds every guess the report makes: city, postcode, labour type; kept under its old name). |
| `colour_unknown` (report_spec) | Jev's top answer at any confidence (today only ≥ 0.6 is used); said in `cityGuessed` with its confidence. No answer at all (Jev down) → the job retries like any transient step. |
| `model_unsure`, `make_not_found` | section 1. |

Kept as stops (they guard something that cannot be undone, they are not questions): Merimen duplicate / confirm dialogs, `case_mismatch`, `insurer_lonpac` (Lonpac cases cannot be deleted), `profile_incomplete` / `workshop_missing` (account setup before a case starts). Page and option failures stay retries as today.

`loop._not_merimen` already treats `pending_doc` like `missing …`: neither is turned into a put-back. The `missing …` prefix is no longer produced by these codes; the check stays for older rows.

### 4. Playbook 09 car-model line + step timing (PR A)
- After the create: one more part on the create line, `Car model: Registration Date 📅 dd/mm/yyyy · RC <model · cc · transmission> · Merimen <variant without bracket> · 📅 <bracket> · <reason>`. Reason = `✅ exact` (status OK) / `closest match (RC)` / `closest match (history)`; `⚠️ no price data` for a white option. One pure helper, tested.
- Every step line (create, report, docs, photos, step2, details) ends with ` (41 s)` or ` (2 min 05 s)`, timed with `time.monotonic()` around that step only, so a requeue loses nothing. Waiting for 「完成」 is between steps, so it is never counted (speed doc §4). The create also keeps writing `DriveResult.minutes` (a stored number, not shown in the line).

### 5. Playbook and comments (PR A)
- playbook 00 "The only stop": the worker's rule (missing document and 「完成」 only; irreversible fields are never guessed).
- playbook 04: impact and colour fallbacks; playbook 12 rule 9: the worker takes the closest option and says so.
- Docstrings that say "never a guessed direction / colour" (`report_spec.impact_of`, `jev_colour`) and the UNSURE note in `pick_model.py` are updated.
- The worker's bundled playbook copies are refreshed by `node scripts/sync-playbook.mjs` (CI runs `--check`).

### Addendum (owner decisions after rev 4, 2026-11-29; PR A)
- **Family alias** (decision card «加进计划:自动对上»): `pick_model.family_alias(fam, first_word, make)` lets an RC family word that Merimen writes differently still count as the family, only in the four shapes of playbook 12 rule 23 (glued engine/code or missing hyphen, make glued in front, Mercedes class code, BMW series number). The family check also needs a word boundary, so "C" never matches "CLA-Class". Both copies (`worker/`, `tools/batch/`) stay the same. Measured on the 472 RC rows of playbook 12, each run against the make's full option list: `model_not_found` 16 → 1, right picks 318 → 331, wrong-family picks 6 → 2.
- **Completion line** («yes do this» point 4): at the end of Phase A the case timeline gets the playbook 09 completion table as one line, `Done: Case ID … · Adjuster Report ✅ · Documents ✅ n · Photos ✅ n · Rates — · Narratives — · Betterment —` (`case_lines.completion_line`, `DriveResult.done`, `Outcome.summary` written as its own `case_events` row). `—` = not done by the worker yet (owned by #175).
- **Review round 1 fixes** (egm review of the build): the RC model text loses only a leading make (`strip_make`), so `HILUX D/C` keeps its cab code and the cab rule; a field the bundle lacks that `plan_case` blocks on (plate, chassis, vehicle model, police report no, accident date, at-fault policy, accident place) and the report fields of the same kind (engine no, JPJ date, cc, claimant / at-fault name, NRIC, state, city, police report time, accident place) wait for the document that holds them (`pending_doc`), as the create step already did; overview photos (`… View`, `Overview`, `Full`, `Number Plate`) give no impact direction and a side door counts as `side` (only a back door / tailgate is rear); a long timeline event is split into rows of at most 400 characters between step lines, nothing cut off (`case_lines.event_rows`); when Jev answered but with no colour of the list, or the case has photos but no overview photo, retrying cannot help, so the report stops for a person (`colour_final`) instead of retrying every pass.

## Tests
- PR A: a `missing_data` stop becomes `pending_doc` and is not put back after a logout; `_pick_model` against the stand-in page (UNSURE picks `top[0]`, no problem; wrong family / empty list still a problem); prior never lifts a bracket-out option; tie → green → shorter; each stops-table row; impact tie rule; colour below 0.6 used; car-model line and timing suffix helpers; a pipeline test that a closest-model case runs on to the report, documents and photos.
- PR B: one test per rule term; the golden corpus; the two-copies test.

## Rollout
Worker only. Merge on green CI + the egm review loop (owner 2026-11-29: skip the Codex PR review label and the Grok / Dots plan review for this work). The worker restart is done by the project thread that runs the live worker. Rollback: revert the PR.

## Alternatives considered
- **A score floor below which an unsure model still stops**: rejected; the owner said "go with the most close one" (2026-11-29). The wrong-family gate stays because no option of the family means nothing to choose.
- **Confirm each guess on the naming page before Phase B**: better, but a web change; deferred (below), the case line names every guess meanwhile.
- **Fuzzy insurer / make matching**: rejected; the insurer cannot be changed after save and the make list is small and known (aliases cover it).
- **Impact from Jev reading the photos**: rejected for now; the photo names and the police report already carry it and cost nothing.
- **One PR**: rejected; the scoring rules are the riskiest part and get their own regression gate.

## Risks and mitigations
| Risk | Mitigation |
|---|---|
| A wrong closest model feeds Step 2 parts and prices | The create line says `closest match` with the next two options; submission to the insurer stays manual; PR B raises the match rate behind the golden corpus. |
| A wrong impact side reaches the report and narrative 500 | Police report words first; tie rule uses the user's own photo order; the guess is in the report line. |
| A low-confidence Jev colour | The confidence is in the report line; the colour field can be changed in Merimen later. |
| `model_choice_stats.json` goes stale | Accepted: it only breaks ties among close options; regenerated by hand on the Mac when wanted. |
| #174 and this PR both edit `report_spec.py` | Report-side part lands after #174. |

## Deferred
- The naming page showing each guess with a one-tap swap (Stage 5 finding IC-1): a web change, follow-up plan.
- Submit to the insurer stays manual (owner 2026-11-28). Phase B / Step 2 logic unchanged. Google Sheet row (Mac only) not ported.
