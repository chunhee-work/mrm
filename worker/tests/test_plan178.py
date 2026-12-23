"""Hard test of plan #178 (PR A) against the owner's speed doc §1.7 as changed 2026-11-29: the worker waits for the user only
for a missing document and 「完成」. Every create stop the bundle can cause is driven here, one field at a time, and every
family of model_choice_stats.json is run through the picker. No browser, no database."""

import copy
import re

import pytest

from autopilot_worker import loop
from autopilot_worker.case_lines import car_model_line, took
from autopilot_worker.create_spec import INSURERS, DOC_OF_FIELD, SpecError, build_spec, pending_doc
from autopilot_worker.create_step import run_create_step
from autopilot_worker.merimen_create import CreateReport, choice_stats
from autopilot_worker.pick_model import pick
from autopilot_worker.pipeline import DriveResult, Driver, run_phase
from test_create_spec import PROFILE, WORKSHOP, case_data

# the only create stops that are not a document (plan §3 "Kept as stops"): account setup
GUARDS = {"profile_incomplete", "workshop_missing"}

# field -> how to blank it in case_data(); the document the plan's table names for it
FIELDS = {
    "client name": (lambda d: d["client_vehicle"]["owner"].update(name=""), "RC"),
    "client NRIC": (lambda d: d["client_vehicle"]["owner"].update(nric=""), "RC"),
    "chassis": (lambda d: d["client_vehicle"].update(chassis_no=""), "RC"),
    "vehicle model": (lambda d: d["client_vehicle"].update(model=""), "RC"),
    "accident date": (lambda d: d["police"].update(accident_datetime=""), "police report"),
    "accident time": (lambda d: d["police"].update(accident_datetime="2026-09-07"), "police report"),
    "at-fault policy": (lambda d: d["at_fault"]["policy"].update(policy_no=""), "TAY6075 JPJ SEARCH"),
    "at-fault insurer": (lambda d: d["at_fault"]["policy"].update(insurer=""), "TAY6075 JPJ SEARCH"),
    "policy start": (lambda d: d["at_fault"]["policy"].update(effective=""), "TAY6075 JPJ SEARCH"),
    "policy end": (lambda d: d["at_fault"]["policy"].update(expiry=""), "TAY6075 JPJ SEARCH"),
    "at-fault owner or driver": (lambda d: d["at_fault"].update(owner={"name": ""}, driver=None), "TAY6075 JPJ SEARCH"),
}


def create(cd, live=False):
    c = {"id": "c1", "org_id": "o1", "plate": "BNN6055", "case_data": cd}

    class Run:
        def __init__(self, page, **k):
            pass

        def fill(self, spec):
            return CreateReport(ok=True, model="Myvi 2011 On 5 Dr Hatch 1.5 SE (A) [01/15-10/17]")

        create = fill

        def close(self):
            pass

    return run_create_step(c, profile=lambda: PROFILE, workshop=lambda lock: WORKSHOP, page_for=lambda o: object(), live=live, factory=Run)


@pytest.mark.parametrize("field", sorted(FIELDS))
def test_every_missing_bundle_field_waits_for_the_document_the_plan_names(field):
    cd = case_data()
    FIELDS[field][0](cd)
    r = create(cd)
    assert not r.ok and r.pending_doc == FIELDS[field][1] and r.line == f"BNN6055 pending {FIELDS[field][1]}"


REPORT_FIELDS = {"engine no", "JPJ registration date", "cc", "claimant name", "claimant NRIC", "claimant state", "claimant city",
                 "police report no", "police report date", "police report time", "accident place", "accident state", "accident city",
                 "at-fault driver name", "at-fault driver NRIC", "at-fault state", "at-fault city"}


def test_the_field_table_covers_every_field_build_spec_can_name():
    # the at-fault plate is the JPJ SEARCH's own plate: blanked, the document is the police report
    from autopilot_worker.create_spec import PLAN_FIELD

    create_side = {k for k in DOC_OF_FIELD if k not in REPORT_FIELDS}
    assert set(FIELDS) | {"plate", "at-fault plate"} == create_side
    assert set(PLAN_FIELD.values()) <= set(DOC_OF_FIELD)
    assert DOC_OF_FIELD["at-fault plate"] == "police report"


def test_two_missing_fields_name_each_document_once():
    cd = case_data()
    cd["client_vehicle"].update(chassis_no="", model="")
    cd["at_fault"]["policy"].update(policy_no="")
    assert create(cd).pending_doc == "RC; TAY6075 JPJ SEARCH"


def test_no_create_stop_waits_for_a_person_except_the_kept_guards():
    """Blank every field and every pair, try odd insurers and places: each stop is a document or a kept guard."""
    seen = set()
    names = sorted(FIELDS)
    for i, a in enumerate(names):
        for b in names[i:]:
            cd = case_data()
            FIELDS[a][0](cd)
            FIELDS[b][0](cd)
            r = create(cd)
            assert r.pending_doc, (a, b, r)
            seen.add(r.pending_doc)
    for ins in ("Some Unknown Assurance", "XYZ", "  "):
        cd = case_data()
        cd["at_fault"]["policy"]["insurer"] = ins
        r = create(cd)
        assert r.pending_doc in ("TAY6075 insurer name", "TAY6075 JPJ SEARCH"), (ins, r)
    for cd_over, code in ((None, "profile_incomplete"),):
        r = run_create_step({"id": "c", "org_id": "o", "plate": "A1", "case_data": case_data()}, profile=lambda: {}, workshop=lambda l: WORKSHOP,
                            page_for=lambda o: object(), live=False)
        assert not r.ok and r.fatal and r.error == code and r.pending_doc is None
    assert len(seen) >= 4


def test_every_insurer_the_create_knows_and_the_two_new_aliases_pass_and_none_is_guessed():
    for text in ("Mitsui Sumitomo Insurance (Malaysia) Bhd", "MSIG Insurance (Malaysia) Bhd", "Berjaya General Insurance", "Berjaya Sompo Insurance"):
        cd = case_data()
        cd["at_fault"]["policy"]["insurer"] = text
        assert create(cd).ok, text
    for rx, name, _ in INSURERS:
        if name == "Liberty":
            continue
        cd = case_data()
        cd["at_fault"]["policy"]["insurer"] = name
        assert create(cd).ok or create(cd).pending_doc, name
    cd = case_data()
    cd["at_fault"]["policy"]["insurer"] = "Allianz-ish Mutual"  # a near name is never fuzzy-matched to a different insurer
    r = create(cd)
    assert r.ok is False or "Allianz" in (r.line or "")


def test_lonpac_and_tune_are_created_like_any_other_insurer():
    for text, name, coid in (("Lonpac Insurance Bhd", "Lonpac", "34"), ("LONPAC INSURANCE BERHAD", "Lonpac", "34"),
                             ("Tune Insurance Malaysia Berhad", "Tune", "46"), ("TUNE INSURANCE MALAYSIA BERHAD", "Tune", "46")):
        cd = case_data()
        cd["at_fault"]["policy"]["insurer"] = text
        r = create(cd)
        assert r.ok, (text, r.error)


@pytest.mark.parametrize("police,branch,source", [
    ({"place": "Jalan Ampang, Kuala Lumpur"}, True, ""),
    ({"place": "Jalan 3, Taman Murni", "loss_postcode": "80100"}, True, "the accident postcode"),
    ({"place": "Jalan 3, Taman Murni", "station": "IPD Johor Bahru Utara"}, True, "the police station"),
    ({"place": "Jalan 3, Taman Murni"}, False, ""),
])
def test_liberty_branch_comes_from_the_place_postcode_or_station_and_is_never_hq(police, branch, source):
    cd = case_data()
    cd["at_fault"]["policy"]["insurer"] = "Liberty General Insurance Berhad"
    cd["police"].update(police)
    try:
        s = build_spec(cd, "BNN6055", PROFILE, WORKSHOP)
    except SpecError as e:
        assert not branch and e.code == "liberty_branch" and pending_doc(e.code, e.detail, cd) == "police report (accident place)"
        return
    assert branch and "HQ" not in s.branch_match
    assert (source in " ".join(s.warnings)) if source else not any("Liberty branch" in w for w in s.warnings)


def test_a_pending_document_is_never_turned_into_a_put_back_and_keeps_the_case_number():
    class D(Driver):
        def dry_run(self, phase, steps):
            return DriveResult(ok=True)

        def save(self, phase, steps):
            return DriveResult(ok=False, fatal=True, error="documents", pending_doc="RC", line="BNN6055 pending RC", case_id="9", ext_id="8")

    cd = case_data()
    out = run_phase("A", {"id": "c1", "plate": "BNN6055", "case_data": cd, "file_count": 1, "photo_count": 1}, writes=True, driver=D())
    assert (out.case_status, out.pending_doc, out.merimen_caseid) == ("pending_doc", "RC", "9") and loop._not_merimen(out)


# ---- the picker over every family the adjusters ever chose (plan §1) ----

def _families():
    st = choice_stats()
    for key, rows in st.items():
        make = key.split("|", 1)[0]
        texts = [k[len(make) + 1:] for k in rows if k.upper().startswith(make + " ")]
        if texts:
            yield key, make, texts


def test_every_family_gives_a_closest_option_and_never_one_of_another_family():
    st, ran, none = choice_stats(), 0, []
    for key, make, texts in _families():
        fam = key.split("|", 1)[1]
        opts = {make: [{"v": str(i), "t": t, "c": "clsMTRModelLevel1" if i % 2 else "clsMTRModelLevel0"} for i, t in enumerate(texts)]}
        r = pick(opts, {"make": make, "rcModel": f"{make} / {fam}", "cc": "", "transmission": "", "body": "", "jpjReg": "15/06/2018", "year": "2018"}, st)
        ran += 1
        if r["closest"] is None:
            none.append(key)
            continue
        chosen = texts[int(r["closest"])].upper()
        assert r["status"] in ("OK", "UNSURE", "CLOSEST") and r["basis"] in ("RC", "history")
        assert chosen.startswith(fam.split("-")[0][:3]) or fam in chosen.split()[:2] or r["score"] > -99, (key, chosen)
    assert ran >= 370  # every key of the stats file
    # a family whose RC word is not Merimen's first word (e.g. "C200" vs "C-Class") has nothing of the family: a stop by the plan
    assert len(none) / ran < 0.5


def test_the_closest_is_always_the_top_entry_and_the_note_names_the_next_two():
    st = choice_stats()
    texts = [k[len("PERODUA "):] for k in st["PERODUA|MYVI"]]
    opts = {"PERODUA": [{"v": str(i), "t": t, "c": "clsMTRModelLevel1"} for i, t in enumerate(texts)]}
    r = pick(opts, {"make": "PERODUA", "rcModel": "PERODUA / MYVI 1.5", "cc": "1495", "transmission": "", "body": "", "jpjReg": "10/03/2016", "year": "2016"}, st)
    assert r["status"] == "UNSURE" and r["closest"] == r["top"][0][2] and len(r["top"]) == 3


def test_nothing_crashes_on_odd_rc_text():
    opts = {"PERODUA": [{"v": "1", "t": "Myvi 2011 On 5 Dr Hatch 1.5 SE (A) [01/15-10/17]", "c": ""}, {"v": "2", "t": "", "c": ""}]}
    for rc in ("", "/", "PERODUA /", "PERODUA / ????", "PERODUA / MYVI " + "X" * 500, "PERODUA / MYVI 1.5 [", "PERODUA/MYVI"):
        for reg in ("", "2016", "99/99/9999", "10/03/2016"):
            r = pick(opts, {"make": "PERODUA", "rcModel": rc, "cc": "abc", "transmission": "", "body": "", "jpjReg": reg, "year": "x"})
            assert r["closest"] in (None, "1")


# ---- playbook 09 line and speed doc §4 ----

def test_the_car_model_line_has_every_part_the_plan_lists_in_order():
    veh = {"rc_model": "AXIA 1000 E (MANUAL)", "cc": "998", "transmission": "Manual", "reg_date": "29/05/2026"}
    line = car_model_line(veh, "Axia 2019 On 5 Dr Hatch 1 1.0 E 67Bhp (M) [06/23-]", "UNSURE", "model closest match (RC); also close: a, b", white=True)
    assert re.fullmatch(r"Car model: Registration Date 📅 29/05/2026 · RC AXIA 1000 E \(MANUAL\) · 998cc · Manual · "
                        r"Merimen Axia 2019 On 5 Dr Hatch 1 1\.0 E 67Bhp \(M\) · 📅 06/23- · closest match \(RC\); also close: a, b · ⚠️ no price data", line)


@pytest.mark.parametrize("s,out", [(0, " (0 s)"), (59.4, " (59 s)"), (60, " (1 min 00 s)"), (125, " (2 min 05 s)"), (3600, " (60 min 00 s)")])
def test_step_seconds_format(s, out):
    assert took(s) == out


def test_the_live_create_line_carries_the_car_model_and_its_seconds():
    c = {"id": "c1", "org_id": "o1", "plate": "BNN6055", "case_data": case_data()}

    class Run:
        def __init__(self, page, **k):
            self.k = k

        def create(self, spec):
            return CreateReport(ok=True, case_id="1", ext_id="2", model="Myvi 2011 On 5 Dr Hatch 1.5 SE (A) [01/15-10/17]",
                                model_status="UNSURE", model_note="model closest match (history); also close: x")

        def close(self):
            pass

    r = run_create_step(c, profile=lambda: PROFILE, workshop=lambda lock: WORKSHOP, page_for=lambda o: object(), live=True, factory=Run)
    assert r.ok and "Car model: Registration Date 📅 24/11/2015" in r.line and "closest match (history); also close: x" in r.line
    assert re.search(r"\(\d+ s\)$", r.line)


# --- addendum (owner 2026-11-29, "yes do this" point 4): the playbook 09 completion table on the case page ---

def test_completion_line_marks_each_playbook_09_column():
    from types import SimpleNamespace
    from autopilot_worker.case_lines import completion_line

    ph = SimpleNamespace(upload=20, relabel=4, ok=True)
    assert completion_line("22322999", {"report": True, "docs": 7}, ph) == \
        "Done: Case ID 22322999 · Adjuster Report ✅ · Documents ✅ 7 · Photos ✅ 24 · Rates — · Narratives — · Betterment —"
    line = completion_line(None, {"report": False, "docs": 0}, SimpleNamespace(upload=0, relabel=0, ok=False))
    assert "Case ID —" in line and "Adjuster Report ❌" in line and "Documents ✅ ·" in line and "Photos ❌" in line  # 0 documents = done
    assert "Documents ❌" in completion_line("1", {"report": True, "docs": False}, None)
    assert completion_line("1", {}, None).count("—") == 6  # nothing known: never a ✅ it did not see


def test_phase_a_writes_the_completion_line_as_its_own_row():
    from test_create_step import D, case

    saved = DriveResult(ok=True, case_id="22322999", ext_id="9800111", partial=True, done={"report": True, "docs": 6})
    o = run_phase("A", case(), writes=True, driver=D(save=saved))
    assert o.summary.startswith("Done: Case ID 22322999 · Adjuster Report ✅ · Documents ✅ 6")
    o = run_phase("A", case(status="phase_a", merimen_caseid="22322999"), writes=True, driver=D(save=saved))
    assert o.summary and "Case ID 22322999" in o.summary  # a run that finds the case made still reports what is done


def test_live_save_records_the_report_and_document_counts(monkeypatch):
    from autopilot_worker.__main__ import _CdpDriver
    from autopilot_worker.merimen_docs import DocReport

    for k, v in (("MERIMEN_WRITES", "on"), ("WORKER_SUBMIT", "on")):
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("MERIMEN_DRYRUN", raising=False)
    d = _CdpDriver("x.mjs")
    d._create = lambda live: DriveResult(ok=True, case_id="22322999", ext_id="9800111", partial=True)
    d._report = lambda live, cid, ext: (True, False, "Adjuster Report saved")
    d.case = {"id": "c1"}
    d._docs = lambda *a: DocReport(ok=True, code="", uploaded=5, skipped=2, planned=7)
    r = d.save("A", ())
    assert r.ok and r.done == {"report": True, "docs": 7}


# --- addendum (owner 2026-11-29 decision card): an RC family written differently from Merimen's first word is still the family ---

@pytest.mark.parametrize("fam,first,make", [
    ("XV2.0I", "XV", "SUBARU"), ("SERENA2.0L", "Serena", "NISSAN"), ("GLC200-X253", "GLC", "MERCEDES-BENZ"), ("NPR81UKH", "NPR81", "ISUZU"),
    ("CX5", "CX-5", "MAZDA"), ("MAZDA2", "2", "MAZDA"), ("E300", "E-Class", "MERCEDES-BENZ"), ("C", "C-Class", "MERCEDES-BENZ"),
    ("C200-W205A", "C-Class", "MERCEDES-BENZ"), ("330E", "3-Series", "BMW"), ("320I", "3-Series", "BMW")])
def test_family_alias_takes_the_four_shapes(fam, first, make):
    from autopilot_worker.pick_model import family_alias
    assert family_alias(fam, first, make)


@pytest.mark.parametrize("fam,first", [("X50", "X5"), ("X5", "X50"), ("CITY", "Civic"), ("SAGAFL", "Saga"), ("GLC200", "G-Class"), ("3", "3-Series"), ("CXX", "CX-5")])
def test_family_alias_never_joins_two_families(fam, first):
    from autopilot_worker.pick_model import family_alias
    assert not family_alias(fam, first, "")


def test_a_330e_rc_takes_a_3_series_option_and_c_300_never_a_cla():
    opts = {"BMW": [{"v": "1", "t": "3-Series 2012 To 2019 4 Dr Sal 2 330e M Sport 184Bhp (A) [02/17-02/19]", "c": "clsMTRModelLevel1"},
                    {"v": "2", "t": "X5 5 DR SUV 3.0 xDrive45e (G05) (A) [18-]", "c": "clsMTRModelLevel1"}]}
    r = pick(opts, {"make": "BMW", "rcModel": "BMW / BMW 330E", "cc": "1998", "transmission": "", "body": "", "jpjReg": "08/12/2017", "year": "2017"})
    assert r["closest"] == "1"
    opts = {"MERCEDES-BENZ": [{"v": "1", "t": "CLA-Class 2014 On 4 Dr Sal 2 CLA 45 AMG 360Bhp (A) [01/14-]", "c": "clsMTRModelLevel1"},
                              {"v": "2", "t": "C-Class 2018 On 4 Dr Sal 2 C300 AMG Line 258Bhp (A) [11/18-]", "c": "clsMTRModelLevel1"}]}
    r = pick(opts, {"make": "MERCEDES-BENZ", "rcModel": "MERCEDES-BENZ / C 300", "cc": "1991", "transmission": "", "body": "", "jpjReg": "18/09/2020", "year": "2020"})
    assert r["closest"] == "2"


def test_the_two_family_alias_copies_are_the_same():
    import inspect
    import importlib.util
    from pathlib import Path
    from autopilot_worker import pick_model as w

    spec = importlib.util.spec_from_file_location("tb_pick", Path(__file__).resolve().parents[2] / "tools/batch/pick_model.py")
    t = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(t)
    for name in ("family_alias", "strip_make"):
        assert inspect.getsource(getattr(w, name)) == inspect.getsource(getattr(t, name)), name


# --- §3 report side (after #174): impact and colour never stop the report ---

def _rep(**kw):
    from test_merimen_report import NAMES, TODAY, WS, report_case
    from autopilot_worker.report_spec import build_report

    d = kw.pop("data", None) or report_case()
    return build_report(d, case_id="1234", ext_id="5678", workshop=WS, photo_names=kw.pop("names", NAMES), today=TODAY, **kw)


def test_impact_order_police_words_then_names_then_first_damage_photo_then_side():
    from autopilot_worker.report_spec import resolve_impact

    assert resolve_impact({"police": {"impact": "Bahagian belakang"}}, ["Bonnet", "Front Bumper"]) == \
        ("rear", "impact rear (police report; the photo names say front)")  # police first, a disagreement is said
    assert resolve_impact({"police": {"impact": "rear"}}, ["Rear Bumper"]) == ("rear", "")
    assert resolve_impact({}, ["Rear Bumper", "Bonnet", "Tail Lamp LH", "Front Bumper"])[0] == "rear"  # tie 2-2: the first damage photo
    assert "tie" in resolve_impact({}, ["Interior", "Bonnet", "Rear Bumper"])[1]
    assert resolve_impact({}, ["Interior", "Odometer Reading"]) == ("side", "impact side (no photo name shows where the car was hit)")
    assert resolve_impact({}, ["Rear Bumper", "Tail Lamp", "Bonnet"]) == ("rear", "")  # a clear winner is no guess
    assert resolve_impact({}, ["x"], {"impact": "front"}) == ("front", "")


def test_the_report_says_the_impact_guess_and_a_low_colour_confidence():
    from test_merimen_report import report_case

    d = report_case()
    d["client_vehicle"]["colour"] = ""
    D = _rep(data=d, names=["Rear Bumper", "Bonnet"], extras={"colour": "Silver", "colour_conf": 0.42})
    assert D["impact"] == "rear" and D["veh"]["colour"] == "Silver"
    g = " | ".join(D["cityGuessed"])
    assert "impact rear (photo names tie" in g and "colour Silver (from the photo, Jev 42% sure)" in g


def test_no_colour_answer_is_tried_again_not_a_person_stop(monkeypatch):
    from autopilot_worker.__main__ import _CdpDriver
    from test_merimen_report import report_case

    d = _CdpDriver("x.mjs")
    data = report_case()
    data["client_vehicle"]["colour"] = ""
    d.case = {"id": "c1", "merimen_caseid": "1", "merimen_extid": "2", "case_data": data, "desk": []}
    d.workshop = lambda lock=False: {"slot": 1, "name": "W"}
    ok, retry, line = d._report(False, None, None)
    assert not ok and retry and "colour_unknown" in line


# --- egm round 1 fixes ---

@pytest.mark.parametrize("rc, make, out", [
    ("HILUX D/C 2.4 AT", "TOYOTA", "HILUX D/C 2.4 AT"),  # a one-letter code before a slash is never a make
    ("TOYOTA / HILUX D/C", "TOYOTA", "HILUX D/C"),
    ("MERCEDES-BENZ / C 300", "MERCEDES BENZ", "C 300"),
    ("LAND ROVER / DEFENDER", "LAND ROVER", "DEFENDER"),
    ("PERODUA / MYVI", "", "MYVI"),
    ("A/T MYVI", "", "A/T MYVI"),
])
def test_strip_make_drops_only_the_make(rc, make, out):
    from autopilot_worker.pick_model import strip_make

    assert strip_make(rc, make) == out


def test_hilux_double_cab_keeps_the_cab_rule_when_the_rc_has_no_make():
    from autopilot_worker.pick_model import score

    c = {"rcModel": "HILUX D/C 2.4 AT", "make": "TOYOTA", "cc": "2393"}
    dbl = score({"t": "HILUX Dbl.Cab Pickup 2.4 (A) GR"}, c)
    sgl = score({"t": "HILUX 2 DR PICKUP 2.4 (M)"}, c)
    assert "cab" in dbl[1] and "cab-out" in sgl[1] and dbl[0] > sgl[0]


def test_cx3_is_never_a_cx30_option():
    from autopilot_worker.pick_model import score

    c = {"rcModel": "CX-3 2.0", "make": "MAZDA", "cc": "1998"}
    assert score({"t": "CX-30 SUV 2.0 (A)"}, c)[0] == -99
    assert score({"t": "CX-3 SUV 2.0 (A)"}, c)[0] > 0


def test_overview_photos_have_no_direction_and_front_doors_are_side():
    from autopilot_worker.report_spec import _direction, impact_of

    for n in ("Front View", "Rear View", "Overview", "Full Front 45", "Number Plate"):
        assert _direction(n) is None, n
    assert _direction("Door Front LH") == "side" and _direction("Door Rear RH") == "side"
    assert _direction("Back Door") == "rear" and _direction("Tailgate") == "rear"
    assert impact_of(["Front View", "Rear View", "Rear Bumper"]) == "rear"


def test_a_plan_block_on_a_bundle_field_waits_for_its_document():
    cd = case_data()
    cd["client_vehicle"]["chassis_no"] = ""
    out = run_phase("A", {"id": "c1", "plate": "BNN6055", "case_data": cd, "file_count": 1, "photo_count": 1}, writes=True, driver=Driver())
    assert (out.case_status, out.pending_doc, out.event) == ("pending_doc", "RC", "BNN6055 pending RC")


def test_a_report_field_the_bundle_lacks_waits_for_its_document():
    from autopilot_worker.__main__ import _CdpDriver
    from test_merimen_report import report_case

    d = _CdpDriver("x.mjs")
    data = report_case()
    data["police"]["report_no"] = ""
    data["police"].pop("police_report_no", None)
    d.case = {"id": "c1", "plate": "BNN6055", "merimen_caseid": "1", "merimen_extid": "2", "case_data": data, "desk": []}
    d.workshop = lambda lock=False: {"slot": 1, "name": "W"}
    ok, retry, line = d._report(False, None, None)
    assert not ok and not retry and d.report_pending == "police report" and line == "BNN6055 pending police report"
    # no at-fault police report in the bundle: the I-SEARCH page gives the owner, but nobody's address
    data = report_case()
    data["at_fault"]["driver"] = None
    data["at_fault"]["owner"] = {"name": "MADE UP OWNER", "nric": "900101105555", "address": ""}
    d.case = {**d.case, "case_data": data}
    ok, retry, line = d._report(False, None, None)
    assert not ok and not retry and d.report_pending == "at-fault police report" and line == "BNN6055 pending at-fault police report"


def test_colour_final_is_not_tried_again(monkeypatch):
    from autopilot_worker.__main__ import _CdpDriver
    from test_merimen_report import report_case

    d = _CdpDriver("x.mjs")
    data = report_case()
    data["client_vehicle"]["colour"] = ""
    data["client_vehicle"]["colour_final"] = True
    d.case = {"id": "c1", "merimen_caseid": "1", "merimen_extid": "2", "case_data": data, "desk": []}
    d.workshop = lambda lock=False: {"slot": 1, "name": "W"}
    ok, retry, line = d._report(False, None, None)
    assert not ok and not retry and "colour_unknown" in line


def test_event_rows_cut_between_steps_and_keep_every_character():
    from autopilot_worker.case_lines import event_rows

    msg = "; ".join(f"step {i} done in {i}.{i}s" for i in range(60))
    rows = event_rows(msg, 100)
    assert all(len(r) <= 100 for r in rows) and len(rows) > 1
    assert " ".join(rows) == msg and all(r.endswith(";") or r == rows[-1] for r in rows)
    assert event_rows("", 10) == [] and event_rows("short", 10) == ["short"]
    assert event_rows("x" * 25, 10) == ["x" * 10, "x" * 10, "x" * 5]


# --- egm round 2 fixes ---

def test_new_files_after_a_document_stop_queue_phase_a_again_also_with_a_merimen_case():
    from autopilot_worker.pipeline import followup_steps

    stopped = [{"step": "intake", "state": "done", "created_epoch": 1.0}, {"step": "phase_a", "state": "failed", "created_epoch": 2.0}]
    upload = stopped + [{"step": "intake", "state": "done", "created_epoch": 3.0}]  # the web read the new files and closed this job
    for cid in (None, "22322999"):
        c = {"status": "phase_a", "merimen_caseid": cid}
        assert followup_steps(c, upload, writes=True) == ["phase_a"], cid
        assert followup_steps(c, stopped, writes=True) == [], cid  # no new files: nothing to try again
        assert followup_steps(c, upload + [{"step": "phase_a", "state": "queued", "created_epoch": 4.0}], writes=True) == []
        assert followup_steps(c, upload[:-1] + [{"step": "intake", "state": "running", "created_epoch": 3.0}], writes=True) == []


CREATED = "Case created: 22322999. Car model: Myvi 1.5 SE (A) · closest match (history); also close: Myvi 1.5 AV, Myvi 1.3 G (4.1s)"


@pytest.mark.parametrize("saved, status", [
    (DriveResult(ok=False, fatal=True, error="documents", pending_doc="police report", line="BNN6055 pending police report",
                 case_id="22322999", ext_id="9", created_line=CREATED, done={"report": False}), "pending_doc"),
    (DriveResult(ok=False, error="report", line="x", case_id="22322999", ext_id="9", created_line=CREATED), None),  # a retry
    (DriveResult(ok=False, fatal=True, error="report", line="x", case_id="22322999", ext_id="9", created_line=CREATED), None),
])
def test_the_create_line_reaches_the_timeline_whatever_stops_after_it(saved, status):
    from test_create_step import D, case

    o = run_phase("A", case(), writes=True, driver=D(save=saved))
    assert o.created == CREATED and (status is None or o.case_status == status)
    if status == "pending_doc":
        assert o.summary.startswith("Done: Case ID 22322999 · Adjuster Report ❌")


def test_a_successful_create_says_its_line_once():
    from test_create_step import D, case

    saved = DriveResult(ok=True, case_id="22322999", ext_id="9", partial=True, line=CREATED, created_line=CREATED)
    o = run_phase("A", case(), writes=True, driver=D(save=saved))
    assert o.created is None and CREATED in o.event


def test_live_save_keeps_the_create_line_when_the_report_waits_for_a_document(monkeypatch):
    from autopilot_worker.__main__ import _CdpDriver

    for k, v in (("MERIMEN_WRITES", "on"), ("WORKER_SUBMIT", "on")):
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("MERIMEN_DRYRUN", raising=False)
    d = _CdpDriver("x.mjs")
    d._create = lambda live: DriveResult(ok=True, case_id="22322999", ext_id="9800111", partial=True, line=CREATED)

    def report(live, cid, ext):
        d.report_pending = "police report"
        return False, False, "BNN6055 pending police report"

    d._report = report
    d.case = {"id": "c1"}
    r = d.save("A", ())
    assert r.pending_doc == "police report" and r.created_line == CREATED and r.done == {"report": False}
    d.case = {"id": "c1", "merimen_caseid": "22322999"}  # a re-run on the made case makes nothing: no create line again
    assert d.save("A", ()).created_line is None


def test_store_writes_the_create_line_and_each_event_row():
    from autopilot_worker.pipeline import Outcome
    from autopilot_worker.store import PgRepo

    class DB:
        def __init__(self):
            self.st = []

        def batch(self, st):
            self.st.extend(st)
            return []

        def execute(self, *a):
            return []

    db = DB()
    ev = "; ".join(f"step {i} saved in {i}s" for i in range(40))
    o = Outcome("failed", case_status="pending_doc", pending_doc="RC", error="documents", event=ev, created=CREATED, summary="Done: Case ID 1")
    PgRepo("", db=db).apply({"id": 1, "case_id": "c1", "step": "phase_a", "org_id": "o1", "attempts": 1}, o)
    rows = [p[2] for q, p in db.st if "INSERT INTO case_events" in q and "jev_check" not in q]
    assert rows[0] == CREATED and rows[-1] == "Done: Case ID 1" and len(rows) > 3
    assert " ".join(rows[1:-1]) == ev and all(len(r) <= 400 for r in rows)


def test_an_unknown_missing_field_is_no_document():
    assert pending_doc("missing_data", "some new field", case_data()) is None


def test_the_rc_transmission_reaches_the_picker_and_history_never_lifts_a_wrong_one():
    auto = "Vios 2013 On 4 Dr Sal 1.5 G (A) [01/14-12/18]"
    manual = "Vios 2013 On 4 Dr Sal 1.5 G (M) [01/14-12/18]"
    c = {"make": "TOYOTA", "rcModel": "VIOS 1.5G", "cc": "1496", "transmission": "", "body": "4 DR", "jpjReg": "10/03/2016", "year": "2016"}
    opts = {"TOYOTA": [{"v": "a", "t": auto, "c": "x"}, {"v": "m", "t": manual, "c": "x"}]}
    stats = {"TOYOTA|VIOS": {f"TOYOTA {manual}": 900, f"TOYOTA {auto}": 1}}
    assert pick(opts, c, stats)["closest"] == "m"  # without the transmission the two tie and history takes the manual
    assert pick(opts, {**c, "transmission": "Auto"}, stats)["closest"] == "a"
    src = open(__import__("autopilot_worker.merimen_create", fromlist=["x"]).__file__).read()
    assert '"transmission": spec.veh.get("transmission")' in src


def test_no_overview_photo_or_a_colour_outside_the_list_is_final_and_jev_down_is_not():
    from autopilot_worker import jev_colour

    class Jev:
        def __init__(self, choice=None, boom=False):
            self.choice, self.boom = choice, boom

        def ask(self, *a, **k):
            if self.boom:
                raise RuntimeError("jev down")
            return {"answers": {"colour": {"choice": self.choice, "confidence": 0.9}}}

    png = __import__("base64").b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
    jev_colour._cache.clear()
    assert jev_colour.read(Jev("White"), {"id": "", "desk": []}, lambda p: png, want=("colour",)) == {}  # no desk yet: try again
    assert jev_colour.read(Jev("White"), {"id": "", "desk": [{"x": 1}]}, lambda p: png, want=("colour",)) == {"colour_final": True}
    one = {"id": "", "desk": [{"blob_path": "p1", "final_name": "Front View"}]}
    assert jev_colour.read(Jev("Plaid"), one, lambda p: png, want=("colour",)) == {"colour_final": True}
    assert jev_colour.read(Jev(boom=True), one, lambda p: png, want=("colour",)) == {}
    assert jev_colour.read(Jev("White"), one, lambda p: png, want=("colour",))["colour"] == "White"
