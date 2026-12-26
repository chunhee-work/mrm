# 04 · Adjuster Report (dsp_estmain, step 4)

Side mapping: INSURED / Insured Driver = the AT-FAULT party; CLAIMANT = OUR client. [merimen-adjuster-report-fields]

## Script path (current)
- Automatic: `phase_a.py` (lane 1) builds the report JSON (`build_report.py`) and runs `reportpar.mjs` (dry, then `save`); by hand only when it stops. [merimen-batch-workflow]
- By hand: build the report JSON (template `~/mrm-bot/report_mdp.json`; `build_report.py` helps). [merimen-batch-workflow]
- Keys reportpar reads: `cid`, `extid`, `adjFile`, `inspectAt`, `reserve`, `police`, `policeDate`, `policeTimeBand`, `policeStation`, `damType`, `collType`, `lossDescCat`, `lossSelect`, `impact`, `accPlace`, `lossState`, `lossCity`, `lossPostcode`, `TL`, `isCompanyInsured`, `insured{name,nric,idType,dob,gender,addr,state,city,postcode,phone}`, `insDriver{…+exp}`, `claimant{name,nric,dob,gender,addr,state,city,postcode,phone,isCompany}`, `clmDriver{name,nric,idType,dob,gender,exp}`, `veh{eng,jpjLogbook,jpjReg,manYear,cc,colour,odo,body}`. [merimen-batch-workflow]
- Run `node reportpar.mjs <PLATE[,PLATE…]> session_base.txt <json>` (dry), then again with `save` → must end `dsp_selection ✅`. `MGR`/`ADJ` env default to the fixed Manager/Adjuster. [merimen-batch-workflow]
- reportpar sets Assignment + Inspection date = TODAY (real date, Asia/Kuala_Lumpur). [merimen-batch-workflow]
- Optional `collType` (e.g. "Motor Cycle") and `lossDescCat` (e.g. "Collision- Head to Side"). [merimen-batch-workflow]
- After every save, run the pink-box check (below) and fix whatever it returns. [merimen-pink-required-fields]

## Save rules
- Fill EVERY required field before "Save & Adjust Estimates": validation is sequential and a failed save reloads and WIPES the form → re-fill everything, not just the flagged field. [merimen-adjuster-report-fields] [merimen-session-timeout-workflow]
- Set postcodes AFTER cities (a city change clears the postcode): states → cities → postcodes → save. [merimen-az-progress]
- Save & Adjust Estimates = `SaveReport(1)` → dsp_selection. [merimen-az-progress]
- Any alert modal → OK. [merimen-adjuster-report-fields]

## Pink (required) boxes
- Find them: inputs/selects/textareas whose computed background is `rgb(242, 204, 204)` and value empty → fix all. [merimen-pink-required-fields]
- `sleINSPECT` Inspection/Investigation Date = today. [merimen-pink-required-fields]
- `sleNUM_REPDAYS` Est. Duration of Repair = 25. [merimen-pink-required-fields]
- `ddlbLocClaim` Acc/Loss Location Type = City Road (select by text). [merimen-pink-required-fields]
- Occupation: set dropdown `ddlbIOCC`/`ddlbDOCC`/`ddlbCLMOCC` (+ `ddlbCMDOCC`) by TEXT AND the text box `sleIOCC`/`sleDOCC`/`sleCLMOCC` = "OTHERS" in the SAME submit (dropdown alone still fails "Insured Occupation should be specified"). Most insurers: "Unemployed" (350); Etiqa General Takaful: "Others" (800); some forms "430=Others: -". After a good save the text boxes read back empty but not pink = fine. [merimen-pink-required-fields] [merimen-session-timeout-workflow] [merimen-adjuster-report-fields] Both \"Unemployed\" and \"Others\" are fine, so use whichever option this insurer's dropdown has (user 2026-10-20).
- ⭐ **Takaful Malaysia (72), cause of loss (CDS7190, 2026-12-26):** Damage Type "THIRD PARTY CLAIM COLLISION" offers only "TPPD - Chain Collision". A normal two-car crash = "THIRD PARTY PROPERTY DAMAGE" + "Motor Collision"; the chain option only for a real chain collision (3+ cars). Then the Description is a list too ("our vehicle" = the at-fault car): rear crash = "Rear collision by our vehicle" (automatic); every other crash: put the fitting phrase in `lossSelect` ("Cutting across", "Switching lane", "Exit junction", "Encroachment", "Traffic light collision", "Lost control", "Grazing", "Obstruction", "Against traffic flow", all "by our vehicle"; "Conflicting version"), else phase_a says CHECK BY HAND. `reportpar.mjs` does this itself; `pinkchk.mjs` prints the saved cause as `loss` on every case: read it. `LOSS_OPTS=1 node pinkchk.mjs <ids>` lists what an insurer offers (never saves).
- ⭐ **Each insurer has its own words for the cause of loss and the collision type (2026-12-26):** Etiqa Takaful "Head to Rear Collision" / "Head to Side Collision" / "Head On Collision" (not "Collision- Head to Rear"); a lorry = "Commercial Vehicle" or, where the list lacks it (Generali, Etiqa), "Lorry". `reportpar.mjs` knows both and prints `CHECK BY HAND` for anything the list lacks. Before this the red-box filler took the FIRST line: QCL288, BPL9459, CBL3758 were saved as "Accdt @ Traffic Light Junction", TAV9292 as "Private Vehicle". Lists: `lossopts.mjs`; correct a saved report: `setloss.mjs` (only these boxes).
- ⭐ **Odometer and workshop are filled BEFORE Phase A** (b22b 2026-12-26: two reports were never saved, "Odometer Reading should be specified"): the readers often leave them empty; read the photo "Odometer Reading" yourself (0 = unreadable). `phase_a.py` stops before it creates anything and names the empty boxes.
- Option values differ per insurer: always select by option TEXT, never a remembered numeric value (e.g. Head to Side = 18 most, 20019 Etiqa Takaful). [merimen-pink-required-fields]
- Naming a separate claimant-driver makes the whole CMD block required: `ddlbCMDMARITAL`, `sleCMDAddr1`, `ddlbCMDState`, `ddlbCMDCity`, `sleCMDPostCode`, `ddlbCMDOCC`, `sleCMDDRVEXP` (fill like the insured-driver block). [merimen-pink-required-fields]
- `sleTINTBRAND` (Tint Film Model) and `mleDATEALTERREASON` can never be saved from the client → they stay pink; flag, don't retry. [merimen-pink-required-fields]

## Header (Adjuster's Claim Reference)
- `sleFILENO` Adj File Ref No (from JSON `adjFile`); `sleASGMT` Assignment Date = today; `sleINSPECT` = today; 2nd/3rd inspection blank. [merimen-adjuster-report-fields] [merimen-batch-workflow]
- `mleINSPECTAT` Inspected At = workshop name + address — never leave empty. [merimen-adjuster-report-fields]
- **Name AND town, never the name alone (owner 2026-11-29, DCD4004 had only "Bengkel Kereta Sinar Gemilang (HQ)"):** e.g. "Bengkel Kereta Sinar Gemilang, Kemaman". Worker: the create step keeps the Lookup row it picked ("Motor Repairer - <name> - <town>") as a `workshop_place` timeline row; the report uses it. Without it (owner 2026-11-30, NCH5773 had only "Bengkel Kereta Sinar Gemilang" again: the Mac batch scripts make the case and keep no Lookup row): the town of the workshops in playbook 02 "Workshop" (`report_spec.KNOWN_TOWNS`: Sinar Gemilang → Kemaman, Extreme Auto Car Care → Kuantan, Lee Kean Hin → George Town, Vp Airbresh → Kuala Lumpur; add a new workshop there too). Only a workshop not in that table gets the name without "(HQ)" and "check by hand: Inspected At". `report_spec.inspect_at_of`.
- `sleRESERVE` Recmd'ed Reserve = 10,000.00. [merimen-adjuster-report-fields]
- Manager/Adjuster as in 02; Clerical blank. [merimen-adjuster-report-fields]

## Claim loss / police
- Police fields come from OUR client's police report: `slePoliceRef` with NO spaces (e.g. `TRAFIKKUANTAN/008375/26`), `slePOLICERPTDT` date, `slePOLICERPTTM` time band. [merimen-adjuster-report-fields]
- Police Station `vaCDPOLICESTATION`: Claude chooses it (user 2026-10-20): Claude fills it via the "Browse..." popup (real gesture): click the STATE, then the station matching the town in the report no. (e.g. TRAFIKPEKAN → "BP Pekan"); that sets station name AND PIAM IPD Code together. [merimen-adjuster-report-fields] [macos-native-dialog-automation] [merimen-az-progress]
- If the popup can't be opened, type a placeholder "IPD <town>" so the save isn't blocked (Liberty hard-blocks an empty station) and flag it. [merimen-adjuster-report-fields]
- PIAM IPD Code `slePOLICEDCODE`: Claude chooses it via the Browse popup (user 2026-10-20); can't be typed (opaque codes PHG01…, TRG01…): set via the Browse popup or leave it and flag. [merimen-pink-required-fields]
- ⭐ **2026-12-26 (b21): the IPD code is looked up, never the first of the list.** `reportpar.mjs` took the first option, so every report said BRU01 (Brunei). Now `tools/mrm-bot/ipd_code.py` + `ipd_codes.json` (the whole list behind the Browse button, 163 districts) give the code of the station: TRAFIK SETIU = TRG07, KUALA TERENGGANU = TRG05, HULU TERENGGANU = TRG03, KEMAMAN = TRG04. Station not in the list (or guessed from the town) → left blank + the note `REPORT FIELD GUESSED: slePOLICEDCODE`, no stop. Phase A prints `ipd` / `ipdName` of every case: read it.
- `ddlbFault` Party At Fault = Third Party. [merimen-adjuster-report-fields]
- `ddlbDAMTYPE` = Collision; `ddlbLossDesc` list fills only after the damage type changes. [merimen-pink-required-fields]
- `ddlbCollType` Collision With = Private Vehicle ("Motor Cycle" when the TP is a motorcycle). [merimen-adjuster-report-fields] [merimen-batch-workflow]
- `ddlbLossDesc` Circumstances — ONLY these 3, decided by where OUR car was hit (read the photos): front → "Collision- Head on collision"; rear → "Collision- Head to Rear" ("(Insured Hit TP)" variant; "(TP Hit Insured)" only if our client hit their rear); side incl. front-corner/side-swipe → "Collision- Head to Side". Never Chain Collision / parked / turning / change lane. [merimen-adjuster-report-fields]
  - Worker (plan #178, owner 2026-11-29: never a stop): the police report's impact words first; else the photo names (a clear winner); a tie → the direction of the first damage photo in the naming-desk order; no photo name shows a direction → side. A guess is said in the report line (`impact … (photo names tie; the first damage photo)`). `report_spec.resolve_impact`, also used by narrative 500.
- Then click "Add Below" (`AddLD`) to fill `mleLossDesc`; don't type it (clear it first if pre-filled). reportpar's fallback text: "COLLISION- HEAD TO REAR/ON/SIDE (INSURED HIT TP)". [merimen-adjuster-report-fields] [merimen-az-progress]
- Acc place `sleAccPlace`, state `ddlbLossState`, city `ddlbLOSSCITY`, postcode `sleAPcode`; GPS blank. [merimen-adjuster-report-fields]
- ⭐ State names are Merimen's SHORT names (owner 2026-12-09, batch 13 against the data really used): Terengganu, Kedah, Perlis, Pahang, Kelantan, Johor, Perak, Selangor, Negeri Sembilan, Melaka, Kuala Lumpur (formats.json: Merimen's state is "Kuala Lumpur"); never "Terengganu Darul Iman". The code drops the "Darul …" tail after the read (`state_name`, web `case-fixes.ts`), the model is not trusted with it; the postcode key matches short and long names. Penang = "Pulau Pinang (Island)" vs "Pulau Pinang (Mainland)"; city "George Town" (not Georgetown). [merimen-session-timeout-workflow]
- **No city in the bundle → never stop (owner 2026-11-28, DCD4004):** take the town the address names, else the postcode's town (21300 → Kuala Terengganu), else the state's main town; say the guessed city in the "check by hand" line. Worker: `my_postcode.guess_city`.
- **No postcode (accident or a person) → the town's main postcode (owner 2026-11-28, DCD4004 Dungun → 23000):** Merimen refuses an empty `sleAPcode`. Said in the "check by hand" line. Worker: `my_postcode.postcode_for`.
- **RC body type only says MOTOKAR (car) → labour type from the model (owner 2026-11-28, DCD4004):** Myvi/Axia… = 5 DR HATCH, Saga/Bezza… = 4 DR|SALOON, Alza/Exora… = MPV; an unknown model = 4 DR|SALOON. Say it in the "check by hand" line. Worker: `report_spec.labour_from_model`.

## Every party (Insured, Insured Driver, Claimant, Claimant Driver)
- Name + NRIC + DOB + Gender (EXACT match: "Male" substring-hits "Female") + Address1 + State → City → Postcode. [merimen-adjuster-report-fields] [merimen-az-progress]
- INSURED Address 1 is required (`sleIAddr1` + state/city/postcode): use the at-fault party's address (same as insured driver). [merimen-adjuster-report-fields]
- **Insured AND Insured Driver = the address in the at-fault DRIVER's police report, never the policy address (owner 2026-11-29, DCD4004: Cyberjaya from the policy was wrong; the police report said LOT 20673K TAMAN PERMINT PERDANA KG BATIN SEBERANG TAKIR, 21300 Kuala Terengganu, Terengganu).** The policy address only fills what that police report lacks, for both of them, street and town chosen apart: no street → the policy street (the report's town stays); no town (state + city) → the policy town, never one from another state; each fill is said on the case (check it). Worker: `report_spec.address_set`, Mac: `build_report.py` (`driverAddr…` keys); `report_spec.build_report`; reader: `at_fault.driver` = their own police report.
- Marital = Unknown (`ddlbIMARITAL`, `ddlbDMARITAL`, `ddlbCLMMARITAL`, claimant-driver). [merimen-adjuster-report-fields]
- Mobile phone for every party, from the police reports: prefix + number (`sleIPhone1pref`/`sleIPhone1`, `sleDPhone1pref`/`sleDPhone1`, `sleCLMPhone1pref`/`sleCLMPhone1`, `sleCMDPhone1pref`); claimant phone as fallback. [merimen-adjuster-report-fields] [merimen-az-progress]
- Phone prefix values differ ("012" vs "6012-" on Allianz) → match by text with `^6?0?<digits without leading 0>-?$`. [merimen-pink-required-fields] [merimen-session-timeout-workflow]
- TIN = "NA" (`sleITIN`, `sleCLMTIN`, `sleDTIN`, `sleCMDTIN` where present). [merimen-adjuster-report-fields]
- SST Registered? = No (`sleISSTRegOpt` / `sleCLMSSTRegOpt`: 1 = Yes, 2 = No). [merimen-adjuster-report-fields] [merimen-session-timeout-workflow]
- E-mail = NOEMAIL; Nationality = Malaysia. [merimen-adjuster-report-fields]
- Fields vary per insurer form: fill whatever the form shows. [merimen-adjuster-report-fields]

## Insured Driver (at-fault driver)
- From the at-fault police report. Driving Experience `sleCDDRVEXP` = age − 18 (full years of age on the ACCIDENT date, owner 2026-12-09). Provisional Licence = No. Relationship `sleDRelation` = Others. [merimen-adjuster-report-fields] [merimen-az-progress]

## Claimant + Claimant Driver (our client)
- Claimant Address `sleCLMAddr1` = the "Alamat" on the RC page; then state → city → postcode. [merimen-adjuster-report-fields]
- Do NOT tick `COPYCLAIMANT` ("same as claimant"); key the driver manually: `sleCMDnm`, `sleCMDID1`, `sleCMDEMAIL` = NOEMAIL; driver experience `sleCMDDRVEXP` = age − 18 where the form has it. [merimen-adjuster-report-fields]
- Company claimant/insured → `claimant.isCompany` / `isCompanyInsured` in the report JSON. [merimen-batch-workflow]

## Vehicle (our client's car)
- From the RC: `sleENGNO`, `sleCHANO`, `sleJPJNO` (JPJ Log Book No, top-right of cert; '-' if none), `sleJPJREG` (JPJ Reg Date), `sleVHMANYEAR`, `sleVehCC`. [merimen-adjuster-report-fields] [merimen-az-progress]
- JPJ Reg Date drives the betterment: use the real reg date from the RC (a `01/01/<year>` placeholder gives a wrong age, e.g. BGF2916). [merimen-az-progress]
- Assembly Type from Status Asal (see 01); Vehicle Class = Private/Company Vehicle; Fuel = Petrol. [merimen-adjuster-report-fields] [merimen-az-progress]
- Colour `ddlbCOLORID` = what the photo shows. [merimen-missing-photo-data-rules]
- Worker (owner 2026-11-27): Jev reads the colour from ONE overview photo of the case. Plan #178 (owner 2026-11-29): Jev's top answer is used at any confidence and the report line says how sure Jev was (`colour Silver (from the photo, Jev 42% sure)`); only no answer at all (Jev down, no photo) makes the report step try again.
- Odometer `sleODO` from the photo named "Odometer Reading" (see the next line); unreadable → 0; units km. [merimen-missing-photo-data-rules] [merimen-az-progress]
- **0 ONLY when the photo is really unreadable (owner 2026-11-29, DCD4004 was 0 while the photo read 169,199 km).** Worker: Jev reads the total (ODO, not TRIP) digit by digit from the photo named "Odometer Reading" (playbook 03's name for it; "Dashboard" / "Meter" are damaged-part names and are never read), then confirms the whole number once; only a confirmed reading is used, else 0 + "check by hand: odometer". `jev_colour.read_odometer`.
- **Owner 2026-11-30 (NCH5773 was 0 again; photo #6 read 234,326 km):** when Jev is not sure, the worker has Claude read the same "Odometer Reading" photo once more (`mac_phase._odo_by_claude`: Read tool only, digits only, "0" when it cannot be read for sure). Only when both give nothing is it 0 + "check by hand: odometer".
- Road Tax expiry `sleRoadTax` from the road-tax disc photo. [merimen-adjuster-report-fields]
- `cbxFLAGS` (Air Cond / Wing Mirror / Clock / Radio / Seat Belts / Lamps) ticked. [merimen-adjuster-report-fields]

## Condition + tyres (fixed)
- General Condition Good; Driveable Yes; Condition of Damage Moderate; Pre-accident Damage No. [merimen-adjuster-report-fields]
- `sleSTEERCON`/`sleFOOTCON`/`sleHANDCON`/`sleFSUSP`/`sleRSUSP` = "Serviceable"; `slePAINTCON` = "Good". [merimen-adjuster-report-fields]
- Tyres: type Michelin ×4 (exact option); size 175/65 R17 front + rear; treads 6.00 ×4; spare 8.00. [merimen-adjuster-report-fields]
- Court Details No; TP Solicitor blank; HP block blank. [merimen-adjuster-report-fields]

## Information for calculating estimates
- `cbxTL` Total Loss = **Yes when the folder/file says TOTAL LOSS / TOTALOST**, otherwise No (user 2026-10-20). JSON `TL`; narrpar adds narrative 550.
- Labour Calculations `ddlbLABTYPE` (required): click the `rbLABTYPE` radio first (the list is empty until then), then pick the THATCHAM type matching the body (5-door → "…5 DR HATCH", 4-door → "…4 DR"/SALOON, MPV → MPV option). [merimen-adjuster-report-fields] [merimen-session-timeout-workflow]
  - Checked 2026-12-09 (`node labtypeopts.mjs <ids file>`, read-only, 6 b14 cases): after `rbLABTYPE` the list holds exactly ONE option, set by the vehicle model chosen at create (`THATCHAM 2 MEDIUM 5 DR HATCH`, `THATCHAM 2 MEDIUM MPV`, `PROTON SAGA 2016 ON 4 DOOR SAL 1.3 Premium`). So the value sent (model word or body pattern) only matters when a list ever has more than one option; with one option take it (`reportpar.mjs` does: `SVonly`).
- Paint Type `ddlbPATYPEID` = Solid (also empty until `rbLABTYPE` is clicked); Liability = 100 (auto). [merimen-az-progress] [merimen-session-timeout-workflow]
