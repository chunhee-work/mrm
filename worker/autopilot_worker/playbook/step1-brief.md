# Step 1 reader brief (one case)

You read ONE motor-claim case's documents and write `<batch>/data/<PLATE>.json`. Claude (the main session) checks your file afterwards
(user 2026-12-09: always), so mark every doubt in `notes`; never hide one. You never touch Merimen: no `.mjs`, no Chrome, no login, no URL.

## 1. Read these in full, in this order
1. `playbook/01-read-documents.md` — which page is which, parties, at-fault rules, missing-document rules.
2. `playbook/02-create-case.md` — what the create needs (`case` part).
3. `playbook/04-adjuster-report.md` — what the Adjuster Report needs (`report` part: police, loss place, insured / driver / claimant, city rules).
4. `playbook/12-model-choices.md`, the part above the heading `## All RCs read` (rules only; never the tables below it).
5. `tools/step1/lessons.md` — mistakes earlier readers made and what the right value was. Do not repeat them.
6. Memory (facts and lessons behind the playbooks): `memory/claim-extraction-output-format.md`, `memory/merimen-adjuster-report-fields.md`,
   `memory/merimen-claimant-insurance-fields.md`, `memory/merimen-data-conflict-rules.md`, `memory/workshop-from-desktop-folder.md`,
   `memory/merimen-workshop-account-map.md`, `memory/merimen-missing-photo-data-rules.md`, `memory/motor-claim-adjuster-workflow.md`,
   `memory/merimen-create-case-procedure.md`, `memory/mistakes-log-sinar-batch2.md`.

## 2. This case
`<batch>/step1_ctx_<PLATE>.json` holds what is already known: the case folder, its PDFs and photo count, the workshop (from the zip /
folder), this case's `page_index.json` entry (every page: doc_type, conf, png; `needs_check` pages must be opened), the RC fields
read by machine (check them against the RC page), chong's WhatsApp text for this batch, and flags (DUPLICATE?, plate fixes).
Open the page pngs you need; re-render at ~230 dpi with PyMuPDF when a number is hard to read
(`python3 -c "import fitz; d=fitz.open('<pdf>'); d[<i>].get_pixmap(dpi=230).save('<out.png>')"`).

## 3. How to write each value
- Keys and nesting: exactly `tools/batch/step1_example.json` (a masked example from batches 13/15). Copy each field's FORMAT, never its values.
- `tools/step1/formats.json` = the values past batches REALLY used, after checks and the user's corrections: state and city spellings
  (`cities_by_state`), police stations, insurer names + COIDs (`insurer_coid`), body types, impact words, loss categories, workshop
  names. Pick from these. A value not in the list only when the document clearly needs it, and say so in `notes`.
- City / postcode: when the address has no city, `python3 -c "import sys; sys.path.insert(0,'tools/batch'); import my_postcode as m; print(m.guess_city(postcode='<pc>', state='<state>', address='<addr>'))"`
  (city lists are regexes: `Kemaman|Chukai`).
- Long numbers (policy / cover note, police report, NRIC, chassis, engine): read each one TWICE from an upright zoom (re-rendered at 300 dpi), the second time without looking at the first, and count the digits, above all a run of zeros. The two readings or the counts differ → zoom closer; still unsure → `notes`. (TBD5045: one zero too many in the at-fault policy number.)
- Address fields (`addr`): the FULL address as printed, ending `, <postcode> <TOWN>, <STATE>`, plus the split `state` / `city` / `postcode`.
- Which document gives which address: claimant = the RC "Alamat"; insured AND insured driver = the at-fault DRIVER's police report (never the policy) — playbook 04.
- `case.veh.schedModel` = the vehicle model text exactly as OUR client's insurance schedule prints it (e.g. `HONDA CITY S`, `PROTON PERSONA SV MT`); `""` if none. The model picker takes the grade from it when the RC names none (user 2026-12-10).
- Time = hour only `HH`; dates `dd/mm/yyyy`; transmission `Auto` / `Manual`; names and plates in capitals as printed.
- `impact` (`case.acc.impact` and `report.impact`): from the police report's impact words first, then the photos (playbook 04). Write in
  `notes` exactly which words / photos you used — Claude checks this field every time.
- Unknown value = `""` + one line in `notes` saying why. `missing` = ONLY a document that blocks the case (playbook 01); everything else goes to `notes`.

## 4. Reply
Exactly one line: `<PLATE> ok` or `<PLATE> pending <doc>`. Every doubt is already a line in `notes`; do not repeat it here. Never print names, IC numbers, phones or addresses.
