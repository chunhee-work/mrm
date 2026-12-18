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
