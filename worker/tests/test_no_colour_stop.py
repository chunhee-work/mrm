"""Owner 2026-12-22 ("it all should be automatic, should never stop and ask user"): when Jev gives no car colour, a second reader looks at
the photos; a colour nobody can read is left empty in the Adjuster Report and said on the case. It never stops the case."""
import json
import os

import pytest

from autopilot_worker import jev_colour, mac_phase, mac_run
from test_mac_run import A_OUT, FakeDriver, _batch_ids, _case

DESK = [{"id": 1, "blob_path": "b/lamp.jpg", "final_name": "Rear Lamp LH"}, {"id": 2, "blob_path": "b/front.jpg", "model_name": "Front View Left"},
        {"id": 3, "blob_path": "b/odo.jpg", "final_name": "Odometer Reading"}, {"id": 4, "blob_path": "b/door.jpg", "final_name": "Door Rear LH"},
        {"id": 5, "blob_path": "b/rear.jpg", "final_name": "General View Rear RH"}, {"id": 6, "blob_path": "b/bonnet.jpg", "final_name": "Bonnet"}]


@pytest.fixture(autouse=True)
def _fresh():
    mac_phase._photo_seen.clear()
    mac_phase._photo_cost.clear()
    jev_colour._cache.clear()


class Says:
    """The agent CLI: gives `text` as its answer, counts the questions."""
    def __init__(self, text="", code=0, cost=None):
        self.text, self.code, self.cost, self.asked = text, code, cost, []

    def __call__(self, cmd, **k):
        self.asked.append(cmd[cmd.index("-p") + 1])
        self.stdout = json.dumps({"result": self.text, "total_cost_usd": self.cost}) if self.cost is not None else self.text
        self.returncode, self.stderr = self.code, ""
        return self


def test_the_second_reader_looks_at_whole_car_photos_first_then_at_body_photos():
    assert [d["id"] for d in jev_colour.colour_photos(DESK)] == [2, 5, 4]       # never a lamp or the odometer
    assert [d["id"] for d in jev_colour.colour_photos(DESK[2:4] + DESK[5:])] == [4, 6]
    assert jev_colour.colour_photos([DESK[0], DESK[2], {"id": 9, "final_name": "Front View"}]) == [] == jev_colour.colour_photos(None)


@pytest.mark.parametrize("text, want", [
    ("White", "White"), ("The car's body is mostly\n**dark GREY**.", "Grey"), ("gray", "Grey"), ("None", mac_phase.NO_COLOUR),
    ("I cannot tell from these images", ""), ("", ""), ("Redwood", "")])
def test_the_answer_is_one_colour_of_merimens_list_or_none_or_no_answer(text, want):
    assert "Grey" in jev_colour.COLOURS and "White" in jev_colour.COLOURS
    says = Says(text)
    assert mac_phase._colour_by_claude({"id": "c1", "desk": DESK}, lambda p: b"\xff\xd8jpg", runner=says) == want
    assert says.asked[0].count(".jpg") == 3 and all(c in says.asked[0] for c in jev_colour.COLOURS)


def test_a_real_answer_is_paid_for_once_and_a_run_that_failed_is_asked_again():
    case, bad, says = {"id": "c1", "desk": DESK}, Says("White", code=1, cost=0.01), Says("White", cost=0.02)
    assert mac_phase._colour_by_claude(case, lambda p: b"jpg", runner=bad) == ""
    assert [mac_phase._colour_by_claude(case, lambda p: b"jpg", runner=says) for _ in range(2)] == ["White", "White"] and len(says.asked) == 1
    mac_phase._odo_by_claude(case, lambda p: b"jpg", runner=Says("123456", cost=0.03))
    cost = mac_phase._photo_cost["c1"]       # every paid look is on the case's timeline, with no vendor name (owner 2026-12-01)
    assert cost == ("Colour photos read a second time (agent cost US$0.01); Colour photos read a second time (agent cost US$0.02); "
                    "Odometer photo read a second time (agent cost US$0.03)")


def test_an_answer_that_names_no_colour_is_asked_again_on_the_next_try():
    """review round 2 (2026-12-22): it was kept as the answer, so the two tries after it asked nobody. An odometer nobody can read is one."""
    case, vague, says = {"id": "c1", "desk": DESK}, Says("I cannot tell from these images"), Says("White")
    assert [mac_phase._colour_by_claude(case, lambda p: b"jpg", runner=vague) for _ in range(2)] == ["", ""] and len(vague.asked) == 2
    assert mac_phase._colour_by_claude(case, lambda p: b"jpg", runner=says) == "White"
    dark = Says("0")
    assert [mac_phase._odo_by_claude(case, lambda p: b"jpg", runner=dark) for _ in range(2)] == ["", ""] and len(dark.asked) == 1


def test_photos_that_do_not_load_are_no_answer_and_a_desk_without_a_body_photo_is_a_final_one():
    says = Says("White")
    assert mac_phase._colour_by_claude({"id": "c1", "desk": DESK}, lambda p: None, runner=says) == ""
    assert mac_phase._colour_by_claude({"id": "c1", "desk": DESK[:1]}, lambda p: b"jpg", runner=says) == mac_phase.NO_COLOUR
    assert mac_phase._colour_by_claude({"id": "c1", "desk": []}, lambda p: b"jpg", runner=says) == "" and not says.asked
    got = mac_phase._colour_by_claude({"id": "c1", "desk": DESK}, lambda p: b"jpg" if p == "b/rear.jpg" else 1 / 0, runner=says)
    assert got == "White" and says.asked[0].count(".jpg") == 1       # one photo that loads is enough
    # but it does not prove that no photo shows the car (review 2026-12-23): the next try asks again, with the others
    none = Says("None")
    case = {"id": "c2", "desk": [{**d, "blob_path": "c/" + d["blob_path"]} for d in DESK]}
    assert mac_phase._colour_by_claude(case, lambda p: b"jpg" if p.endswith("rear.jpg") else None, runner=none) == ""
    assert [mac_phase._colour_by_claude(case, lambda p: b"jpg", runner=none) for _ in range(2)] == [mac_phase.NO_COLOUR] * 2 and len(none.asked) == 2


def test_the_second_reader_is_asked_only_for_what_nobody_else_knows(monkeypatch):
    asked = []
    monkeypatch.setattr(mac_phase, "_odo_by_claude", lambda case, fetch: "5")
    monkeypatch.setattr(mac_phase, "_colour_by_claude", lambda case, fetch: asked.append(1) or answer)
    d, answer = FakeDriver(), "Blue"
    jev = {}
    monkeypatch.setattr(jev_colour, "read", lambda *a, **k: dict(jev))
    case = {"id": "c1", "desk": DESK, "case_data": {"client_vehicle": {}}}
    assert mac_phase._extras_read(d, case) == {"colour": "Blue", "colour_conf": None, "odometer": "5"} and len(asked) == 1
    answer = mac_phase.NO_COLOUR
    assert mac_phase._extras_read(d, case) == {"colour": "", "colour_conf": None, "odometer": "5", "no_colour": True}
    jev = {"colour": "Red", "colour_conf": 0.6}
    assert mac_phase._extras_read(d, case)["colour"] == "Red" and len(asked) == 2
    jev, case["case_data"]["client_vehicle"]["colour"] = {}, "Silver"
    assert mac_phase._extras_read(d, case)["colour"] == "Silver" and len(asked) == 2


def _no_colour_case(**k):
    c = _case(**k)
    c["case_data"]["client_vehicle"]["colour"] = ""
    return c


def _runner(seen):
    def runner(batch, plate, **k):
        with open(os.path.join(batch, "data", f"{plate}.json"), encoding="utf-8") as f:
            seen.append(json.load(f))
        return mac_run.parse("A", plate, 0, A_OUT, _batch_ids(batch))
    return runner


def test_no_answer_is_tried_again_twice_and_then_the_case_goes_on_without_a_colour(tmp_path, monkeypatch):
    monkeypatch.setattr(mac_phase, "_extras_read", lambda driver, case: {"colour": "", "colour_conf": None, "odometer": "5"})
    d, seen = FakeDriver(), []
    for d.attempts in (1, 2):
        o = mac_phase.phase_a(_no_colour_case(), writes=True, driver=d, base=str(tmp_path), runner=_runner(seen))
        assert o.job_state == "requeue" and o.event.startswith("Phase A interrupted") and "colour could not be read" in o.event and not seen
    d.attempts = mac_phase.COLOUR_TRIES
    o = mac_phase.phase_a(_no_colour_case(), writes=True, driver=d, base=str(tmp_path), runner=_runner(seen))
    note = "BNN6055: the car's colour could not be read from the photos: check it in the Adjuster Report before submitting"
    assert o.job_state == "done" and "1 to check" in o.event and o.script_lines[-1] == f"NOTE {note}" and seen[0]["report"]["veh"]["colour"] == ""
    assert "colour left empty (could not be read from the photos: check it)" in seen[0]["notes"]
    notes = tmp_path / "c1" / "phase_a_notes_BNN6055.json"
    assert json.loads(notes.read_text()) == [note]       # Phase B puts it on the ready event
    # a later run that knows the colour takes the note back
    monkeypatch.setattr(mac_phase, "_extras_read", lambda driver, case: {"colour": "Silver", "colour_conf": 0.9, "odometer": "5"})
    o = mac_phase.phase_a(_no_colour_case(), writes=True, driver=d, base=str(tmp_path), runner=_runner(seen))
    assert o.job_state == "done" and "to check" not in o.event and json.loads(notes.read_text()) == []


def test_a_colour_no_photo_shows_goes_on_at_the_first_try_and_a_test_run_leaves_no_note(tmp_path, monkeypatch):
    monkeypatch.setattr(mac_phase, "_extras_read", lambda driver, case: {"colour": "", "colour_conf": None, "odometer": "5", "no_colour": True})
    d, seen = FakeDriver(), []
    d.attempts = 1
    o = mac_phase.phase_a(_no_colour_case(), writes=True, driver=d, base=str(tmp_path / "live"), runner=_runner(seen))
    assert o.job_state == "done" and "colour could not be read" in o.script_lines[-1]
    o = mac_phase.phase_a(_no_colour_case(), writes=False, driver=d, base=str(tmp_path / "test"), runner=_runner(seen))
    assert o.job_state == "done" and "to check" not in o.event and not (tmp_path / "test" / "c1" / "phase_a_notes_BNN6055.json").exists()


def test_phase_b_never_asks_for_a_colour(tmp_path, monkeypatch):
    monkeypatch.setattr(mac_phase, "_extras_read", lambda driver, case: {"colour": "", "colour_conf": None, "odometer": ""})
    d = FakeDriver()
    d.attempts = 1
    mac_phase.build(_no_colour_case(merimen_caseid="22549300", merimen_extid="998877"), driver=d, lock=False, base=str(tmp_path), need_docs=False)
    assert json.loads((tmp_path / "c1" / "data" / "BNN6055.json").read_text())["report"]["veh"]["colour"] == ""
