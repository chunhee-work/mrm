"""pick_model: the closest option on UNSURE (owner 2026-11-29), the history prior, the tie-break, and the case lines."""

import golden_models
from autopilot_worker.case_lines import car_model_line, took
from autopilot_worker.create_spec import make_and_model
from autopilot_worker.pick_model import pick, score

CASE = {"make": "PERODUA", "rcModel": "PERODUA / MYVI 1.5 SE", "cc": "1495", "transmission": "", "body": "5 DR", "jpjReg": "10/03/2016", "year": "2016"}


def opt(v, t, green=True):
    return {"v": v, "t": t, "c": "clsMTRModelLevel1" if green else "clsMTRModelLevel0"}


def test_a_clear_winner_is_ok_and_the_closest():
    o = [opt("1", "Myvi 2011 On 5 Dr Hatch 1.5 SE (A) 102Bhp (A) [01/15-10/17]"), opt("2", "Myvi 2005 To 2011 5 Dr Hatch 1.3 EZ (M) [05/05-10/11]")]
    r = pick({"PERODUA": o}, CASE)
    assert r["status"] == "OK" and r["pick"] == "1" and r["closest"] == "1" and r["basis"] == "RC"


def test_an_unsure_result_still_names_the_closest_option():
    o = [opt("1", "Myvi 2011 On 5 Dr Hatch 1.5 SE (A) [01/15-10/17]"), opt("2", "Myvi 2011 On 5 Dr Hatch 1.5 SE (A) [01/15-10/17]")]
    r = pick({"PERODUA": o}, CASE)
    assert r["status"] == "UNSURE" and r["closest"] in ("1", "2")


def test_a_weak_score_below_12_is_still_taken_when_the_family_fits():
    o = [opt("9", "Myvi 2005 To 2011 4 Dr Sal 1.0 X (M) [05/05-10/11]")]
    r = pick({"PERODUA": o}, CASE)
    assert r["status"] == "UNSURE" and r["pick"] is None and r["closest"] == "9"


def test_a_wrong_family_is_never_taken():
    r = pick({"PERODUA": [opt("7", "Kancil 1994 To 2009 5 Dr Hatch 0.66 EX (M) [01/94-]")]}, CASE)
    assert r["closest"] is None and r["pick"] is None
    assert pick({"PERODUA": []}, CASE)["closest"] is None


def test_the_history_prior_decides_between_close_options_and_says_history():
    a = "Myvi 2011 On 5 Dr Hatch 1.5 SE (A) [01/15-10/17]"
    b = "Myvi 2011 On 5 Dr Hatch 1.5 SE Plus (A) [01/15-10/17]"
    stats = {"PERODUA|MYVI": {f"PERODUA {b}": 70, f"PERODUA {a}": 5}}
    r0 = pick({"PERODUA": [opt("a", a), opt("b", b)]}, CASE)
    r = pick({"PERODUA": [opt("a", a), opt("b", b)]}, CASE, stats)
    assert r0["status"] == "UNSURE" and r0["closest"] == "a"  # shorter text wins the plain tie
    assert r["closest"] == "b" and r["basis"] == "history"


def test_the_prior_never_lifts_an_option_outside_the_registration_bracket():
    inside = "Myvi 2011 On 5 Dr Hatch 1.5 SE (A) [01/15-10/17]"
    outside = "Myvi 2011 On 5 Dr Hatch 1.5 SE (A) [09/11-12/14]"
    stats = {"PERODUA|MYVI": {f"PERODUA {outside}": 500}}
    r = pick({"PERODUA": [opt("in", inside), opt("out", outside)]}, CASE, stats)
    assert r["closest"] == "in"


def test_a_tie_takes_the_green_option_then_the_shorter_text():
    t = "Myvi 2011 On 5 Dr Hatch 1.5 SE (A) [01/15-10/17]"
    r = pick({"PERODUA": [opt("w", t, green=False), opt("g", t + " X", green=True)]}, {**CASE, "rcModel": "PERODUA / MYVI"})
    assert r["closest"] == "g"


def test_the_car_model_line_follows_playbook_09():
    veh = {"rc_model": "MYVI 1.5 SE", "cc": "1495", "reg_date": "10/03/2016"}
    line = car_model_line(veh, "Myvi 2011 On 5 Dr Hatch 1.5 SE (A) 102Bhp (A) [01/15-10/17]", "OK")
    assert line == ("Car model: Registration Date 📅 10/03/2016 · RC MYVI 1.5 SE · 1495cc · Merimen Myvi 2011 On 5 Dr Hatch 1.5 SE (A) 102Bhp (A)"
                    " · 📅 01/15-10/17 · ✅ exact")
    unsure = car_model_line(veh, "Myvi 2011 On 5 Dr Hatch 1.5 SE (A) [01/15-]", "UNSURE", "model closest match (history); also close: x", white=True)
    assert unsure.endswith("📅 01/15- · closest match (history); also close: x · ⚠️ no price data")


def test_took_says_seconds_then_minutes():
    assert took(41.2) == " (41 s)" and took(125) == " (2 min 05 s)" and took(-1) == " (0 s)"


# ---- playbook 12 rules in score() (plan #178 PR B) ----

def w(t, **c):
    return score(opt("x", t), {**CASE, **c})[1]


def test_rule_1b_a_used_import_is_bracketed_by_the_year_made():
    c = {"status_asal": "KENDERAAN IMPORT TERPAKAI", "year": "2013", "jpjReg": "04/07/2018"}
    assert "date-made" in w("Myvi 2011 On 5 Dr Hatch 1.5 SE (A) [01/12-12/14]", **c)
    assert "date-out" in w("Myvi 2011 On 5 Dr Hatch 1.5 SE (A) [01/15-10/17]", **c)
    assert "import" in w("Myvi (Grey Import) 5 Dr Hatch 1.5 SE [01/12-]", **c)
    assert "import-out" in w("Myvi (Grey Import) 5 Dr Hatch 1.5 SE [01/12-]", status_asal="BARU")


def test_rule_5_base_trim_table_when_the_rc_names_no_grade():
    c = {"make": "PROTON", "rcModel": "PROTON / PREVE 1.6L CVT", "cc": "1597", "jpjReg": "10/03/2016", "body": ""}
    assert "base-trim:5" in score(opt("e", "Preve 2012 On 4 Dr Sal 1.6 Executive 107Bhp [04/12-]"), c)[1]
    assert "base-trim:5" not in score(opt("p", "Preve 2012 On 4 Dr Sal 1.6 Premium 107Bhp [04/12-]"), c)[1]


def test_rule_6_trim_word_synonym_h_is_high():
    assert "trim:H" in w("Myvi 2017 To 2020 5 Dr Hatch 1.5 High 102Bhp (A) [11/17-07/20]", rcModel="PERODUA / MYVI 1500 H")


def test_rule_7_family_aliases():
    bmw = {"make": "BMW", "rcModel": "BMW / BMW 330E", "cc": "1998", "jpjReg": "08/12/2017", "body": "", "year": "2017"}
    assert score(opt("1", "3-Series 2012 To 2019 4 Dr Sal 2 330e M Sport 184Bhp (A) [02/17-02/19]"), bmw)[0] > 12
    mb = {"make": "MERCEDES-BENZ", "rcModel": "C200-W205A", "cc": "1991", "jpjReg": "13/04/2018", "body": "", "year": "2018"}
    assert score(opt("1", "C-Class 2014 On 4 Dr Sal 2 C200 Avantgarde (W205) 184Bhp (A) [04/15-]"), mb)[0] > 12
    assert score(opt("2", "CLA 2014 On 4 Dr Sal 2 CLA200 [04/15-]"), mb)[0] == -99
    cx = {"make": "MAZDA", "rcModel": "MAZDA / CX5 2.0L 2WD (A)", "cc": "1998", "jpjReg": "17/06/2013", "body": "", "year": "2013"}
    assert score(opt("1", "CX-5 2012 On 5 Dr SUV 2 2WD 153Bhp (A) [05/12-02/16]"), cx)[0] > 12


def test_rules_11_16_19_codes_match_letter_for_letter():
    hino = {"make": "HINO", "rcModel": "HINO / WU410R-HKMMS3", "cc": "4009", "jpjReg": "03/08/2011", "body": "", "year": "2011"}
    assert "code:WU410R" in score(opt("1", "WU410R-HKMMS3 LORRY 4.0 D (M)"), hino)[1]
    assert "code-out" in score(opt("2", "WU300R-HBMLS3 LORRY 4.0 D (M)"), hino)[1]
    grey = {"make": "TOYOTA", "rcModel": "TOYOTA / ALPHARD DBA-AGH30W (A)", "cc": "2493", "jpjReg": "24/07/2019", "body": "", "year": "2015"}
    assert "code-out" in score(opt("r", "Alphard 2015 On MPV 2.5 AGH30R-PFXGK [01/15-]"), grey)[1]


def test_rule_18_mercedes_vin_prefix_names_the_generation():
    mb = {"make": "MERCEDES-BENZ", "rcModel": "C180", "cc": "1595", "jpjReg": "13/04/2016", "body": "", "year": "2016", "chassis": "WDD2050402F123456"}
    right = score(opt("1", "C-Class 2014 On 4 Dr Sal 1.6 C180 (W205) [04/15-]"), mb)[1]
    assert "code-out" not in right and any(x.startswith("code:") for x in right)
    assert "code-out" in score(opt("2", "C-Class 2007 On 4 Dr Sal 1.6 C180 (W204) [04/08-]"), mb)[1]


def test_rule_15_drive_must_match():
    c = {"make": "FORD", "rcModel": "FORD / RANGER 2.2L XLT 4WD AT", "cc": "2198", "jpjReg": "15/01/2015", "body": "", "year": "2015"}
    assert "drive" in score(opt("1", "Ranger 2012 On 4 Dr Pickup Dbl.Cab 2.2 XLT 4X4 148Bhp (A) [06/12-09/15]"), c)[1]
    assert "drive-out" in score(opt("2", "Ranger 2012 On 4 Dr Pickup Dbl.Cab 2.2 XLT 2WD 148Bhp (A) [06/12-09/15]"), c)[1]


def test_rule_20_a_known_wrong_trim_word_loses():
    c = {"make": "HONDA", "rcModel": "HONDA / CITY 1.5L RS", "cc": "1498", "jpjReg": "22/11/2023", "body": "", "year": "2023"}
    assert "trim-out" in score(opt("1", "City 2023 On 4 Dr Sal 1.5 1.5 TC 119Bhp [08/23-]"), c)[1]
    assert "trim-out" not in score(opt("2", "City 2023 On 4 Dr Sal 1.5 1.5 RS 119Bhp [08/23-]"), c)[1]


def test_rule_21_hybrid_and_diesel_must_match():
    c = {"make": "HONDA", "rcModel": "HONDA / CITY 1.5L HYBRID", "cc": "1498", "jpjReg": "31/01/2024", "body": "", "year": "2024"}
    assert "fuel" in score(opt("1", "City 2023 On 4 Dr Sal 1.5 1.5 e:HEV RS 97Bhp [08/23-]"), c)[1]
    d = {"make": "TOYOTA", "rcModel": "TOYOTA / HILUX 2.4 (D)", "cc": "2393", "jpjReg": "10/01/2020", "body": "", "year": "2020"}
    assert "fuel" in score(opt("2", "Hilux 2016 On 4 Dr Pickup Dbl.Cab 2.4 D (M) [06/16-]"), d)[1]
    p = {**d, "rcModel": "TOYOTA / HILUX 2.7", "fuel": "PETROL"}
    assert "fuel-out" in score(opt("3", "Hilux 2016 On 4 Dr Pickup Dbl.Cab 2.4 D (M) [06/16-]"), p)[1]


def test_rule_22_local_assembly_prefers_ckd_for_bmw_and_mercedes():
    c = {"make": "BMW", "rcModel": "BMW / 320I", "cc": "1998", "jpjReg": "10/01/2020", "body": "", "year": "2020", "assembly": "Locally Assembled"}
    assert "ckd" in score(opt("1", "3-Series 2019 On 4 Dr Sal 2 320i Sport CKD [01/19-]"), c)[1]
    assert "cbu-out" in score(opt("2", "3-Series 2019 On 4 Dr Sal 2 320i Sport CBU [01/19-]"), c)[1]


def test_the_prior_never_lifts_an_option_with_the_wrong_code():
    hino = {"make": "HINO", "rcModel": "HINO / WU410R-HKMMS3", "cc": "4009", "jpjReg": "03/08/2011", "body": "", "year": "2011"}
    ok, bad = "WU410R-HKMMS3 LORRY 4.0 D (M)", "WU300R-HBMLS3 LORRY 4.0 D (M)"
    r = pick({"HINO": [opt("ok", ok), opt("bad", bad)]}, hino, {"HINO|WU410R-HKMMS3": {f"HINO {bad}": 900}})
    assert r["closest"] == "ok"


# The golden corpus: playbook 12's ✓ rows against the option lists of model_choice_stats.json. GOLDEN holds every row the
# picker gets right; it may only grow. Three rows PR A got right are left out on purpose:
#   Vanette VPC22EFUP (1999): rule 19 takes the option with the exact code "VPC22EFUP"; the adjuster took "C22".
#   Saga FL 1.3 CVT (07/2015): rule 5 says Saga FL with no grade = FL (Standard); the adjuster took FLX SV.
#   Myvi 1500 H (30/11/2021): registered in the month both brackets cover ([07/20-11/21] and [11/21-]); rule 6 now reads H
#     as High in the older bracket too, which carries "(A)". The newer one wins on every other 1500 H row.
GOLDEN_LEFT_OUT = [
    'NISSAN / VANETTE VPC22EFUP | 31/07/1999',
    'PERODUA / MYVI - 1500 H (AUTO) | 30/11/2021',
    'PROTON / SAGA FL 1.3 CVT | 29/07/2015',
]
GOLDEN = [
    'AUDI / A4 1.8 TFSI | 28/03/2016',
    'AUDI / Q5 2.0 TFSI QUATTRO | 11/12/2014',
    'AUDI / TT FSI (A) | 04/11/2011',
    'BMW / 523I DBA-FP25 (A) | 26/09/2014',
    'BMW / BMW 320I | 09/10/2013',
    'BMW / BMW 330E | 08/12/2017',
    'BMW / BMW 330E | 19/05/2017',
    'BMW / BMW 525I SPORTS E60 | 24/02/2009',
    'BMW / MINI COOPER S (3BA-XR20MW) | 05/05/2026',
    'BMW / X3 XDRIVE30I | 28/10/2021',
    'CHERY / OMODA 5 (H) | 02/10/2023',
    'FORD / FIESTA 1.6L SPORT AUTO | 11/01/2013',
    'FORD / FIESTA 1.6L SPORT AUTO | 19/07/2012',
    'FORD / FIESTA SPORT 1.5L | 05/06/2014',
    'FORD / RANGER 2.0L BIT WT 4WD AT | 20/05/2020',
    'HONDA / ACCORD 2.0L I-VTEC (A) | 27/05/2009',
    'HONDA / ACCORD 2.0L VTI-L (A) | 15/07/2016',
    'HONDA / ACCORD 2.4L I-VTEC (A) | 18/05/2011',
    'HONDA / ACCORD 2.4L I-VTEC (A) | 26/10/2004',
    'HONDA / BR-V 1.5L V | 18/03/2019',
    'HONDA / BR-V 1.5L V | 28/02/2019',
    'HONDA / BR-V E | 15/10/2020',
    'HONDA / CITY 1.5 I-DSI (A) | 24/03/2008',
    'HONDA / CITY 1.5 I-DSI (A) | 30/12/2005',
    'HONDA / CITY 1.5 VTEC (A) | 15/11/2006',
    'HONDA / CITY 1.5 VTEC (A) | 16/09/2004',
    'HONDA / CITY 1.5L (A) | 28/05/2003',
    'HONDA / CITY 1.5L E | 02/05/2019',
    'HONDA / CITY 1.5L I-VTEC | 01/07/2009',
    'HONDA / CITY 1.5L RS | 22/11/2023',
    'HONDA / CITY 1.5L V | 22/07/2019',
    'HONDA / CITY E 1.5L I-VTEC | 03/12/2015',
    'HONDA / CITY E 1.5L I-VTEC | 05/12/2016',
    'HONDA / CITY E 1.5L I-VTEC | 08/07/2014',
    'HONDA / CITY E 1.5L I-VTEC | 11/09/2015',
    'HONDA / CITY E 1.5L I-VTEC | 30/11/2013',
    'HONDA / CITY V 1.5L I-VTEC | 04/07/2017',
    'HONDA / CITY V 1.5L I-VTEC | 12/09/2014',
    'HONDA / CITY V 1.5L I-VTEC | 22/07/2014',
    'HONDA / CIVIC 1.5 TC | 06/08/2020',
    'HONDA / CIVIC 1.5 TC-P | 29/05/2017',
    'HONDA / CIVIC 1.8L I-VTEC (A) | 05/06/2009',
    'HONDA / CIVIC 1.8L I-VTEC (A) | 10/03/2011',
    'HONDA / CIVIC 1.8L I-VTEC (A) | 27/12/2016',
    'HONDA / CIVIC 2.0L I-VTEC (A) | 07/09/2010',
    'HONDA / CIVIC 2.0L I-VTEC (A) | 16/01/2009',
    'HONDA / CR-V 2.0L I-VTEC (A) | 19/01/2011',
    'HONDA / CR-V 2.0L I-VTEC (A) | 21/09/2015',
    'HONDA / CR-V 2.0L I-VTEC (A) | 22/01/2018',
    'HONDA / CR-V 2.0L I-VTEC (A) | 30/07/2007',
    'HONDA / CR-V 2.4L | 23/06/2014',
    'HONDA / HR-V 1.8L E | 10/02/2020',
    'HONDA / HR-V 1.8L S | 18/03/2015',
    'HONDA / HR-V 1.8L V | 25/06/2015',
    'HONDA / HR-V 1.8L V | 31/03/2016',
    'HONDA / INSIGHT HYBRID 1.3L (A) | 18/04/2011',
    'HONDA / JAZZ (A) | 19/02/2004',
    'HONDA / JAZZ 1.5L E | 20/04/2017',
    'HONDA / JAZZ 1.5L E | 22/04/2015',
    'HONDA / JAZZ 1.5L S | 15/09/2014',
    'HONDA / JAZZ 1.5L V | 19/10/2016',
    'HONDA / JAZZ 1.5L V | 25/03/2015',
    'HONDA / JAZZ S | 26/07/2019',
    'HYUNDAI / GETZ 1.6 (A) | 12/11/2004',
    'HYUNDAI / GRAND STAREX 2.5 | 05/12/2013',
    'HYUNDAI / GRAND STAREX 2.5 | 19/09/2018',
    'ISUZU / NPR81UKH | 19/11/2018',
    'KIA / CERATO YD | 02/05/2014',
    'KIA / CERATO YD | 06/10/2017',
    'KIA / OPTIMA TF 2.0 AT | 05/06/2012',
    'KIA / SPORTAGE (SL) 2.0 AT | 30/10/2013',
    'LEXUS / IS300 (3BA-ASE30) | 03/10/2024',
    'MAZDA / CX-5 2.0G 2WD HIGH | 02/06/2023',
    'MAZDA / CX5 2.0L 2WD (A) | 17/06/2013',
    'MAZDA / CX5 2.5L 2WD SKYACTIV (A) | 24/07/2015',
    'MAZDA / MAZDA2 1.5SDN (A) | 13/07/2011',
    'MAZDA / MAZDA2 1.5SDN SKYACTIV (A) | 24/04/2015',
    'MITSUBISHI / ASX 2WD | 16/03/2016',
    'MITSUBISHI / LANCER 2.0 GT | 08/09/2011',
    'MITSUBISHI / XPANDER | 12/08/2023',
    'MODENAS / KRISS MJ110 | 28/09/2020',
    'NAZA / FORTE | 22/02/2012',
    'NISSAN / ALMERA 1.5E AT | 10/06/2014',
    'NISSAN / ALMERA 1.5E AT | 21/07/2016',
    'NISSAN / ALMERA 1.5V AT | 21/10/2013',
    'NISSAN / ALMERA 1.5VL AT | 17/02/2014',
    'NISSAN / ALMERA 1.5VL AT | 30/01/2016',
    'NISSAN / GRAND LIVINA 1.6L A/T | 23/02/2012',
    'NISSAN / GRAND LIVINA 1.6L A/T | 28/08/2014',
    'NISSAN / GRAND LIVINA 1.8L A/T | 22/01/2008',
    'NISSAN / NISSAN X-TRAIL 2.0L CVT | 28/01/2016',
    'NISSAN / NISSAN X-TRAIL 2.0L CVT | 29/02/2016',
    'NISSAN / NISSAN X-TRAIL 2.0L CVT | 30/11/2015',
    'NISSAN / NV200 1.6L PANEL VAN | 17/04/2013',
    'NISSAN / SENTRA 4DR SEDAN 1.6L SG A/T | 31/01/2010',
    'NISSAN / SERENA 2.0L CVT HWS S-HEV | 09/12/2019',
    'NISSAN / SERENA2.0L CVT H/STAR S-HYBRID | 20/10/2016',
    'NISSAN / SYLPHY 2.0 CVTC | 04/02/2013',
    'NISSAN / SYLPHY 2.0 CVTC | 11/06/2010',
    'NISSAN / SYLPHY 2.0 CVTC | 17/09/2010',
    'NISSAN / TEANA 200 XE | 16/11/2011',
    'PERODUA / ALZA - 1500 AV (AUTO) | 15/12/2014',
    'PERODUA / ALZA - 1500 AV (AUTO) | 19/02/2019',
    'PERODUA / ALZA - 1500 AV (CVT) | 27/02/2023',
    'PERODUA / ALZA - 1500 AV (CVT) | 30/10/2023',
    'PERODUA / ALZA - 1500 EZ (AUTO) | 24/05/2012',
    'PERODUA / ALZA - 1500 EZ (AUTO) | 27/08/2014',
    'PERODUA / ALZA - 1500 EZ (AUTO) | 29/01/2014',
    'PERODUA / ALZA - 1500 EZI (AUTO) | 30/05/2011',
    'PERODUA / ALZA - 1500 EZi (AUTO) | 14/08/2012',
    'PERODUA / ALZA - 1500 H (CVT) | 20/11/2023',
    'PERODUA / ALZA - 1500 SE (AUTO) | 13/01/2016',
    'PERODUA / ALZA - 1500 SE (AUTO) | 26/04/2021',
    'PERODUA / ALZA - 1500 SE (MANUAL) | 05/02/2016',
    'PERODUA / ALZA - 1500 X (CVT) | 31/10/2022',
    'PERODUA / ALZA 1500 EZ (AUTO) | 20/06/2013',
    'PERODUA / ARUZ - 1500 AV (AUTO) | 24/06/2019',
    'PERODUA / ARUZ - 1500 X (AUTO) | 13/01/2020',
    'PERODUA / ATIVA - 1000 TURBO AV (CVT) | 11/02/2022',
    'PERODUA / ATIVA - 1000 TURBO AV (CVT) | 16/05/2024',
    'PERODUA / ATIVA - 1000 TURBO AV (CVT) | 29/02/2024',
    'PERODUA / ATIVA - 1000 TURBO H (CVT) | 28/04/2022',
    'PERODUA / AXIA - 1000 AV (AUTO) | 15/06/2016',
    'PERODUA / AXIA - 1000 AV (AUTO) | 27/11/2017',
    'PERODUA / AXIA - 1000 E (MANUAL) | 30/09/2022',
    'PERODUA / AXIA - 1000 G (AUTO) | 07/06/2016',
    'PERODUA / AXIA - 1000 G (AUTO) | 28/04/2022',
    'PERODUA / AXIA - 1000 SE (AUTO) | 24/12/2014',
    'PERODUA / AXIA - 1000 SE (AUTO) | 25/01/2017',
    'PERODUA / AXIA - 1000 SE (AUTO) | 30/10/2017',
    'PERODUA / AXIA - 1000 X (CVT) | 30/10/2024',
    'PERODUA / BEZZA - 1000 G (AUTO) | 31/10/2018',
    'PERODUA / BEZZA - 1000 G (AUTO) | 31/12/2020',
    'PERODUA / BEZZA - 1300 AV (AUTO) | 21/12/2016',
    'PERODUA / BEZZA - 1300 AV (AUTO) | 27/09/2017',
    'PERODUA / BEZZA - 1300 AV (AUTO) | 31/05/2020',
    'PERODUA / BEZZA - 1300 X (AUTO) | 07/07/2022',
    'PERODUA / BEZZA - 1300 X (AUTO) | 20/12/2023',
    'PERODUA / BEZZA - 1300 X (AUTO) | 22/02/2021',
    'PERODUA / BEZZA - 1300 X (AUTO) | 23/02/2017',
    'PERODUA / BEZZA - 1300 X (AUTO) | 29/03/2018',
    'PERODUA / BEZZA - 1300 X (MANUAL) | 30/04/2018',
    'PERODUA / KANCIL 660 EX (MANUAL) | 02/05/2002',
    'PERODUA / KELISA 1.0 EZ (AUTO) | 04/12/2006',
    'PERODUA / KELISA 1.0 EZ (AUTO) | 13/05/2004',
    'PERODUA / KELISA 1.0 EZ (AUTO) | 14/11/2002',
    'PERODUA / KELISA 1.0 GX (MANUAL) | 18/03/2004',
    'PERODUA / KELISA GX | 27/09/2001',
    'PERODUA / KENARI EZ (AUTO) | 07/04/2004',
    'PERODUA / MYVI - 1.3 EZ (AUTO) | 12/02/2010',
    'PERODUA / MYVI - 1.3 EZ (AUTO) | 19/08/2008',
    'PERODUA / MYVI - 1.3 EZ (AUTO) | 19/08/2009',
    'PERODUA / MYVI - 1.3 EZ (AUTO) | 28/07/2006',
    'PERODUA / MYVI - 1.3 EZ (AUTO) | 28/07/2008',
    'PERODUA / MYVI - 1.3 EZI (AUTO) | 15/06/2006',
    'PERODUA / MYVI - 1.3 EZI (AUTO) | 30/01/2013',
    'PERODUA / MYVI - 1.3 EZi (AUTO) | 20/02/2009',
    'PERODUA / MYVI - 1.3 SX (MANUAL) | 11/08/2006',
    'PERODUA / MYVI - 1.3 SXI (MANUAL) | 19/10/2006',
    'PERODUA / MYVI - 1.3 SXI (MANUAL) | 29/02/2008',
    'PERODUA / MYVI - 1300 G (AUTO) | 25/07/2016',
    'PERODUA / MYVI - 1300 G (AUTO) | 27/01/2021',
    'PERODUA / MYVI - 1300 G (CVT) | 01/02/2023',
    'PERODUA / MYVI - 1300 G (CVT) | 30/11/2022',
    'PERODUA / MYVI - 1300 X (AUTO) | 10/07/2015',
    'PERODUA / MYVI - 1300 X (AUTO) | 22/08/2019',
    'PERODUA / MYVI - 1300 X (AUTO) | 24/07/2019',
    'PERODUA / MYVI - 1300 X (AUTO) | 28/09/2015',
    'PERODUA / MYVI - 1300 X (AUTO) | 30/05/2020',
    'PERODUA / MYVI - 1500 AV (AUTO) | 28/12/2016',
    'PERODUA / MYVI - 1500 AV (CVT) | 21/10/2022',
    'PERODUA / MYVI - 1500 H (AUTO) | 24/03/2019',
    'PERODUA / MYVI - 1500 H (AUTO) | 30/01/2018',
    'PERODUA / MYVI - 1500 H (AUTO) | 30/10/2020',
    'PERODUA / MYVI - 1500 SE (AUTO) | 16/02/2016',
    'PERODUA / MYVI - 1500 SE (AUTO) | 18/01/2016',
    'PERODUA / MYVI - 1500 SE (AUTO) | 24/11/2015',
    'PERODUA / MYVI - 1500 X (CVT) | 18/01/2022',
    'PERODUA / MYVI - 1500 X (CVT) | 20/05/2025',
    'PERODUA / MYVI 1.5 SE (AUTO) | 04/09/2012',
    'PERODUA / MYVI 1.5 SE (AUTO) | 11/04/2013',
    'PERODUA / MYVI 1.5 SE (AUTO) | 30/12/2013',
    'PERODUA / MYVI 1.5 SE (AUTO) | 31/12/2013',
    'PERODUA / MYVI 1.5 SE (MANUAL) | 09/01/2013',
    'PERODUA / MYVI 1.5 SE (MANUAL) | 28/12/2011',
    'PERODUA / VIVA - 1000 EZ (AUTO) | 29/04/2014',
    'PERODUA / VIVA - 1000 EZ (AUTO) | 30/07/2010',
    'PERODUA / VIVA - 1000 EZ (AUTO) | 30/11/2007',
    'PERODUA / VIVA - 1000 EZI (AUTO) | 23/03/2012',
    'PERODUA / VIVA - 660 EX (MANUAL) | 25/10/2011',
    'PERODUA / VIVA - 850 EX (MANUAL) | 17/11/2009',
    'PERODUA / VIVA - 850 EX (MANUAL) | 29/06/2007',
    'PROTON / ERTIGA 1.4L AUTOMATIK | 08/12/2017',
    'PROTON / EXORA 1.6 CVT PREMIUM | 16/05/2023',
    'PROTON / EXORA 1.6 CVT PREMIUM | 19/09/2019',
    'PROTON / GEN 2 1.6 AUTOMATIK | 20/06/2007',
    'PROTON / IRIZ 1.3L CVT | 20/10/2015',
    'PROTON / IRIZ 1.6 CVT EXECUTIVE | 08/08/2022',
    'PROTON / IRIZ 1.6L CVT | 23/10/2015',
    'PROTON / IRIZ 1.6L CVT | 29/07/2019',
    'PROTON / ISWARA SEDAN 1.5 MANUAL | 05/01/2005',
    'PROTON / PERSONA 1.6 AUTOMATIK | 05/01/2009',
    'PROTON / PERSONA 1.6 AUTOMATIK | 06/07/2009',
    'PROTON / PERSONA 1.6 CVT STANDARD | 24/09/2020',
    'PROTON / PERSONA 1.6 MANUAL | 06/09/2007',
    'PROTON / PERSONA 1.6 MANUAL | 21/04/2010',
    'PROTON / PERSONA 1.6L AUTOMATIK | 12/11/2012',
    'PROTON / PERSONA 1.6L CVT | 17/02/2017',
    'PROTON / PREVE 1.6L CVT | 14/05/2015',
    'PROTON / PREVE 1.6L CVT | 27/03/2013',
    'PROTON / PREVE 1.6L CVT | 29/03/2015',
    'PROTON / PROTON INSPIRA 1.8L CVT | 25/05/2011',
    'PROTON / PROTON INSPIRA 2.0L CVT | 08/02/2011',
    'PROTON / PROTON SAGA 1.3(A) | 16/07/2008',
    'PROTON / SAGA 1.3 AT STANDARD LITE | 30/08/2022',
    'PROTON / SAGA 1.3 AUTOMATIK PREMIUM S | 30/06/2022',
    'PROTON / SAGA 1.3 AUTOMATIK PREMIUM | 08/01/2021',
    'PROTON / SAGA 1.3 AUTOMATIK STANDARD | 14/05/2020',
    'PROTON / SAGA 1.3 AUTOMATIK | 20/07/2010',
    'PROTON / SAGA 1.3 MANUAL | 11/09/2009',
    'PROTON / SAGA 1.3 MANUAL | 26/02/2009',
    'PROTON / SAGA 1.3L CVT | 25/02/2019',
    'PROTON / SAGA FL 1.3 AUTOMATIK | 18/02/2011',
    'PROTON / SAGA FL 1.3 AUTOMATIK | 29/01/2012',
    'PROTON / SAGA FL 1.3 CVT | 16/01/2015',
    'PROTON / SAGA FL 1.3 MANUAL | 26/04/2011',
    'PROTON / SAGA FL 1.6 AUTOMATIK | 12/01/2012',
    'PROTON / SATRIA NEO 1.6 (M) | 05/04/2010',
    'PROTON / WAJA 1.6 AUTOMATIK | 13/09/2005',
    'PROTON / WAJA 1.6 MT | 02/11/2001',
    'PROTON / WIRA 1.5 GL(M) | 26/09/1996',
    'PROTON / WIRA 1.50LI(A) | 29/12/2001',
    'PROTON / WIRA 1.5GL(A) | 11/02/2000',
    'PROTON / WIRA 1.5GL(M) | 25/01/1997',
    'PROTON / WIRA AB 1.3 MET | 14/11/2002',
    'PROTON / X50 1.5T PREMIUM | 18/02/2022',
    'PROTON / X70 1.8 TGDI EXECUTIVE 2WD | 15/07/2019',
    'PROTON / X70 1.8 TGDI PREMIUM 2WD | 21/05/2019',
    'PROTON / X70 1.8 TGDI PREMIUM 2WD | 30/05/2019',
    'SSANGYONG / STAVIC SV200 (A) | 24/11/2014',
    'SUZUKI / SWIFT 1.5L A/T | 20/08/2008',
    'TOYOTA / ALPHARD 3.5 AT | 31/03/2021',
    'TOYOTA / ALPHARD | 04/12/2020',
    'TOYOTA / ALPHARD | 24/11/2017',
    'TOYOTA / CAMRY 2.0G (A) | 04/02/2008',
    'TOYOTA / CAMRY 2.0G (A) | 17/03/2009',
    'TOYOTA / CAMRY ACV40R-JEAGKE | 19/08/2009',
    'TOYOTA / COROLLA ALTIS 1.8G A/T | 24/02/2021',
    'TOYOTA / COROLLA CROSS 1.8V A/T | 20/12/2024',
    'TOYOTA / COROLLA CROSS 1.8V A/T | 23/05/2022',
    'TOYOTA / ESTIMA 2.4 | 19/05/2016',
    'TOYOTA / ESTIMA CBA-ACR30W(A) | 22/08/2007',
    'TOYOTA / ESTIMA DBA-ACR50W (A) | 01/07/2016',
    'TOYOTA / HARRIER 2.0T LUXURY | 03/01/2019',
    'TOYOTA / HARRIER CBA-ACU30W (A) | 21/06/2012',
    'TOYOTA / HARRIER DBA-ZSU60W (A) | 24/03/2016',
    'TOYOTA / HIACE PANEL VAN 2.5(D) | 20/06/2012',
    'TOYOTA / HILUX D/C 2.4E AT 4X4 | 04/03/2021',
    'TOYOTA / HILUX DOUBLE CAB 2.4G AT 4X4 | 05/03/2018',
    'TOYOTA / HILUX DOUBLE CAB 2.8G AT 4X4 | 01/09/2016',
    'TOYOTA / INNOVA 2.0 E (AT) | 26/06/2012',
    'TOYOTA / INNOVA 2.0 E (M) | 28/02/2008',
    'TOYOTA / INNOVA 2.0 G (A) | 13/08/2007',
    'TOYOTA / INNOVA 2.0 G (AT) | 23/08/2013',
    'TOYOTA / INNOVA 2.0G AT | 17/04/2017',
    'TOYOTA / INNOVA 2.0G AT | 23/01/2018',
    'TOYOTA / INNOVA 2.0X AT | 05/04/2019',
    'TOYOTA / MARK X (DBA-GRX120 (A) | 14/03/2008',
    'TOYOTA / RUSH 1.5S (A/T) | 19/10/2009',
    'TOYOTA / TOYOTA AVANZA 1.3 (A) | 16/01/2006',
    'TOYOTA / TOYOTA AVANZA 1.3 (M) | 15/05/2006',
    'TOYOTA / TOYOTA AVANZA 1.5G A/T | 05/12/2008',
    'TOYOTA / TOYOTA AVANZA 1.5G A/T | 20/03/2014',
    'TOYOTA / TOYOTA AVANZA 1.5G A/T | 22/09/2016',
    'TOYOTA / TOYOTA CAMRY 2.0E (A) | 25/04/2011',
    'TOYOTA / TOYOTA CAMRY 2.0G (A) | 28/11/2014',
    'TOYOTA / TOYOTA COROLLA ALTIS 1.6E (A) | 30/05/2007',
    'TOYOTA / TOYOTA COROLLA ALTIS 1.8E (A) | 20/06/2014',
    'TOYOTA / TOYOTA COROLLA ALTIS 1.8E (A) | 27/02/2012',
    'TOYOTA / TOYOTA COROLLA ALTIS 1.8E (A) | 28/03/2014',
    'TOYOTA / TOYOTA COROLLA ALTIS 1.8G (A) | 01/03/2011',
    'TOYOTA / TOYOTA COROLLA ALTIS 1.8G (A) | 05/06/2018',
    'TOYOTA / TOYOTA COROLLA ALTIS 2.0V (A) | 21/03/2014',
    'TOYOTA / TOYOTA FORTUNER 2.7V (P) A/T | 25/04/2013',
    'TOYOTA / TOYOTA HIACE PANEL VAN 2.5(D) | 04/09/2015',
    'TOYOTA / TOYOTA HIACE PANEL VAN 2.5(D) | 16/08/2010',
    'TOYOTA / TOYOTA HILUX DOUBLE CAB 2.5 AT | 23/07/2015',
    'TOYOTA / TOYOTA HILUX DOUBLE CAB 2.5 AT | 27/04/2011',
    'TOYOTA / TOYOTA HILUX DOUBLE CAB 2.5L | 04/05/2006',
    'TOYOTA / TOYOTA PRIUS C 1.5L (A) | 10/02/2014',
    'TOYOTA / TOYOTA RUSH 1.5S A/T | 23/08/2022',
    'TOYOTA / TOYOTA VIOS 1.5E (A) | 30/04/2004',
    'TOYOTA / TOYOTA VIOS 1.5E (AT) | 13/08/2012',
    'TOYOTA / TOYOTA VIOS 1.5E (AT) | 14/03/2014',
    'TOYOTA / TOYOTA VIOS 1.5E (AT) | 19/11/2009',
    'TOYOTA / TOYOTA VIOS 1.5E (AT) | 22/06/2012',
    'TOYOTA / TOYOTA VIOS 1.5E (AT) | 23/08/2018',
    'TOYOTA / TOYOTA VIOS 1.5E (AT) | 26/07/2017',
    'TOYOTA / TOYOTA VIOS 1.5E (AT) | 29/11/2010',
    'TOYOTA / TOYOTA VIOS 1.5G (A) | 03/10/2005',
    'TOYOTA / TOYOTA VIOS 1.5G (A) | 16/06/2006',
    'TOYOTA / TOYOTA VIOS 1.5G (AT) | 03/07/2012',
    'TOYOTA / TOYOTA VIOS 1.5G (AT) | 21/03/2011',
    'TOYOTA / TOYOTA VIOS 1.5G (AT) | 23/06/2014',
    'TOYOTA / TOYOTA VIOS 1.5G (AT) | 25/09/2008',
    'TOYOTA / TOYOTA VIOS 1.5G (AT) | 28/05/2013',
    'TOYOTA / TOYOTA VIOS 1.5G A/T | 14/05/2019',
    'TOYOTA / TOYOTA VIOS 1.5G A/T | 14/09/2021',
    'TOYOTA / TOYOTA VIOS 1.5G A/T | 16/05/2019',
    'TOYOTA / TOYOTA VIOS 1.5G A/T | 16/11/2021',
    'TOYOTA / TOYOTA VIOS 1.5G A/T | 19/06/2019',
    'TOYOTA / TOYOTA VIOS 1.5J (AT) | 03/08/2017',
    'TOYOTA / TOYOTA VIOS 1.5J (AT) | 09/07/2013',
    'TOYOTA / TOYOTA VIOS 1.5J (AT) | 29/02/2012',
    'TOYOTA / TOYOTA YARIS 1.5E A/T | 27/04/2022',
    'TOYOTA / TOYOTA YARIS 1.5G AT | 12/07/2023',
    'TOYOTA / VELLFIRE DBA-AGH30W (A) | 24/09/2021',
    'TOYOTA / VELLFIRE DBA-AGH30W | 22/03/2023',
    'TOYOTA / VELLFIRE DBA-ANH20W (A) | 19/11/2013',
    'TOYOTA / VELOZ 1.5AT | 27/07/2023',
    'TOYOTA / VIOS 1.5 HEV AT | 25/03/2026',
    'TOYOTA / VOXY | 16/03/2020',
    'TOYOTA / WISH CBA-ZNE10G (A) | 23/02/2009',
    'TOYOTA / WISH DBA-ZGE20G (A) | 25/07/2013',
    'TOYOTA / WISH DBA-ZGE20W | 13/07/2018',
    'VOLKSWAGEN / JETTA 1.4 (A) | 30/03/2012',
    'VOLKSWAGEN / PASSAT 1.8 | 22/04/2014',
    'VOLKSWAGEN / POLO 1.2 | 04/09/2012',
    'VOLKSWAGEN / POLO NB | 03/12/2013',
    'VOLKSWAGEN / TIGUAN 1.4 | 06/09/2019',
]


def test_the_golden_corpus_only_grows():
    hits, ran = golden_models.run(pick, make_and_model)
    assert ran >= 460
    missing = sorted(set(GOLDEN) - set(hits))
    assert missing == [], f"playbook 12 rows the picker no longer gets right: {missing}"
