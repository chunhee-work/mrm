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
