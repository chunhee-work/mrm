import pytest

from autopilot_worker.create_spec import SpecError, build_spec, fmt_ic, hour_of, insurer_of, liberty_region, loss_text, polcover_rx

PROFILE = {"manager": "VINCENT KANG", "adjuster": "Terrence Chia"}
WORKSHOP = {"slot": 2, "name": "Bengkel Kereta Sinar Gemilang"}


def case_data(**over):
    d = {
        "plate": "BNN 6055",
        "client_vehicle": {"owner": {"name": "Azeyam Binti Ramli", "nric": "770124115274", "phone": "012-345 6789"}, "chassis_no": "pm2m603s002140821",
                           "cc": "1495", "model": "PERODUA / MYVI - 1500 SE (AUTO)", "body_type": "4 Dr Hatch", "registration_date": "2015-11-24", "year_body": "2015"},
        "client_policy": {"insurer": "Zurich General Takaful Malaysia Berhad", "policy_no": "562160030165-00"},
        "police": {"report_no": "TRAFIKKUANTAN/008375/26", "place": "Jalan Tun Razak, Kuantan, Pahang", "accident_datetime": "2026-09-07 21:30", "blamed_plate": "TAY6075"},
        "at_fault": {"plate": "TAY 6075", "policy": {"insurer": "Allianz General Insurance Malaysia Berhad", "policy_no": "AEKT1268872", "cover_note_no": "AEKT1268872",
                                                      "effective": "2026-08-23", "expiry": "2027-08-22", "cover_type": "Comprehensive"},
                     "owner": {"name": "Muhammad Rakhimie", "nric": "060907110019"}, "driver": None},
    }
    d.update(over)
    return d


def test_a_full_case_maps_to_the_form_values():
    s = build_spec(case_data(), "BNN 6055", PROFILE, WORKSHOP)
    assert (s.plate, s.insurer, s.ins_coid, s.branch_match) == ("BNN6055", "Allianz", "35", "HQ|Head")
    assert (s.acc_date, s.acc_hour) == ("07/09/2026", "21")
    assert s.client["ins_coid"] == "9616" and s.client["policy"] == "562160030165-00" and s.client["phone"] == "0123456789"
    assert s.veh["make"] == "PERODUA" and s.veh["rc_model"] == "MYVI - 1500 SE (AUTO)" and s.veh["chassis"] == "PM2M603S002140821"
    assert s.veh["reg_date"] == "24/11/2015"
    a = s.atfault
    assert (a["plate"], a["from"], a["to"], a["is_cover_note"], a["owner_name"]) == ("TAY6075", "23/08/2026", "22/08/2027", True, "MUHAMMAD RAKHIMIE")
    assert s.polcover == "Comprehensive" and (s.manager, s.adjuster, s.workshop_slot) == ("VINCENT KANG", "Terrence Chia", 2)


def test_a_missing_field_stops_with_its_name_never_a_guess():
    cd = case_data()
    cd["police"]["accident_datetime"] = "2026-09-07"  # a date but no time
    with pytest.raises(SpecError) as e:
        build_spec(cd, "BNN6055", PROFILE, WORKSHOP)
    assert e.value.code == "missing_data" and "accident time" in e.value.detail
    cd = case_data()
    cd["at_fault"]["policy"]["policy_no"] = ""
    with pytest.raises(SpecError) as e:
        build_spec(cd, "BNN6055", PROFILE, WORKSHOP)
    assert "at-fault policy" in e.value.detail


def test_profile_and_workshop_are_required_and_no_workshop_never_falls_back():
    with pytest.raises(SpecError) as e:
        build_spec(case_data(), "BNN6055", {"manager": "X", "adjuster": ""}, WORKSHOP)
    assert e.value.code == "profile_incomplete"
    for ws in (None, {"slot": 1, "name": "  "}):
        with pytest.raises(SpecError) as e:
            build_spec(case_data(), "BNN6055", PROFILE, ws)
        assert e.value.code == "workshop_missing"


def test_an_unknown_at_fault_insurer_stops():
    cd = case_data()
    cd["at_fault"]["policy"]["insurer"] = "Kurnia Insurans Bhd"
    with pytest.raises(SpecError) as e:
        build_spec(cd, "BNN6055", PROFILE, WORKSHOP)
    assert e.value.code == "insurer_unknown"
    # owner 2026-12-09: Lonpac and Tune are known insurers now (COID 34 / 46), the create builds a spec for them
    for text, name, coid in (("Lonpac Insurance Bhd", "Lonpac", "34"), ("Tune Insurance Malaysia Berhad", "Tune", "46")):
        cd["at_fault"]["policy"]["insurer"] = text
        sp = build_spec(cd, "BNN6055", PROFILE, WORKSHOP)
        assert (sp.insurer, sp.ins_coid) == (name, coid)


def test_liberty_needs_a_region_from_the_place_and_hq_never_goes_out():
    cd = case_data()
    cd["at_fault"]["policy"]["insurer"] = "Liberty General Insurance Berhad"
    assert build_spec(cd, "BNN6055", PROFILE, WORKSHOP).branch_match == "^East\\ Coast"
    cd["police"]["place"] = "somewhere unknown"
    with pytest.raises(SpecError) as e:
        build_spec(cd, "BNN6055", PROFILE, WORKSHOP)
    assert e.value.code == "liberty_branch"
    assert liberty_region("Selangor and Johor") is None  # two regions: not guessed


def test_liberty_region_comes_from_the_postcode_state_or_station_and_says_so():
    # owner 2026-11-29: not a stop while the bundle tells where it happened; never HQ (VDV9302)
    for police, want, said in (({"loss_postcode": "21300"}, "^East\\ Coast", "postcode"),
                               ({"loss_state": "Johor"}, "^Southern", "state"),
                               ({"station": "IPD Kuantan"}, "^East\\ Coast", "station")):
        cd = case_data()
        cd["at_fault"]["policy"]["insurer"] = "Liberty General Insurance Berhad"
        cd["police"]["place"] = "Jalan Besar"
        cd["police"].update(police)
        s = build_spec(cd, "BNN6055", PROFILE, WORKSHOP)
        assert s.branch_match == want and any(said in w for w in s.warnings)
    # review r14: a lot number in the place is not the accident postcode (10234 would be Penang, "Northern")
    cd = case_data()
    cd["at_fault"]["policy"]["insurer"] = "Liberty General Insurance Berhad"
    cd["police"].update({"place": "LOT 10234 KG X, KEMAMAN", "loss_postcode": "", "loss_state": "Terengganu"})
    s = build_spec(cd, "BNN6055", PROFILE, WORKSHOP)
    assert s.branch_match == "^East\\ Coast"


def test_no_claimant_insurance_is_blank_but_an_unusable_one_stops():
    s = build_spec(case_data(client_policy=None), "BNN6055", PROFILE, WORKSHOP)
    assert s.client["ins_coid"] == "" and s.client["policy"] == ""  # the bundle has none: not a blocker (playbook 01)
    for change in ({"insurer": "Kurnia Insurans"}, {"policy_no": ""}):  # playbook 02: mandatory when the bundle has it, blank would say "none"
        cd = case_data()
        cd["client_policy"].update(change)
        with pytest.raises(SpecError) as e:
            build_spec(cd, "BNN6055", PROFILE, WORKSHOP)
        assert e.value.code == "client_insurance"


def test_owner_falls_back_to_the_driver_and_a_company_is_noticed():
    cd = case_data()
    cd["at_fault"]["owner"] = None
    cd["at_fault"]["driver"] = {"name": "Ali bin Abu", "nric": "800101015555"}
    assert build_spec(cd, "BNN6055", PROFILE, WORKSHOP).atfault["owner_name"] == "ALI BIN ABU"
    cd["at_fault"]["owner"] = {"name": "ABC Trading Sdn Bhd", "nric": "123456-A"}
    assert build_spec(cd, "BNN6055", PROFILE, WORKSHOP).atfault["owner_is_company"] is True


def test_small_helpers():
    assert fmt_ic("770124115274") == "770124-11-5274" and fmt_ic("A1234567") == "A1234567" and fmt_ic("") == "-"
    assert hour_of("2026-09-07 21:30") == "21" and hour_of("07/09/2026 9.30 PM") == "21" and hour_of("12:05 AM") == "00" and hour_of("2026-09-07") is None
    assert insurer_of("Etiqa General Takaful") == ("Etiqa General Takaful", "9516") and insurer_of("Etiqa General Insurance")[1] == "9517"
    assert polcover_rx("TP, Fire & Theft") == "Fire|TPFT" and polcover_rx("") == "Comprehensive"
    assert loss_text("rear") == "COLLISION- HEAD TO REAR (INSURED HIT TP)" and loss_text("") == "COLLISION (INSURED HIT TP)"


def test_make_aliases_and_number_parsing():
    from autopilot_worker.create_spec import make_and_model

    assert make_and_model("BMW / MINI COOPER S") == ("MINI", "COOPER S") and make_and_model("MERCEDES BENZ / C180")[0] == "MERCEDES-BENZ"
    assert make_and_model("PERODUA / MYVI - 1500 SE")[0] == "PERODUA"
    assert make_and_model("INOKOM CORPORATION SDN. BHD. / ELANTRA 1.6 AUTO") == ("INOKOM", "ELANTRA 1.6 AUTO")  # rule 7 rebadges (playbook 11)
    assert make_and_model("NAZA KIA / RIA")[0] == "NAZA"
    from autopilot_worker.create_spec import transmission_of
    assert [transmission_of(x) for x in ("AXIA 1000 E (MANUAL)", "SAGA 1.3 AUTOMATIK", "VIOS 1.5G A/T", "MYVI 1.5 SE")] == ["Manual", "Auto", "Auto", ""]
    cd = case_data()
    cd["client_vehicle"].update({"cc": "1,495 cc", "year_body": "SALOON / 2015"})
    s = build_spec(cd, "BNN6055", PROFILE, WORKSHOP)
    assert s.veh["cc"] == "1495" and s.veh["year"] == "2015"


def test_a_two_word_make_is_not_split_in_the_middle():
    from autopilot_worker.create_spec import make_and_model
    assert make_and_model("MERCEDES BENZ C 200 AVANTGARDE") == ("MERCEDES-BENZ", "C 200 AVANTGARDE")
    assert make_and_model("LAND ROVER EVOQUE") == ("LAND ROVER", "EVOQUE")


def test_d_c_inside_a_model_is_not_a_make_separator_but_a_tight_make_is():
    from autopilot_worker.create_spec import make_and_model
    assert make_and_model("ISUZU D-MAX 3.0 D/C") == ("ISUZU", "D-MAX 3.0 D/C")
    assert make_and_model("PERODUA/MYVI 1.5") == ("PERODUA", "MYVI 1.5")


def test_a_missing_field_names_the_document_that_holds_it():
    from autopilot_worker.create_spec import pending_doc

    d = {"at_fault": {"plate": "ABC 123"}}
    assert pending_doc("missing_data", "chassis, vehicle model", d) == "RC"
    assert pending_doc("missing_data", "accident time", d) == "police report"
    # whose report: our client's own is usually in the bundle already, so "police report" alone sent the user for the wrong one
    assert pending_doc("missing_data", "at-fault state, at-fault city", d) == "at-fault police report"
    assert pending_doc("missing_data", "accident place, at-fault driver name, at-fault driver NRIC", d) == "police report; at-fault police report"
    assert pending_doc("missing_data", "at-fault policy, policy end", d) == "ABC123 JPJ SEARCH"
    assert pending_doc("missing_data", "chassis, at-fault insurer", {}) == "RC; at-fault JPJ SEARCH"
    assert pending_doc("insurer_unknown", "Some Insurer", d) == "ABC123 insurer name"
    assert pending_doc("client_insurance", "", d) == "claimant insurance policy"
    assert pending_doc("liberty_branch", "", d) == "police report (accident place)"
    for code in ("profile_incomplete", "workshop_missing"):  # account setup is not a document
        assert pending_doc(code, "", d) is None


def test_insurer_aliases_resolve_without_guessing():
    from autopilot_worker.create_spec import insurer_of

    assert insurer_of("Mitsui Sumitomo Insurance (Malaysia) Bhd") == ("MSIG", "44")
    assert insurer_of("BERJAYA GENERAL INSURANCE BERHAD") == ("Berjaya Sompo", "32")
    assert insurer_of("Unknown Assurance Bhd") is None


def test_no_model_on_the_rc_takes_the_insurance_schedules_model_and_says_so():
    cd = case_data()
    cd["client_vehicle"]["model"] = ""
    cd["client_policy"]["vehicle_model"] = "PERODUA / MYVI 1.5 SE"
    s = build_spec(cd, "BNN6055", PROFILE, WORKSHOP)
    assert s.veh["make"] == "PERODUA" and "insurance schedule" in " ".join(s.warnings)
    del cd["client_policy"]["vehicle_model"]
    with pytest.raises(SpecError) as e:  # nothing names the model: pending the RC (playbook 12 rule 13)
        build_spec(cd, "BNN6055", PROFILE, WORKSHOP)
    assert e.value.code == "missing_data" and "vehicle model" in e.value.detail


def test_insurer_tables_agree_with_the_web_table():
    """web/src/lib/insurers.ts and create_spec.INS_FULL carry the same COID -> Merimen name pairs; every worker rule has a full name."""
    import pathlib
    import re as _re
    from autopilot_worker.create_spec import INSURERS, INS_FULL

    src = (pathlib.Path(__file__).resolve().parents[2] / "web/src/lib/insurers.ts").read_text()
    web = dict(_re.findall(r'coid:\s*"(\d+)",\s*text:\s*"([^"]+)"', src))
    assert web == INS_FULL
    assert {c for _, _, c in INSURERS} <= set(INS_FULL)


def test_front_corner_loss_text_is_head_to_side():
    from autopilot_worker.create_spec import loss_text
    assert loss_text("front-left") == "COLLISION- HEAD TO SIDE (INSURED HIT TP)"
    assert loss_text("front") == "COLLISION- HEAD TO ON (INSURED HIT TP)"
    assert loss_text("rear-left") == "COLLISION- HEAD TO REAR (INSURED HIT TP)"


def test_round_3_review_small_rules():
    # review 2026-12-18
    from autopilot_worker import create_spec, my_postcode, report_spec

    assert create_spec.make_and_model("KIA/CERATO 1.6") == ("KIA", "CERATO 1.6")  # a 3-letter make written tight
    assert create_spec.make_and_model("BMW/320I")[0] == "BMW" and create_spec.make_and_model("PERODUA/MYVI")[0] == "PERODUA"
    # names.json "Door Back ..." is the tailgate: rear, not side
    assert report_spec._direction("Door Back Trimboard") == "rear" and report_spec._direction("Door Back Lock") == "rear"
    assert report_spec._direction("Door Front LH") == "side" and report_spec._direction("Back Door Glass") == "rear"
    assert "Puchong" in str(my_postcode.lookup("47100")) and "Petaling Jaya" in str(my_postcode.lookup("47300"))
    assert "Batu Caves" in str(my_postcode.lookup("68100")) and "Ampang" in str(my_postcode.lookup("68000"))  # review r24/r25


def test_a_name_the_rules_replaced_never_keeps_the_dropped_names_score():
    import os
    import sys

    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "typesafe", "photo_train"))
    import name_rules as nr

    final = lambda n: None if n == "Banned Part" else n  # noqa: E731
    assert nr.pick_conf(["Bonnet", "Fender LH"], final, 0.92) == ("Bonnet", nr.alts_of(["Bonnet", "Fender LH"], "Bonnet", final), 0.92)
    name, _alts, conf = nr.pick_conf(["Banned Part", "Fender LH"], final, 0.92)
    assert name == "Fender LH" and conf == 0.59  # the second name was taken: unsure, a person confirms
    name, _alts, conf = nr.pick_conf(["Banned Part"], final, 0.92)
    assert name == "Banned Part" and conf == 0.59
