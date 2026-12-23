# 12 · Which Merimen model to choose for the RC (ddlbMan → ddlbModel)

Read with playbook 02 "Vehicle model" before every create. **The RC always wins** (02). Built 2026-11-01 from:
- **559 RCs read by opening each case's DOC in Merimen** (111 TC0607 + 73 Newvest + 375 Aman Kepong), set against the model chosen in that case. The table at the end lists them all; ✗ = the choice does not fit the RC (made by someone else, don't copy it).
- **1,157 more RCs for the rare options at Aman** (one case per option for the 1,655 least-used options): `playbook/12b-model-rc-table-aman-rare.md`. Look up a rare model there first.
- **What adjusters chose in 7,239 cases** (TC0607, Newvest, Aman Kepong; `tools/batch/model_choice_stats.json`). Aman cases open only from the Aman login (CHONGAIAI); the counts below show which spelling or variant is normal.

## Rules
1. **Date bracket.** Use the RC **Tarikh Pendaftaran** to choose the generation ("YYYY On" / "YYYY To YYYY") and the `[mm/yy-mm/yy]` bracket that contains it, not the newest bracket.
   - For a **used import** (Status Asal "KENDERAAN IMPORT TERPAKAI", e.g. MINI, Mercedes, Alphard/Vellfire), the bracket must hold the **Tahun Dibuat** (year made).
     - ⭐ **Year made on a model-change year → take the newer bracket that the registration falls in or nearest to, and the grade the insurance schedule names** (user 2026-12-14, WUH8189 BMW 525i: made 2007, registered 09/2010, schedule "5 25I SPORTS … E60 FACELIFT" → `525i Sports (E60) N52B25 215Bhp (A) [08/07-04/10]`, not the pre-facelift `525i (E60) … [09/03-07/07]`; "it's 2010 and this is also 04/2010").
   - Mistakes seen:
     - Myvi 1.5 SE registered 2016 was given [09/11-12/14]; it should be [01/15-10/17].
     - Alza 1.5 SE registered 2014 was given [09/18-07/22].
     - Saga 1.3 Automatik Premium registered 2022 and 2024 were given "Saga 2016 To 2019"; they should be "Saga 2022 On".
     - X-Trail registered 2019 was given "X-Trail 2003 On"; it should be "2015 On (T32)".
     - Waja 1.6 Manual registered 2006 was given "CPS [02/08-]"; it should be "(CF1) [08/00-12/05]".
2. **Transmission must match the RC**: AUTO, AUTOMATIK, A/T, AT, CVT → (A); MANUAL, M/T, MT, (M) → (M).
   - Mistakes seen: Grand Livina 1.6L M/T was given (A); Saga FL 1.3 MANUAL was given FLX (Executive) (A); it should be FL (Standard) (M).
3. **Body must match the RC**: Hilux S/C (single cab) → "2 DR Pickup", never "Dbl.Cab". Mistake seen: Hilux S/C 2.4 MT 4X4 was given a Dbl.Cab.
4. **The RC trim word wins.** Don't take a higher or lower grade. Mistake seen: Persona 1.6 CVT **STANDARD** was given **Executive**.
5. **RC with no trim word → the base trim of that generation**:

   | RC | Merimen |
   |---|---|
   | Saga 1.3 AUTOMATIK / MANUAL (2008–10) | B-Line |
   | Saga 1.3L CVT (2016–19) | **Executive** (user 2026-12-15, b18 VBU4435: "CVT = Executive"; was Standard) |
   | Saga FL 1.3 MANUAL | FL (Standard) (M) |
   | Persona 1.6 AUTOMATIK (2007–10) | Base Line |
   | Preve 1.6L CVT | Executive |
   | Iriz 1.3L CVT | Standard |
   | Ertiga 1.4L AUTOMATIK | Executive |
   | Swift 1.5L A/T | GLX |
   | Xpander | 1.5 |
   | Grand Starex 2.5 | Royale |
   | Hilux DOUBLE CAB 2.5 AT | G |
   | Civic 2.0L i-VTEC (2006–09) | 2 S |
   | City 1.5L i-VTEC (2008–13, no grade word) | 1.5 i-VTEC (Grade S) — b16 WC2332N: pick_model tied E/S; the schedule said "CITY S" |

   - ⭐ **RC with no grade word but the insurance schedule names the grade → take that grade (user 2026-12-10, WC2332N: "got S = S").** The schedule said "HONDA CITY S" → Grade S. The RC still wins whenever the RC itself prints a grade. (`pick_model.py`: +3 for the schedule's grade word, +5 for the RC's own grade; website: the second check reads the schedule's model text into `client_policy.vehicle_model`.)

   - **Saga FL 1.3 AUTOMATIK (2011–14), no grade:** other adjusters chose FLX (Executive) 2 times and FLX (Standard) once (ours, accepted by the user). Follow this rule (Standard) unless the RC or the photos show Executive.
6. **RC trim word → Merimen word** (all confirmed on real RCs):

| Model | RC | Merimen option |
|---|---|---|
| Perodua Myvi 2005–11 | 1.3 EZ / EZI / SXI | `1.3 EZ` / `1.3 EZi` / `1.3 SXi` |
| Perodua Myvi 2011–17 | 1.5 SE / 1300 X | `1.5 SE (A)` or `(M)` / `1.3 X (A)` |
| Perodua Myvi 2017–20 | 1300 X / 1500 H / AV | `1.3 Premium X` / `1.5 High` / `1.5 Advanced` |
| Perodua Myvi 2021+ | 1300 G / 1500 X / AV | `1.3 1.3 G` / `1.5 1.5 X` / `1.5 1.5 AV` |
| Perodua Bezza | 1300 X | 2016–19 `1.3 Premium X`, 2020+ `1.3 X`; AV 2020+ = `1.3 AV`, AV 2016–19 = `1.3 Advance` |
| Perodua Axia | 1000 E / G / SE | `1.0 E` / `G` / `SE` (2014–19 `1 SE (A)`, 2023+ `1.0 SE`) |
| Perodua Alza | 1500 EZ / EZI / SE / AV | `1.5 EZ` / `EZi` / `SE` / `Advance` (2018–22) |
| Perodua Aruz / Ativa | 1500 X / 1000 TURBO AV | `1.5 X` / `1.0 AV` |
| Perodua Viva / Kelisa / Kenari | 1000 EZ, 850 EX, 1.0 GX | `1 EZ`, `0.85 EX`, `1 GX` (engine written `1` / `0.85`) |
| Proton Saga | AUTOMATIK PREMIUM / AT STANDARD LITE / FL | `Premium` / `Standard Lite` / `FL…` (`FLX` only when the RC or the car says FLX) |
| Proton Exora / S70 | 1.6 CVT PREMIUM / 1.5T FLAGSHIP | `Premium CVT` / `1.5T Flagship` |
| Proton Satria Neo / Wira | SATRIA NEO 1.6 (M) / WIRA 1.5 GL(M), 1.3GL | `1.6 Neo (M)` / `1.5 GL (M)`, `1.3 GL` |
| Honda City 2014+ | E / V | `1.5 E` / `1.5 V` (bracket [04/14-02/17] or [03/17-]) |
| Honda Jazz 2014–17 | 1.5L E / V | `1.5 i-VTEC (Grade E)` / `(Grade V)` |
| Honda Civic 2016–20 | 1.5 TC | `1.5 TC` |
| Mazda CX-5 | 2.5G 2WD HIGH / 2.0G 2WD HIGH | 2019–24 `2.5 GLS SkyActiv-G`; 2024+ `2.0 High 2WD` |
| Toyota Vios / Altis / Camry / Innova | 1.5G, 1.5E, 1.8E, 2.0G, 2.0 E (M) | the same letter with the chassis code: `1.5G (NGC102R…)`, `E (NSP151R…)`, `1.8 E (ZRE172R…)`, `2 G (ACV41R…)`, `2 E (M)` |
| Toyota Vios 2026 | 1.5 HEV AT | `1.5 HEV (NYC100R…)` |
| Toyota Corolla Cross | 1.8V A/T | `1.8V (ZSG10R…)` |
| Toyota Alphard / Vellfire / Wish (import) | DBA-AGH30W, CBA-ZNE10G, DBA-ZGE20G | the `(Grey Import)` option or `WISH MPV 1.8 <code> (A)`, matched on the model code |
| Ford Fiesta | 1.6L SPORT AUTO | `1.6 S (A)` |
| Mitsubishi Lancer / ASX | 2.0 GT / 2WD | `2 GT` / `2 2WD` |
| Subaru XV | XV2.0I | `2.0i-Premium` |
| Mercedes (import) | E300 | `E300 AMG Line`, body as in the photos |
| Mercedes old local (1976–85) | MERCEDES BENZ / 200, chassis `123…` | `200 4 DR SAL 2.0 W123 (M)` (value 595; chassis 123 = W123, W115 ended 1976; pick_model gives UNSURE) |

7. **The make on the RC is not always the Merimen make.** "BMW / MINI COOPER S" → make `MINI`, `Cooper 2021 On 3 Dr Hatch 2 Cooper S`. "MERCEDES BENZ" → `MERCEDES-BENZ`. Inokom and Naza rebadges: see 11.
8. **Two options mean the same variant** (e.g. `1.30 Premium X AUTO` and `1.3 Premium X`) → take the green one; if both are green, take the normal spelling, which is also the one most adjusters chose.
9. **When pick_model says UNSURE or CLOSEST**, never stop or ask (user 2026-11-29): go with the closest option and create the case. If there is time, check the lists below for which option adjusters normally choose (RC trim word, transmission, body, bracket) and switch to it; flag the case ⚠️ in the car-model report either way.
   - **Website worker (owner 2026-11-29): UNSURE is not a stop.** It takes the closest option of the right family. When the top options are close, the adjusters' choice counts (`tools/batch/model_choice_stats.json`) add up to 3 points, never to an option outside the registration bracket or with the wrong transmission / cab. The script's line says `closest match (RC)` or `closest match (history)` and the next two options; the case gets the note `the car model is not certain: the RC says …, the closest was used (…): check the model in Merimen before submitting`.
   - **A family Merimen's list does not have (owner 2026-12-22: "It all should be automatic, should never stop and ask user"):** `closest_of_make` takes the family of the same make whose name is nearest (VI0S → Vios, PERSNA → Persona; `closest match (name)`, the same note); no name near enough → the make's option that fits engine, body, gearbox and year best (`closest match (facts)`), and the case gets the note `MODEL NOT IN MERIMEN'S LIST: the RC says …, the closest … was used`. Only a make Merimen does not have stops the case, on our side.
9b. **Two picker fixes (b19 2026-12-16, in `tools/batch/pick_model.py`):** (a) an RC that repeats the make after the slash ("PEUGEOT / PEUGEOT 408") is read as the model "408" (CCJ5558 crashed phase_a with no option at all); (b) an old-style **Level0** option (no year bracket, e.g. `CIVIC 4 DR SAL 1.8 S (A) [16-]`) has **no price data / parts catalogue**: the case's estimate page (dsp_estmain) does not open. It counts 2 points less, so the bracketed option of the same car wins (JYX3217 Civic 1.8 2017 → `Civic 2016 To 2020 4 Dr Sal 1.8 S 139Bhp [06/16-02/20]`). A case already created on a Level0 option: `setmodel.mjs` (playbook 02) before Step 2.
10. **Old-format card** ("Perakuan Pendaftaran Kenderaan") prints make and model on separate lines; read them as "MAKE / MODEL". The cc can carry "S.P" or "SP": ignore it.

11. **Imports and commercial vehicles: match the chassis/model code on the RC, not the name.**
   - Mistakes seen (Newvest):
     - Mercedes C180 with chassis WDD205 (W205) was given W203.
     - Isuzu TFS87 (1.9 RZ4E) was given TFS55 2.8.
     - Hino WU410R was given WU300R.
     - A Ford Mustang built in 2016 was given the MY20 option.
   - Mercedes W205 is the saloon and C205 is the coupe. Check the body against the photos.
12. **More bracket mistakes (registration date outside the chosen bracket).** All seen on Newvest cases:

    | RC | Registered | Was given | Should be |
    |---|---|---|---|
    | Vios 1.5G | 2010 | [07/12-09/13] Limited | NCP93R bracket covering 2010 |
    | Altis 1.6E | 2002 | [02/04-02/08] | the older bracket |
    | Mazda6 | 2013 | [07/10-02/13] | the newer GJ generation |
    | Persona 1.6 CVT Executive | 04/2021 | bracket from 08/21 | the earlier bracket |
    | Preve 1.6 | 2013 | [04/18-] | the earlier bracket |
    | NV350 | 2016 | [17-] | the earlier bracket |

    Iriz 1.3L CVT was given (M). Hilux 2.4G was given L-Edition.
13. **Bundle without an RC** (invoice only, police papers only, password-protected PDF): use the insurance schedule's model, cc and year, and say so in the report. If nothing names the model, the case is pending the RC (00). The same bundle can be uploaded to two cases (WWD5547 had WA510U's documents), so check the plate on the RC.

14. **Plain RC trim → plain Merimen option, never a special edition.** Don't choose Limited, Exclusive, Black Series, TRD Sportivo, "EZi Advanced" or "G Limited" unless the RC says it.
    - Mistakes seen (Aman):
      - Alza 1500 EZI was given EZi Advanced.
      - Kelisa EZ was given EZ Limited Edition.
      - Myvi 1.3 EZi was given EZi Exclusive Edition.
      - Vios 1.5G was given G Limited.
      - Vios 1.5S was given TRD Sportivo.
15. **Engine size and drive must match the RC (cc, 2WD/4WD).**
    - Confirmed mistakes (the right option exists):
      - Myvi 1.5 SE was given the 1.3 SE; Merimen has `1.5 SE (A)`.
      - CLA 250 was given CLA 45 AMG.
    - Not proven, check the option list first:
      - X-Trail 2.5L 4WD (2012–2014) was given `X-Trail 2010 On 2 137Bhp`. In 7,239 cases nobody chose a 2.5 option for that generation, so Merimen may only list the 2.0. If no 2.5 / 4WD option exists, the closest same-generation option is acceptable; note it.
      - CR-V 2.0 i-VTEC (2015) was given 4WD. The RC does not say 2WD/4WD; the "RM1 = 2WD" reading came from the chassis number only. Both `2WD` and `4WD` options exist, so decide from the RC or insurance (4WD/AWD written?) or the photos (AWD badge).
16. ⭐ **Automated 2026-12-15 (b18 CDT2000 / BLN93):** `pick_model.py` takes the Japanese model code from the RC text (DBA-ANH20W → ANH20) or, when the RC has none, from a Japanese chassis number (ANH25-8055326 → ANH25): options with that code +5, options with another code −6, a green "(Grey Import)" option with the code +2 more. Emission prefixes (DBA/CBA/DAA…) are not trim words.
16. **Grey imports (KENDERAAN IMPORT TERPAKAI) use the import option with the Japanese chassis code on the RC** (DBA-ANH20W, DBA-AGH30W, DBA-XG20, MXUA80-), and the bracket for the year made. Don't use the local "R" model (ANH20R, AGH30R, MXUA80R) or a newer bracket.
    - Mistakes seen: Alphard, Vellfire, Harrier, BMW 520i.
17. **Facelift brackets — check the exact month.**
    - Axia 2019 On starts [09/19-]: a car registered before that is "Axia 2014 To 2019".
    - Saga 2019 On starts [08/19-]: SAGA 1.3L CVT registered 06/2019 is the 2016–2019 Saga.
    - Accord 2.0 made 2008 with chassis CP… is the 8th generation, not "2006 On".

18. **Generation from the chassis code on the RC** (No. Chasis), when the name alone fits two generations. Pairs that were confused:

    | RC chassis/code | Is | Not |
    |---|---|---|
    | Honda Civic FE… (2022+) | 11th gen | the "2020 On" FC |
    | Honda City GM6 (reg 12/2019) | old gen | "City 2020 On" |
    | Jazz GK5 | 3rd gen | GE |
    | Accord CP… | 8th gen | — |
    | Toyota Harrier ACU10 | 1st gen | ACU35 |
    | Toyota Camry ACV40 | XV40 | the 1994–2006 car |
    | Audi A4 8K | B8 | B7 |
    | Mercedes WDD204 | W204 | W203 |
    | Mercedes WDB211 | W211 | W210 |
    | Mercedes 2023 C-Class | W206 | W205 |
    | BMW 740Li 2979cc 2009 | F02 | E66 |
    | Mercedes G350 CDI 2014 | old W463 | — |
    | Peugeot 5008 P87 | 2nd gen | — |
    | Kia KF | KF | KE |

    Body from the code too:
    - Mercedes W177 = 5-door hatch; 211041 / 212 / 204.047 = saloon (not estate or coupe); C238 = coupe (not cabriolet).
    - Subaru Legacy BP5 = wagon.
    - MINI F60 = Countryman 5-door.
    - Defender 110 = 5-door, not a pickup.
19. **Truck and bus codes must match letter for letter**, e.g. FE83PE vs FE83PG vs FG83PE (Fuso), NLR77UHE vs NLR85UEE (Isuzu), WU410R vs WU300R (Hino), ANF125MRM7 vs …M5 (Honda), BU94 vs BU346. If the exact code is not in the list, choose the nearest same-series code and note it.
20. **Exact trim words**, more seen at Aman. Each pair is RC → wrong choice:
    - VTi-L → VTi; SE-L → SE; SX → SE; 1.5G → 1.5 J
    - HIGH PLUS → High; AUTOBIO(graphy) → Vogue
    - AVANTGARDE → AMG Line; RS → TC; SPORT → LX
    - Alza EZ → S; Myvi SXi → SXE Elegance
    - Kelisa EZ → EZQ Imago; Exora "1.6 CVT PREMIUM" → R3 Limited Edition
21. **Fuel and engine on the RC choose the option.**
    - Hybrid on the RC → the hybrid option: C350e, E350, E300 BlueTEC Hybrid.
    - Diesel → the D option. Petrol xDrive20i ≠ diesel xDrive20d.
    - Turbo 1.5 TGDI ≠ 1.8.
22. **Local assembly vs CBU** ("PEMASANGAN TEMPATAN" on the RC): choose the locally assembled (CKD) option and bracket for BMW and Mercedes, not the imported CBU line.
23. **The RC family word written differently from Merimen's is still the same family** (owner 2026-11-29). Only these shapes:
    - engine or code glued to the name: XV2.0I → XV, SERENA2.0L → Serena, GLC200-X253 → GLC, NPR81UKH → NPR81; a missing hyphen: CX5 → CX-5
    - the make glued in front: MAZDA2 → 2
    - a Mercedes class code: E300, C 300, C200-W205A → E-Class / C-Class (never CLA-Class for "C")
    - a BMW series number: 330E, 320I → 3-Series
    Two different families never join: X50 is not X5, City is not Civic. (Only when Merimen's list has no such family at all does rule 9 take the closest other one, with a note.)

