"""The Adjuster Report step: the pure report JSON (report_spec) and the page driver against a local stand-in for dsp_estmain."""
from datetime import date

import pytest

from autopilot_worker.create_spec import SpecError
from autopilot_worker.merimen_report import MerimenReport
from autopilot_worker.report_spec import build_report, driving_exp, impact_of, labour_rx, nric_dob_gender, state_name
from test_create_spec import case_data
from test_merimen_create import LOGGED_IN, browser  # noqa: F401  (fixture)

TODAY = date(2026, 11, 27)
WS = {"slot": 1, "name": "Bengkel Kereta Sinar Gemilang (HQ)", "place": "Bengkel Kereta Sinar Gemilang, Kemaman"}
NAMES = ["Rear Bumper", "Boot Lid", "Rear Panel", "Tail Lamp LH"]


def report_case():
    d = case_data()
    d["client_vehicle"].update(engine_no="k3ve123456", jpj_log_book_no="", colour="Silver", odometer="169,199")
    d["client_vehicle"]["owner"].update(address="No 1 Jalan Satu", state="Pahang", city="Kuantan", postcode="25000", dob="", gender="")
    d["police"].update(report_datetime="2026-09-07 23:10", station="", loss_state="Pahang Darul Makmur", loss_city="Kuantan", loss_postcode="25050")
    d["at_fault"]["driver"] = {"name": "Ali Bin Abu", "nric": "900101-03-5531", "address": "Lot 2 Kg Dua", "phone": "+60 13-999 8888",
                               "dob": "", "gender": "", "state": "Terengganu", "city": "Kemaman", "postcode": "24000"}
    d["total_loss"] = False
    return d


def test_report_json_follows_playbook_04():
    D = build_report(report_case(), case_id="22322999", ext_id="9800111", workshop=WS, photo_names=NAMES, today=TODAY)
    assert D["adjFile"] == "EXT/22322999/TP" and D["reserve"] == "10000.00" and D["TL"] == "No"
    assert D["police"] == "TRAFIKKUANTAN/008375/26" and D["policeDate"] == "07/09/2026" and D["policeTimeBand"] == "23"
    assert D["policeStation"] == "TRAFIK KUANTAN" and D["stationGuessed"]  # no station in the report: placeholder, flagged for a person
    assert D["lossDescCat"] == "Head to Rear" and D["lossState"] == "Pahang"
    i, c = D["insDriver"], D["claimant"]
    assert (i["dob"], i["gender"], i["exp"], i["phone"], i["state"]) == ("01/01/1990", "Male", "18", "0139998888", "Terengganu")
    assert D["insured"]["name"] == "MUHAMMAD RAKHIMIE" and D["insured"]["addr"] == "Lot 2 Kg Dua, 24000 KEMAMAN, Terengganu"  # insured address = at-fault party's
    assert (c["dob"], c["gender"], c["state"]) == ("24/01/1977", "Female", "Pahang")
    assert D["clmDriver"]["name"] == c["name"]  # no separate driver: the claimant drove
    v = D["veh"]
    assert (v["eng"], v["jpjLogbook"], v["jpjReg"], v["cc"], v["odo"], v["labour"]) == ("K3VE123456", "-", "24/11/2015", "1495", "169199", "5 DR HATCH")


def test_dcd4004_owner_fixes_2026_11_29():
    """Owner's DCD4004 review: insured address from the at-fault driver's police report, odometer from the photo, Inspected At = name + town."""
    d = report_case()
    d["at_fault"]["owner"] = {"name": "Ali Bin Abu", "nric": "900101-03-5531", "address": "CT-15-11 CAMBRIDGE TOWER, 63000 CYBERJAYA",
                              "state": "Selangor", "city": "Cyberjaya", "postcode": "63000", "phone": "", "dob": "", "gender": ""}
    D = build_report(d, case_id="1", ext_id="2", workshop=WS, photo_names=NAMES, today=TODAY)
    for who in ("insured", "insDriver"):  # never the policy's Cyberjaya address
        assert (D[who]["addr"], D[who]["city"], D[who]["postcode"]) == ("Lot 2 Kg Dua, 24000 KEMAMAN, Terengganu", "Kemaman", "24000")
        assert D[who]["state"] == "Terengganu"
    assert D["inspectAt"] == "Bengkel Kereta Sinar Gemilang, Kemaman"
    assert not any("odometer" in g or "Inspected" in g for g in D["cityGuessed"])
    # the police report gives no street: the policy street, said on the case
    d["at_fault"]["driver"].update(address="")
    D = build_report(d, case_id="1", ext_id="2", workshop=WS, photo_names=NAMES, today=TODAY)
    # the report's town still wins (Kemaman), only the missing street comes from the policy, said on the case
    assert (D["insured"]["city"], D["insured"]["postcode"]) == ("Kemaman", "24000") and D["insured"]["addr"].startswith("CT-15-11")
    assert any(g.startswith("insured street from the policy") for g in D["cityGuessed"])
    # photo unreadable: 0, and the case says so; workshop town unknown: name without (HQ), and the case says so
    d = report_case()
    d["client_vehicle"]["odometer"] = ""
    D = build_report(d, case_id="1", ext_id="2", workshop={"slot": 1, "name": "Bengkel Kereta Sinar Gemilang (HQ)"}, photo_names=NAMES, today=TODAY)
    assert D["veh"]["odo"] == "0" and any(g.startswith("odometer 0") for g in D["cityGuessed"])
    # owner 2026-11-30 (NCH5773): a playbook 02 workshop gets its town even with no Lookup row
    assert D["inspectAt"] == "Bengkel Kereta Sinar Gemilang, Kemaman"
    D = build_report(d, case_id="1", ext_id="2", workshop={"slot": 1, "name": "Bengkel Baru Jaya (HQ)"}, photo_names=NAMES, today=TODAY)
    assert D["inspectAt"] == "Bengkel Baru Jaya" and any(g.startswith("Inspected At") for g in D["cityGuessed"])
    from autopilot_worker.report_spec import inspect_at_of
    assert inspect_at_of({"name": "Bengkel Ali, Ahmad & Sons (HQ)"}) == ("Bengkel Ali, Ahmad & Sons", False)  # a comma is no town
    assert inspect_at_of({"name": "Bengkel X (HQ)", "address": "Kemaman"}) == ("Bengkel X, Kemaman", True)
    # the stored Lookup row belongs to another workshop (the case's workshop changed after the create): never its name or town
    assert inspect_at_of({"name": "Bengkel B", "place": "Bengkel A, Kemaman"}) == ("Bengkel B", False)
    assert inspect_at_of({"name": "Sinar Gemilang", "place": "Bengkel Kereta Sinar Gemilang, Kemaman"}) == ("Bengkel Kereta Sinar Gemilang, Kemaman", True)
    assert inspect_at_of({"name": "Bengkel Kereta Sinar", "place": "Bengkel Kereta Sinar Gemilang, Kemaman"}) == ("Bengkel Kereta Sinar Gemilang, Kemaman", True)
    # a policy street without state / city keeps the street and takes the report's town
    d2 = report_case()
    d2["at_fault"]["owner"] = {"name": "Ali Bin Abu", "nric": "900101-03-5531", "address": "No 5 Jalan X", "state": "", "city": "", "postcode": "",
                               "phone": "", "dob": "", "gender": ""}
    d2["at_fault"]["driver"].update(address="")
    D2 = build_report(d2, case_id="1", ext_id="2", workshop=WS, photo_names=NAMES, today=TODAY)
    assert D2["insured"]["city"] == D2["insDriver"]["city"] and D2["insured"]["state"] == D2["insDriver"]["state"]
    assert D2["insured"]["addr"] == D2["insDriver"]["addr"] == "No 5 Jalan X"
    assert any(g.startswith("insured street from the policy") for g in D2["cityGuessed"])
    from autopilot_worker.report_spec import address_set
    rep = {"addr": "Lot 2 Kg Dua", "state": "", "city": "", "postcode": "", "cityGuessed": "", "pcGuessed": ""}
    pol = {"addr": "CT-15-11", "state": "Selangor", "city": "Cyberjaya", "postcode": "63000", "cityGuessed": "", "pcGuessed": ""}
    out, notes = address_set(rep, pol)  # report street with no town: the street stays, the town comes from the policy, said
    assert (out["addr"], out["city"], out["postcode"]) == ("Lot 2 Kg Dua", "Cyberjaya", "63000") and notes[0].startswith("insured town from the policy")
    guessed = dict(rep, state="Terengganu Darul Iman", city="Kuala Terengganu", postcode="20000", cityGuessed="state", pcGuessed="x")
    out, _n = address_set(guessed, dict(pol, state="Terengganu Darul Iman", city="Kemaman", postcode="24000"))
    assert (out["city"], out["postcode"]) == ("Kemaman", "24000")  # a guessed town never beats the policy's real one
    # DCD4004: the town only inside the police report's street text is the report's town, never the policy's Cyberjaya
    dcd = {"addr": "LOT 20673K TAMAN PERMINT PERDANA KG BATIN SEBERANG TAKIR, 21300 KUALA TERENGGANU, TERENGGANU", "state": "Terengganu Darul Iman",
           "city": "Kuala Terengganu", "postcode": "21300", "cityGuessed": "postcode", "pcGuessed": ""}
    out, _n = address_set(dcd, pol)
    assert (out["city"], out["postcode"]) == ("Kuala Terengganu", "21300")
    # report: Terengganu street, state only (city = the state-capital guess); policy in Selangor: never a Selangor town on a Terengganu street
    ter = dict(rep, state="Terengganu Darul Iman", city="Kuala Terengganu", postcode="20000", cityGuessed="state")
    out, notes = address_set(ter, pol)
    assert out["state"] == "Terengganu Darul Iman" and out["city"] == "Kuala Terengganu" and notes == []
    # report city with no state field (the state is filled from the town by _person; even without it, a policy town is never taken)
    nost = dict(rep, city="Kuala Terengganu", postcode="21300")
    out, notes = address_set(nost, pol)
    assert (out["city"], out["postcode"]) == ("Kuala Terengganu", "21300") and notes == []
    from autopilot_worker.report_spec import _person
    kl = _person({"name": "A", "address": "No 3 Jalan Kuala Lumpur", "city": "Kuantan"}, TODAY)
    kb = _person({"name": "A", "address": "No 3 Jalan Kuala Lumpur", "city": "Kampung Batin"}, TODAY)
    assert kb["state"] == ""  # an unknown town with no postcode: no state from the street (the policy fills it for the same town)
    assert kl["state"] == "Pahang"  # the town's own state, never the town a street is named after
    pz = _person({"name": "A", "address": "LOT 20673K TAMAN PERMINT", "city": "Kuala Terengganu", "postcode": "21300"}, TODAY)
    assert pz["state"] and pz["cityGuessed"] == "town"  # filled from the town, and said on the case
    pcg = dict(rep, addr="-", state="Terengganu Darul Iman", city="Kemaman", postcode="24000", cityGuessed="postcode")
    out, _n = address_set(pcg, pol)  # street from the policy, town guessed from the report's postcode: the guess note stays
    assert out["addr"] == "CT-15-11" and out["city"] == "Kemaman" and out["cityGuessed"] == "postcode"
    kt = dict(rep, state="Terengganu Darul Iman", city="Kuala Terengganu", postcode="20000", pcGuessed="postcode 20000 (main postcode of Kuala Terengganu)")
    out, _n = address_set(kt, dict(pol, city="Kuala Terengganu", state="Terengganu Darul Iman", postcode="21300"))
    assert out["postcode"] == "21300" and out["pcGuessed"] == ""  # the policy's real postcode for the same town beats the main-postcode guess
    kb = dict(rep, addr="LOT 1", city="Kampung Batin")  # a town the postcode table does not know, no state: the policy's state for the same town
    out, notes = address_set(kb, dict(pol, city="Kampung Batin", state="Terengganu Darul Iman", postcode="21300"))
    assert (out["state"], out["postcode"]) == ("Terengganu Darul Iman", "21300") and notes[0].startswith("insured state and postcode from the policy")
    D = build_report(d, case_id="1", ext_id="2", workshop=WS, photo_names=NAMES, extras={"odometer": "169199"}, today=TODAY)
    assert D["veh"]["odo"] == "169199"
    for raw in ("169199.5", "169,199.5 km", "169,199", "169199.5km", "169,199.50", "169.199", "169199 km (trip 12.3)", "ODO 169,199 / TRIP 45.6", "169199 345.6"):
        assert build_report(d, case_id="1", ext_id="2", workshop=WS, photo_names=NAMES, extras={"odometer": raw}, today=TODAY)["veh"]["odo"] == "169199"
    for raw in ("169 199 km", "ODO 169 199"):
        assert build_report(d, case_id="1", ext_id="2", workshop=WS, photo_names=NAMES, extras={"odometer": raw}, today=TODAY)["veh"]["odo"] == "169199"
    two = build_report(d, case_id="1", ext_id="2", workshop=WS, photo_names=NAMES, extras={"odometer": "199 345.6"}, today=TODAY)
    assert two["veh"]["odo"] == "199" and "another number" in str(two)  # two numbers: the first, and a person checks it


def test_report_stops_only_for_missing_data_and_no_colour_answer():
    # plan #178 §3: no photo name shows the impact -> side, said in the report line (never impact_unknown)
    D = build_report(report_case(), case_id="1234", ext_id="5678", workshop=WS, photo_names=["Interior"], today=TODAY)
    assert D["impact"] == "side" and any("impact side" in g for g in D["cityGuessed"])
    d = report_case()
    d["client_vehicle"]["colour"] = ""
    with pytest.raises(SpecError) as e:
        build_report(d, case_id="1234", ext_id="5678", workshop=WS, photo_names=NAMES, extras={}, today=TODAY)
    assert e.value.code == "colour_unknown"
    d = report_case()
    d["police"].update(loss_city="", loss_state="", loss_postcode="", place="")  # nothing to tell the city from
    with pytest.raises(SpecError) as e:
        build_report(d, case_id="1234", ext_id="5678", workshop=WS, photo_names=NAMES, today=TODAY)
    assert e.value.code == "missing_data" and "accident city" in e.value.detail
    with pytest.raises(SpecError) as e:
        build_report(report_case(), case_id="1234", ext_id="", workshop=WS, photo_names=NAMES, today=TODAY)
    assert e.value.code == "no_case"


def test_a_missing_city_comes_from_the_postcode_and_is_said():
    # DCD4004 (2026-11-28): the at-fault address had postcode 21300 and no city; owner: never stop on it
    d = report_case()
    d["at_fault"]["driver"].update(city="", postcode="", state="Terengganu Darul Iman",
                                   address="LOT 20673K TAMAN PERMINT PERDANA KG BATIN SEBERANG TAKIR, 21300 TERENGGANU")
    d["police"].update(loss_city="", loss_postcode="25050")
    D = build_report(d, case_id="1234", ext_id="5678", workshop=WS, photo_names=NAMES, today=TODAY)
    assert D["insDriver"]["city"] == "Kuala Terengganu" and D["insDriver"]["postcode"] == "21300"
    assert D["lossCity"] == "Kuantan"
    assert "at-fault driver city Kuala Terengganu (from the postcode)" in D["cityGuessed"]
    assert any(g.startswith("accident city Kuantan") for g in D["cityGuessed"])
    full = build_report(report_case(), case_id="1234", ext_id="5678", workshop=WS, photo_names=NAMES, today=TODAY)
    assert [g for g in full["cityGuessed"] if not g.startswith("JPJ log book")] == [] and full["insDriver"]["city"] == "Kemaman"  # a city the bundle gives is never replaced


def test_a_body_type_that_says_only_car_takes_the_labour_type_from_the_model():
    # DCD4004 (2026-11-28): RC body type "MOTOKAR", model "PERODUA / MYVI 1.5 SE (MANUAL)"
    d = report_case()
    d["client_vehicle"].update(body_type="MOTOKAR", model="PERODUA / MYVI 1.5 SE (MANUAL)")
    D = build_report(d, case_id="1234", ext_id="5678", workshop=WS, photo_names=NAMES, today=TODAY)
    assert D["veh"]["labour"] == "5 DR HATCH" and "labour type 5 DR HATCH (from the model)" in D["cityGuessed"]
    d["client_vehicle"].update(model="PROTON SAGA 1.3")
    assert build_report(d, case_id="1234", ext_id="5678", workshop=WS, photo_names=NAMES, today=TODAY)["veh"]["labour"] == "4 DR|SALOON"
    d["client_vehicle"].update(model="PERODUA ALZA 1.5")
    assert build_report(d, case_id="1234", ext_id="5678", workshop=WS, photo_names=NAMES, today=TODAY)["veh"]["labour"] == "MPV"
    d["client_vehicle"].update(model="ZZZ UNKNOWN")
    D = build_report(d, case_id="1234", ext_id="5678", workshop=WS, photo_names=NAMES, today=TODAY)
    assert D["veh"]["labour"] == "4 DR|SALOON" and any("unknown" in g for g in D["cityGuessed"])


def test_an_empty_accident_postcode_takes_the_towns_main_postcode():
    # DCD4004 (2026-11-28): place "KM 362.8 LPT2", city Dungun, no postcode; Merimen refused the empty sleAPcode
    d = report_case()
    d["police"].update(loss_city="Dungun", loss_state="Terengganu Darul Iman", loss_postcode="", place="KM 362.8 LPT2")
    D = build_report(d, case_id="1234", ext_id="5678", workshop=WS, photo_names=NAMES, today=TODAY)
    assert D["lossPostcode"] == "23000" and "accident postcode 23000 (from main postcode of Dungun)" in D["cityGuessed"]
    from autopilot_worker.my_postcode import postcode_for
    assert postcode_for("Kuala Terengganu") == "20000" and postcode_for("Dungun", "Selangor Darul Ehsan") == "" and postcode_for("Nowhere") == ""


def test_guess_city_order():
    from autopilot_worker.my_postcode import guess_city
    assert guess_city(postcode="", state="", address="NO 3 JALAN BESAR, 20400 KUALA TERENGGANU") == ("Kuala Terengganu", "Terengganu Darul Iman", "address")
    assert guess_city(postcode="21600", state="Terengganu Darul Iman", address="KG X") == ("Marang", "Terengganu Darul Iman", "postcode")
    assert guess_city(postcode="25000", state="Terengganu Darul Iman", address="KG X") == ("Kuala Terengganu", "Terengganu Darul Iman", "state")
    assert guess_city(postcode="", state="", address="KG X") == ("", "", "")


def test_helpers():
    assert nric_dob_gender("060907110019", TODAY) == ("07/09/2006", "Male")
    assert nric_dob_gender("770124115274", TODAY) == ("24/01/1977", "Female")
    assert nric_dob_gender("A1234567", TODAY) == ("", "")
    assert driving_exp("01/12/1990", TODAY) == "17" and driving_exp("", TODAY) == "10"
    assert impact_of(["Front Bumper", "Bonnet", "Head Lamp RH"]) == "front"
    assert impact_of(["Front Bumper", "Fender RH", "Front Door RH"]) == "side"  # a front corner is Head to Side
    assert impact_of(["Rear Bumper", "Front Bumper"]) is None
    assert labour_rx("SEDAN") == "4 DR|SALOON" and labour_rx("MPV") == "MPV" and labour_rx("") is None
    assert state_name("Penang") == "Pulau Pinang (Island)" and state_name("Kedah") == "Kedah"


# --- the page: a cut-down dsp_estmain with the owner's field names -------------------------------------------------------------------------
FORM = """<html><head><style>.req{background:rgb(242,204,204)}</style></head><body><form>
<input name=sleFILENO><input name=sleASGMT><input name=sleINSPECT class=req><input name=sleNUM_REPDAYS><textarea name=mleINSPECTAT></textarea><input name=sleRESERVE>
<input name=slePoliceRef><input name=slePOLICERPTDT><select name=slePOLICERPTTM><option value="">-</option><option value=23>23:00 - 23:59</option></select>
<input name=vaCDPOLICESTATION><input name=slePOLICEDCODE>
<select name=ddlbFault><option value="">-</option><option value=2>Third Party</option></select>
<select name=ddlbDAMTYPE><option value="">-</option><option value=1>Collision</option></select>
<select name=ddlbLossDesc><option value="">-</option><option value=a>Collision- Head to Rear (TP Hit Insured)</option><option value=b>Collision- Head to Rear (Insured Hit TP)</option></select>
<textarea name=mleLossDesc></textarea><input type=button name=AddLD onclick="var s=document.querySelector('[name=ddlbLossDesc]');document.querySelector('[name=mleLossDesc]').value=s.options[s.selectedIndex].text.toUpperCase()">
<input name=sleAccPlace><select name=ddlbLocClaim><option value="">-</option><option value=1>City Road</option></select>
<input name=sleInm><input name=sleIID1><input name=sleIDOB><select name=sleIGender><option value="">-</option><option>Female</option><option>Male</option></select>
<input name=sleIAddr1 class=req><select name=ddlbIState><option value="">-</option><option>Terengganu Darul Iman</option></select>
<input name=sleDnm><input name=sleDID1><input name=sleDDOB><select name=sleDGender><option value="">-</option><option>Female</option><option>Male</option></select>
<input name=sleCLMnm><input name=sleCLMID1><select name=sleCLMGender><option value="">-</option><option>Female</option><option>Male</option></select>
<select name=sleCLMPhone1pref><option value="">-</option><option>6012-</option><option>6013-</option></select><input name=sleCLMPhone1>
<input name=sleENGNO><input name=sleJPJREG><select name=ddlbCOLORID class=req><option value="">-</option><option>Silver</option></select>
<input name=sleODO><select name=cbxTL><option value="">-</option><option>Yes</option><option>No</option></select>
<input type=radio name=rbLABTYPE onclick="document.querySelector('[name=ddlbLABTYPE]').innerHTML='<option value=\\'\\'>-</option><option>THATCHAM 4 DR SALOON</option><option>THATCHAM 5 DR HATCH</option>'">
<select name=ddlbLABTYPE><option value="">-</option></select>
<input name=sleTINTBRAND class=req>
</form><script>
function SaveReport(n){ var bad=['sleINSPECT','sleIAddr1'].filter(function(x){return !document.querySelector('[name='+x+']').value;});
  if (%(reject)s || bad.length) { document.title='rejected'; return; }
  location.href='/claims/index.cfm?fusebox=MTRadjuster&fuseaction=dsp_selection&caseid=22322999&CFID=11&CFTOKEN=22&USID=33&RID=44'; }
</script></body></html>"""


def site(browser, reject="false"):  # noqa: F811
    ctx = browser.new_context()
    seen = {"opened": []}

    def route(r):
        url = r.request.url
        if "fuseaction=dsp_estmain" in url:
            seen["opened"].append("caseid=22322999&extid=9800111" in url)
            r.fulfill(content_type="text/html", body=FORM % {"reject": reject})
        elif "fuseaction=dsp_selection" in url:
            r.fulfill(content_type="text/html", body="<html><body>Select parts</body></html>")
        else:
            r.fulfill(content_type="text/html", body="<html><body>home</body></html>")

    ctx.route("https://www.merimen.com.my/**", route)
    base = ctx.new_page()
    base.goto(LOGGED_IN)
    return ctx, base, seen


def D():
    return build_report(report_case(), case_id="22322999", ext_id="9800111", workshop=WS, photo_names=NAMES, today=TODAY)


def test_fill_reads_back_and_saves_nothing(browser):  # noqa: F811
    ctx, base, seen = site(browser)
    run = MerimenReport(base, timeout_scale=0.05, today="27/11/2026")
    res = run.fill(D())
    page = run.cur
    vals = page.evaluate("""() => { var g = n => { var e = document.querySelector('[name=' + n + ']'); return e.tagName === 'SELECT' ? e.options[e.selectedIndex].text : e.value; };
      return ['sleINSPECT','slePOLICERPTTM','ddlbLossDesc','mleLossDesc','sleIGender','sleDGender','sleCLMGender','sleCLMPhone1pref','sleCLMPhone1','ddlbLABTYPE','ddlbCOLORID','sleIID1'].map(g); }""")
    run.close()
    assert seen["opened"] == [True]
    assert vals[0] == "27/11/2026" and vals[1].startswith("23:")
    assert vals[2] == "Collision- Head to Rear (Insured Hit TP)" and vals[3] == "COLLISION- HEAD TO REAR (INSURED HIT TP)"
    assert vals[4:7] == ["Male", "Male", "Female"]  # exact match: "Female" is never picked for "Male" (it is listed first)
    assert vals[7:9] == ["6012-", "3456789"] and vals[9] == "THATCHAM 5 DR HATCH" and vals[10] == "Silver" and vals[11] == "060907-11-0019"
    assert res.ok and res.missing == []  # sleTINTBRAND stays pink by design and is not counted
    assert any("IPD" in n for n in res.notes)
    ctx.close()


def test_save_lands_on_select_parts(browser):  # noqa: F811
    ctx, base, _ = site(browser)
    res = MerimenReport(base, timeout_scale=0.05, today="27/11/2026").save(D())
    assert res.saved and res.ok and res.code == ""
    ctx.close()


def test_save_rejected_stops_for_a_person(browser):  # noqa: F811
    ctx, base, _ = site(browser, reject="true")
    res = MerimenReport(base, timeout_scale=0.05, today="27/11/2026").save(D())
    assert not res.saved and res.code == "report_rejected"
    ctx.close()


def test_a_case_without_ids_never_opens_a_page(browser):  # noqa: F811
    ctx, base, seen = site(browser)
    d = D()
    d["extid"] = "../x"
    res = MerimenReport(base, timeout_scale=0.05).fill(d)
    assert res.code == "no_case" and seen["opened"] == []
    ctx.close()


def test_workshop_town_is_used_only_for_the_workshop_the_case_was_made_with():
    from types import SimpleNamespace

    from autopilot_worker.__main__ import _CdpDriver
    from autopilot_worker.create_step import FOR_WS

    stored = "Bengkel Ali Jaya, Kuantan" + FOR_WS + "Bengkel Ali Jaya"
    same = SimpleNamespace(workshop=lambda _l: {"name": "Bengkel Ali Jaya"}, workshop_place=lambda: stored)
    assert _CdpDriver._workshop_with_place(same)["place"] == "Bengkel Ali Jaya, Kuantan"
    other = SimpleNamespace(workshop=lambda _l: {"name": "Bengkel Ali"}, workshop_place=lambda: stored)  # workshop changed later
    assert "place" not in _CdpDriver._workshop_with_place(other)
    old = SimpleNamespace(workshop=lambda _l: {"name": "Bengkel Ali Jaya"}, workshop_place=lambda: "Bengkel Ali Jaya, Kuantan")
    assert "place" not in _CdpDriver._workshop_with_place(old)  # no record of which workshop: never guessed


def test_owner_2026_12_09_state_short_name_experience_on_accident_date_coll_type_and_new_vehicle_fields():
    from autopilot_worker.my_postcode import _key
    # one key for the short and the long state names, so a postcode's state matches whichever spelling the report has
    assert _key("Terengganu") == _key("Terengganu Darul Iman") == _key("Terengganu D.I.") == "terengganu"
    assert _key("Wilayah Persekutuan Kuala Lumpur") == _key("Kuala Lumpur")
    assert state_name("Terengganu Darul Iman") == "Terengganu" and state_name("Johor Darul Ta'zim") == "Johor" and state_name("Negeri Sembilan Darul Khusus") == "Negeri Sembilan"
    assert state_name("Pulau Pinang (Mainland)") == "Pulau Pinang (Mainland)"
    # driving experience = full years of age on the accident date - 18, whatever day the report is built
    d = report_case()
    d["police"]["accident_datetime"] = "2026-01-10 14:00"
    d["at_fault"]["driver"].update(nric="900115-03-5531")  # born 15 Jan 1990: 35 on 10 Jan 2026 -> 35-18 = 17 (36 on 15 Jan)
    late = build_report(d, case_id="1", ext_id="2", workshop=WS, photo_names=NAMES)  # built "today" (2026-12-09 or later): age then would be 36
    assert late["insDriver"]["exp"] == "17"
    d["at_fault"]["driver"].update(nric="900110-03-5531")  # birthday on the accident day: 36 -> 18
    assert build_report(d, case_id="1", ext_id="2", workshop=WS, photo_names=NAMES)["insDriver"]["exp"] == "18"
    # Merimen's collision type is "Private Vehicle"; the new RC fields travel when read, stay "" when not
    D = build_report(report_case(), case_id="1", ext_id="2", workshop=WS, photo_names=NAMES, today=TODAY)
    assert D["collType"] == "Private Vehicle" and (D["veh"]["fuel"], D["veh"]["vehClass"], D["veh"]["roadTax"]) == ("", "", "")
    d = report_case()
    d["client_vehicle"].update(fuel="Diesel", veh_class="Private", road_tax_expiry="2027-03-01")
    v = build_report(d, case_id="1", ext_id="2", workshop=WS, photo_names=NAMES, today=TODAY)["veh"]
    assert (v["fuel"], v["vehClass"], v["roadTax"]) == ("Diesel", "Private", "01/03/2027")
    assert state_name("Kuala Lumpur") == "Kuala Lumpur" and state_name("Wilayah Persekutuan Kuala Lumpur") == "Kuala Lumpur"


def test_coll_type_comes_from_the_read_then_the_notes():
    d = report_case()
    assert build_report(d, case_id="1", ext_id="2", workshop=WS, photo_names=NAMES, today=TODAY)["collType"] == "Private Vehicle"
    d["coll_type"] = "Motor Cycle"
    assert build_report(d, case_id="1", ext_id="2", workshop=WS, photo_names=NAMES, today=TODAY)["collType"] == "Motor Cycle"
    d["coll_type"], d["notes"] = "", "the at-fault vehicle is a motosikal"
    assert build_report(d, case_id="1", ext_id="2", workshop=WS, photo_names=NAMES, today=TODAY)["collType"] == "Motor Cycle"


def test_data_json_has_the_mac_shape_for_the_new_fields():
    """tools/batch/step1_example.json: rcModel "MAKE / MODEL", case.veh.fuel + status, Etiqa branch "ET HQ|HQ|Head", full insurer names, tpKind by collType."""
    import json, os
    from autopilot_worker.mac_batch import data_json
    from test_create_spec import PROFILE
    d = report_case()
    d["client_vehicle"].update(status_asal="PEMASANGAN TEMPATAN", fuel="Diesel")
    case = {"plate": "BNN6055", "case_data": d}
    out = data_json(case, profile=PROFILE, workshop={"slot": 1, "name": WS["name"], "place": WS["place"]}, photo_names=NAMES)
    ex = json.load(open(os.path.join(os.path.dirname(__file__), "..", "..", "tools", "batch", "step1_example.json")))
    v = out["case"]["veh"]
    assert " / " in v["rcModel"] and v["rcModel"].startswith(v["make"] + " / ")
    assert (v["fuel"], v["status"]) == ("Diesel", "PEMASANGAN TEMPATAN")
    assert out["case"]["insName"].endswith(("Berhad", "Bhd")) and out["case"]["insCOID"]
    # every key of the example's case/report blocks exists in ours (nested ones too), so the Mac scripts find what they read
    def keys(o, pre=""):
        return {pre + k for k in o} | {x for k, val in o.items() if isinstance(val, dict) for x in keys(val, pre + k + ".")}
    missing = (keys(ex["case"]) - keys(out["case"])) | {"report." + k for k in keys(ex["report"]) - keys(out["report"])}
    assert not missing, sorted(missing)
    d["coll_type"] = "Lorry"
    assert data_json({"plate": "BNN6055", "case_data": d}, profile=PROFILE, workshop={"slot": 1, "name": WS["name"], "place": WS["place"]}, photo_names=NAMES)["report"]["tpKind"] == "lorry"
    d["at_fault"]["policy"]["insurer"] = "Etiqa General Takaful Berhad"
    assert data_json({"plate": "BNN6055", "case_data": d}, profile=PROFILE, workshop={"slot": 1, "name": WS["name"], "place": WS["place"]}, photo_names=NAMES)["case"]["branchMatch"] == "ET HQ|HQ|Head"


def test_front_corner_police_impact_is_head_to_side():
    from autopilot_worker.report_spec import _said_impact
    assert _said_impact({"police": {"impact": "front-left"}}) == "side"
    assert _said_impact({"police": {"impact": "front-right"}}) == "side"
    assert _said_impact({"police": {"impact": "front"}}) == "front"
    assert _said_impact({"police": {"impact": "rear-left"}}) == "rear"


def test_address_and_place_are_in_the_mac_shape():
    from autopilot_worker.report_spec import _acc_place, _full_addr
    assert _full_addr("NO 5 JALAN SATU, TAMAN DUA", "21300", "Kuala Terengganu", "Terengganu") == "NO 5 JALAN SATU, TAMAN DUA, 21300 KUALA TERENGGANU, Terengganu"
    assert _full_addr("NO 5 JALAN SATU, 21300 KUALA TERENGGANU, TERENGGANU", "21300", "Kuala Terengganu", "Terengganu").endswith("21300 KUALA TERENGGANU, TERENGGANU")
    assert _full_addr("NO 5 JALAN SATU, KUALA TERENGGANU, TERENGGANU", "21300", "Kuala Terengganu", "Terengganu") == "NO 5 JALAN SATU, 21300 KUALA TERENGGANU, Terengganu"
    assert _full_addr("-", "", "", "") == "-"
    assert _acc_place("jalan kuala berang, ulu terengganu", "Terengganu") == "JALAN KUALA BERANG, ULU TERENGGANU, TERENGGANU"
    assert _acc_place("KM 5 JALAN X, TERENGGANU", "Terengganu") == "KM 5 JALAN X, TERENGGANU"
    assert _acc_place("KM 5 JALAN X", "Terengganu", "Marang") == "KM 5 JALAN X, MARANG, TERENGGANU"
    assert _acc_place("", "Terengganu") == ""


def test_acc_place_has_three_parts_and_the_postcode_has_sources():
    from autopilot_worker.report_spec import _acc_place, loss_postcode_pick
    assert _acc_place("jalan kuala berang, kg bukit payong", "Terengganu", "Marang") == "JALAN KUALA BERANG, KG BUKIT PAYONG, MARANG, TERENGGANU"
    assert _acc_place("JALAN X, MARANG, TERENGGANU", "Terengganu", "Marang") == "JALAN X, MARANG, TERENGGANU"
    assert _acc_place("JALAN X", "", "") == "JALAN X"
    # (a) printed, (b) a party's address in the same area, (c) the police office, (d) the town's main postcode
    assert loss_postcode_pick("JALAN X", "21600", [], "", "", "") == ("21600", "printed with the accident place")
    assert loss_postcode_pick("JALAN KUALA BERANG, KG BUKIT PAYONG", "", ["NO 3 KG BUKIT PAYONG, 21700 MARANG"], "21600 MARANG", "Marang", "Terengganu")[0] == "21700"
    assert loss_postcode_pick("KM 5 JALAN X", "", ["LOT 1 TAMAN MAJU, 20000 KT"], "21600 MARANG", "Marang", "Terengganu") == ("21600", "the investigating police office")
    pc, src = loss_postcode_pick("KM 5 JALAN X", "", [], "", "Marang", "Terengganu")
    assert pc and src.startswith("main postcode of Marang")


def test_loss_desc_has_no_takaful_special_case():
    from autopilot_worker.report_spec import build_report
    import inspect
    assert "Motor Collision" not in inspect.getsource(build_report)


def test_a_labour_list_with_one_option_is_picked_directly(browser):  # noqa: F811
    # owner 2026-12-09: the list holds one option (the car model fixes it): take it even when its text does not match
    from autopilot_worker.merimen_report import ONLY_OPTION_JS
    page = browser.new_page()
    page.set_content("<select name=ddlbLABTYPE><option value=''>-</option><option value=7>THATCHAM 3 DR COUPE</option></select>"
                     "<select name=two><option value=''>-</option><option value=1>A</option><option value=2>B</option></select>")
    assert page.evaluate(ONLY_OPTION_JS, "ddlbLABTYPE") == 1
    assert page.evaluate("() => document.querySelector('[name=ddlbLABTYPE]').value") == "7"
    assert page.evaluate(ONLY_OPTION_JS, "two") == 0 and page.evaluate("() => document.querySelector('[name=two]').value") == ""
    page.close()


def test_both_paths_fall_back_to_the_only_labour_option():
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[2]
    assert "SVonly('ddlbLABTYPE')" in (root / "tools/mrm-bot/reportpar.mjs").read_text()
    assert "ONLY_OPTION_JS" in (root / "worker/autopilot_worker/merimen_report.py").read_text()


def test_follow_up_address_tail_area_part_phones_and_jpj_note():
    from autopilot_worker.report_spec import _acc_place, _full_addr, loss_postcode_pick
    # the print has the postcode but no town / state: both are added, the village between street and postcode stays
    assert _full_addr("NO 5 JALAN SATU, TAMAN DUA, 21300", "21300", "Kuala Terengganu", "Terengganu") == "NO 5 JALAN SATU, TAMAN DUA, 21300 KUALA TERENGGANU, Terengganu"
    assert _full_addr("NO 5 JALAN SATU, TAMAN DUA, 21300 KUALA TERENGGANU", "21300", "Kuala Terengganu", "Terengganu") == "NO 5 JALAN SATU, TAMAN DUA, 21300 KUALA TERENGGANU, Terengganu"
    assert _full_addr("NO 5 JALAN SATU, 21300 KUALA TERENGGANU, TERENGGANU", "21300", "Kuala Terengganu", "Terengganu").endswith("21300 KUALA TERENGGANU, TERENGGANU")
    # no postcode in the print: the postcode and town are added after the whole print
    assert _full_addr("LOT 1 KG BARU, TAMAN INDAH", "21300", "Kuala Terengganu", "Terengganu") == "LOT 1 KG BARU, TAMAN INDAH, 21300 KUALA TERENGGANU, Terengganu"
    # four parts when a statement names the area, three when not
    assert _acc_place("JALAN KUALA BERANG", "Terengganu", "Marang", "KG BATU 14") == "JALAN KUALA BERANG, KG BATU 14, MARANG, TERENGGANU"
    assert _acc_place("JALAN KUALA BERANG, KG BATU 14", "Terengganu", "Marang", "KG BATU 14") == "JALAN KUALA BERANG, KG BATU 14, MARANG, TERENGGANU"
    assert _acc_place("JALAN KUALA BERANG", "Terengganu", "Marang", "") == "JALAN KUALA BERANG, MARANG, TERENGGANU"
    # the area named by the statements counts as "same area" for a party's address
    assert loss_postcode_pick("JALAN X KG BATU TIGABELAS", "", ["LOT 3 KG BATU TIGABELAS, 21700 MARANG"], "20000", "Marang", "Terengganu")[0] == "21700"
    # transmission words on the RC
    from autopilot_worker.create_spec import transmission_of
    assert [transmission_of(x) for x in ("VIVA 1.0 (AUTO)", "ALTIS 1.8 4AT", "CITY 1.5 E-CVT", "AXIA 1.0 5MT", "MYVI")] == ["Auto", "Auto", "Auto", "Manual", ""]


def test_a_shorter_reader_city_becomes_the_postcodes_town_and_a_different_town_is_kept():
    from autopilot_worker.my_postcode import fix_city
    assert fix_city("Terengganu", "21300", "Terengganu") == ("Kuala Terengganu", "short form")
    assert fix_city("", "21300", "") == ("Kuala Terengganu", "empty")
    assert fix_city("Kuala Terengganu", "21300", "Terengganu") == ("Kuala Terengganu", "")
    assert fix_city("Marang", "21300", "Terengganu") == ("Marang", "")  # a different town: kept
    assert fix_city("Terengganu", "", "") == ("Terengganu", "")  # no postcode: unchanged
    assert fix_city("Terengganu", "21300", "Pahang") == ("Terengganu", "")  # another state: not used
    assert fix_city("Kuala Terengganu Jaya", "21300", "Terengganu") == ("Kuala Terengganu Jaya", "")  # never shortened to the table's name
    assert fix_city("Kuala Terengganu|Kuala Nerus", "21300", "Terengganu") == ("Kuala Terengganu|Kuala Nerus", "")  # a pattern: untouched
    d = report_case()
    d["client_vehicle"]["owner"].update(city="Terengganu", postcode="21300", state="Terengganu", address="NO 5 JALAN SATU, TAMAN DUA, 21300")
    D = build_report(d, case_id="1234", ext_id="5678", workshop=WS, photo_names=NAMES, today=TODAY)
    assert D["claimant"]["city"] == "Kuala Terengganu" and D["claimant"]["addr"].endswith("21300 KUALA TERENGGANU, Terengganu")
    assert any("claimant city Kuala Terengganu (from the postcode, the read said Terengganu)" in g for g in D["cityGuessed"])
    d = report_case()
    d["police"].update(loss_city="Terengganu", loss_state="Terengganu Darul Iman", loss_postcode="21300", place="JALAN X")
    D = build_report(d, case_id="1234", ext_id="5678", workshop=WS, photo_names=NAMES, today=TODAY)
    assert D["lossCity"] == "Kuala Terengganu"
    d["police"].update(loss_postcode="")  # no printed postcode, no party in the same area: the office / main postcode never rewrites the town
    D = build_report(d, case_id="1234", ext_id="5678", workshop=WS, photo_names=NAMES, today=TODAY)
    assert D["lossCity"] == "Terengganu"


def test_a_city_pattern_from_the_read_is_one_town_in_the_report_and_the_address():
    d = report_case()
    d["client_vehicle"]["owner"].update(city="Kemaman|Chukai", postcode="24000", state="Terengganu", address="NO 5 JALAN SATU, 24000 CHUKAI")
    D = build_report(d, case_id="1234", ext_id="5678", workshop=WS, photo_names=NAMES, today=TODAY)
    assert D["claimant"]["city"] == "Chukai"  # the alternative the address prints (the site's own filler escapes the city: one town)
    assert "|" not in D["claimant"]["addr"]
    d["client_vehicle"]["owner"].update(address="NO 5 JALAN SATU, 24000")
    D = build_report(d, case_id="1234", ext_id="5678", workshop=WS, photo_names=NAMES, today=TODAY)
    assert D["claimant"]["city"] == "Kemaman" and "|" not in D["claimant"]["addr"]  # none printed: the first one


def test_r13_a_lot_number_in_an_address_is_never_taken_as_its_postcode():
    from autopilot_worker import my_postcode as mp
    assert mp.address_postcode("LOT 10234 KG X, KEMAMAN, TERENGGANU", "Terengganu") == ""
    assert mp.address_postcode("NO 5, JALAN A, 24000 KEMAMAN, TERENGGANU", "Terengganu") == "24000"
    assert mp.address_postcode("NO 5, JALAN A, 10234 KEMAMAN, TERENGGANU", "Terengganu") == ""  # a Penang number with a Terengganu state
    # no city read: the address's own town, never George Town / Butterworth from the lot number
    assert mp.guess_city(postcode="", state="", address="LOT 10234 KG X, KEMAMAN, TERENGGANU")[0] == "Kemaman"
    # review r14: title words, street words after the number, and the KL/Selangor block
    assert mp.address_postcode("LOT PT 12345, KG BUKIT, KEMAMAN", "") == ""
    assert mp.address_postcode("HS(D) 23456 MUKIM X", "") == ""
    assert mp.address_postcode("HS(D) 23456, KEMAMAN, TERENGGANU", "Terengganu") == ""  # r15: the bracket form itself
    assert mp.address_postcode("HS (M) 23456, KEMAMAN", "") == ""
    assert mp.address_postcode("NO 4, JALAN E, 83000 BATU PAHAT, JOHOR", "Johor") == "83000"
    assert mp.address_postcode("NO 3, JALAN X, 68100 BATU CAVES, SELANGOR", "Selangor") == "68100"  # r16: a town not in the table
    assert mp.address_postcode("24123 KG BUKIT BESAR", "Terengganu") == ""  # r17: a street word first is a lot number, state or not
    assert mp.address_postcode("NO 9, 45000 TAMAN MAJU", "Selangor") == ""
    assert mp.address_postcode("12345 KG BUKIT BESAR", "") == ""  # still refused with no state to agree
    # review r16: the city keeps its exact state (a road named after a Selangor town is not a KL city)
    assert mp.guess_city(postcode="58100", state="Kuala Lumpur", address="NO 12, JALAN KLANG LAMA, 58100")[0] != "Klang"  # r15: a town that starts with BATU
    assert mp.address_postcode("GERAN 24000, KEMAMAN", "") == ""
    assert mp.address_postcode("12345 KG BUKIT BESAR", "") == ""
    assert mp.address_postcode("NO 3, JALAN B, 53100 GOMBAK, SELANGOR", "Selangor") == "53100"
    assert mp.address_postcode("NO 1, JALAN C, 50480 KUALA LUMPUR, WILAYAH PERSEKUTUAN KUALA LUMPUR", "") == "50480"
    assert mp.address_postcode("NO 2, JALAN D, 43000 KAJANG, HULU LANGAT, SELANGOR DARUL EHSAN", "Selangor") == "43000"


def test_ipd_code_comes_from_the_station():
    """2026-12-26: the list behind Merimen's Browse button (tools/mrm-bot/ipd_codes.json); a station not in it gives nothing."""
    from autopilot_worker.merimen_report import ipd_code_of

    assert ipd_code_of("TRAFIK KUALA TERENGGANU", "") == "TRG05" and ipd_code_of("", "TRAFIKKUALATERENGGANU/001/26") == "TRG05"
    assert ipd_code_of("TRAFIK NOWHERE", "") is None and ipd_code_of("", "") is None


def test_the_known_ipd_code_is_picked_on_the_page(browser, monkeypatch):  # noqa: F811
    import sys

    box = "<input name=slePOLICEDCODE>"
    assert box in FORM
    monkeypatch.setattr(sys.modules[__name__], "FORM", FORM.replace(box, "<select name=slePOLICEDCODE><option value=''>-</option><option value=1>BRU01</option><option value=2>TRG05</option></select>"))
    ctx, base, _ = site(browser)
    run = MerimenReport(base, timeout_scale=0.05, today="27/11/2026")
    res = run.fill({**D(), "policeStation": "TRAFIK KUALA TERENGGANU", "stationGuessed": False})
    got = run.cur.evaluate("() => document.querySelector('[name=slePOLICEDCODE]').value")
    run.close()
    assert got == "2" and not any("IPD" in n for n in res.notes)
    ctx.close()
