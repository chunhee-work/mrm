# Step-1 reader: Mac accuracy (PR #282)

## Problem
Batch 13 (12 real Sinar cases) compared the site's step-1 reader (`web/src/lib/read-docs.ts`, then the worker's `data_json`) with the data really used in Merimen. Only 8 of 12 cases produced data (one PDF over the 23 MB upload limit, one Lonpac stop, two Tune cases with no insurer entry). On those 8, 68% of fields matched (about 85% without format-only fields); the Mac flow's reader scored 96% because it gets a full hand-over. Real reading errors: accident place and addresses, police station, city, loss postcode, phones. Format errors: long state names, insurer names without "Berhad", rcModel without "MAKE / ", body as raw RC text, collType "Private". Never produced: fuel, vehicle class, road tax.

## Goal
The site reader produces the same fields in the same formats as the Mac flow's `data/<PLATE>.json`, and a second automatic check catches reading mistakes that the Mac flow catches with a Claude session. Target on batch 13: at least 95% of fields equal to the final data.

## Scope
In: PDF size limit, Lonpac and Tune creation, the reader prompt and schema, code-side format fixes, the second check, playbook rules, tests. Out: the Mac scripts `vmodel.mjs`, `pinkchk.mjs`, `adjtotal.mjs`; colour (comes from photos via Jev); any change to how Merimen is driven.

## Design
1. **50 MB per PDF.** `MAX_PDF_BYTES` is 50 MB at upload, zip split and read. One model request holds 32 MB and a PDF travels inline as base64 (x4/3). If the base64 total of a case's PDFs exceeds 28 MB, every PDF is uploaded through the Files API and the request carries `file_id`s; the uploaded files are deleted in a `finally`. Pages are never dropped. The model's own page and token limits still end as "too long for one case" on the case timeline.
2. **Lonpac.** The `insurer_lonpac` stop is removed. Lonpac (COID 34) joins the insurer table. The duplicate-case check before create stays, because Lonpac cases cannot be deleted in Merimen.
3. **Insurer table.** Names and COIDs come from `tools/step1/formats.json` `insurer_coid` (Tune 46, Lonpac 34, Chubb 50, Great Eastern 69, ...), plus the remaining entries of Merimen's own dropdown. The worker table (`create_spec.INSURERS`, `INS_FULL`) and the web table (`insurers.ts`) are kept equal by hand.
4. **Hand-over.** The Mac `brief.md`, `lessons.md`, `formats.json` and `step1_example.json` are copied into the repo and, with playbook 02, 04 and the rules part of 12 (everything before the heading "## All RCs read"), into the reader's prompt (`sync-playbook.mjs`: `FILES`, `DERIVED`, `EXTRA`). The schema gains fuel, veh_class, road_tax_expiry, police.impact, coll_type and page_map.
5. **Fixes in code, after the read** (never by the model): short state names, Hatchback to Hatch, insurer text as Merimen writes it, driving experience as full years of age on the accident date minus 18, `rcModel` as "MAKE / MODEL", Etiqa `branchMatch` "ET HQ|HQ|Head", `tpKind` by collision type, police station placeholder "TRAFIK <TOWN>", city and postcode from `my_postcode` whose `_key` matches short and long state names. A test holds `data_json` to every key of `step1_example.json`.
6. **Second check.** The first read returns `page_map` (file and 1-based pages for Keputusan, both police reports, RC, our policy, I-SEARCH, up to 4 overview photos). `selectPages` builds one small PDF of those pages (pdf-lib). One call reads 12 fields from those pages (impact, collType, at-fault plate, policy and insurer, claimant insurer, claimant address, insured address, JPJ log book no., loss postcode, two phones). A field is disputed when the normalised values differ. One more call decides the disputed fields only. The third call siding with the second reader changes the value (note on the timeline). Siding with the first reader keeps it silently. Otherwise the field is unsure: kept as read with a timeline note, and if it is locked (at-fault insurer, claim type, at-fault policy, at-fault plate) it is added to `missing`, so the case waits as pending like a missing document. A failing or late check (under 20 s left of the 250 s read budget) never fails the read: a note says it was skipped.

## Decisions and trade-offs
- Files API over re-rendering scans: Vercel has no PDF renderer and nothing is lost.
- The second check is booked as purpose `read_docs` to avoid a ledger migration; its cost is therefore not separable in the admin cost view.
- `lossDescCat` stays "Head to Rear": the Merimen driver matches that word.
- Impact finer than rear / front / side is read and checked but the worker's create-form text and report category use three ways (front, rear, side; the report's side may be left-side/right-side from RH/LH photo names), and the second check's left/right is not used.

## Not verified
No live API call, no batch-13 PDFs and truth files were available: the real 24.1 MB read, the second-check cost per case and the 95% score are unmeasured.

## Acceptance
All web and worker tests pass, `sync-playbook.mjs --check` is clean; a 24.1 MB PDF is accepted; a Lonpac and a Tune case produce a create spec; the second-check disagreement path is covered by tests; no personal data in git, logs or the PR.

## Non-goals
No auto-submit to the insurer (owner decision 2026-11-28, in project memory). No change to the Mac flow or its repo. No new Merimen steps. Colour is not second-checked.

## Terms
- **COID**: Merimen's numeric insurer code. **Second check**: one extra model call on only the key pages. **Third call**: arbiter on the disputed fields only. **Locked field**: client insurer is not locked; the four locked ones are claim type, at-fault plate, at-fault policy, at-fault insurer, which cannot change after the case is saved in Merimen.

## Alternatives considered
| Option | Why not |
|---|---|
| Re-render scanned PDFs to small images | Loses text quality, and silently drops pages. The Files API sends the original bytes. |
| Check every field twice | Cost and time grow with no gain: the twelve fields are where batch 13 disagreed. |
| Ask the owner when the check is unsure | Pausing on every unsure field would turn the check into a manual queue (owner decision 2026-11-28, recorded in the project memory index, not a public link); a locked field stops as pending only because it cannot be fixed later. |
| Share one insurer table through a generated file | Two languages, no build step between them. A parity test (worker INS_FULL vs web insurers.ts) catches drift. |

## Risks and mitigations
| Risk | Mitigation |
|---|---|
| Uploaded files stay at the provider if the function is killed mid-read | Deleted in a `finally`; a killed function can leak one file. Accepted for now: a sweeper is a follow-up, listed as open. |
| Second/third call returns an empty value | An empty answer is never a dispute and never overwrites a field. |
| Third call fails | Note on the timeline, first read kept, no pending. |
| A pending case has no exit button | Known gap (a pending case has no exit button of its own: the person sends a better document and the case re-queues): the owner can fix the document and re-queue; a manual confirm is a follow-up. |
| Time: read budget 250 s of 300 s | Each check call is skipped with a note when under 20 s of the budget remain before it. A skipped third call keeps the first read and adds no pending, so a wrong locked field can pass unflagged: accepted, the note tells the person to look. |
| Cost | One extra call on a few pages per case; measured only once a live key and batch-13 PDFs exist. |

## Open follow-ups
Sweeper for leaked provider files; manual confirm for a pending case; police station placeholder wording; fuel default "Petrol" is a Mac-flow default; jev-checks.ts still carries a third insurer table.

## Further risks and limits
- **Privacy**: case PDFs are uploaded to the model provider for the Files API path and deleted in a `finally` right after the read; a failed delete is swallowed, so a killed function can leave a file there until the provider's retention ends. No personal data goes to git, logs or the PR.
- **Scale**: a 50 MB PDF is about 67 MB of base64 in memory; above 200 MB of base64 (counted on both paths) the read fails as "too long for one case".
- **Companions**: a changed at-fault policy carries its cover note, dates, cover type and holder name and NRIC (the holder's address is not re-read), and a changed at-fault plate carries that vehicle's own policy, holder and driver, all or nothing (or the case waits). A changed at-fault insurer alone changes alone (known limit).
- **Unverified**: the Files API with the beta header on the live API, and whether the second reader's one-line address matches the first reader's split fields.
- **Acceptance**: this PR does not claim the 95% target; a batch-13 measurement run is the follow-up that gates rollout. A test with a PDF set over 28 MB of base64 covers the Files API path.
- **Alternatives for the check**: one stronger single read costs the same as two and shares its blind spots; a deterministic check (postcode table) covers only city and state; majority vote needs three full reads, so the third call is limited to disputed fields.

- **Impact**: the reader and second check read the fine value (rear-left, front-right...); the worker reduces it as described under "Impact output", and a front corner counts as Head to Side per playbook 04 (`_said_impact`).
- **Impact output**: the worker's report impact has five values (front, rear, side, left-side, right-side, the side taken from RH/LH words in photo names); the second check's left/right is read and checked but not used. Front corners give Head to Side in both the create-form text and the report.
- **Police station placeholder**: `TRAFIK <TOWN>` keeps spaces when the report number has them; the reader writes it without spaces, so a multi-word town can read as one word. It is flagged as guessed (`stationGuessed`) and the Adjuster Report step corrects it.

## Follow-up after the batch-13 run (supersedes any earlier line about the check changing a value)
- **The second check never changes the first read.** Batch 13 on the owner's Mac: the check moved the score by one field and made phones, addresses and one claim type worse, and put two good cases on pending. It now only adds a timeline note "Please check <field>: first read X, check read Y".
- **Pending only with a code test.** A locked field (claim type, at-fault plate, policy, insurer) makes the case wait only when the check doubts it AND a plain code test of the first read also fails: plate differs from the Keputusan's blamed plate (or is empty); policy empty or its period does not cover the accident date; insurer not in the table; claim type not one of the five. Unknown (a field missing) never stops a case. This replaces the companion-field logic (policy parts, address parts, corrected plate), which is removed.
- **Format**: `lossDescCat` in the Mac data is the full text ("Collision- Head to Rear"); addresses end ", <postcode> <TOWN>, <STATE>" (code appends what it knows); `accPlace` is capitals ending ", <STATE>". Left as they are on purpose: `workshopMatch` stays an anchored regex of the plain name (a plain name would let "Bengkel Ali" pick "Bengkel Ali Jaya"); `veh.body` stays the Thatcham labour type (the Merimen options are "... 5 DR HATCH", a model word would not match them in the worker's own path).

## Follow-up 2 (batch 13 at 519ee66: 1045/1193)
- **Chain collision never pends.** The plate code test passes when the at-fault plate equals the Keputusan's blamed plate, OR the plate is on the bundle's I-SEARCH/JPJ insurance page AND named in a police report (new reader fields `police.plates_named`, `at_fault.policy_plate`). Then the timeline says "Chain collision: claim against <plate>, police blamed <plate2> (playbook 01)". Pending only when the plate is on neither the Keputusan nor any insurance page; exactly one of the two proofs is "unknown", which never stops a case.
- **accPlace** = `<Tempat Kejadian as written>, <TOWN>, <STATE>` in capitals (TOWN = loss city; not repeated when the text ends with it).
- **lossPostcode** never empty; first source found, and the timeline says which: (a) printed with the place, (b) a party's address in the same village/area, (c) the investigating police office (Keputusan header), (d) the loss town's main postcode.
- **lossDescCat**: the takaful "Motor Collision" special case is removed. No playbook line supports it (it lived only in `report_spec`, `merimen_report`, `reportpar` lossSelect); the category now always comes from the impact (batch 13 VHT7701 used Collision- Head to Rear).
- Prompt lines: insured and insured driver = the at-fault driver's own police-report address; phones from the Butir Pengadu; owner NRIC and cover type checked (Mac data maps "Fire|TPFT" to "TP, Fire & Theft").
- Not done: `workshopMatch` stays exact; `veh.body` waits for the Mac's real ddlbLABTYPE option texts. Score and 0-pending are unmeasured until the owner re-runs batch 13.
