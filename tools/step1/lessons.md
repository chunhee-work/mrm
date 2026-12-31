# Step 1 reader lessons

Mistakes step-1 readers made, with the right way. Read before every case. `tools/batch/step1_learn.py <batch>` adds a section after
each batch: what the readers wrote vs the final value (after Claude's check and the user's corrections). Non-personal values only.

## 2026-12-09 test on batch 14 (8 cases, before the hand-over brief)
- State = the Merimen short name: `Terengganu`, `Perak`, `Negeri Sembilan` — never `Terengganu Darul Iman` (step1_auto.py also fixes it in code).
- Address = the FULL line as printed, ending `, <postcode> <TOWN>, <STATE>`; readers wrote only the street part.
- Time = hour only (`09`), not `09:00-09:59 (Morning)`. Police time band the same (`11`).
- Transmission `Auto` / `Manual`, not `A` / `M`. Body `5 Dr Hatch` (not Hatchback), `4 Dr Sedan`.
- Police station = `TRAFIK <PLACE>` as in formats.json (`TRAFIK KEMAMAN`), not `IPD Kemaman`.
- Insurer names exactly as formats.json `insurer_coid` (`... Malaysia Berhad`), not shortened (`Bhd`, `Zurich General Takaful`).
- Etiqa branch: `branchMatch` = `ET HQ|HQ|Head`.
- Kemaman area city = `Kemaman|Chukai`.
- `rcModel` = `MAKE / MODEL TEXT` as on the RC (`PERODUA / MYVI 1.5 SE (MANUAL)`), make included.
- `tpKind` = `m/car` for a car.
- Claimant address = the RC "Alamat" (MAS3414: a reader took another document's address in another state).
- Impact disagreed on 3 of 8 cases (rear-left vs rear-right, left-side vs rear-left, rear vs rear-right): always say in notes which
  police-report words / photos decided it; Claude checks it.

## 2026-12-09 fair test on batch 13 (12 cases, with this brief): 1146/1193 fields as final
- Readers took the insured address from the at-fault DRIVER's police report (playbook 04, rule of 2026-11-30); batch 13's old data still
  had the policy address. Readers are right: keep doing it.
- Colour (2 cases wrong: Grey read as Blue / Dark Blue): colour = what the overview PHOTOS show (playbook 04), never the RC text. Say in notes which photo.
- WVF4608 (lorry hit from behind): impact `rear`, collType `Commercial Vehicle` (not `Lorry`), lossDescCat `Collision- Head to Rear`.
  lossDescCat follows the impact: head-to-rear when our client was hit from behind, head-to-side for a side hit.
- JPJ Log Book No = the code in the RC's TOP-RIGHT corner; 2 readers misread / left it empty. Zoom that corner at 230 dpi.
- Loss postcode: the postcode of the accident place (police report), not of an address. 2 differed.
- Insured / driver phone: copy it from the police report "Butir Pengadu" when it is there (1 case left it empty).
- Workshop: 3 readers left it empty; now filled from the batch's file names (step1_auto.py batch_workshop).
- Driving experience: now computed in code (full years of age on the accident date - 18).

- (user 2026-12-10, TAX9985) No Keputusan but a JPJ SEARCH page: at-fault = the JPJ SEARCH plate, NOT pending; police fields from our client's own police report; say it in notes, never in `missing`.
- (user 2026-12-10, TAU1771) mySIKAP lists only the next policy (starts after the accident) + an NCD page with the current period: same insurer and policy no. from mySIKAP, period from the NCD page's Current Policy Period of Cover. Not pending.
- (user 2027-01-01, TBE8338) At-fault policy no. in no document: `policy` = "-" and a line in `notes`; it never blocks the case. Only a missing insurer name does.
- (user 2026-12-31, TBE8338) The NCD "Result" page (Vehicle Reg. No., ID Number, Next / Current NCD Percentage, Current Policy Period of Cover) IS the JPJ SEARCH page: period and owner's ID from it. Never write "JPJ SEARCH" in `missing` when it is there; if no page of the bundle prints the insurer, `missing` = "insurer name of <AT-FAULT PLATE>" only.

## 2026-12-10 batch b16: 1626/1627 fields as final
- WUH1984 `report.TL`: reader `No` → final `Yes`

## 2026-12-15 batch b18: 942/942 fields as final
- every field as final

## 2026-12-15 batch b18b: 352/352 fields as final
- every field as final

## 2026-12-22 batch b20: 115/118 fields as final
- TBD5045 `case.veh.odo`: reader's value was wrong (personal field, value not shown) — check which document it came from
- TBD5045 `case.atfault.policy`: reader's value was wrong (personal field, value not shown) — check which document it came from
- TBD5045 `report.veh.odo`: reader's value was wrong (personal field, value not shown) — check which document it came from
