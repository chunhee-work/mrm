"""phase_a.py, website worker (owner 2026-12-10, Mac b16): a create Merimen answers "must have Handling Insurer indicated" made no case and
is submitted again after 20 s, at most 5 tries in all; any other answer keeps the stop. Mocked page answers, made-up plates."""

import importlib.util
import json
import os
import sys

import pytest

PLATE = "TST1234"
REFUSED = f'{PLATE}: ws=clicked => dsp_clmreg caseid=? MSG=["Policy must have Handling Insurer indicated"]'
MADE = f"{PLATE}: ws=clicked => dsp_estmain caseid=777"
OTHER = f'{PLATE}: ws=clicked => dsp_clmreg caseid=? MSG=["Branch is required"]'
WL = "ZZZ9999 111 9001\n"  # the worklist always shows some open case; none of this plate


@pytest.fixture()
def pa(tmp_path, monkeypatch):
    tb = os.path.join(os.path.dirname(__file__), "..", "..", "tools", "batch")
    monkeypatch.syspath_prepend(tb)
    spec = importlib.util.spec_from_file_location("phase_a_hi", os.path.join(tb, "phase_a.py"))
    try:
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    except Exception as e:  # noqa: BLE001  (needs the scripts' own imports)
        if os.environ.get("CI"):  # review r12: in CI a broken phase_a.py fails, never a silent skip
            raise
        pytest.skip(f"phase_a.py does not import here: {e}")
    batch = tmp_path / "case1"
    batch.mkdir()
    monkeypatch.setattr(sys, "argv", ["phase_a.py", str(batch), PLATE])
    # what s3 writes before the first submit, and createpar2's mark that Next was pressed
    json.dump({"before": []}, open(batch / f"create_submitted_{PLATE}", "w"))
    open(batch / f"create_next_{PLATE}", "w").write("x")
    return mod


def run(pa, first, answers, wl=WL):
    subs, waits = [], []

    def submit(plates):
        subs.append(list(plates))
        return answers[len(subs) - 1] if len(subs) <= len(answers) else answers[-1]

    lines, n = pa.retry_handling_insurer([PLATE], first, submit, lambda: (wl, bool(wl)), sleep=waits.append)
    return lines, n, subs, waits


def test_fails_twice_then_succeeds_one_case_two_waits(pa):
    lines, n, subs, waits = run(pa, REFUSED, [REFUSED, MADE])
    assert waits == [20, 20] and subs == [[PLATE], [PLATE]] and n[PLATE] == 3
    assert sum("caseid=777" in l for l in lines) == 1  # exactly one case
    assert pa.create_stops([PLATE], lines, n) == []
    pa.submit_result(PLATE, lines)
    assert pa.new_rows(PLATE, {}) == ["777"]  # the mark holds the case the third try made


def test_an_older_case_a_person_released_does_not_hold_the_next_try_back(pa):
    """worker/README.md: its number in create_ok_<PLATE> = another accident of the car, whoever made that case"""
    batch = sys.argv[1]
    json.dump({"before": ["500"]}, open(os.path.join(batch, f"create_submitted_{PLATE}"), "w"))
    other = os.path.join(os.path.dirname(batch), "case2")
    os.mkdir(other)
    open(os.path.join(other, "ids.txt"), "w").write(f"{PLATE} 500 9005\n")
    wl = f"{PLATE} 500 9005\n" + WL
    assert run(pa, REFUSED, [MADE], wl)[2] == []  # not released: another website case of the plate
    open(os.path.join(batch, f"create_ok_{PLATE}"), "w").write("500\n")
    lines, n, subs, waits = run(pa, REFUSED, [MADE], wl)
    assert subs == [[PLATE]] and n[PLATE] == 2 and lines[-1] == MADE


def test_always_refused_stops_after_5_tries_with_the_message(pa):
    lines, n, subs, waits = run(pa, REFUSED, [REFUSED])
    assert n[PLATE] == 5 and len(subs) == 4 and waits == [20] * 4
    stops = pa.create_stops([PLATE], lines, n)
    assert len(stops) == 1 and "not created: Merimen did not accept the form" in stops[0]
    assert "must have Handling Insurer indicated" in stops[0] and "5 tries" in stops[0]
    pa.submit_result(PLATE, lines)
    assert pa.new_rows(PLATE, {}) is None  # every try refused: the marks go, as before


def test_another_message_is_never_retried(pa):
    lines, n, subs, waits = run(pa, OTHER, [MADE])
    assert subs == [] and waits == [] and n[PLATE] == 1
    stops = pa.create_stops([PLATE], lines, n)
    assert len(stops) == 1 and "Branch is required" in stops[0] and "tries" not in stops[0]


def test_an_err_or_a_duplicate_page_is_never_retried(pa):
    for first in (REFUSED + f"\n{PLATE}:: ERR timeout", REFUSED.replace("ws=clicked", "DUPCONFIRM")):
        _, n, subs, waits = run(pa, first, [MADE])
        assert subs == [] and waits == [] and n[PLATE] == 1


def test_no_new_submit_when_the_worklist_shows_a_new_case_or_cannot_be_read(pa, monkeypatch):
    _, n, subs, waits = run(pa, REFUSED, [MADE], wl=WL + f"{PLATE} 555 9005\n")  # a case of the plate appeared since the submit
    assert subs == [] and waits == [20] and n[PLATE] == 1
    _, n, subs, _ = run(pa, REFUSED, [MADE], wl="")  # unreadable worklist: no proof that no case was made
    assert subs == [] and n[PLATE] == 1
    monkeypatch.setattr(pa.time, "sleep", lambda s: None)  # a firm whose list is empty (wl.mjs says so twice): nothing was made, sent again
    monkeypatch.setattr(pa, "safe", lambda name: "EMPTY: the worklist page shows no case\n")
    lines, n = pa.retry_handling_insurer([PLATE], REFUSED, lambda ps: MADE, pa.worklist, sleep=lambda s: None)
    assert n[PLATE] == 2 and MADE in lines


def test_each_new_submit_starts_without_the_next_mark(pa):
    seen = []

    def submit(plates):
        seen.append(pa.next_pressed(PLATE))
        return MADE

    pa.retry_handling_insurer([PLATE], REFUSED, submit, lambda: (WL, True), sleep=lambda s: None)
    assert seen == [False]


NOTPRESSED = f"{PLATE}: ERR branch not set on the submit form, Next not pressed"


def test_review_r26_refused_before_next_drops_the_marks_and_the_stop_names_that_try(pa, tmp_path):
    """review r26: a last try that createpar2 refused before Next sent nothing: the marks go (a case of the plate made later is
    never taken as this batch's), and create_stops leaves the reason to s4 instead of quoting an older Merimen answer."""
    batch = tmp_path / "case1"
    os.remove(batch / f"create_next_{PLATE}")  # this try never pressed Next
    lines = [REFUSED, NOTPRESSED]
    assert pa.not_pressed(PLATE, lines) and not pa.not_pressed(PLATE, [NOTPRESSED, MADE])
    assert pa.create_stops([PLATE], lines, {PLATE: 2}) == []
    pa.submit_result(PLATE, lines)
    assert not os.path.exists(batch / f"create_submitted_{PLATE}")
    assert pa.new_rows(PLATE, {PLATE: {"999": "1"}}) is None  # no mark: a later case of the plate is not ours


def test_review_r26_next_mark_kept_when_a_try_pressed_next(pa, tmp_path):
    pa.submit_result(PLATE, [NOTPRESSED])  # create_next still there (fixture): something may have gone out
    assert os.path.exists(tmp_path / "case1" / f"create_submitted_{PLATE}")


def test_review_r27_refused_before_next_then_handling_insurer_is_still_retried(pa):
    """review r27: try 1 refused before Next (nothing sent), the at-once resubmit got "must have Handling Insurer indicated": the
    owner's retry still runs, counting the resubmit as a try, and its success makes one case."""
    first = NOTPRESSED + "\n" + REFUSED
    subs, waits = [], []

    def submit(plates):
        subs.append(list(plates))
        return MADE

    lines, n = pa.retry_handling_insurer([PLATE], first, submit, lambda: (WL, True), sleep=waits.append, sent={PLATE: 2})
    assert subs == [[PLATE]] and n[PLATE] == 3
    assert pa.create_stops([PLATE], lines, n) == []
    pa.submit_result(PLATE, lines)
    assert pa.new_rows(PLATE, {}) == ["777"]


def test_review_r27_refused_before_next_then_any_refusal_drops_the_marks(pa, tmp_path):
    """review r27: try 1 refused before Next, try 2 refused by Merimen: nothing was made, so the marks go (Try again can run)."""
    lines = [NOTPRESSED, OTHER]
    assert not pa.err_maybe_sent(PLATE, lines) and pa.err_maybe_sent(PLATE, [f"{PLATE}: ERR timeout after Next"])
    pa.submit_result(PLATE, lines)
    assert not os.path.exists(tmp_path / "case1" / f"create_submitted_{PLATE}")
    assert not os.path.exists(tmp_path / "case1" / f"create_next_{PLATE}")
