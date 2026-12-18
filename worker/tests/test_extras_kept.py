"""2026-12-11 (web WUH1984: Phase B and every put-back read the colour and the odometer again, the odometer with a second paid agent
call): mac_phase._extras keeps a whole answer in the case's batch folder and reuses it for the same two photos."""
import json
import os

from autopilot_worker import mac_phase

DESK = [{"id": 1, "blob_path": "b/over.jpg", "final_name": "Front View Left"},
        {"id": 2, "blob_path": "b/odo.jpg", "final_name": "Odometer Reading"}]


def _count(monkeypatch, answers):
    calls = []

    def read(driver, case):
        calls.append(1)
        return answers[min(len(calls), len(answers)) - 1]
    monkeypatch.setattr(mac_phase, "_extras_read", read)
    return calls


def test_a_whole_answer_is_kept_and_reused_for_the_same_photos(tmp_path, monkeypatch):
    calls = _count(monkeypatch, [{"colour": "White", "colour_conf": 1.0, "odometer": "337678"}])
    case = {"id": "c1", "desk": DESK}
    b = str(tmp_path / "c1")
    first = mac_phase._extras(None, case, b)
    again = mac_phase._extras(None, case, b)  # Phase B / a put-back / after a worker restart
    assert first == again == {"colour": "White", "colour_conf": 1.0, "odometer": "337678"} and len(calls) == 1
    assert json.load(open(os.path.join(b, mac_phase.EXTRAS_FILE)))["got"]["odometer"] == "337678"


def test_another_photo_reads_again(tmp_path, monkeypatch):
    calls = _count(monkeypatch, [{"colour": "White", "odometer": "1"}, {"colour": "Red", "odometer": "2"}])
    b = str(tmp_path / "c1")
    mac_phase._extras(None, {"id": "c1", "desk": DESK}, b)
    renamed = [dict(DESK[0]), {"id": 3, "blob_path": "b/odo2.jpg", "final_name": "Odometer Reading"}, dict(DESK[1], final_name="Dashboard")]
    assert mac_phase._extras(None, {"id": "c1", "desk": renamed}, b)["odometer"] == "2" and len(calls) == 2


def test_a_missing_colour_or_odometer_is_never_kept(tmp_path, monkeypatch):
    for ans in ({"colour": "", "odometer": "5"}, {"colour": "White", "odometer": ""}):
        calls = _count(monkeypatch, [ans])
        b = str(tmp_path / ans["colour"])
        mac_phase._extras(None, {"id": "c1", "desk": DESK}, b)
        mac_phase._extras(None, {"id": "c1", "desk": DESK}, b)
        assert len(calls) == 2 and not os.path.exists(os.path.join(b, mac_phase.EXTRAS_FILE))


def test_without_a_batch_folder_it_reads_as_before(monkeypatch):
    calls = _count(monkeypatch, [{"colour": "White", "odometer": "9"}])
    mac_phase._extras(None, {"id": "c1", "desk": DESK})
    mac_phase._extras(None, {"id": "c1", "desk": DESK})
    assert len(calls) == 2


def test_r21_a_colour_the_documents_gain_later_wins_over_the_kept_photo_reading(tmp_path, monkeypatch):
    calls = _count(monkeypatch, [{"colour": "Silver", "odometer": "1000"}])
    b = str(tmp_path / "c1")
    mac_phase._extras(None, {"id": "c1", "desk": DESK}, b)
    later = {"id": "c1", "desk": DESK, "case_data": {"client_vehicle": {"colour": "WHITE"}}}  # the RC came after a pending_doc stop
    got = mac_phase._extras(None, later, b)
    assert got["colour"] == "WHITE" and got["odometer"] == "1000" and len(calls) == 1
