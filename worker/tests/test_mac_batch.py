"""mac_batch: a website case as a Mac batch folder (plan egm-mac §1). The shape check runs against the key shapes of a real Mac pair
(~/mrm-bot/cases_b12.json + report_b12.json, values replaced by their types, no case data)."""

import json
import os

import pytest

from autopilot_worker.create_spec import SpecError
from autopilot_worker.mac_batch import data_json, desk_layout, side_of, workshop_keys, write_batch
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
    assert c["workshopKeyword"] == "bengkel kereta sinar" and c["workshopMatch"] == "Bengkel Kereta Sinar Gemilang"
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
    assert workshop_keys("Extreme Auto Car Care") == ("extreme auto car", "Extreme Auto Car Care")


DESK = [  # the desk in the user's order (ORDER BY position): photo 3 moved first, photo 2 renamed
    {"id": "p3", "src_name": "c.jpg", "model_name": "Bonnet", "final_name": "Bonnet"},
    {"id": "p1", "src_name": "a.jpg", "model_name": "Front View Right", "final_name": "Front View Right"},
    {"id": "p2", "src_name": "b.jpg", "model_name": "Fender Front LH", "final_name": "Fender Front RH"},
]


def test_desk_numbers_by_arrival_and_keeps_the_users_order_and_edits():
    rows, names, order, ex = desk_layout("BNN6055", DESK, [{"name": "Bumper Clips"}, "Bumper Clips", ""])
    assert [(r["n"], r["src"], r["name"]) for r in rows] == [(1, "a.jpg", "Front View Right"), (2, "b.jpg", "Fender Front LH"), (3, "c.jpg", "Bonnet")]
    assert names == {2: "Fender Front RH"} and order == [3, 1, 2] and ex == ["Bumper Clips"]


def test_the_batch_folder_is_what_phase_a_and_naming_py_read(tmp_path):
    d = data_json(_case(), profile=PROFILE, workshop=WORKSHOP, photo_names=NAMES)
    b = write_batch(str(tmp_path), _case(), d, desk=DESK, files=[("BNN6055 SINAR.pdf", b"%PDF")],
                    photos={"a.jpg": b"1", "b.jpg": b"2", "c.jpg": b"3", "../x.jpg": b"4"}, ids=("22322999", "9800111"))
    ls = sorted(os.listdir(os.path.join(b, "BNN6055")))
    assert ls == ["BNN6055 SINAR.pdf", "a.jpg", "b.jpg", "c.jpg", "x.jpg"]  # a path in a name never leaves the folder
    assert json.load(open(os.path.join(b, "data", "BNN6055.json")))["case"]["insCOID"] == d["case"]["insCOID"]
    assert open(os.path.join(b, "ids.txt")).read() == "BNN6055 22322999 9800111\n"
    assert os.path.exists(os.path.join(b, "db", "orders", ".listed"))
    assert json.load(open(os.path.join(b, "db", "names", "BNN6055-02.json"))) == {"case": "BNN6055", "n": 2, "name": "Fender Front RH"}
    assert json.load(open(os.path.join(b, "report", "rows_BNN6055.json")))[0]["src"] == "a.jpg"


def test_the_real_naming_py_reads_the_desk_edits_and_order(tmp_path):
    import subprocess
    import sys

    nd = os.path.join(os.path.dirname(__file__), "..", "..", "tools", "naming-desk", "naming.py")
    d = data_json(_case(), profile=PROFILE, workshop=WORKSHOP, photo_names=NAMES)
    b = write_batch(str(tmp_path), _case(), d, desk=DESK, files=[], photos={"a.jpg": b"1", "b.jpg": b"2", "c.jpg": b"3"})
    subprocess.run([sys.executable, nd, "final", b + "/report", b + "/db", "BNN6055"], check=True, capture_output=True)
    fin = json.load(open(b + "/report/final_BNN6055.json"))
    assert [(r["src"], r["name"]) for r in fin] == [("c.jpg", "Bonnet"), ("a.jpg", "Front View Right"), ("b.jpg", "Fender Front RH")]
    pp = str(tmp_path / "pp.json")
    subprocess.run([sys.executable, nd, "plan", b + "/report", b, "BNN6055"], check=True, capture_output=True, env={**os.environ, "PHOTOPLAN": pp})
    assert [x[2] for x in json.load(open(pp))["BNN6055"]] == ["Bonnet", "Front View Right", "Fender Front RH"]
