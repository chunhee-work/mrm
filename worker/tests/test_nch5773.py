"""Owner feedback 2026-11-30 on NCH5773 (rear-LH hit by a motorcycle): the 5 points must not happen again."""
import importlib.util
from pathlib import Path

from autopilot_worker import mac_batch, mac_phase
from autopilot_worker.report_spec import inspect_at_of

_spec = importlib.util.spec_from_file_location("side_guard", Path(__file__).resolve().parents[2] / "tools/step2/side_guard.py")
sg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sg)


def _desk(pairs):
    return [{"src_name": f"{i}.jpg", "model_name": m, "final_name": f, "blob_path": f"b/{i}"} for i, (m, f) in enumerate(pairs)]


# the NCH5773 desk (positions 18-26 and 40-50): the user typed LH names, three model RH names were left as they were
TAIL = [("Quarter Panel RH", "Quarter Panel LH")] * 6 + [("Quarter Panel RH", "Door Rear LH")] * 3 + [("Rear Shock Absorber RH", "Rear Shock Absorber LH"), ("Rear Shock Absorber RH", "Rear Shock Absorber LH")] + \
       [("Rear Lamp Panel RH", "Rear Panel")] * 5 + \
       [("Quarter Liner RH", None), ("Quarter Liner RH", None), ("Quarter Panel RH", "Bumper Bracket Rear LH"), ("Rear Lamp Panel RH", None)]


def test_point3_lone_rh_names_in_a_run_of_lh_are_flipped():
    desk, flips = mac_batch.fix_lone_sides(_desk(TAIL))
    assert flips == [("Quarter Liner RH", "Quarter Liner LH"), ("Quarter Liner RH", "Quarter Liner LH"), ("Rear Lamp Panel RH", "Rear Lamp Panel LH")]
    assert [d["final_name"] for d in desk[-4:]] == ["Quarter Liner LH", "Quarter Liner LH", "Bumper Bracket Rear LH", "Rear Lamp Panel LH"]
    rows, names, _, _ = mac_batch.desk_layout("NCH5773", desk)
    assert names[17] == "Quarter Liner LH" and names[20] == "Rear Lamp Panel LH"


def test_point3_never_changes_typed_names_or_long_runs():
    # a name the user typed stays, even alone
    desk, flips = mac_batch.fix_lone_sides(_desk([("Door Rear LH", None), ("Rear Lamp LH", "Rear Lamp RH"), ("Quarter Panel LH", None)]))
    assert flips == []
    # 3 RH in a row is a real side, not a slip
    desk, flips = mac_batch.fix_lone_sides(_desk([("Door Rear LH", None)] + [("Rear Lamp RH", None)] * 3 + [("Quarter Panel LH", None)]))
    assert flips == []
    # at the end, only when the neighbour is a name the user typed
    desk, flips = mac_batch.fix_lone_sides(_desk([("Door Rear LH", None), ("Rear Lamp RH", None)]))
    assert flips == []


PHOTOS = ["Odometer Reading", "Rear View Left", "Rear Lamp LH", "Rear Bumper", "Quarter Panel LH", "Door Rear LH",
          "Runningboard Spoiler LH", "Rear Tyre LH", "Rear Suspension View LH", "Rear Suspension Crossmember", "Rear Shock Absorber LH",
          "Rear Panel", "Quarter Liner LH", "Bumper Bracket Rear LH", "Rear Lamp Panel LH"]


def test_point4_lines_with_no_same_side_photo_are_taken_out():
    cat = {"cat": [[f"1@{i}", l, False] for i, l in enumerate([
        "Bumper Clips [FRT]", "Bumper Clips [FRT & RR Bumper Same]", "Quarter Panel Liner Rear RH", "Quarter Panel Liner Rear LH",
        "Rear Lamp Panel RH", "Rear Lamp Panel LH", "Lamp Assembly Rear RH", "Lamp Assembly Rear LH", "Bumper Rear Cover",
        "Bumper Rear Sensor", "Door Rear LH", "Shock Absorber Rear LH", "Tailgate"])]}
    P = {"CP": [v for v, *_ in cat["cat"]],
         "N": ["Rear Lamp Panel RH", "Lamp Assembly Rear RH (tts)", "Quarter Panel RH", "Door Front LH", "Quarter Panel LH",
               "Bumper Rear R&R", "Door Rear LH", "Tailgate"],
         "R": ["Door Front Weatherstrip Retainer Panel LH", "Door Glass Front Window LH", "Front Pillar Inner RH", "Front Pillar Inner Upper RH",
               "Front Pillar Reinforcement RH", "Centre Pillar Inner RH", "Centre Pillar Reinforcement RH", "Centre Pillar Reinforcement Upper RH",
               "Quarter Panel Inner RH", "Chassis Member Rear Section Rear RH", "Rear Lamp Panel Inner RH", "Door Glass Rear Window LH"],
         "CM": ["Number plate, front", "Number plate, rear", "Road test"]}
    gone = {(k, l) for k, l, _ in sg.guard(P, cat, PHOTOS)}
    assert gone == {("part", "Bumper Clips [FRT]"), ("part", "Quarter Panel Liner Rear RH"), ("part", "Rear Lamp Panel RH"),
                    ("part", "Lamp Assembly Rear RH"), ("N", "Rear Lamp Panel RH"), ("N", "Lamp Assembly Rear RH (tts)"),
                    ("N", "Quarter Panel RH"), ("N", "Door Front LH"), ("R", "Door Front Weatherstrip Retainer Panel LH"),
                    ("R", "Door Glass Front Window LH"), ("R", "Front Pillar Inner RH"), ("R", "Front Pillar Inner Upper RH"),
                    ("R", "Front Pillar Reinforcement RH"), ("R", "Centre Pillar Inner RH"), ("R", "Centre Pillar Reinforcement RH"),
                    ("R", "Centre Pillar Reinforcement Upper RH"), ("misc", "Number plate, front"),
                    ("part", "Tailgate"), ("N", "Tailgate")}
    # kept: the LH lines, the rear inner panels R on the other side (rear hit), R&R jobs, side-less rear parts
    assert "Quarter Panel Inner RH" in P["R"] and "Chassis Member Rear Section Rear RH" in P["R"] and "Door Glass Rear Window LH" in P["R"]
    assert "Bumper Rear R&R" in P["N"] and "Number plate, rear" in P["CM"]


def test_point4_the_clips_of_the_other_bumper_as_select_parts_names_them():
    """review 2026-12-23: Select Parts writes the bracket in FRONT of the name ("CM1145 [FRT] Bumper Clips (number)"); it was cut off there, so
    the owner's rule only held for names written as above."""
    cat = {"cat": [["70@1", "CM1145 [FRT & RR Bumper Same] - as above - (9004468378)", False], ["70@2", "CM1145 [FRT] Bumper Clips (9004467500)", False],
                   ["70@3", "LT0071 [Inner - at Tailgate] Lamp Assembly Rear LH (tts) (81590BZ120)", False]]}
    P = {"CP": ["70@1", "70@2", "70@3"], "N": [], "R": [], "CM": []}
    assert [l for _, l, _ in sg.guard(P, cat, PHOTOS)] == ["Bumper Clips [FRT]"] and P["CP"] == ["70@1", "70@3"]


def test_point4_front_hit_keeps_both_side_r_and_bumper_pairs():
    P = {"CP": [], "N": ["Headlamp RH R&R"], "R": ["Fender Front Inner Upper RH", "Chassis Member Front End Closing RH", "Bonnet"],
         "CM": [], "manual": [["50", "Bumper Front Sensor RH", "120"]]}
    assert sg.guard(P, {"cat": []}, ["Front Bumper", "Headlamp LH", "Fender Front LH"]) == []


def test_point4_no_names_takes_nothing_out():
    P = {"CP": ["1@1"], "N": ["Door Front LH"], "R": [], "CM": []}
    assert sg.guard(P, {"cat": [["1@1", "Door Front LH", False]]}, None) == [] and P["N"] == ["Door Front LH"]


def test_point5_one_rear_sensor_row_is_qty_2_with_comment():
    cat = {"cat": [["1@1", "Bumper Rear Sensor", False], ["1@2", "Bumper Front Sensor LH", False], ["1@3", "Bumper Front Sensor RH", False]]}
    P = {"CP": ["1@1", "1@2", "1@3"], "cmt": [["Tailgate", "x"]]}
    assert sg.sensor_pairs(P, cat) == ["Bumper Rear Sensor"]
    assert P["qty"] == {"Bumper Rear Sensor": 2} and P["cmt"]["Bumper Rear Sensor"] == "Rear LH & Rear RH"


def test_point2_inspected_at_has_the_town_without_a_lookup_row():
    assert inspect_at_of({"name": "Bengkel Kereta Sinar Gemilang (HQ)"}) == ("Bengkel Kereta Sinar Gemilang, Kemaman", True)
    assert inspect_at_of({"name": "Some Other Garage"}) == ("Some Other Garage", False)


class _R:
    def __init__(self, out, code=0):
        self.stdout, self.returncode = out, code


def test_point1_odometer_read_again_by_claude(monkeypatch):
    mac_phase._photo_seen.clear()
    case = {"desk": [{"src_name": "a", "model_name": "Front View", "blob_path": "b/0"},
                     {"src_name": "b", "model_name": "Odometer Reading", "blob_path": "b/5"}]}
    seen = []

    def run(cmd, **kw):
        seen.append(cmd)
        return _R("The total is\n234,326\n")
    assert mac_phase._odo_by_claude(case, lambda k: b"jpg", runner=run) == "234326"
    assert mac_phase._odo_by_claude(case, lambda k: b"jpg", runner=run) == "234326" and len(seen) == 1  # asked once
    assert "Read" in seen[0]
    mac_phase._photo_seen.clear()
    assert mac_phase._odo_by_claude(case, lambda k: b"jpg", runner=lambda c, **k: _R("0")) == ""   # unreadable -> 0 + check by hand
    assert mac_phase._odo_by_claude({"desk": []}, lambda k: b"jpg", runner=run) == ""


def test_tailgate_kept_when_photographed():
    P = {"CP": ["1@1", "1@2"], "N": ["Tailgate"], "R": [], "CM": []}
    cat = {"cat": [["1@1", "Tailgate", False], ["1@2", "Tailgate Lock", False]]}
    assert sg.guard(P, cat, ["Boot Lid", "Rear Bumper"]) == [] and P["N"] == ["Tailgate"]


def test_point3_a_hand_named_photo_with_no_model_name_is_never_flipped():
    """review r23: a photo the model never named and the user named RH is the user's name (as desk_layout counts it)."""
    lh = [("Door Rear LH", None), ("Quarter Panel LH", None)]
    desk, flips = mac_batch.fix_lone_sides(_desk(lh + [(None, "Rear Lamp RH")] + [("Rear Bumper LH Bracket", None), ("Quarter Liner LH", None)]))
    assert flips == [] and desk[2]["final_name"] == "Rear Lamp RH"


def test_point3_a_name_the_user_confirmed_is_never_flipped():
    """review round 3: Enter on the model's own name is the user's word too. The website stores it as no name of theirs and only counts the
    save (`touched`, store.load)."""
    walk = lambda: _desk([(n, None) for n in ("Door Rear LH", "Quarter Panel LH", "Rear Lamp RH", "Rear Bumper LH Bracket", "Quarter Liner LH")])  # noqa: E731
    assert mac_batch.fix_lone_sides(walk())[1] == [("Rear Lamp RH", "Rear Lamp LH")]
    desk = walk(); desk[2]["touched"] = True
    assert mac_batch.fix_lone_sides(desk) == (desk, [])
    assert mac_batch.desk_layout("ABC1", desk)[1] == {3: "Rear Lamp RH"}   # and naming.py keeps it as it is
    # at the end of the walk a confirmed neighbour counts like a typed one
    end = walk()[:3]
    assert mac_batch.fix_lone_sides(end)[1] == []
    end[1]["touched"] = True
    assert mac_batch.fix_lone_sides(end)[1] == [("Rear Lamp RH", "Rear Lamp LH")]
    # saved once and put back to a photo the model never named: there is no name to keep
    assert mac_batch.desk_layout("ABC1", [{"src_name": "a.jpg", "touched": True}])[1] == {}
