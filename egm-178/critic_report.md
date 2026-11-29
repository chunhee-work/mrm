# Stage 7 — Critic Review: plan #178 FeatureRange (lines 1-34, revision 2)

Reviewers: egm-design (feature-spec-standard) completed; egm-structural (feature-spec-standard) completed; egm-style completed. Single pass (uninterrupted mode); the egm-review-loop runs after Stage 9.

| id | sev | reviewer | finding | resolution (revision 3) |
|---|---|---|---|---|
| D-B1 | 🔴 | design | "Today" contradicted by the tree | CONTEST in part: "Today" describes main at 18bc987; the reviewer read the working branch where PR A is half written. Heading now names the commit. |
| D-B2 / S-B1 / S-M1 | 🔴 | design, structural | no Alternatives, no Risks sections | Added both sections. |
| D-M1 | 🟡 | design | missing_data ends as waiting_user with error `missing_data`; `_not_merimen` misses it (no space) | Baseline fixed; the new pending_doc path closes the put-back gap; test added. |
| D-M2 | 🟡 | design | model variant / Liberty branch changeable after save? | Model: owner's explicit choice (closest, 2026-11-29) and the case says so; listed as a risk. Liberty: region comes from a fixed postcode/state table, not a guess; no match → pending. |
| D-M3 | 🟡 | design | no success measure | Added: no case waits for a person on the six codes; step timing shows per-step seconds; measured on the next 10 cases. |
| D-M4 | 🟡 | design | impact contract with #175 | One helper `report_spec.resolve_impact(case_data, names, extras)` used by the report and by #175; same inputs give the same answer, nothing stored. Sent to the #175 thread. |
| D-M5 | 🟡 | design | order with #174 | PR A's report_spec part lands after #174 merges; the create-side part does not touch #174's files. |
| ST-M1 | 🟡 | style | "ONLY" vs kept guards | Rewritten: waits for the user only for (a)/(b); four guards listed. |
| ST-M2 / D-N1 / S-M4 | 🟡 | style, design, structural | score scale incomplete; tiers not in glossary | Full scale with tiers. |
| ST-M3 | 🟡 | style | rule status list incomplete | Every rule listed. |
| ST-M5 / S-N7 | 🟡 | style | "It is rebased" unclear | Names PR A. |
| S-M2 | 🟡 | structural | no problem statement | Added. |
| S-M3 | 🟡 | structural | two non-goal sections | Renamed "Owned by other work" vs "Deferred". |
| S-M5 | 🟡 | structural | no flow | One-line flow added under Delivery. |
| nits | 🟢 | all | title, 完成 form, glossary bullets, links, price flag, PR B baseline | Applied where cheap; price flags = not in scope (no price step in the worker yet). |
