# 01 · Read the documents (step 1)

## Where the case files are
- Desktop: `~/Desktop/<workshop>/<PLATE>/` — the parent folder = the workshop; the case folder holds the PDF(s) (`<plate> <workshop>.pdf`) + numbered photos. [workshop-from-desktop-folder]
- WhatsApp zip: `<workshop>/<PLATE>/*.JPG` (downloaded to ~/Downloads).
- ⭐ **The case PDF can sit at the TOP of the zip, next to the folder** (`LKH .zip`: `PRY826/` photos + `PRY826 adj.pdf` at the root). List with `unzip -Z1 <zip>` (full names — names contain spaces) and move every PDF into its case folder before saying a document is missing (user 2026-10-30; I wrongly reported PRY826 pending). [case-photo-naming-artifact]
- Folder named `(TOTALOST)` / `TOTAL LOSS` (e.g. `BGF2916 (TOTALOST)`) = TOTAL LOSS case; PDF usually `<plate> DOC - total loss ….pdf`. [workshop-from-desktop-folder]
- Count the cases first; read ALL cases' PDFs + photos up front (names, NRIC, policies, vehicle, accident, odo, colour, damage zone) before touching Merimen. [merimen-create-case-procedure]
- If the source folder is gone, the user uploads the files again. Never fetch dsp_getfile, not even for our own case (00-start-and-rules, 2026-11-29: it logged TC0607 out). [merimen-document-upload-naming]

## Page index first (user 2026-11-10, Jev page triage v2)
- `intake.py` starts `tools/batch/page_index.py` in the background (~10-30 s) -> `<batch_dir>/page_index.json` (log `page_index.log`; not there → run `python3 tools/batch/page_index.py <batch_dir>` or read pages by hand as below). Read this file while intake runs; the reading must not hold up the case.
- Per case: every page with `doc_type` / `conf` / `ours` (our side; for police reports = "complainant drives our plate") / `blamed` + `png_path` (100 dpi, `<batch_dir>/pages/<PLATE>/`).
- Step 1 opens page_index.json FIRST, then reads only the pages it needs (RC, our INS, Keputusan, both police reports, I-search) **plus every `needs_check` page** (conf < 0.7 — e.g. RC back page, police photo page). Re-render at ~230 dpi to read numbers.
- `maybe_missing` is a DRAFT hint only. Never send `<PLATE> pending` from it: open the pages yourself first (playbook 00 "Before calling anything missing").

## Automatic readers + Claude ALWAYS checks (user 2026-12-09)
- `intake.py` starts `tools/batch/step1_auto.py`: one headless reader per case, all at once (~2 min). Each reader gets the hand-over: `tools/step1/brief.md` (this playbook, 02, 04, 12 rules, the reading memory files, `tools/step1/lessons.md`), `tools/step1/formats.json` (values past batches really used), `tools/batch/step1_example.json` (keys + formats) and `<batch>/step1_ctx_<PLATE>.json` (page index entry, RC machine read, the sender's text, flags). Save the sender's WhatsApp text for the batch to `<batch>/wa_text.txt` BEFORE intake so the readers get it.
- ⭐⭐ **Claude checks EVERY `data/<PLATE>.json` before phase_a, every time (user 2026-12-09: "always 读完后由 you 核对")**: open the pages and confirm at least `impact` + `lossDescCat` + `collType` (police words + photos), the at-fault plate + policy (Keputusan + JPJ SEARCH), both insurers + COIDs, `missing`, the claimant address (RC Alamat), the insured address (at-fault driver's police report), colour (an overview photo), the JPJ Log Book No (RC top-right), the loss postcode, phones, and every line in `notes`. (b13 fair test 2026-12-09: these were the only fields the readers got wrong.) Fix the file; never pass a reader's file to phase_a unchecked. Fast way: `typesafe/photo_train/.venv/bin/python tools/batch/step1_checksheet.py <batch_dir>` → `<batch>/check/<PLATE>.jpg` (reader's key values + notes, Keputusan, RC top-right, 4 overview photos; local only, personal data) and open several in one go (b13 WVF4608 checked in ~30 s).
- New rule from the user about reading → into this playbook (readers read it in full every time). ⭐ **Speed (user 2026-12-10 "do all"): check each case the moment ITS reader writes `STEP1 <P> ok` (tail step1.log), while the photo model / naming page are still running, not after all of them. Start with the fields that cannot be changed after the create (insurer + COID, at-fault plate + policy + period, claim type); once those are right for every case, phase_a may start, and the rest of the check (addresses, phones, colour…) goes on beside it and is fixed with the report scripts.** After the batch: `python3 tools/batch/step1_learn.py <batch_dir>` adds the readers' mistakes vs the final values to `tools/step1/lessons.md` and rebuilds `formats.json`.

## Reading the bundle
- A case may be split across several PDFs and page order may jump: read ALL files, work out which page is which, report missing pages. [claim-extraction-output-format] [workshop-from-desktop-folder]
- Read PDFs with the Read tool. Scans have no text layer: render pages with PyMuPDF into one contact sheet per case to find pages, then re-render the page at ~230 dpi to read numbers. [merimen-document-upload-naming]
- ⭐ **Unclear word or digit → zoom in and key your best reading; don't ask the user** (user 2026-10-30: "try ur best"). [claim-extraction-output-format] [car-part-item-names]
- Full bundle pages: (1) JPJ Sijil Pemilikan Kenderaan = our client's RC; (2–3) our client's insurance schedule; (4) police investigation result (Keputusan Penyiasatan Kes); (5) other party police report; (6) our party police report; (7) sketch (Rajah Kasar) = ignore; (8) other party vehicle + insurance (I-SEARCH / JPJ SEARCH). [claim-extraction-output-format]
- Each bundle has TWO insurances: our client's own (INS) and the at-fault party's (JPJ SEARCH). [claim-extraction-output-format] [workshop-from-desktop-folder]
- File-label meaning: RC = our client's ownership cert; INS = our client's own insurance; P.REPORT = police report(s); JPJ SEARCH = 对方保单 = the at-fault party's insurance/I-SEARCH page. [workshop-from-desktop-folder]

## Parties
- Every case is a Third Party (TPPD) claim lodged against the AT-FAULT party's insurer. [motor-claim-adjuster-workflow]
- Claimant = OUR client = the not-at-fault party (pengadu); their RC + own insurance are in the bundle. [merimen-create-case-procedure]
- Lock the at-fault party in two steps: (1) police Keputusan Penyiasatan names the "disalahkan" plate; (2) the at-fault insurer = the JPJ SEARCH / I-SEARCH page for THAT exact plate. The plates must match. [workshop-from-desktop-folder]
- An insurance doc naming a different plate is misfiled from another case → ignore it; never pick by "which doc looks more complete". [workshop-from-desktop-folder]
- JPJ SEARCH is usually the last page but NOT always: read the whole PDF and look for the second insurance-search page naming a different insurer/plate than our client. Never mark a case "no at-fault JPJ" before reading every page (BMB8496, STA8148A, VMJ6957, VNL7354 were wrongly skipped). [workshop-from-desktop-folder]
- ⭐⭐ **Chain collision — never ask (user 2026-10-30):** claim against the car whose insurance IS in the bundle (normally the one that directly hit our client), even when the police blame a car further back. Just do it; no question to the user.
- Chain collision: claim against the vehicle that DIRECTLY hit our client; the party whose insurance is provided in the bundle is the one (CCX3911 → WGQ4340, not the summoned WRD9621; VFA1371 → middle car TCP6855). [motor-claim-adjuster-workflow]
- Insured = at-fault OWNER; owner unknown or owner has no NRIC → Insured = the at-fault DRIVER. [merimen-data-conflict-rules] [merimen-az-progress]
- Insured Driver = the at-fault driver (from the at-fault police report). [merimen-adjuster-report-fields]
- Accident date/time = Tarikh & Masa Kejadian on the police investigation page; it is also the date for policy matching. [merimen-create-case-procedure] [claim-extraction-output-format]

## Data-conflict rules
- Document content beats file/folder names (folder `PMV7499`, docs `PMW7499` → case is PMW7499). [merimen-data-conflict-rules]
- Claimant's own policy/cover note: always key the number in the bundle; never date-match it to the accident. [merimen-data-conflict-rules] [merimen-claimant-insurance-fields]
- ⭐ **Count the digits of every long number** (policy, cover note, police report, NRIC, chassis), above all a run of zeros, on an upright 300-dpi zoom; the at-fault policy number is checked the same way once more before the create (Mac: by the main session; website worker: by the reader itself) (TBD5045 2026-12-22: the reader wrote one zero too many).
- At-fault policy: pick the policy whose period covers the accident date (I-SEARCH may list several). [claim-extraction-output-format]
- ⭐⭐ **mySIKAP shows only the NEXT policy (starts after the accident) but an NCD page gives the current period → use it (user 2026-12-10, TAU1771 / TBW6157):** insurer + policy no. from the mySIKAP page, period = the NCD page's "Current Policy Period of Cover" (e.g. 11/12/2025 - 10/12/2026). Not pending.
- Policy-number conflict between I-SEARCH and another doc for the same period → use the I-SEARCH number. [claim-extraction-output-format]
- At-fault Policy Cover = whatever the I-SEARCH row says (e.g. "TP, Fire & Theft", Third Party); if the bundle doesn't say → Comprehensive, don't ask. [merimen-data-conflict-rules] [merimen-az-progress]
- RC vs insurance schedule conflict (chassis no., CC…) → either value is fine; pick one and move on. [merimen-data-conflict-rules]
- Vehicle model: use the JPJ cert "Buatan/Nama Model" code (e.g. TOYOTA / WISH DBA-ZGE20G), never the chassis prefix (VFA1371 chassis ZGE25 ≠ model DBA-ZGE20G). [merimen-claim-subfolder-fields]
- EV (watts, not CC): do the other cases first; come back only if Merimen won't accept it. [merimen-data-conflict-rules]

## Missing data
- No usable photos at all → pass the case (pending), finish all others, report at the end. [merimen-missing-photo-data-rules]
- No at-fault insurance / no police report / unreadable key field with no rule → pending line, carry on. [batch-autonomy-rule]
- ⭐⭐ **No Keputusan Penyiasatan but a JPJ SEARCH / I-SEARCH page in the bundle → NOT pending (user 2026-12-10, TAX9985):** at-fault = the plate on the JPJ SEARCH page (the workshop ordered that search for the party at fault), even when the two police reports blame each other. Accident date/time, report no. and place from OUR client's police report. Write it in `notes`, never in `missing`. Pending only when neither a Keputusan nor a JPJ SEARCH page is there.
- No claimant insurance in the bundle → NOT a blocker: leave the INS fields blank, untick TPOWN, say so in the final report. [merimen-claimant-insurance-fields]
- Odometer unreadable (LCD off / no cluster photo) → key `0`; never blank, never guess. [merimen-missing-photo-data-rules]
- Colour → what the PHOTO shows, even if wrapped in film (SMG5678 pink/rose); never the catalogue/document colour. [merimen-missing-photo-data-rules]
- In `data/<PLATE>.json`, `missing` is ONLY for documents that block the case. Notes (no claimant INS, transmission unknown, no road-tax disc, at-fault owner = driver) go in `notes`, or phase_a.py skips the case (TM2555, 2026-11-19).

## Insurers (claimant's insurer `ddlb3INSCOID` values)
- Allianz `35` · Etiqa General Insurance `9517` · Etiqa General Takaful `9516` · Liberty `61` · Syarikat Takaful Malaysia Am `72` · Takaful Ikhlas `1713` · Zurich General Insurance `70` · Zurich General Takaful `9616` · Generali `37` · Berjaya Sompo `32` · MSIG `44` · RHB `67` · Tokio Marine `64` · AIG `29` · Pacific & Orient `38` · The Pacific `57` · Lonpac `34` · Tune Insurance `46` · AIA General `77` · Chubb `50` · Great Eastern General `69` · Progressive `40` · QBE `41` · Hong Leong MSIG Takaful `8070` · Prudential BSN Takaful `3062` · Sun Life Takaful `2622` (owner 2026-12-09, from Merimen's own insurer dropdown; written as Merimen writes them, e.g. "TUNE INSURANCE MALAYSIA BERHAD"). [merimen-claimant-insurance-fields]
- Which number to key: Allianz schedules with "Policy No. N/A" → the E-Cover Note No. (AEKT…/AEKN…); takaful → Certificate / E-Certificate / Certificate Ref. No.; conventional → Policy Number verbatim, slashes kept (e.g. `KLM712629/25-01`). [merimen-claimant-insurance-fields]
- Other dropdown option codes differ per insurer (Etiqa General Takaful uses different values) → always select by option TEXT. [merimen-pink-required-fields]

## Fields to extract per case
- RC (our client): JPJ Log Book No (code in the TOP-RIGHT corner), plate, owner name, NRIC, address (Alamat), chassis no., engine no., Keupayaan Enjin (CC), Buatan/Nama Model, Status Asal, Kelas Kegunaan, Jenis Badan + Tahun, Tarikh Pendaftaran (= JPJ Reg Date, drives betterment). [claim-extraction-output-format] [merimen-adjuster-report-fields]
- Status Asal → Assembly Type: Pemasangan Tempatan = Locally Assembled; Kenderaan Import Terpakai = Reconditioned; Kenderaan Import Baru = New Import; ignore "Rebuild". [merimen-adjuster-report-fields]
- Our INS: insurer, E-Cover Note No., Policy No. [claim-extraction-output-format]
- Police investigation: report no. (no spaces, e.g. `TRAFIKKUANTAN/008375/26`), report date/time, place, accident date/time, disalahkan plate. [claim-extraction-output-format] [merimen-adjuster-report-fields]
- Police reports (each party): name, NRIC, address, phone (Butir Pengadu); our client's report no. goes into narrative 510. [claim-extraction-output-format] [merimen-adjuster-report-fields]
- At-fault vehicle: plate, insurer, policy no., effective/expiry dates, E-Cover Note (tick cover-note box), cover type, owner + driver. [claim-extraction-output-format] [merimen-create-case-procedure]
- ⭐ **Left or right (RP4115, 2026-12-26: "left-side" read, the car was hit on the RIGHT, and the narrative was saved wrong):** seen from the FRONT the car's right side is on the LEFT of the picture; the driver's door (steering wheel) is RH. `phase_a.py` compares the side with the photo names (nearly all on the other side → it takes that side and prints `WARN damaged side`): look at photos 1-4 when it does.
- From photos: odometer, colour, road-tax expiry, impact area (front / rear / side / corner), body type/doors. [merimen-adjuster-report-fields] [merimen-create-case-procedure]

## "send me data" output format
- Each copyable value in its OWN fenced code block; label as a plain line directly above (English/Malay only); keep the PDF's field order. [claim-extraction-output-format]
- Display-only fields (Status Asal, Kelas Kegunaan, insurer names) in heading size; the insurer name bigger than its label. [claim-extraction-output-format]
- Beginner-friendly layout (title / heading / subheading / body + emojis); other party plate = 🚗, our client = 🚙; police sections titled `🚗 <plate> Driver` / `🚙 <plate> Driver`. [claim-extraction-output-format]
- Say which at-fault policy matched the accident date. [claim-extraction-output-format]

## Website reader: size, fixes in code, second check (owner 2026-12-09, batch 13)
- ⭐ **A PDF may be up to 50 MB** (was 23). One request to the model holds 32 MB, so a set that does not fit inline goes through the Files API (file_id, deleted after the read); pages are never dropped silently. The model's own limits (100 pages / the token window) still end as "too long for one case" on the timeline.
- ⭐ **What the CODE fixes after the read (never the model):** state = Merimen short name (no "Darul …"); body `Hatchback` → `Hatch`; insurer written as Merimen's dropdown writes it ("… Berhad"); driving experience = full years of age ON THE ACCIDENT DATE − 18; a missing city / postcode from the postcode / town table (`my_postcode`, the key matches short and long state names); collType `Private Vehicle`.
- ⭐ **Automatic second check** (no Claude checks each case on the site): after the read ONE more call gets only the pages that matter (Keputusan, both police reports, RC, our policy, I-SEARCH, up to 4 overview photos) and the reader's values for: impact (lossDescCat follows), collType, at-fault plate + policy no., both insurers, claimant address (RC Alamat), insured address (the at-fault driver's own police report), JPJ log book no., loss postcode, phones. Where it disagrees, a THIRD call decides on those fields only. Still unsure → said on the case's activity; fields that cannot be changed after save (insurer, claim type, at-fault policy, at-fault plate) then stop the case as pending like a missing document; every other field goes on with the note (only two waits). Colour is not checked here: it comes from the photos (Jev).
- ⭐ **The reader's full hand-over = the Mac step-1 hand-over** (copied from the Mac repo, commit 14d04e1, 2026-12-09): `tools/step1/brief.md` (how to write each value), `lessons.md` (what earlier readers got wrong), `formats.json` (the values past batches really used: states, cities, police stations `TRAFIK <PLACE>`, insurer names + COIDs, body types `5 Dr Hatch`, impact words, collision / loss types) and `tools/batch/step1_example.json` (the exact shape and formats of `data/<PLATE>.json`). They are in the site's prompt together with playbook 02, 04 and the rules part of 12, and the worker's `data_json` is held to the example's keys by a test. Format rules from the lessons applied in code: `rcModel` = `MAKE / MODEL`, Etiqa `branchMatch` = `ET HQ|HQ|Head`, `tpKind` by collision type (lorry / bus / m/cycle), `case.insName` = the full formats.json name, police station placeholder `TRAFIK <TOWN>`.
- New fields the reader now returns: fuel, vehicle status, vehicle class, road tax expiry (`""` when the documents do not show them; the Adjuster Report script keeps its old default Petrol / Private then).
