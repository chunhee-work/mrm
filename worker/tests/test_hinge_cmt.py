"""2026-12-02 speed test round 4 (DCD4004): door hinge rows with no Upper/Lower comment stopped Phase B (checkall HINGE NO CMT).
finish.py now fills them with tools/step2/hinge_cmt.py (playbook 07 + 08 door hinge comments)."""
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("hinge_cmt", Path(__file__).resolve().parents[2] / "tools/step2/hinge_cmt.py")
hc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hc)


def _rows(*names):
    return [[n, "1", "100.00"] for n in names]


def test_side_less_pairs_on_one_side_get_upper_and_lower():
    rows = _rows("Door Front LH", "Door Lock Front LH", "Door Front Hinge", "Door Front Hinge",
                 "Door Rear LH", "Door Check Strap Rear LH", "Door Rear Hinge", "Door Rear Hinge")
    assert hc.door_hinge_cmts(rows, []) == {
        "Door Front Hinge#1": "Upper LH", "Door Front Hinge#2": "Lower LH",
        "Door Rear Hinge#1": "Upper LH", "Door Rear Hinge#2": "Lower LH"}


def test_both_sides_get_one_pair_each():
    rows = _rows("Door Front LH", "Door Front RH", "Door Front Hinge", "Door Front Hinge")
    assert hc.door_hinge_cmts(rows, []) == {"Door Front Hinge#1": "Upper LH & Lower LH", "Door Front Hinge#2": "Upper RH & Lower RH"}


def test_one_sided_row_gets_the_pair_comment():
    assert hc.door_hinge_cmts([["Door Front Hinge LH", "2", "50"]], []) == {"Door Front Hinge LH": "Upper LH & Lower LH"}


def test_rows_that_say_upper_lower_or_already_have_a_comment_are_left_alone():
    rows = _rows("Door Rear Hinge Upper RH", "Door Rear Hinge Lower RH", "Door Front Hinge LH", "Door Hinge [Upr. RH,Lwr. LH]")
    assert hc.door_hinge_cmts(rows, [["Door Front Hinge LH", "Upper LH & Lower LH"]]) == {}


def test_unclear_side_is_left_for_checkall():
    assert hc.door_hinge_cmts(_rows("Door Front Hinge"), []) == {}
    assert hc.door_hinge_cmts(_rows("Bonnet Hinge LH", "Tailgate Hinge"), []) == {}
