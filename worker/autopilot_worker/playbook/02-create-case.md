# 02 · Create the case (step 2)

## Script path (current)
- Build a cases JSON per plate (keys the script reads: `insCOID`, `branchMatch`, `polcover`, `insVehClass`, `client{name,nric,phone,policy,insCOID,isCompany}`, `veh{make,modelValue,chassis}`, `acc{date,time,impact}`, `atfault{plate,policy,from,to,isCoverNote,ownerName,ownerNric,ownerIsCompany,driverName,driverNric}`, `workshopKeyword`, `workshopMatch`). [merimen-batch-workflow]
- Run `node createpar2_sinar.mjs <PLATE[,PLATE…]> session_base.txt cases.json` (dry), then add `submit`. It also sets Manager/Adjuster. [merimen-batch-workflow]
- Get the extid with `node getext_one.mjs <cid> session_base.txt` (worklist). Keep a cid/extid list from the moment each case exists (re-entry after relogin is cheap). [merimen-batch-workflow] [merimen-session-timeout-workflow]
- Verify by re-opening the form; never trust the landing on dsp_clmheader alone. [merimen-claimant-insurance-fields]

## Create form (dsp_clmreg) — fixed rules
- Set dependent dropdowns in order and dispatch `change` each time: insurer → branch/coverage, claim type → damage type, manufacturer → model. [merimen-claim-subfolder-fields]
- Insurer `ddlbInsurer` = the AT-FAULT party's insurer (locked after save). [merimen-claim-subfolder-fields]
- Branch `ddlbINSCOID` = HQ (Etiqa General Insurance = "ET/EI HQ"; **Etiqa General Takaful (9516) = "ET HQ"** (its only option, branchopts.mjs 2026-11-04); Liberty = region, e.g. East Coast); locked after save. [merimen-az-progress] [merimen-create-case-procedure]
  - Liberty branches (2026-11-04, branchopts.mjs): East Coast · East Malaysia · Klang Valley · Northern · Southern — pick by the accident state (Selangor/KL = Klang Valley). branchMatch "HQ" fails with "must have Handling Insurer indicated" (VDV9302).
- Tokio Marine: `ddlbVehClass_TMI` = Private. [merimen-az-progress]
- Claim Type `_CLMTYPECTRL` = "Third Party Vehicle Damage (TP)"; set it FIRST, then re-read labels (they change after TP is chosen). [merimen-create-case-procedure]
- `sleACCDATE` dd/mm/yyyy; `sleACCTIME` = hour band (e.g. 19:00-19:59 (Evening)). [merimen-create-case-procedure]
- Claimant = OUR client: `sleCLMnm`, `sleCLMID1` (NRIC), `sleREGNO` (plate), `sleCHANO` (chassis). [merimen-claim-subfolder-fields]
- Initial Estimation `sleINITIALEST_DD` = "10,000 - 12,500" every case (cannot change after notification). Settlement Type = CLAIMS. [merimen-claim-subfolder-fields]
- Damage Type `ddlbDAMTYPE` = Collision; `mleLossDesc` = one-line description ("COLLISION- HEAD TO REAR/ON/SIDE (INSURED HIT TP)"). [merimen-create-case-procedure] [merimen-az-progress]
- Issued-against block (at-fault policy): `slePOLNO` (+ tick `chkCOVERNOTE` if it is an E-Cover Note), `ddlbPOLCOVER` (Comprehensive unless the doc says TP/TPFT), `ddlbNEWPOL` = Yes always, `slePOLFROM`/`slePOLTO` = the period covering the accident date. [merimen-create-case-procedure] [merimen-az-progress]
- Insured `sleInm` / `sleIID1` = at-fault owner (fallback: at-fault driver). Company owner → `atfault.ownerIsCompany` in the JSON. [merimen-az-progress] [merimen-data-conflict-rules]
- TP block: `sleTPnm` / `sleTPID1` = OUR client; `sleTPREGNO` ("Vehicle Reg. No. (Handling Insurer)") = the AT-FAULT plate, never our plate; `ddlbInjury` = No. [merimen-create-case-procedure]
- Hidden `sleCURINSCOID` = handling insurer = the main insurer COID (setting the insurer by JS doesn't fill it). [merimen-az-progress]
- Fixed defaults, never vary: Branch HQ · Initial Est 10,000 - 12,500 · New Policy Yes · Damage Type Collision · TP Injury No. [merimen-create-case-procedure]
- Total-loss folder → select Total Loss for the case (no normal parts estimate). [workshop-from-desktop-folder]

## Claimant's own insurance (INS) — mandatory when the bundle has it
- Fill all three every time the bundle has our client's insurance: `ddlb3INSCOID` (claimant's insurer, values in 01), `sleTPPOLNO` (claimant's policy/cover note), tick `TPOWN`. [merimen-claimant-insurance-fields]
- Only when the bundle truly has no claimant insurance → leave blank, untick, and say so in the report. [merimen-claimant-insurance-fields]
- Gate: `ddlb3INSCOID` and `sleTPPOLNO` ship DISABLED; disabled fields don't submit, so the save "works" and stores nothing. Tick TPOWN first. [merimen-claimant-insurance-fields]
- `TPOWN` has an EMPTY name → use `document.getElementById("TPOWN")`, `if(!t.checked) t.click()`; then set both fields + `change`, then click "Next (Save & Return) >>", then re-open to verify. [merimen-claimant-insurance-fields]
- Don't confuse `TPOWN` with `cbxSUBCLMTYPE` / `_subclmtype1` (claim-type sub-option). [merimen-create-case-procedure]
- Don't confuse with the at-fault side (`slePOLNO`/`ddlbPOLCOVER`/`slePOLFROM`-`TO`). [merimen-claimant-insurance-fields]

## Workshop
- Folder → workshop → Lookup keyword (search matches from the START of the name):
  - `extreme` → Extreme Auto Car Care (HQ), COID 72619, keyword `extreme` (row "Motor Repairer - Extreme Auto Car Care - Kuantan"). [workshop-from-desktop-folder]
    - In cases.json set `workshopMatch: "Extreme Auto Car Care"` (plain "Extreme" picked another workshop, COID 7960, in the dry run 2026-10-23). Check `rep=72619` in the dry-run line before submit.
  - `sinar` → Bengkel Kereta Sinar Gemilang (Kemaman), COID 29709, keyword `bengkel kereta sinar`; avoid "Bengkel Kereta Sinar Jaya". [workshop-from-desktop-folder]
  - `LKH` / `LKH penang` → Lee Kean Hin Car Body Repairs Sdn Bhd (George Town), keyword `lee kean hin`, take the FIRST result → **COID 70382** "Lee kean Hin Car Body Repairs Sdn Bhd (HQ)", Lot 923 Lintang Kampung Rawa 1, George Town (verified 2026-10-30, PRY826). [workshop-from-desktop-folder]
  - `VP AIRBRESH` → **Vp Airbresh Services (Kuala Lumpur), COID 22209**, account TC0607 (user 2026-11-04 "same autoris"), keyword `vp air`, `workshopMatch: "Vp Airbresh Services"` (a second entry "Vp Air Bresh Services" also exists — not that one). Find any new workshop with `node wslookup.mjs session_base.txt "kw1|kw2"` (read-only, prints the Lookup rows).
- Register the workshop through the Lookup popup; a bare hidden `ddlbREPCOID` set does NOT register. Missing workshop blocks the create. [merimen-az-progress]
- Lookup button `#MTRworkshopbtn` has an EMPTY name (select by id). Needs a real gesture (osascript Space / Playwright real click); keyword box `#MTRworkshopslcFilter` → Search (`MTRworkshop.Search`) → click the result row; that sets `ddlbREPCOIDTEXT` + `ddlbREPCOID` and closes the popup. [merimen-az-progress] [macos-native-dialog-automation]
- Use a popup handler per page (`page.on('popup')`), not context-wide, so parallel popups don't cross. Never `window.close()` the popup by hand (it kills the other create tabs). [merimen-az-progress] [workshop-from-desktop-folder]
- After the workshop selection re-set `ddlbDAMTYPE` = Collision (the re-render can clear it). [workshop-from-desktop-folder]
- The server-side XML search endpoint does not filter; drive the popup UI. [workshop-from-desktop-folder]

## Vehicle model (ddlbMan → ddlbModel)
- ⭐⭐ **Read the Rules part of `playbook/12-model-choices.md` (lines 1–152) before choosing; search its tables and `12b` for this make/model (`grep -n -i`), don't read them in full (user 2026-11-30)**: RC word → Merimen option table, base-trim rule, bracket/transmission/body checks and the mistakes other adjusters made (111 real RCs + 7,239 chosen models, 2026-11-01).
- ⭐⭐ **Always follow the RC (JPJ Buatan/Nama Model) for the variant — never the body look, badges or the insurance schedule** (user 2026-10-30, WUE6407: RC "VIVA 1000 EZ" → Viva 1 EZ, not Viva Elite). Don't ask.
- Match in this order, all must line up: TRIM → engine + body + transmission (A)/(M) → the `[date bracket]` containing the registration year → prefer green options. [merimen-model-variant-trim-match]
- Trim words: Proton `Executive` → the `Executive` option; Perodua `AV` → `Advanced`/`Advance`, never Standard/Premium/SE/X/G. Check trim last before moving on. [merimen-model-variant-trim-match]
- Use the JPJ cert model code (e.g. "WISH MPV 1.8 DBA-ZGE20G (A)"), not the chassis prefix. [merimen-claim-subfolder-fields]
- Green = has parts/price data (option class `clsMTRModelLevel1`, background rgb(218,250,220)); white = `clsMTRModelLevel0`, no data. Pick a green variant whenever one fits the RC; dump options with `dumpmodels_sinar.mjs` (`c` = class). [car-model-report-warning]
- White model chosen → mark ⚠️ in the step-12 car-model report and say why no green one fitted (see 09). [car-model-report-warning]
- Model registration is valid only 3 days; changing it later costs RM12 → get it right first time. [merimen-model-variant-trim-match]
- ⭐ **Wrong model on a case already created → `node setmodel.mjs <cid> <ext> <option value> [save]`** (2026-12-14, WUH8189 523i → 525i Sports, user "figure out how to do it"). The page is the claim's **Edit Reg** (`MTRclaim dsp_clmreg &caseid &extid &tpins=0`, the create form again): only `ddlbModel` is set, every other field is compared before the submit ("Next (Save & Return) >>" = `SubmitEntry()`), then the page is read again. Without `save` = dry run. The option value comes from `~/mrm-bot/model_opts_sinar.json`. Do it BEFORE Step 2 (the Select Parts catalogue follows the model), within the 3 days; check with `vmodel.mjs` after. WUH8189: no alert, only the model changed.
- The model string decides body type for photos (4 Dr/Sal = Boot Lid; 5 Dr/Hatch/MPV = Tailgate) and PERODUA/LORRY naming → start the photo artifact (03) as soon as the model is chosen. [case-workflow-order]

## After "Next (Enter Details)"
- Any insurer API warning (e.g. Zurich "Policy not found!", "charged 14 pts") → click OK at once and continue; the number is still right. [merimen-create-case-procedure] [merimen-az-progress]
- Lands on dsp_adjclmref = case created. If it looks stuck on act_clmreg, wait and re-check (dsp_clmheader with a real caseid; or the survey list dsp_maindtl). [merimen-az-progress]

## Manager / Adjuster (dsp_adjclmref)
- Manager `ddlbMGRNAME` = "(HQ) <fixed manager>"; Adjuster `ddlbADJNAME` = "(HQ) <the user>", the plain variant, not the alternate spelling. The scripts default to the right names (`MGR`/`ADJ` env). [merimen-manager-adjuster] [merimen-batch-workflow]
- Website worker (2026-11-30): `MGR`/`ADJ` are the names the user saved on the Details page. The scripts pick the option whose text is exactly that name (the "(HQ)" prefix and letter case do not count), first match; no such option → the script prints `names mgr=0`/`adj=0` and the worker stops the case and tells the user to correct the name. Never skipped, never a near match.
- Duplicate options exist → match exact text, take the first. Clerical `ddlbASSNAME` = default "(First Pick-up)". [merimen-manager-adjuster]
- Click OK on the CHARGEADJ points modal, then Next (Save & Return) / `SaveReport(2)`. [merimen-manager-adjuster] [merimen-az-progress]

## Automatic in phase_a (2026-11-04, batch 9 gaps)
- ⭐ **Jev check before the create (user 2026-11-10, only checks that earn their place):** phase_a step 1 asks Jev (~0.3 s) for the at-fault insurer, our client's insurer and, for Liberty, the branch from the accident place (test: insurer 94.5%, 43/43 at conf >= 0.9; branch 98%; VDV9302 failed the create with branch HQ). A `Jev ...` warning line = Claude re-reads the I-SEARCH / policy (or sets the branch) BEFORE the create. Model variant and loss description get NO Jev vote (pick_model 16/16 already; user: marginal checks are not added).
- A make with no model list in `model_opts_sinar.json` is dumped first (`dumpmodels_sinar.mjs <MAKE>`), so the model pick never comes back UNSURE with an empty top 3 (WYY3391 SUZUKI).
- A create that Merimen rejected (`MSG=...` and still on `dsp_clmreg`, `caseid=?`) is retried once on its own. No case was made, so the retry cannot duplicate one. Any other failure: check the worklist before re-running.
- ⭐⭐ **A duplicate / wrong case: never ask the user to cancel it — mark it (user 2026-11-12).** Set ALL name/plate fields on dsp_clmreg to `WRONG CASE`: `sleREGNO`, `sleCLMnm`, `sleTPnm`, `sleInm` = "WRONG CASE"; `sleTPREGNO` = "WRONGCASE" (Merimen refuses two identical plates with a space: "Insured & Claimant vehicle no. must be different"; it strips the space from sleREGNO anyway). Verify on the worklist row (*WRONGCASE / WRONG CASE / [WRONGCASE] / [WRONG CASE]).
- ⭐ **Spare Lonpac case used up (2026-11-29):** caseid 22322366 (the old WRONG CASE) now holds TAP9700, filled with `REUSE=TAP9700=22322366:9812654 node createpar2_sinar.mjs …` (opens that case's dsp_clmreg instead of a new one). No spare is left (and owner 2026-12-09: the website worker no longer stops for Lonpac, `insurer_lonpac` is gone; Lonpac = COID 34 in the insurer table, the duplicate-case check before the create is the guard): Lonpac claims are created normally. To fill any existing WRONG CASE again, use the same `REUSE=PLATE=cid:ext`. phase_a never creates a plate that is already in the worklist.

## Website worker: a plate already open in the worklist (2026-11-29)
Under the website worker (`MRM_WORKER=1`), the submit first records the plate's open worklist rows (`create_submitted_<PLATE>`). A run put back after the submit takes a worklist row as this case only when it is the ONE row new since then. Rows that were there before (an older claim on the car, another website case of the plate) are never taken over: the case is created as on the Mac. Two or more new rows are a STOP for a person. An open case of the plate that ANOTHER website case already made (the same claim uploaded twice) is also a STOP: createpar2 would click through Merimen's "already an active claim" and make a second case. This is checked every time the plate is about to be submitted, also after a submit of this batch that stopped before Next. Another website case of the same Merimen account that pressed Next for the plate with no known result holds the plate back too: its new worklist row is its case, and with no row yet the plate waits 3 days (a case without an adjuster may exist); a person checks Merimen, then removes that batch folder's `create_submitted_<PLATE>` to let this one be created. A case this batch made that does not show in the worklist (its Adjuster was not saved) is a STOP too: a person sets the Adjuster on the case in Merimen, then the case is run again.
- Website worker, 2026-11-30: (1) no retry inside the run. A form Merimen answered with a message (`MSG=[…]` not empty) made no case: the run stops with that message, its marks are removed, and the next run of the job submits afresh. `MSG=[]` and still on `dsp_clmreg` is a page still loading after Next: the case may be made, so the marks stay (the next run looks at the worklist first and never submits blind). MSG holds only texts that were not on the form before Next (the form's own hints are not an answer) and only when the page is a new document (the same document still showing = no answer yet, `MSG=[]`), and a submit that went through the duplicate-warning page (`DUPCONFIRM`) is never retried by itself. A plate the dry run could not fill (no FILL line) is not submitted. (2) Next is pressed only after `create_next_<PLATE>` was written; the dry line carries `v=next2`, and a `~/mrm-bot` copy without it stops Phase A before any submit (`FORCE=1 bash tools/mrm-bot/sync.sh install`). (3) Manager / Adjuster: a name typed with its "(HQ)"-style prefix must match with the prefix; a name without one matches any prefix, exactly as before.

## Same car already in Merimen (user 2026-12-16)
**The user's rule:** the car may already have a case. Compare the at-fault plate on THIS case's JPJ SEARCH with the earlier case's at-fault plate. **Same = a repeat: never create. Different = the same car hit by a different car: a new case, create it.**

Merimen does not stop a second case of the same car (its "already an active claim" warning shows only for an active claim within 1 day, and `createpar2_sinar.mjs` clicks through it), so this check comes before the create.

- The police report no. and the accident date only guard against a misread plate; they are not part of the user's rule. Same at-fault plate, or the same police report with no different at-fault car = repeat. A different, well-formed at-fault plate AND a different accident date = new accident. Anything unsure (a plate missing or misread, no at-fault car, a date missing, the same date or police report with a different or unknown earlier at-fault car) = compare by hand: re-read this case's JPJ SEARCH and police report and the earlier case's at-fault plate; same at-fault car = repeat, a different one = new accident, even on the same day. No at-fault car on either side: compare date, place and damage photos. Still unsure → ask the user.
- A new accident's case id is only the one that appears after its own create, never the earlier case's.
- On the Mac this is `tools/batch/dup_check.py` (verdicts REPEAT / NEW ACCIDENT / CHECK / WAIT from the earlier batches' report files) plus a phase_a STOP for an open case of the plate that was there before the create. Neither is in this repo yet (2026-12-18). The website worker's worklist check above does not judge this: an older open claim of the car is never taken over, and the case is created. Until it is ported, a person applies this rule when the same car is uploaded again.
