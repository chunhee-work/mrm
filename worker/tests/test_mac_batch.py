"""mac_batch: a website case as a Mac batch folder (egm-mac/design.md). The shape check runs against the key shapes of a real Mac pair
(~/mrm-bot/cases_b12.json + report_b12.json, values replaced by their types, no case data)."""

import json
import os

import pytest

from autopilot_worker.create_spec import SpecError
from autopilot_worker.mac_batch import city_pattern, data_json, desk_layout, photo_file, side_of, workshop_keys, write_batch
from test_create_spec import PROFILE, WORKSHOP
from test_merimen_report import NAMES, report_case

SHAPE = json.load(open(os.path.join(os.path.dirname(__file__), "fixtures", "mac_b12_shape.json")))
WRITTEN_LATER = {"cid", "extid", "adjFile", "betterment", "modelValue", "modelText"}  # phase_a.py sets these itself
# what only the Mac's step-1 agents note for their own report (no script reads them: grep tools/mrm-bot, tools/batch)
INFO_ONLY = {"fuel", "status", "vehClass", "roadTax"}


def _case(**cd):
    d = report_case()
    d["client_vehicle"]["colour"] = d["client_vehicle"].get("colour") or "Silver"
    d.update(cd)
    return {"id": "c1", "plate": "BNN6055", "case_data": d}


def _missing(shape, got, path=""):
    out = []
    for k, v in shape.items():
        if k.startswith("_") or k in WRITTEN_LATER or k in INFO_ONLY:
            continue
        if k not in got:
            out.append(path + k)
        elif isinstance(v, dict):
            out += _missing(v, got[k] if isinstance(got[k], dict) else {}, path + k + ".")
        elif v == "bool" and not isinstance(got[k], bool):
            out.append(path + k + " (not a bool)")
    return out


def test_every_key_the_mac_scripts_read_is_there_with_its_type():
    d = data_json(_case(), profile=PROFILE, workshop=WORKSHOP, photo_names=NAMES)
    assert _missing(SHAPE["case"], d["case"]) == []
    assert _missing(SHAPE["report"], d["report"]) == []
    assert d["missing"] == [] and set(d) == {"case", "report", "missing", "notes"}


def test_values_follow_the_mac_formats():
    d = data_json(_case(), profile=PROFILE, workshop=WORKSHOP, photo_names=NAMES)
    c, r = d["case"], d["report"]
    assert len(c["acc"]["time"]) == 2 and c["acc"]["time"].isdigit()  # the hour, as the Mac writes it ("18")
    assert c["workshopKeyword"] == "bengkel kereta sinar" and c["workshopMatch"] == r"(^|\s-\s)\s*Bengkel Kereta Sinar Gemilang( \(HQ\))?\s*(\s-\s|$)"
    assert r["afplate"] == c["atfault"]["plate"] and r["tpKind"] in ("m/car", "m/cycle")
    assert r["veh"]["body"] and "labour" not in r["veh"]  # reportpar reads the labour type as veh.body
    assert not {"cid", "extid", "adjFile"} & set(r)  # placeholders never reach Merimen: phase_a sets them


def test_a_missing_field_is_a_spec_error_like_the_worker_steps():
    case = _case()
    case["case_data"]["client_vehicle"]["chassis_no"] = ""
    with pytest.raises(SpecError) as e:
        data_json(case, profile=PROFILE, workshop=WORKSHOP, photo_names=NAMES)
    assert e.value.code == "missing_data"


@pytest.mark.parametrize("names, out", [
    (["Door Front RH", "Fender Front RH", "Bonnet"], "right-side"), (["Door Rear LH", "Quarter Panel LH"], "left-side"),
    (["Door Front RH", "Door Front LH"], "side")])
def test_side_takes_the_side_most_photos_name(names, out):
    assert side_of("side", names) == out and side_of("rear", names) == "rear"


def test_workshop_keys():
    assert workshop_keys("Extreme Auto Car Care") == ("extreme auto car", r"(^|\s-\s)\s*Extreme Auto Car Care( \(HQ\))?\s*(\s-\s|$)")


DESK = [  # the desk in the user's order (ORDER BY position): photo 3 moved first, photo 2 renamed
    {"id": "p3", "src_name": "c.jpg", "model_name": "Bonnet", "final_name": "Bonnet"},
    {"id": "p1", "src_name": "a.jpg", "model_name": "Front View Right", "final_name": "Front View Right"},
    {"id": "p2", "src_name": "b.jpg", "model_name": "Fender Front LH", "final_name": "Fender Front RH"},
]


def test_desk_numbers_by_arrival_and_keeps_the_users_order_and_edits():
    rows, names, order, ex = desk_layout("BNN6055", DESK, [{"name": "Bumper Clips"}, "Bumper Clips", ""])
    assert [(r["n"], r["src"], r["name"]) for r in rows] == [(1, "p1_a.jpg", "Front View Right"), (2, "p2_b.jpg", "Fender Front LH"), (3, "p3_c.jpg", "Bonnet")]
    assert names == {2: "Fender Front RH"} and order == [3, 1, 2] and ex == ["Bumper Clips"]


def test_a_photo_named_by_hand_with_no_model_name_is_a_user_name():
    """review r22: naming.py keeps a user's desk-list name as picked; a hand-named photo was not marked and got rewritten."""
    rows, names, order, ex = desk_layout("BNN6055", [{"id": "p1", "src_name": "a.jpg", "model_name": None, "final_name": "Exhaust Silencer"}])
    assert rows[0]["name"] == "Exhaust Silencer" and names == {1: "Exhaust Silencer"}


def test_the_batch_folder_is_what_phase_a_and_naming_py_read(tmp_path):
    d = data_json(_case(), profile=PROFILE, workshop=WORKSHOP, photo_names=NAMES)
    b = write_batch(str(tmp_path), _case(), d, desk=DESK, files=[("BNN6055 SINAR.pdf", b"%PDF")],
                    photos={"p1_a.jpg": b"1", "p2_b.jpg": b"2", "p3_c.jpg": b"3", "../x.jpg": b"4"}, ids=("22322999", "9800111"))
    ls = sorted(os.listdir(os.path.join(b, "BNN6055")))
    assert ls == ["BNN6055 SINAR.pdf", "p1_a.jpg", "p2_b.jpg", "p3_c.jpg", "x.jpg"]  # a path in a name never leaves the folder
    assert json.load(open(os.path.join(b, "data", "BNN6055.json")))["case"]["insCOID"] == d["case"]["insCOID"]
    assert open(os.path.join(b, "ids.txt")).read() == "BNN6055 22322999 9800111\n"
    assert os.path.exists(os.path.join(b, "db", "orders", ".listed"))
    assert json.load(open(os.path.join(b, "db", "names", "BNN6055-02.json"))) == {"case": "BNN6055", "n": 2, "name": "Fender Front RH", "model": "Fender Front LH"}
    assert json.load(open(os.path.join(b, "report", "rows_BNN6055.json")))[0]["src"] == "p1_a.jpg"


def test_the_real_naming_py_reads_the_desk_edits_and_order(tmp_path):
    import subprocess
    import sys

    nd = os.path.join(os.path.dirname(__file__), "..", "..", "tools", "naming-desk", "naming.py")
    d = data_json(_case(), profile=PROFILE, workshop=WORKSHOP, photo_names=NAMES)
    b = write_batch(str(tmp_path), _case(), d, desk=DESK, files=[], photos={"p1_a.jpg": b"1", "p2_b.jpg": b"2", "p3_c.jpg": b"3"})
    subprocess.run([sys.executable, nd, "final", b + "/report", b + "/db", "BNN6055"], check=True, capture_output=True)
    fin = json.load(open(b + "/report/final_BNN6055.json"))
    assert [(r["src"], r["name"]) for r in fin] == [("p3_c.jpg", "Bonnet"), ("p1_a.jpg", "Front View Right"), ("p2_b.jpg", "Fender Front RH")]
    pp = str(tmp_path / "pp.json")
    subprocess.run([sys.executable, nd, "plan", b + "/report", b, "BNN6055"], check=True, capture_output=True, env={**os.environ, "PHOTOPLAN": pp})
    assert [x[2] for x in json.load(open(pp))["BNN6055"]] == ["Bonnet", "Front View Right", "Fender Front RH"]


def test_two_photos_with_one_name_and_two_pdfs_with_one_name_are_all_kept(tmp_path):
    desk = [{"id": "100", "src_name": "image.jpg", "model_name": "Bonnet"}, {"id": "99", "src_name": "image.jpg", "model_name": "Bumper Front"}]
    rows = desk_layout("BNN6055", desk)[0]
    assert [(r["n"], r["src"]) for r in rows] == [(1, "99_image.jpg"), (2, "100_image.jpg")]  # numeric ids by number
    d = data_json(_case(), profile=PROFILE, workshop=WORKSHOP, photo_names=NAMES)
    b = write_batch(str(tmp_path), _case(), d, desk=desk, files=[("POLICE.pdf", b"%PDF1"), ("POLICE.pdf", b"%PDF2")],
                    photos={"99_image.jpg": b"1", "100_image.jpg": b"2"})
    assert sorted(os.listdir(os.path.join(b, "BNN6055"))) == ["100_image.jpg", "99_image.jpg", "POLICE.pdf", "POLICE_2.pdf"]


def test_the_workshop_match_is_the_exact_escaped_name():
    import re as _re

    kw, mt = workshop_keys("Bengkel A.B (HQ)")
    rx = _re.compile(mt.replace("-", "."), _re.I)
    assert kw == "bengkel a.b"
    assert rx.search("BENGKEL A.B") and rx.search(" Bengkel A.B (HQ) ")
    assert not rx.search("Bengkel A.B Jaya") and not rx.search("Bengkel AxB") and not rx.search("Ah Bengkel A.B")


def test_the_workshop_match_hits_the_lookup_row_text():
    """WUH1984 2026-12-11: Merimen's Lookup row is one line "Motor Repairer - <name> - <town>"; the old ^name$ never matched it."""
    import re as _re

    _, mt = workshop_keys("Bengkel Kereta Sinar Gemilang (HQ)")
    rx = _re.compile(mt.replace("-", "."), _re.I)
    assert rx.search("Motor Repairer - Bengkel Kereta Sinar Gemilang (HQ) - Kemaman")
    assert rx.search("Motor Repairer - Bengkel Kereta Sinar Gemilang - Kemaman")
    assert rx.search("Bengkel Kereta Sinar Gemilang (HQ)")
    assert not rx.search("Motor Repairer - Bengkel Kereta Sinar Gemilang Jaya - Kemaman")
    assert not rx.search("Motor Repairer - Bengkel Kereta Sinar Jaya - Kemaman")


def test_loss_desc_is_the_full_merimen_text():
    d = data_json(_case(), profile=PROFILE, workshop=WORKSHOP, photo_names=NAMES)
    assert d["report"]["lossDescCat"] in ("Collision- Head to Rear", "Collision- Head to Side", "Collision- Head on collision")


def test_polcover_is_the_cover_text_of_the_mac_data():
    d = data_json(_case(), profile=PROFILE, workshop=WORKSHOP, photo_names=NAMES)
    assert d["case"]["polcover"] in ("Comprehensive", "TP, Fire & Theft") or d["case"]["polcover"].startswith("^Third")


def test_the_city_is_the_value_past_batches_used_most_for_that_town():
    # formats.json cities_by_state (Terengganu: "Kemaman|Chukai" 50 times, "Kemaman" 4; "Kuala Terengganu" 80, "Kuala Terengganu|Kuala Nerus" 1)
    assert city_pattern("Kemaman", "Terengganu") == "Kemaman|Chukai"
    assert city_pattern("CHUKAI", "Terengganu") == "Kemaman|Chukai"
    assert city_pattern("Kuala Terengganu", "Terengganu") == "Kuala Terengganu"
    assert city_pattern("Kemaman|Cukai", "Terengganu") == "Kemaman|Cukai"  # already a pattern: unchanged
    assert city_pattern("Nowhere Town", "Terengganu") == "Nowhere Town"  # in no value: unchanged
    assert city_pattern("Kemaman", "") == "Kemaman"  # no state: unchanged
    assert city_pattern("George Town", "Pulau Pinang (Island)") == "George Town"


def test_data_json_report_cities_use_the_pattern():
    d = report_case()
    d["client_vehicle"]["owner"].update(city="Kemaman", postcode="24000", state="Terengganu", address="NO 5 JALAN SATU, 24000 KEMAMAN")
    out = data_json({"plate": "ABC1234", "case_data": d}, profile=PROFILE, workshop=WORKSHOP, photo_names=[])
    assert out["report"]["claimant"]["city"] == "Kemaman|Chukai"
    assert out["report"]["claimant"]["addr"].endswith("24000 KEMAMAN, Terengganu")


def test_owner_without_nric_takes_the_drivers_when_it_is_the_same_person():
    d = report_case()
    d["at_fault"]["owner"] = None
    out = data_json({"plate": "ABC1234", "case_data": d}, profile=PROFILE, workshop=WORKSHOP, photo_names=[])
    af = out["case"]["atfault"]
    assert af["ownerNric"] == af["driverNric"] and af["ownerNric"]
    d = report_case()
    d["at_fault"]["owner"] = {**(d["at_fault"]["driver"] or {}), "name": "SYARIKAT LAIN SDN BHD", "nric": ""}
    out = data_json({"plate": "ABC1234", "case_data": d}, profile=PROFILE, workshop=WORKSHOP, photo_names=[])
    assert out["case"]["atfault"]["ownerNric"] == ""  # another owner: never the driver's number


def test_client_phone_falls_back_to_our_drivers_phone():
    d = report_case()
    d["client_vehicle"]["owner"]["phone"] = ""
    d["client_driver"] = {**(d.get("client_driver") or {}), "name": d["client_vehicle"]["owner"].get("name", "X"), "phone": "019-777 6666"}
    out = data_json({"plate": "ABC1234", "case_data": d}, profile=PROFILE, workshop=WORKSHOP, photo_names=[])
    assert out["case"]["client"]["phone"] == "0197776666"
    assert out["report"]["claimant"]["phone"] == "0197776666"


def test_a_png_or_webp_photo_goes_to_merimen_as_a_jpg(tmp_path):
    """Review 2026-12-22: the website takes PNG and WebP, Merimen's photo list only "Load JPG" rows: such a photo was never counted."""
    import io

    from PIL import Image

    def img(fmt, mode="RGB", colour=(200, 30, 30)):
        f = io.BytesIO()
        Image.new(mode, (40, 20), colour).save(f, fmt)
        return f.getvalue()

    desk = [{"id": 1, "src_name": "front.PNG", "model_name": "Bonnet"}, {"id": 2, "src_name": "IMG 0002.webp", "model_name": "Tailgate"},
            {"id": 3, "src_name": "c.JPG", "model_name": "Fender LH"}, {"id": 4, "src_name": "see.through.png", "model_name": "Grille"},
            {"id": 5, "src_name": "broken.png", "model_name": "Grille"}]
    raw = [img("PNG"), img("WEBP"), img("JPEG"), img("PNG", "RGBA", (0, 0, 0, 0)), b"not a picture"]
    names = [photo_file(d) for d in desk]
    assert names == ["1_front.jpg", "2_IMG 0002.jpg", "3_c.JPG", "4_see.through.jpg", "5_broken.jpg"]
    b = write_batch(str(tmp_path), _case(), data_json(_case(), profile=PROFILE, workshop=WORKSHOP, photo_names=NAMES), desk=desk, files=[], photos=dict(zip(names, raw)))
    got = [open(os.path.join(b, "BNN6055", n), "rb").read() for n in names]
    assert [r["src"] for r in json.load(open(os.path.join(b, "report", "rows_BNN6055.json")))] == names
    assert all(x[:2] == b"\xff\xd8" for x in got[:4]) and got[2] == raw[2] and got[4] == raw[4]   # a JPEG is not saved a second time
    assert Image.open(io.BytesIO(got[0])).size == (40, 20) and Image.open(io.BytesIO(got[3])).getpixel((5, 5)) == (255, 255, 255)
