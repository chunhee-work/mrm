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


# ---- plan #246 E: hinge_rule (HINGE_CMT_RULE) -----------------------------------------------------------------------------------------
def _full(full, cmt="", kind="catalogue"):
    return [full[:45], "1", "100.00", "", full, kind, cmt]


DCD = [_full("Door Front RH"), _full("Door Rear RH"),
       _full("Door Front Hinge [RH Lower,LH Upper]"), _full("Door Front Hinge [RH Upper,LH Lower]"),
       _full("Door Rear Hinge [RH Upper,LH Lower]"), _full("Door Rear Hinge [RH Lower,LH Upper]")]


def test_dcd4004_rows_get_the_bracket_entry_for_their_side_in_any_page_order():
    fix, checks, _, rec = hc.hinge_rule(DCD)
    assert fix == {"Door Front Hinge [RH Lower,LH Upper]": "Lower RH", "Door Front Hinge [RH Upper,LH Lower]": "Upper RH",
                   "Door Rear Hinge [RH Upper,LH Lower]": "Upper RH", "Door Rear Hinge [RH Lower,LH Upper]": "Lower RH"}
    assert checks == [] and rec["catalogue|Door Front Hinge [RH Lower,LH Upper]|"] == {"written": ["Lower RH"], "count": 1}
    assert hc.hinge_rule(list(reversed(DCD)))[0] == fix
    assert all(len(k) > 30 for k in fix)  # keyed by the FULL text, not the 45-character cut


def test_identical_pair_uses_the_count_rule_and_the_set_does_not_depend_on_order():
    rows = [_full("Door Front LH"), _full("Door Front Hinge"), _full("Door Front Hinge")]
    fix, _, lines, _ = hc.hinge_rule(rows)
    assert sorted(fix.values()) == ["Lower LH", "Upper LH"] and any("count rule" in l for l in lines)
    assert sorted(hc.hinge_rule(list(reversed(rows)))[0].values()) == sorted(fix.values())


def test_single_row_and_odd_brackets_fall_back_to_the_count_rule():
    assert hc.hinge_rule([_full("Door Front LH"), _full("Door Front Hinge LH")])[0] == {"Door Front Hinge LH": "Upper LH & Lower LH"}
    fix, _, lines, _ = hc.hinge_rule([_full("Door Front RH"), _full("Door Front Hinge [RH Upper,RH Lower]")])
    assert fix == {"Door Front Hinge [RH Upper,RH Lower]": "Upper RH & Lower RH"} and any("count rule" in l for l in lines)
    assert hc.hinge_rule([_full("Door Front RH"), _full("Door Front Hinge [Upr. RH,Lwr. LH]")])[0] == {
        "Door Front Hinge [Upr. RH,Lwr. LH]": "Upper RH"}


def test_perodua_cut_bracket_gives_each_row_its_own_position_wuh1984():
    # 2026-12-11 web WUH1984 (Myvi): both front hinge rows got "Upper LH & Lower LH"; 68770B1020 is the LH lower one, 68780B1020 the LH upper one
    rows = [_full("Door Front LH"), _full("Door Glass Front Window LH"),
            _full("Door Front Hinge [LH Lower RH Upper,LH Lower,RH]"), _full("Door Front Hinge [RH Lower LH Upper,RH Lower,LH]")]
    fix, checks, _, _ = hc.hinge_rule(rows)
    assert fix == {"Door Front Hinge [LH Lower RH Upper,LH Lower,RH]": "Lower LH", "Door Front Hinge [RH Lower LH Upper,RH Lower,LH]": "Upper LH"}
    assert checks == []
    assert hc.bracket_entries("Door Front Hinge [LH Lower RH Upper,LH Lower,RH]") == [("LH", "Lower"), ("RH", "Upper")]
    assert hc.bracket_entries("Door Hinge [LH Upper LH Lower]") is None   # one side, two positions: the count rule decides


def test_unknown_side_is_a_line_to_check():
    for rows in ([_full("Door Front Hinge [RH Upper,LH Lower]")],
                 [_full("Door Front LH"), _full("Door Front RH"), _full("Door Front Hinge [RH Upper,LH Lower]")]):
        fix, checks, lines, _ = hc.hinge_rule(rows)
        assert fix == {} and len(checks) == 1 and any(l.startswith("HINGE SIDE UNKNOWN") for l in lines)


def test_unknown_side_with_the_comment_a_person_wrote_is_not_said_again():
    r = _full("Door Front Hinge [RH Upper,LH Lower]"); r[6] = "Upper RH"   # what the person wrote (review r5)
    fix, checks, lines, _ = hc.hinge_rule([r])
    assert fix == {} and checks == [] and any(l.startswith("HINGE CMT kept, typed in Merimen") for l in lines)
    r[6] = "see photo"   # not an answer: said again
    assert len(hc.hinge_rule([r])[1]) == 1


def test_typed_comment_is_kept_and_no_record_keeps_the_page_comment():
    rec = {"catalogue|Door Front Hinge [RH Lower,LH Upper]|": {"written": ["Lower RH"], "count": 1}}
    rows = [_full("Door Front RH"), _full("Door Front Hinge [RH Lower,LH Upper]", "Lower RH (bent)")]
    fix, _, lines, _ = hc.hinge_rule(rows, rec)
    assert fix == {} and any("typed in Merimen" in l for l in lines)
    fix2, _, lines2, _ = hc.hinge_rule([_full("Door Front RH"), _full("Door Front Hinge [RH Lower,LH Upper]", "Upper RH")])
    assert fix2 == {} and any("no record" in l for l in lines2)


def test_wrong_comment_we_wrote_and_duplicated_pair_are_overwritten():
    rec = {"catalogue|Door Front Hinge [RH Lower,LH Upper]|": {"written": ["Lower RH"], "count": 1}}
    # the page still shows what we wrote: nothing to do
    assert hc.hinge_rule([_full("Door Front RH"), _full("Door Front Hinge [RH Lower,LH Upper]", "Lower RH")], rec)[0] == {}
    rows = [_full("Door Front LH"), _full("Door Front Hinge", "Upper LH"), _full("Door Front Hinge", "Upper LH")]
    fix, _, lines, _ = hc.hinge_rule(rows)
    assert sorted(fix.values()) == ["Lower LH", "Upper LH"] and any('"Upper LH" ->' in l for l in lines)


def test_switch():
    assert hc.rule_on({}) and not hc.rule_on({"HINGE_CMT_RULE": "off"})


# ---- 2026-12-06: Door Regulator Motor Front/Rear from its bracket ----------------------------------------------------------------
def test_regulator_comment_from_the_bracket():
    regulator_cmt = hc.regulator_cmt
    f1, f2 = "Door Regulator Motor [LHF & RHR same]", "Door Regulator Motor [RHF & LHR same]"
    assert regulator_cmt(f1, "Front RH") == "Rear RH"
    assert regulator_cmt(f1, "RH") == "Rear RH"
    assert regulator_cmt(f1, "Rear LH") == "Front LH"
    assert regulator_cmt(f2, "Rear RH") == "Front RH" and regulator_cmt(f2, "Front LH") == "Rear LH"
    assert regulator_cmt(f2, "Front LH & Rear RH") == "Front LH & Rear RH"  # two doors: left alone
    assert regulator_cmt("Door Regulator Motor", "Front RH") == "Front RH"  # manual copy row, no bracket
    assert regulator_cmt(f1, "") == "" and regulator_cmt("Door Lock [LHF & RHR same]", "Front RH") == "Front RH"


def test_regulator_rule_writes_only_wrong_rows_with_full_keys():
    regulator_rule = hc.regulator_rule
    R = [["Door Regulator Motor", "1", "1", "Broken", "Door Regulator Motor [LHF & RHR same]", "catalogue", "Front RH"],
         ["Door Regulator Motor", "1", "1", "Broken", "Door Regulator Motor [RHF & LHR same]", "catalogue", "Front RH"],
         ["Door Regulator Motor", "1", "1", "Broken", "Door Regulator Motor", "manual", "Rear RH"]]
    fix, lines = regulator_rule(R)
    assert fix == {"=Door Regulator Motor [LHF & RHR same]": "Rear RH"} and len(lines) == 1


def test_review_r24_half_written_pair_is_written_again_not_kept():
    """review r24: #1 landed, #2 did not, the record was dropped (comment NOT SET): one comment for two rows is not the person's answer."""
    rows = [_full("Door Front LH"), _full("Door Front Hinge", "Upper LH"), _full("Door Front Hinge")]
    fix, _, lines, _ = hc.hinge_rule(rows)
    assert sorted(fix.values()) == ["Lower LH", "Upper LH"]
    assert not any("kept" in l for l in lines)
    rec = {"catalogue|Door Front Hinge|": {"written": ["Lower LH", "Upper LH"], "count": 2}}
    assert sorted(hc.hinge_rule(rows, rec)[0].values()) == ["Lower LH", "Upper LH"]
    both = [_full("Door Front LH"), _full("Door Front Hinge", "Upper LH & Lower LH"), _full("Door Front Hinge", "x LH Upper")]
    assert hc.hinge_rule(both)[0] == {}  # two comments on two rows, typed by a person: kept


def test_review_r25_qty_zero_row_is_not_part_of_the_hinge_group():
    """review r25: a row left at qty 0 is not in the estimate: a typed answer on the real row is kept, and a first run comments
    only the real row, keyed by its own place among rows of that text."""
    dead = ["Door Front Hinge", "0", "100.00", "", "Door Front Hinge", "catalogue", ""]
    typed = [_full("Door Front LH"), _full("Door Front Hinge", "Upper LH & Lower LH"), dead]
    fix, _, lines, _ = hc.hinge_rule(typed)
    assert fix == {} and any("kept" in l for l in lines)
    fresh = [_full("Door Front LH"), dead, _full("Door Front Hinge")]
    assert hc.hinge_rule(fresh)[0] == {"Door Front Hinge#2": "Upper LH & Lower LH"}


def test_review_r26_one_side_upper_and_lower_bracket_is_both_hinges():
    """review r26: "[LH Upper & Lower]" is one part for both LH hinges: one row gets the pair comment, never "Upper LH" alone."""
    assert hc.hinge_rule([_full("Door Front LH"), _full("Door Front Hinge [LH Upper & Lower]")])[0] == {
        "Door Front Hinge [LH Upper & Lower]": "Upper LH & Lower LH"}
    two = hc.hinge_rule([_full("Door Front LH"), _full("Door Front Hinge [LH Upper & Lower]"), _full("Door Front Hinge [LH Upper & Lower]")])[0]
    assert sorted(two.values()) == ["Lower LH", "Upper LH"]
