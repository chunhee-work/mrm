"""Whole-project review, round 4 (2026-12-18): one test per fix that had none."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "typesafe", "photo_train"))


def test_a_safety_switch_with_a_trailing_space_is_refused():
    from autopilot_worker.__main__ import refuse_mistyped_safety

    for bad in ("on ", "on\r", "On", "1", "true", " on"):
        with pytest.raises(SystemExit):
            refuse_mistyped_safety({"MERIMEN_DRYRUN": bad})
        with pytest.raises(SystemExit):
            refuse_mistyped_safety({"WORKER_LOGIN_ONLY": bad})
    for fine in ("on", "off", "", "0", "false", "OFF ", "no"):
        refuse_mistyped_safety({"MERIMEN_DRYRUN": fine, "WORKER_LOGIN_ONLY": fine})
    refuse_mistyped_safety({})


def test_a_body_named_in_a_model_text_is_read_by_whole_words():
    from autopilot_worker.report_spec import labour_from_model

    assert labour_from_model("PROTON SAGA ADVANCE 1.3") == "4 DR|SALOON"       # "van" inside ADVANCE is not a van
    assert labour_from_model("TOYOTA HILUX D/C 4 DR 2.4") == "4X4|SUV|ESTATE|PICK"  # a double cab is a pick-up, whatever its doors
    assert labour_from_model("ISUZU D-MAX 1.9 4D") == "4X4|SUV|ESTATE|PICK"
    assert labour_from_model("Myvi 2011 On 5 Dr Hatch") == "5 DR HATCH"
    assert labour_from_model("NISSAN NV200 PANEL VAN") == "MPV"
    assert labour_from_model("HONDA CITY 1.5D") == "4 DR|SALOON"                # "5D" in "1.5D" is not five doors


def test_the_make_is_read_from_a_slash_or_two_word_vehicle_text():
    import name_rules as nr

    assert nr.brand_of("KIA/CERATO 1.6") == "KIA"
    assert nr.brand_of("MERCEDES BENZ C200") == "MERCEDES-BENZ"
    assert nr.brand_of("MERCEDES-BENZ C200") == "MERCEDES-BENZ"
    assert nr.brand_of("LAND ROVER DISCOVERY") == "LAND ROVER"
    assert nr.brand_of("PERODUA MYVI") == "PERODUA" and nr.brand_of("") == ""


def test_the_colour_photo_is_a_whole_car_photo_not_a_close_up_with_view_or_plate_in_its_name():
    from autopilot_worker.jev_colour import pick_photos

    row = lambda n: {"blob_path": "b/" + n, "final_name": n}  # noqa: E731
    over, _ = pick_photos([row("Interior View"), row("Front Number Plate"), row("Front Suspension View LH"), row("General View Rear RH"), row("Bonnet")])
    assert over["final_name"] == "General View Rear RH"
    over, _ = pick_photos([row("Interior View"), row("Bumper Rear Treadplate"), row("Bonnet")])
    assert over["final_name"] == "Interior View"  # no whole-car photo at all: the first photo, as before
    over, dash = pick_photos([row("Bonnet"), row("Front View Left"), row("Odometer Reading")])
    assert over["final_name"] == "Front View Left" and dash["final_name"] == "Odometer Reading"


def test_a_job_waiting_for_the_head_start_or_the_host_lock_is_given_back_when_the_worker_stops(tmp_path, monkeypatch):
    from autopilot_worker import mac_headstart, mac_phase, mac_run

    batch = str(tmp_path)
    monkeypatch.setattr(mac_headstart, "enabled", lambda: True)
    monkeypatch.setattr(mac_headstart, "_alive", lambda pid: True)
    monkeypatch.setattr(mac_headstart, "_load", lambda path, default=None: {"pid": 4242} if path.endswith("pid") else default)
    monkeypatch.setattr(mac_headstart, "_p", lambda b, kind, plate, ext="json": os.path.join(b, kind))
    open(os.path.join(batch, "snap"), "w").write("{}")
    monkeypatch.setattr(mac_run, "STOPPING", True)
    slept = []
    assert mac_headstart.plan(batch, "ABC1", sleep=slept.append) == (False, "the worker is stopping") and slept == []

    import fcntl

    monkeypatch.setattr(mac_phase, "_state", lambda name: os.path.join(batch, name))
    held = open(os.path.join(batch, "worker_run.lock"), "a")
    fcntl.flock(held, fcntl.LOCK_EX)
    try:
        with pytest.raises(mac_phase.WorkerStopping):
            mac_phase._HostLock(lambda: "Rules: x").__enter__()
    finally:
        fcntl.flock(held, fcntl.LOCK_UN); held.close()
    out = mac_phase._restart_outcome("B")
    assert out.job_state == "requeue" and out.error == "worker_restart"


def test_a_follow_up_job_is_only_queued_while_the_case_is_still_where_the_step_belongs():
    from autopilot_worker.store import PgRepo

    seen = []

    class Db:
        def execute(self, sql, params=None):
            seen.append((sql, params))
            return []

    r = PgRepo("x", db=Db())
    r.enqueue("c1", "phase_a")
    assert "WHERE EXISTS" in seen[0][0] and "status = 'phase_a'" in seen[0][0] and "deleted_at IS NULL" in seen[0][0]
    seen.clear()
    r.enqueue("c1", "phase_b")
    assert "status IN ('waiting_user', 'phase_b')" in seen[0][0] and seen[0][1] == ("c1", "phase_b", "c1")


# ---- round 5 ----
def test_a_plate_that_is_not_letters_and_digits_never_becomes_a_path():
    from autopilot_worker import mac_phase
    from autopilot_worker.create_spec import SpecError

    for plate in ("../../../PHOTOPLAN", "N/A", "..", "WXY-1234", "A" * 21):
        with pytest.raises(SpecError) as e:
            mac_phase.build({"id": "c1", "plate": plate, "desk": []}, driver=object(), lock=False)
        assert e.value.code == "plate_unusable"   # review r6: never a path, and not "pending RC" either
    with pytest.raises(SpecError) as e:
        mac_phase.build({"id": "c1", "plate": "", "desk": []}, driver=object(), lock=False)
    assert e.value.code == "missing_data" and e.value.detail == "plate"
    out = mac_phase._spec_stop(SpecError("plate_unusable", "WXY-1234"), {"id": "c1", "plate": "WXY-1234"}, "A")
    assert out.case_status == "waiting_user" and not out.pending_doc and "letters and digits" in out.event


def test_a_five_door_suv_body_is_an_suv():
    from autopilot_worker.report_spec import labour_rx

    assert labour_rx("5 Dr SUV") == "4X4|SUV|ESTATE|PICK" and labour_rx("Pick-up Double Cab 4 Dr") == "4X4|SUV|ESTATE|PICK"
    assert labour_rx("4 Dr Hatch") == "5 DR HATCH" and labour_rx("4 Dr Saloon") == "4 DR|SALOON" and labour_rx("MPV") == "MPV"


def test_the_login_result_that_could_not_be_written_is_kept_from_the_first_failure(monkeypatch):
    """review r5: the read between two write tries can fail too; the put-back must already be remembered then."""
    from autopilot_worker import chrome_ports, login_flow, loop
    from autopilot_worker.db import DbError

    class Repo:
        def stale_checks(self, minutes=15, typed=True): return []
        def claim_verify(self, skip=()): return {"org_id": "o1"}
        def mark_typing(self, org): pass
        def owner_email(self, org): return None
        def verify_state(self, org): raise DbError("away")
        def finish_verify(self, org, decision, email_to=None, poster=None): raise DbError("away")

    class PM:
        accounts = {"acc": 9322}
        def account(self, org): return "acc"
        def is_auto(self, org): return False

    class Cfg:
        mailer = None
        slots = 1

    monkeypatch.setattr(chrome_ports, "current", lambda cfg: PM())
    monkeypatch.setattr(chrome_ports, "same_browser", lambda port: True)
    monkeypatch.setattr(login_flow, "open_secret", lambda *a, **k: "x")
    monkeypatch.setattr(loop.time, "sleep", lambda s: None)
    loop._verify_wait.clear(); loop._unwritten_release.clear()
    with pytest.raises(DbError):
        loop.verify_once(Cfg(), Repo(), fetch_page=lambda *a, **k: {"result": "not_login_page", "submitted": False}, master=b"k")
    assert loop._unwritten_release["o1"]["reason"] == "not_login_page"
    loop._verify_wait.clear(); loop._unwritten_release.clear()


def test_phase_a_moves_to_phase_b_only_while_done_still_stands():
    """完成 taken back while Phase A ran: no Phase B job and no 'phase_b' status from Phase A's old reading (review r5)."""
    from autopilot_worker.pipeline import Outcome
    from test_requeue import applied

    st = applied({"id": 1, "case_id": "c1", "step": "phase_a", "org_id": "o1", "attempts": 1},
                 Outcome("done", case_status="phase_b", enqueue=["phase_b"], event="Phase A done"))
    ins = [s for s, _ in st if s.startswith("INSERT INTO jobs")]
    assert len(ins) == 1 and "photos_done_at IS NOT NULL" in ins[0]
    upd = [s for s, _ in st if "UPDATE cases SET" in s]
    assert "photos_done_at IS NULL THEN 'waiting_user'" in upd[0]


def test_the_case_carries_when_a_person_last_asked_for_phase_b():
    import inspect

    from autopilot_worker import mac_phase, store

    assert "Trying again%%" in inspect.getsource(store.PgRepo.load) and '"seen_at"' in inspect.getsource(store.PgRepo.load)
    assert 'pressed_at' in inspect.getsource(mac_phase._phase_b)


def test_a_price_stop_is_stamped_when_the_run_that_shows_it_ends(tmp_path):
    """review r6: stop_at = the end of the run (when the person can see it), not the moment apply_plan priced the row."""
    import json

    from autopilot_worker import mac_run

    f = tmp_path / "manual_prices_TST1.json"
    f.write_text(json.dumps({"rows": {"manual|A|10": {"stop": "no price", "stop_at": 10.0},
                                      "manual|B|10": {"stop": "no price", "stop_at": 10.0, "settled": True},
                                      "manual|C|10": {"stop": None}}}))
    mac_run._stamp_price_stops(str(tmp_path), "TST1", now=lambda: 500.0)
    rows = json.loads(f.read_text())["rows"]
    assert rows["manual|A|10"]["stop_at"] == 500.0 and rows["manual|B|10"]["stop_at"] == 10.0 and "stop_at" not in rows["manual|C|10"]
    mac_run._stamp_price_stops(str(tmp_path / "none"), "TST1")   # no record: nothing to do, no error


def test_the_loss_postcode_is_never_taken_from_a_party_by_a_state_name_or_a_street_word():
    from autopilot_worker.report_spec import loss_postcode_pick as pick

    assert pick("JALAN SULTAN OMAR, KUALA TERENGGANU", "", ["NO 1, 24000 KEMAMAN, Terengganu"], "", "KUALA TERENGGANU", "Terengganu")[0] != "24000"
    assert pick("KM 12 JALAN RAYA KUANTAN-KEMAMAN", "", ["JALAN RAYA TIMUR, 41000 KLANG, Selangor"], "", "KUANTAN", "Pahang")[0] != "41000"
    assert pick("KAMPUNG GONG PAUH, DUNGUN", "", ["LOT 5 KAMPUNG GONG PAUH, 23000 DUNGUN, Terengganu"], "", "DUNGUN", "Terengganu") == \
        ("23000", "a party's address in the same area as the accident place")
