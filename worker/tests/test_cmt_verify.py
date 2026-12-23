import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools", "step2"))
import cmt_verify


def test_no_verify_line_means_every_key_missing():
    assert cmt_verify.missing({"Bumper Front": "LH"}, "comments set on Bumper Front\n") == ["Bumper Front"]


def test_a_comment_on_the_page_is_set_and_one_that_is_not_is_missing():
    out = "VERIFY Sensor Rear -> Rear LH & Rear RH | Door Striker -> Rear LH | Door Striker -> "
    assert cmt_verify.missing({"Sensor Rear": "Rear LH & Rear RH", "Door Striker#1": "Rear LH", "Door Striker#2": "Rear RH"}, out) == ["Door Striker#2"]


def test_save_not_landed_shows_old_comments():
    assert cmt_verify.missing({"Lamp Head": "LH"}, "VERIFY Lamp Head -> ") == ["Lamp Head"]


def test_full_text_and_rewritten_hinge_and_taking_off():
    out = "VERIFY Door Front Hinge -> Upper LH | Front Panel Upper -> "
    assert cmt_verify.missing({"=Door Front Hinge [LH Upper]": "LH", "=Front Panel Upper [x]": ""}, out) == []
    assert cmt_verify.missing({"=Front Panel Upper [x]": ""}, "VERIFY Front Panel Upper -> LH") == ["=Front Panel Upper [x]"]


def test_r21_same_side_on_another_row_is_not_enough():
    out = "VERIFY Door Striker -> Rear LH | Door Striker -> "
    assert cmt_verify.missing({"Door Striker#2": "Front LH"}, out) == ["Door Striker#2"]
    assert cmt_verify.missing({"Sensor Rear": "Rear LH (Inner)"}, "VERIFY Sensor Rear -> Rear LH") == ["Sensor Rear"]
    assert cmt_verify.missing({"=Door Front Hinge [LH Upper]#2": "Lower RH"}, "VERIFY Door Front Hinge -> Upper RH | Door Front Hinge -> ") == ["=Door Front Hinge [LH Upper]#2"]


def test_r21_exact_name_before_a_longer_one_and_empty_verify():
    out = "VERIFY Bumper Front Bracket Upper -> LH | Bumper Front Bracket -> "
    assert cmt_verify.missing({"Bumper Front Bracket": "LH"}, out) == ["Bumper Front Bracket"]
    assert cmt_verify.missing({"=Front Panel Upper [x]": ""}, "VERIFY ") == ["=Front Panel Upper [x]"]


def test_a_reload_that_did_not_load_counts_every_comment_as_missing():
    """review r21: setcmt prints VERIFY NOTLOADED when the reload after Save shows no estimate: a planned take-off is not counted as gone."""
    assert cmt_verify.missing({"Front Panel Upper": "", "Bonnet": "LH"}, "comments set on Bonnet\nVERIFY NOTLOADED") == ["Front Panel Upper", "Bonnet"]


def test_keyed_read_back_checks_each_key_against_the_row_setcmt_wrote():
    """review r22: VERIFYK holds the write's own keys: a boxless catalogue row ahead no longer shifts #2 onto #3's comment."""
    out = 'VERIFYK {"Door Striker#2": "Rear LH", "Door Striker#3": "Rear RH"}\nVERIFY Door Striker -> Rear LH | Door Striker -> Rear RH'
    assert cmt_verify.missing({"Door Striker#2": "Rear LH", "Door Striker#3": "Rear RH"}, out) == []
    out = 'VERIFYK {"=Door Front Hinge [LH Upper,LH Lower]#1": "Upper LH", "Bonnet": null}\nVERIFY Door Front Hinge -> Upper LH'
    assert cmt_verify.missing({"=Door Front Hinge [LH Upper,LH Lower]#1": "LH", "Bonnet": "LH", "=Front Panel Upper": ""}, out) == ["Bonnet"]


def test_a_page_not_read_back_is_unread_not_missing_proof():
    assert cmt_verify.unread("comments set on Bonnet\nVERIFY NOTLOADED")
    assert not cmt_verify.unread("TypeError: reading 'value'")   # review r23: setcmt died before writing: not written, keeps the stop
    assert not cmt_verify.unread("VERIFY ") and not cmt_verify.unread('VERIFYK {}\nVERIFY ')


def test_keyed_lists_check_every_row_a_plain_key_wrote():
    """review r23: setcmt writes a plain key into every row of that text; one row that did not take it is missing."""
    out = 'VERIFYK {"Sensor Rear": ["Rear LH & Rear RH", ""], "Bonnet": ["LH"]}\nVERIFY '
    assert cmt_verify.missing({"Sensor Rear": "Rear LH & Rear RH", "Bonnet": "LH"}, out) == ["Sensor Rear"]


def test_landed_is_nothing_left_to_do_for_a_second_start():
    """review 2026-12-23: a lost Save shows the old comments; a key without a row (NOT SET) would find none the second time either."""
    want = {"Headlamp": "LH", "Roof Rack": "RH"}
    keyed = lambda **d: "VERIFYK " + __import__("json").dumps({"Headlamp": ["LH"], "Roof Rack": ["RH"], **d}) + "\nVERIFY "
    assert cmt_verify.landed(want, keyed()) and not cmt_verify.landed(want, keyed(Headlamp=[""]))
    gone = keyed().replace(', "Roof Rack": ["RH"]', "")
    assert cmt_verify.landed(want, "NOT SET Roof Rack\n" + gone) and not cmt_verify.landed(want, gone)
    for broke in ("", "page did not load", "comments set on Headlamp\nVERIFY NOTLOADED"):
        assert not cmt_verify.landed(want, broke)
