"""b19 2026-12-17 (Mac QCL288 Yaris port): ONE Boot Lid / Tailgate Hinge (or Support Strut) row -> qty 2 + "Rear LH & Rear RH"
(side_guard.rear_pairs), and sync_check's note for an unreadable Misc file. The cases live in tools/step2/test_side_guard.py
(also runnable alone: python3 tools/step2/test_side_guard.py); this wrapper lets pytest collect them."""
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("test_side_guard_tools", Path(__file__).resolve().parents[2] / "tools/step2/test_side_guard.py")
_m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_m)

import unittest

for _n, _c in vars(_m).items():
    if isinstance(_c, type) and issubclass(_c, unittest.TestCase) and _c.__module__ == _m.__name__:
        globals()[_n] = _c


def test_a_door_photo_is_not_a_front_or_rear_end_photo():
    # review 2026-12-18 (playbook 07, WYN5733): a pure side hit with only door photos must not let front-end lines through
    import side_guard as sg

    ph = sg.photos_of(["Door Front RH", "Door Rear RH"])
    assert sg.why_not("Number plate, front", "CM", ph) == "no front photo (the hit is not at the front)"
    assert sg.why_not("Bumper Front R&R", "N", ph)
    assert sg.why_not("Door Front RH", "CP", ph) is None           # the door itself still has its photo
    ph2 = sg.photos_of(["Bumper Front", "Door Front RH"])
    assert sg.why_not("Number plate, front", "CM", ph2) is None    # a real front photo lets it through


def test_a_quarter_pillar_photo_is_still_a_rear_photo():
    # review 2026-12-18 round 2: the door rule must not take the zone from a rear-quarter photo
    import side_guard as sg

    ph = sg.photos_of(["Quarter Pillar RH"])
    assert sg.why_not("Quarter Pillar Outer RH", "CP", ph) is None
    assert sg.why_not("Quarter Panel RH", "CP", ph) is None
    ph = sg.photos_of(["Front Pillar LH"])
    assert sg.why_not("Number plate, front", "CM", ph)   # a front (A) pillar photo is a side photo, not a front-end one
