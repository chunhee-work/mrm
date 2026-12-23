import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { eventKind, eventTr, type Tr } from "./case-text";
import { notesTr } from "./case-notes";
import { DICTS, translate } from "./i18n";

const LANGS = ["en", "zh", "ms"] as const;
const say = (l: Tr) => translate("en", l.key, l.vars);

// [the script that prints it, its words there, the row as the worker writes it, what the person reads]
const M = "worker/autopilot_worker/", B = "tools/batch/", S = "tools/step2/", N = "tools/naming-desk/";
const ROWS: [string, string, string, string][] = [
  [M + "mac_phase.py", "more to check: look over the whole estimate in Merimen before submitting", "NOTE BNN6055: 7 more to check: look over the whole estimate in Merimen before submitting", "7 more: look over the whole estimate"],
  // photos
  [M + "mac_run.py", "the photos in Merimen could not be finished, check them before submitting", "NOTE BNN6055: the photos in Merimen could not be finished, check them before submitting", "Photos: not all are uploaded, named or in order"],
  [M + "mac_run.py", "the photo list in Merimen could not be checked, check the photos before submitting", "NOTE BNN6055: the photo list in Merimen could not be checked, check the photos before submitting", "Photos: Merimen's photo list could not be read"],
  [M + "mac_run.py", "photos are in Merimen, check the photos before submitting", "NOTE BNN6055: only 40 of 42 photos are in Merimen, check the photos before submitting", "Photos: only 40 of 42 are in Merimen"],
  [M + "mac_run.py", "(some are there twice), check the photos before submitting", "NOTE BNN6055: 44 photos in Merimen for 42 files (some are there twice), check the photos before submitting", "Photos: 44 in Merimen for 42 files, so some are there twice"],
  [M + "mac_run.py", "photos in Merimen differ from the naming page (name or order), check them before submitting", "NOTE BNN6055: 2 of 42 photos in Merimen differ from the naming page (name or order), check them before submitting", "Photos: 2 of 42 have another name or place than you gave"],
  [N + "naming.py", "NEEDS A NAME (banned)", "NOTE 1 final names: BNN6055 42 photos  NEEDS A NAME (banned): #2 General View, #7 STOP Sign", "Unusual photo names: #2 General View, #7 STOP Sign"],
  // documents
  [M + "mac_run.py", " PDF documents are in Merimen", "NOTE BNN6055: only 1 of 3 PDF documents are in Merimen (missing DOC, P.REPORT): check this in Merimen before submitting", "Documents: still missing in Merimen: DOC, P.REPORT"],
  [M + "mac_run.py", " PDF documents are in Merimen", "NOTE BNN6055: only 2 of 3 PDF documents are in Merimen: check this in Merimen before submitting", "Documents: only 2 of 3 are in Merimen"],
  [M + "mac_run.py", " PDF documents are in Merimen, this case has ", "NOTE BNN6055: 3 PDF documents are in Merimen, this case has 3: one may be there twice (missing INS): check this in Merimen before submitting", "Documents: still missing in Merimen: INS"],
  [M + "mac_run.py", " PDF documents are in Merimen, this case has ", "NOTE BNN6055: 4 PDF documents are in Merimen, this case has 3: one may be there twice: check this in Merimen before submitting", "Documents: 4 are in Merimen, this case has 3. One may be there twice"],
  [M + "mac_run.py", "Merimen's list of documents could not be read", "NOTE BNN6055: Merimen's list of documents could not be read: check this in Merimen before submitting", "Documents: Merimen's document list could not be read"],
  // the Adjuster Report and the car
  [M + "mac_run.py", "the Adjuster Report was not saved", "NOTE BNN6055: the Adjuster Report was not saved: check this in Merimen before submitting", "Adjuster Report: not saved"],
  [M + "mac_run.py", "(Merimen said: ", "NOTE BNN6055: the Adjuster Report was not saved (Merimen said: Please select Vehicle Colour): check this in Merimen before submitting", "Adjuster Report: not saved. Merimen said: Please select Vehicle Colour"],
  [M + "mac_run.py", "the Adjuster Report was saved without its Manager and Adjuster", "NOTE BNN6055: the Adjuster Report was saved without its Manager and Adjuster (their list did not load): check this in Merimen before submitting", "Adjuster Report: the Manager and Adjuster may not be set"],
  [M + "mac_run.py", "the check for empty Adjuster Report fields did not run", "NOTE BNN6055: the check for empty Adjuster Report fields did not run: check this in Merimen before submitting", "Adjuster Report: look for empty boxes"],
  [M + "mac_run.py", "Adjuster Report fields are still empty (", "NOTE BNN6055: Adjuster Report fields are still empty (Odometer (km), Colour): check this in Merimen before submitting", "Adjuster Report: still empty: Odometer (km), Colour"],
  ["tools/mrm-bot/reportpar.mjs", "REPORT FIELD GUESSED: ", "NOTE BNN6055 REPORT FIELD GUESSED: Body Type, Transmission (left empty, Merimen required it: the first option was picked, check in Merimen)", "Adjuster Report: not in the documents, so the first choice was picked: Body Type, Transmission"],
  [M + "mac_phase.py", "the car's colour could not be read from the photos", "NOTE BNN6055: the car's colour could not be read from the photos: check it in the Adjuster Report before submitting", "Adjuster Report: the car's colour could not be told from the photos"],
  [B + "phase_a.py", "MODEL NOT IN MERIMEN'S LIST: the RC says ", "NOTE BNN6055 MODEL NOT IN MERIMEN'S LIST: the RC says \"E.MAS 7\", the closest PROTON was used (Exora 1.6 (A) [2009-2023]): check the model in Merimen before submitting", "Car model: the RC says E.MAS 7. Merimen's list does not have it, so the closest was used: Exora 1.6 (A) [2009-2023]"],
  [B + "phase_a.py", "the car model is not certain: the RC says ", "NOTE BNN6055: the car model is not certain: the RC says \"TOYOTA / NEW VI0S 1.5G\", the closest was used (Vios 2019 To 2023 4 Dr Sal 1.5 G (A) [01/19-12/23]): check the model in Merimen before submitting", "Car model: not certain. The RC says TOYOTA / NEW VI0S 1.5G, the closest in Merimen's list was used: Vios 2019 To 2023 4 Dr Sal 1.5 G (A) [01/19-12/23]"],
  [B + "phase_a.py", " was entered as ", "NOTE BNN6055: the at-fault insurer 'LONPAC INS' was entered as Lonpac Insurance Bhd, a second check reads Liberty General Insurance: check it in Merimen before submitting", 'Please double-check the at-fault insurer "LONPAC INS": a second check reads it as Liberty General Insurance, our rules read Lonpac Insurance Bhd.'],
  [B + "phase_a.py", ", a second check reads ", "NOTE BNN6055: the client insurer 'TUNE' was entered as AIG Malaysia, a second check reads none of Merimen's insurers: check it in Merimen before submitting", 'Please double-check our client\'s insurer "TUNE": a second check reads it as none of Merimen\'s insurers, our rules read AIG Malaysia.'],
  [B + "phase_a.py", "Liberty branch for '", "NOTE BNN6055: the Liberty branch for 'JALAN AMPANG, KUALA LUMPUR' was entered as Johor, a second check reads Klang Valley: check it in Merimen before submitting", 'Please double-check the Liberty branch for "JALAN AMPANG, KUALA LUMPUR": a second check says Klang Valley, our rules say Johor.'],
  [M + "mac_run.py", "the discount and labour rates were not confirmed", "NOTE BNN6055: the discount and labour rates were not confirmed (Merimen shows PD=0 SP=0 L=30,30,30,30): check this in Merimen before submitting", "Part discount and labour rates: not confirmed"],
  [M + "mac_run.py", "the narratives (500-540) were not saved, Merimen showed no betterment", "NOTE BNN6055: the narratives (500-540) were not saved, Merimen showed no betterment: check this in Merimen before submitting", "Narratives 500 to 540: not confirmed"],
  [M + "mac_run.py", "the narratives (500-540) were not confirmed", "NOTE BNN6055: the narratives (500-540) were not confirmed: check this in Merimen before submitting", "Narratives 500 to 540: not confirmed"],
  // Select Parts, manual rows, estimate details
  [M + "mac_run.py", "a save on Select Parts was not confirmed twice", "NOTE BNN6055: a save on Select Parts was not confirmed twice (tried once more by itself), the worker went on: check the ticks, manual rows and estimate details in Merimen before submitting. Cause: BNN6055 STOP: x", "Parts and labour: not everything was confirmed. Look over the ticks, manual rows, misc and paint"],
  [M + "mac_run.py", "parts only the earlier photo names needed may still be on the estimate", "NOTE BNN6055: parts only the earlier photo names needed may still be on the estimate (no record of what was ticked for them): check the estimate before submitting", "Parts and labour: not everything was confirmed. Look over the ticks, manual rows, misc and paint"],
  [M + "mac_run.py", "Step 2 did not fully land in Merimen", "NOTE BNN6055: Step 2 did not fully land in Merimen (ticks, manual rows, PDC, misc or paint), the worker went on: check the estimate before submitting", "Parts and labour: not everything was confirmed. Look over the ticks, manual rows, misc and paint"],
  [M + "mac_run.py", "the estimate details (conditions, misc, paint)", "NOTE BNN6055: the estimate details (conditions, misc, paint) printed nothing (estfill)", "Estimate details: conditions, misc or paint may not be set"],
  [S + "apply_plan.py", "ESTIMATE DETAILS NOT SET", "NOTE BNN6055 ESTIMATE DETAILS NOT SET: PDC, misc", "Estimate details: conditions, misc or paint may not be set"],
  [S + "apply_plan.py", "NOT TAKEN OFF (", "NOTE BNN6055 NOT TAKEN OFF (only the earlier photo names needed it; left on the estimate, check before submitting): [\"Fender LH\", \"Lamp Assembly Front LH\"]", "Should be off, but still on the estimate: Fender LH, Lamp Assembly Front LH"],
  [S + "finish.py", "NOT DELETED after the automatic second delete", "NOTE BNN6055 NOT DELETED after the automatic second delete (left on the estimate, check before submitting): [\"Windscreen Front\"]", "Should be off, but still on the estimate: Windscreen Front"],
  [S + "side_guard.py", "(rows unreadable after the delete)", "NOTE BNN6055 NOT DELETED after the automatic second delete (left on the estimate, check before submitting): [\"Windscreen Front\", \"(rows unreadable after the delete)\"]", "Should be off, but still on the estimate: Windscreen Front"],
  [S + "apply_plan.py", "EMPTY PLAN: ", "NOTE BNN6055 EMPTY PLAN: the new plan has no part, what the earlier photo names put on the estimate is left there", "The new photo names need no part. What the earlier names put on the estimate is still there"],
  [S + "apply_plan.py", "AUTO MANUAL ROW NOT ADDED (no name in the catalogue file, left out)", "NOTE BNN6055 AUTO MANUAL ROW NOT ADDED (no name in the catalogue file, left out): [\"CP 20@99999ZZZ\"]", "Not on the estimate yet: 20@99999ZZZ"],
  [S + "apply_plan.py", "AUTO MANUAL ROW NOT ADDED (same name as another auto row of this case", "NOTE BNN6055 AUTO MANUAL ROW NOT ADDED (same name as another auto row of this case; the row is on the estimate once, check the qty / add the second part): [\"CP 11@2\"] -> [\"Bumper Clips\"]", "Not on the estimate yet: Bumper Clips"],
  [S + "apply_plan.py", "AUTO MANUAL ROWS (not kept on / not on Select Parts)", "NOTE BNN6055 AUTO MANUAL ROWS (not kept on / not on Select Parts): [\"CP 10@2\", \"CP 7@1\"] -> [\"Door Striker\", \"Radiator \\u00d8 40\"]", "Added as manual rows: Door Striker, Radiator Ø 40"],
  [S + "apply_plan.py", "THATCHAM LABOUR STILL TICKED (", "NOTE BNN6055 THATCHAM LABOUR STILL TICKED (untick off): [\"N Door Front LH\"]", "Labour lines Merimen added by itself: N Door Front LH"],
  [S + "tick_check.py", "MISC NOT TICKED (Merimen does not keep / list it, left out)", "NOTE BNN6055 MISC NOT TICKED (Merimen does not keep / list it, left out): [\"CM Rust Proof\", \"CM Wheel Alignment\"]", "Misc items not ticked: Rust Proof, Wheel Alignment"],
  ["tools/mrm-bot/estfill.mjs", "PAINT NOT SET (", "NOTE BNN6055 LOGGEDOUT VERIFY: PAINT NOT SET (not checked, the page did not load after Save)", "Paint details: not confirmed"],
  // prices
  ["tools/mrm-bot/estfill.mjs", "MISC PRICE NOT SET:", "NOTE BNN6055 MISC PRICE NOT SET: [\"Rust Proof 80.00\"]", "Prices to check: Rust Proof 80.00"],
  [S + "apply_plan.py", "MANUAL PRICE NOT SET:", "NOTE BNN6055 MANUAL PRICE NOT SET: [\"Bumper Clips 10.00 (page 0.00)\"]", "Prices to check: Bumper Clips 10.00 (page 0.00)"],
  [S + "finish.py", "CATALOGUE PRICES STILL OFF:", "NOTE BNN6055 CATALOGUE PRICES STILL OFF: [[3, 'Bonnet'], [5, 'Driver\\'s Door']]", "Prices to check: Bonnet, Driver's Door"],
  [S + "finish.py", "PRICES NOT WRITTEN ", "NOTE PRICES NOT WRITTEN BNN6055: fillprices.py failed (exit 1): check the N/A rows and the settled prices in Merimen", "Prices from Merimen's catalogue: not all confirmed"],
  [S + "finish.py", "CATALOGUE PRICES NOT CHECKED: ", "NOTE BNN6055 CATALOGUE PRICES NOT CHECKED: listprice.mjs gave no result (it may have saved part of it)", "Prices from Merimen's catalogue: not all confirmed"],
  [S + "manual_prices.py", "the manual row is not on the estimate: add it", "NOTE BNN6055: Door Striker: the manual row is not on the estimate: add it before submitting", "Not on the estimate yet: Door Striker"],
  [S + "manual_prices.py", "no price for this car", "NOTE BNN6055: Fog Lamp Cover LH: no price for this car (also Fog Lamp Cover RH), 45.00 on the estimate: check it before submitting", "Prices to check: Fog Lamp Cover LH 45.00"],
  [S + "manual_prices.py", "several catalogue rows have different prices", "NOTE BNN6055: Side Mirror LH: several catalogue rows have different prices, 1,250.00 on the estimate: check it before submitting", "Prices to check: Side Mirror LH 1,250.00"],
  [S + "manual_prices.py", "the catalogue rows could not be read", "NOTE BNN6055: Side Mirror LH: the catalogue rows could not be read, 0.00 on the estimate: type its price before submitting", "Prices to check: Side Mirror LH 0.00"],
  [S + "apply_plan.py", "no price from the plan (MANUAL_PRICES is off)", "NOTE BNN6055: Door Striker: no price from the plan (MANUAL_PRICES is off): type its price before submitting", "Prices to check: Door Striker"],
  [B + "fillprices.py", ": its copy row has ", "NOTE BNN6055: Wiper Cowl [All]: its copy row has 66.00, 40.00 on the estimate: check it before submitting", "Prices to check: Wiper Cowl [All] 40.00"],
  // quantities and comments
  [S + "apply_plan.py", "QTY NOT SET", "NOTE BNN6055 QTY NOT SET Bumper Clips (setqty did not run)", "Quantities to check: Bumper Clips"],
  [S + "finish.py", "quantity NOT SET ", "NOTE BNN6055 quantity NOT SET Bumper Clips#2", "Quantities to check: Bumper Clips#2"],
  [S + "apply_plan.py", "comment NOT SET", "NOTE BNN6055 APPLY comment NOT SET Rim (setcmt did not run)", "Comments to check: Rim"],
  [S + "finish.py", "comment NOT SET ", "NOTE BNN6055 comment NOT SET Door Hinge Front LH (not on the page after Save)", "Comments to check: Door Hinge Front LH"],
  [S + "side_guard.py", "not LH & RH: kept", "NOTE BNN6055 comment NOT SET Tailgate Hinge LH (it says 'left one (old)', not LH & RH: kept)", "Comments to check: Tailgate Hinge LH"],
  [S + "finish.py", "comment not checked ", "NOTE BNN6055 comment not checked Fender (LH) (the page did not load after Save)", "Comments to check: Fender (LH)"],
  [S + "finish.py", "comment not checked (the page did not load twice)", "NOTE BNN6055 comment not checked (the page did not load twice): pair and hinge comments not written, check before submitting", "Comments on LH/RH pairs and hinges: not confirmed"],
  [S + "hinge_cmt.py", "the door's side is unclear", "NOTE BNN6055: Door Hinge: the door's side is unclear: write Upper / Lower and the side in its comment before submitting", "Door hinge, Upper or Lower and the side not clear: Door Hinge"],
  // the last check of the estimate
  [M + "mac_run.py", "the final checks did not run (", "NOTE BNN6055: the final checks did not run (finish.py)", "The last check did not run: look over the whole estimate"],
  [M + "mac_run.py", "the final checks did not run (", "NOTE BNN6055: the final checks did not run (KeyError: 'Bonnet')", "The last check did not run: look over the whole estimate"],
  [M + "mac_run.py", "the photo-vs-estimate check did not run (finish.py)", "NOTE BNN6055: the photo-vs-estimate check did not run (finish.py)", "The last check did not run: look over the whole estimate"],
  [M + "mac_run.py", "the final checks were switched off (FINISH=0)", "NOTE BNN6055: the final checks were switched off (FINISH=0): check the estimate before submitting", "The last check did not run: look over the whole estimate"],
  [B + "checkall.py", "ROWS NOT READ (", "NOTE BNN6055: final check: ROWS NOT READ (rows.mjs gave no rows after 3 tries; nothing below was checked)", "The last check did not run: look over the whole estimate"],
  [B + "checkall.py", "SELECT PARTS NOT READ (", "NOTE BNN6055: final check: SELECT PARTS NOT READ (the page did not load): misc checks skipped", "The last check did not run: look over the whole estimate"],
  [B + "checkall.py", "EMPTY COND ", "NOTE BNN6055: final check: EMPTY COND NOT READ (the page did not load)", "The last check did not run: look over the whole estimate"],
  [B + "checkall.py", "EMPTY COND ", "NOTE BNN6055: final check: EMPTY COND [\"Bonnet\", \"Fender LH\"]", "Condition not chosen: Bonnet, Fender LH"],
  [B + "checkall.py", "COMMENTS NOT READ (", "NOTE BNN6055: final check: COMMENTS NOT READ (the page did not load): comment checks skipped", "Comments on LH/RH pairs and hinges: not confirmed"],
  [B + "checkall.py", "NO PRICE ", "NOTE BNN6055: final check: NO PRICE Bonnet, Fender LH", "Prices to check: Bonnet, Fender LH"],
  [B + "checkall.py", "QTY2 NO CMT ", "NOTE BNN6055: final check: QTY2 NO CMT Headlamp Assembly", "Comments to check: Headlamp Assembly"],
  [B + "checkall.py", "COPY NO CMT ", "NOTE BNN6055: final check: COPY NO CMT Door Striker x2 comments ['', 'Rear LH'] (each copy its own, e.g. Front LH / Rear LH)", "Comments to check: Door Striker"],
  [B + "checkall.py", "CMT NOT NEEDED ", "NOTE BNN6055: final check: CMT NOT NEEDED Fender LH (['LH'])", "Comments to check: Fender LH"],
  [B + "checkall.py", "HINGE NO CMT ", "NOTE BNN6055: final check: HINGE NO CMT Door Front Hinge LH (needs Upper LH & Lower LH etc.)", "Door hinge, Upper or Lower and the side not clear: Door Front Hinge LH"],
  [B + "checkall.py", " BUMPER BRACKET (bumper selected", "NOTE BNN6055: final check: NO FRONT BUMPER BRACKET (bumper selected, no Front bracket/retainer)", "Not on the estimate yet: Front Bumper Bracket"],
  [B + "checkall.py", " BUMPER BRACKET (bumper selected", "NOTE BNN6055: final check: NO REAR BUMPER BRACKET (bumper selected, no Rear bracket/retainer)", "Not on the estimate yet: Rear Bumper Bracket"],
  [B + "checkall.py", "COWL CLIPS missing (", "NOTE BNN6055: final check: COWL CLIPS missing (Cowl Panel Grille selected, no Cowl Grille Clips row)", "Not on the estimate yet: Cowl Grille Clips"],
  [B + "checkall.py", "CHASSIS SET missing ", "NOTE BNN6055: final check: CHASSIS SET missing ['Chassis Member Front End Plate LH']", "Not on the estimate yet: Chassis Member Front End Plate LH"],
  [B + "checkall.py", "DUP ROW ", "NOTE BNN6055: final check: DUP ROW Grille x2 at 90.00 (node dedup_rows.mjs <cid> <ext> <session file> \"Grille\")", "On the estimate twice: Grille"],
  [B + "checkall.py", "(must be 15)", "NOTE BNN6055: final check: CLIPS QTY Bumper Clips qty 10 (must be 15)", "Quantities to check: Bumper Clips = 15"],
  [B + "checkall.py", "(must be 9)", "NOTE BNN6055: final check: CLIPS QTY Cowl Grille Clips qty 4 (must be 9)", "Quantities to check: Cowl Grille Clips = 9"],
  [B + "checkall.py", "(must be 2 + Rear LH & Rear RH)", "NOTE BNN6055: final check: HINGE Tailgate Hinge qty 1 (must be 2 + Rear LH & Rear RH)", "Quantities to check: Tailgate Hinge = 2"],
  [B + "checkall.py", "AIRCON MISC without Radiator/Condenser: ", "NOTE BNN6055: final check: AIRCON MISC without Radiator/Condenser: ['Air-cond Gas R134a']", "Should be off, but still on the estimate: Air-cond Gas R134a"],
  [B + "checkall.py", "DOOR? ", "NOTE BNN6055: final check: DOOR? Door Assembly Rear LH has no photo (Thatcham add? delete it in Merimen, or add a photo of it)", "On the estimate, but no photo shows it: Door Assembly Rear LH"],
  [B + "checkall.py", "WINDSCREEN? ", "NOTE BNN6055: final check: WINDSCREEN? Windscreen Front has no photo (Thatcham add? delete it in Merimen, or add a photo of it)", "On the estimate, but no photo shows it: Windscreen Front"],
  [B + "checkall.py", "LAMP? ", "NOTE BNN6055: final check: LAMP? Lamp Assembly Rear LH has no photo (Thatcham add? delete it in Merimen, or add a photo of it)", "On the estimate, but no photo shows it: Lamp Assembly Rear LH"],
  [B + "checkall.py", "  < 6000 !", "NOTE BNN6055: final check: TOTAL RM5,120.50  < 6000 !", "The total is only RM5,120.50: look for parts that are missing"],
  [B + "checkall.py", "TOTAL RM", "NOTE BNN6055: final check: TOTAL RM?  < 6000 !", "The last check did not run: look over the whole estimate"],
  [N + "sync_check.py", "has a photo but no estimate row", "NOTE BNN6055: ADD?    'Fog Lamp Front LH' has a photo but no estimate row", "Not on the estimate yet: Fog Lamp Front LH"],
  [N + "sync_check.py", "no photo any more, still selected", "NOTE BNN6055: final check: REMOVE? 'BONNET' no photo any more, still selected: ['Bonnet', 'Bonnet Hinge']", "On the estimate, but no photo shows it: Bonnet, Bonnet Hinge"],
];
// what a second look at the documents reads another way: rows without the tag, of the website (steps second_check, jev_check) and of the worker (jev_check)
const W = "web/src/lib/", ASK = "Please check ${f.label}: first read ${JSON.stringify(a)}, check read ${JSON.stringify(b)} (${where})";
const READS: [string, string, string, string][] = [
  [W + "second-check.ts", ASK, `Please check at-fault plate: first read "DCD4004", check read "DCD4O04" (police result)`, `At-fault plate: we used "DCD4004", a second look reads "DCD4O04" (police result)`],
  [W + "second-check.ts", ASK, String.raw`Please check claim type (collType): first read "KFK", check read "\"OD\", KFK" (our policy)`, `Claim type: we used "KFK", a second look reads ""OD", KFK" (our policy)`],
  [W + "second-check.ts", ASK, `Please check claimant phone: first read "", check read "0123456789" (police report)`, `Claimant phone: not found at first, a second look reads "0123456789" (police report)`],
  [W + "second-check.ts", ", the check read was unsure of it: please look", "JPJ log book no. was empty in the first read; filled from the check read (RC), the check read was unsure of it: please look", "JPJ log book no.: hard to read (RC), check it"],
  [W + "jev-checks.ts", 'insurer "${t.text}": Jev says ', `Jev check: at-fault insurer "LONPAC INS": Jev says Liberty General Insurance, our rules say Lonpac Insurance Bhd`, `Please double-check the at-fault insurer "LONPAC INS": a second check reads it as Liberty General Insurance, our rules read Lonpac Insurance Bhd.`],
  [W + "jev-checks.ts", 'Liberty branch for "${place}": Jev says ', `Jev check: Liberty branch for "JALAN AMPANG": Jev says Klang Valley, our rules say Johor`, `Please double-check the Liberty branch for "JALAN AMPANG": a second check says Klang Valley, our rules say Johor.`],
  [M + "jev_pages.py", "Jev check: no {DOC_WORDS[doc]} page found in the files", "Jev check: no RC page found in the files", "A second check found no RC (JPJ ownership certificate) page in the files. Please check the files."],
  [M + "jev_pages.py", "not seen on the RC card by Jev", `Jev check: RC cc "1,496" not seen on the RC card by Jev`, `Please double-check the engine capacity (cc) on the RC: a second check does not see "1,496" there.`],
];
// not notes: lines of the timeline that only the closed case page repeats
const LINES: [string, string, string, string][] = [
  [S + "tick_check.py", "LABOUR NOT TICKED (Merimen took it off, check)", "BNN6055 LABOUR NOT TICKED (Merimen took it off, check): [\"N Front Pillar Outer RH\"]", "Labour lines Merimen did not keep: N Front Pillar Outer RH"],
  [S + "tick_check.py", "planned but not on the page: ", "BNN6055 planned but not on the page: [\"N Bonnet\"]", "Labour lines Merimen did not keep: N Bonnet"],
  [M + "mac_run.py", "Step 2 plan to check: ", "Step 2 plan to check: price Grille Clips 3 rows", "Parts plan: price Grille Clips 3 rows"],
  [M + "mac_run.py", " more doubts", "Step 2 plan to check: 5 more doubts", "5 more: look over the whole estimate"],
  [M + "report_spec.py", " (from the photo, Jev ", "Guessed: colour White (from the photo, Jev 83% sure)", "Not in the documents, worked out by us: colour White (from the photo, 83% sure)"],
  [M + "report_spec.py", "(no reading from the dashboard photo: check it)", "Guessed: odometer 0 (no reading from the dashboard photo: check it)", "Not in the documents, worked out by us: odometer 0 (no reading from the dashboard photo)"],
  [M + "mac_phase.py", " more, in the case data", "Guessed: 5 more, in the case data", "Not in the documents, worked out by us: …"],
];

test("every note of the worker is one short line in plain words, and the script still prints those words", () => {
  const src = new Map<string, string>();
  const read = (f: string) => src.get(f) ?? (src.set(f, readFileSync(new URL(`../../../${f}`, import.meta.url), "utf8")), src.get(f)!);
  for (const [file, words, row, want] of [...ROWS, ...READS, ...LINES]) {
    assert.ok(read(file).includes(words), `${file} no longer prints: ${words}`);
    const lines = notesTr([row]);
    assert.deepEqual(lines.map(say), [want], row);
    assert.notEqual(lines[0].key, "note.other", row);
    for (const l of LANGS) assert.ok((DICTS[l] as Record<string, string>)[lines[0].key], `${l} ${lines[0].key}`);
  }
  // no text is left without a rule
  const used = new Set([...ROWS, ...READS, ...LINES].map(([, , row]) => notesTr([row])[0].key).concat("note.other"));
  assert.deepEqual(Object.keys(DICTS.en).filter((k) => k.startsWith("note.") && !used.has(k)), []);
});

test("the timeline says a note in the same words, whole, as a plain note", () => {
  for (const [, , row, want] of [...ROWS, ...READS, ...LINES]) {
    const { key, vars, sub, raw } = eventTr(row);
    assert.equal(translate("en", key, vars), want, row);
    assert.ok(!raw && !sub?.length && eventKind(row) === "note", row);
  }
});

test("the same thing said about several parts is one line with all their names; other rows are left out", () => {
  const rows = [
    "== 9 finish",
    "NOTE BNN6055: final check: NO PRICE Bonnet, Fender LH",
    "NOTE BNN6055: Side Mirror LH: the catalogue rows could not be read, 0.00 on the estimate: type its price before submitting",
    "NOTE BNN6055: final check: NO PRICE Bonnet",
    "NOTE BNN6055: ADD?    'Fog Lamp Front LH' has a photo but no estimate row",
    "NOTE BNN6055: final check: ADD?    'Fog Lamp Front LH' has a photo but no estimate row",
    "NOTE BNN6055: the final checks did not run (finish.py)",
    "NOTE BNN6055: the photo-vs-estimate check did not run (finish.py)",
    "BNN6055 kept the N/R already ticked: [\"N Bonnet\"]",
    "Ready to submit in Merimen by hand (Phase B done by the batch scripts). 7 to check in Merimen before submitting, one line each.",
  ];
  assert.deepEqual(notesTr(rows).map(say), [
    "Prices to check: Bonnet, Fender LH, Side Mirror LH 0.00",
    "Not on the estimate yet: Fog Lamp Front LH",
    "The last check did not run: look over the whole estimate",
  ]);
  assert.deepEqual(notesTr([]), []);
  // the second look at the insurers is done by the website and by the worker: one line for one insurer, the first one given
  assert.deepEqual(notesTr([
    "NOTE BNN6055: the at-fault insurer 'LONPAC INS' was entered as Lonpac Insurance Bhd, a second check reads Liberty General Insurance: check it in Merimen before submitting",
    `Jev check: at-fault insurer "LONPAC INS": Jev says AIG Malaysia, our rules say Lonpac Insurance Bhd`,
    `Jev check: client insurer "TUNE": Jev says -, our rules say AIG Malaysia`,
  ]), [
    { key: "ev.jevAt", vars: { text: "LONPAC INS", mine: "Lonpac Insurance Bhd", jev: "Liberty General Insurance" } },
    { key: "ev.jevCli", vars: { text: "TUNE", mine: "AIG Malaysia", jev: "-" } },
  ]);
});

test("a row cut at 400 characters ends with …, and a sentence nobody mapped is shown as it is, without the tag and the plate", () => {
  const long = `NOTE BNN6055 AUTO MANUAL ROWS (not kept on / not on Select Parts): ["CP 1@1"] -> ["Door Striker", "Bumper Cli`;
  assert.deepEqual(notesTr([long]).map(say), ["Added as manual rows: Door Striker, …"]);
  assert.deepEqual(notesTr([`NOTE BNN6055 MISC NOT TICKED (Merimen does not keep / list it, left out): ["CM Rust`]).map(say), ["Misc items not ticked: …"]);
  assert.deepEqual(notesTr(["NOTE BNN6055 something new to look at"]), [{ key: "note.other", vars: { text: "something new to look at" } }]);
  assert.deepEqual(notesTr(["NOTE PRICES ARE NEW TODAY"]).map(say), ["PRICES ARE NEW TODAY"]);   // no plate behind the tag: every word stays
  assert.equal(say(notesTr([`NOTE BNN6055: ${"y".repeat(390)}`])[0]).length, 200);
});
