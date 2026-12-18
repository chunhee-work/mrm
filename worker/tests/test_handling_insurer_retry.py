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

    lines, n = pa.retry_handling_insurer([PLATE], first, submit, lambda: wl, sleep=waits.append)
    return lines, n, subs, waits


def test_fails_twice_then_succeeds_one_case_two_waits(pa):
    lines, n, subs, waits = run(pa, REFUSED, [REFUSED, MADE])
    assert waits == [20, 20] and subs == [[PLATE], [PLATE]] and n[PLATE] == 3
    assert sum("caseid=777" in l for l in lines) == 1  # exactly one case
    assert pa.create_stops([PLATE], lines, n) == []
    pa.submit_result(PLATE, lines)
    assert pa.new_rows(PLATE, {}) == ["777"]  # the mark holds the case the third try made


def test_always_refused_stops_after_5_tries_with_the_message(pa):
    lines, n, subs, waits = run(pa, REFUSED, [REFUSED])
    assert n[PLATE] == 5 and len(subs) == 4 and waits == [20] * 4
    stops = pa.create_stops([PLATE], lines, n)
    assert len(stops) == 1 and "not created: Merimen did not accept the form" in stops[0]
    assert "must have Handling Insurer indicated" in stops[0] and "retried 5 times" in stops[0]
    pa.submit_result(PLATE, lines)
    assert pa.new_rows(PLATE, {}) is None  # every try refused: the marks go, as before


def test_another_message_is_never_retried(pa):
    lines, n, subs, waits = run(pa, OTHER, [MADE])
    assert subs == [] and waits == [] and n[PLATE] == 1
    stops = pa.create_stops([PLATE], lines, n)
    assert len(stops) == 1 and "Branch is required" in stops[0] and "retried" not in stops[0]


def test_an_err_or_a_duplicate_page_is_never_retried(pa):
    for first in (REFUSED + f"\n{PLATE}:: ERR timeout", REFUSED.replace("ws=clicked", "DUPCONFIRM")):
        _, n, subs, waits = run(pa, first, [MADE])
        assert subs == [] and waits == [] and n[PLATE] == 1


def test_no_new_submit_when_the_worklist_shows_a_new_case_or_cannot_be_read(pa):
    _, n, subs, waits = run(pa, REFUSED, [MADE], wl=WL + f"{PLATE} 555 9005\n")  # a case of the plate appeared since the submit
    assert subs == [] and waits == [20] and n[PLATE] == 1
    _, n, subs, _ = run(pa, REFUSED, [MADE], wl="")  # unreadable worklist: no proof that no case was made
    assert subs == [] and n[PLATE] == 1


def test_each_new_submit_starts_without_the_next_mark(pa):
    seen = []

    def submit(plates):
        seen.append(pa.next_pressed(PLATE))
        return MADE

    pa.retry_handling_insurer([PLATE], REFUSED, submit, lambda: WL, sleep=lambda s: None)
    assert seen == [False]
