"""pick_model: the closest option on UNSURE (owner 2026-11-29), the history prior, the tie-break, and the case lines."""

from autopilot_worker.case_lines import car_model_line, took
from autopilot_worker.pick_model import pick

CASE = {"make": "PERODUA", "rcModel": "PERODUA / MYVI 1.5 SE", "cc": "1495", "transmission": "", "body": "5 DR", "jpjReg": "10/03/2016", "year": "2016"}


def opt(v, t, green=True):
    return {"v": v, "t": t, "c": "clsMTRModelLevel1" if green else "clsMTRModelLevel0"}


def test_a_clear_winner_is_ok_and_the_closest():
    o = [opt("1", "Myvi 2011 On 5 Dr Hatch 1.5 SE (A) 102Bhp (A) [01/15-10/17]"), opt("2", "Myvi 2005 To 2011 5 Dr Hatch 1.3 EZ (M) [05/05-10/11]")]
    r = pick({"PERODUA": o}, CASE)
    assert r["status"] == "OK" and r["pick"] == "1" and r["closest"] == "1" and r["basis"] == "RC"


def test_an_unsure_result_still_names_the_closest_option():
    o = [opt("1", "Myvi 2011 On 5 Dr Hatch 1.5 SE (A) [01/15-10/17]"), opt("2", "Myvi 2011 On 5 Dr Hatch 1.5 SE (A) [01/15-10/17]")]
    r = pick({"PERODUA": o}, CASE)
    assert r["status"] == "UNSURE" and r["closest"] in ("1", "2")


def test_a_weak_score_below_12_is_still_taken_when_the_family_fits():
    o = [opt("9", "Myvi 2005 To 2011 4 Dr Sal 1.0 X (M) [05/05-10/11]")]
    r = pick({"PERODUA": o}, CASE)
    assert r["status"] == "CLOSEST" and r["pick"] is None and r["closest"] == "9"


def test_a_wrong_family_is_never_taken():
    r = pick({"PERODUA": [opt("7", "Kancil 1994 To 2009 5 Dr Hatch 0.66 EX (M) [01/94-]")]}, CASE)
    assert r["closest"] is None and r["pick"] is None
    assert pick({"PERODUA": []}, CASE)["closest"] is None


def test_the_history_prior_decides_between_close_options_and_says_history():
    a = "Myvi 2011 On 5 Dr Hatch 1.5 SE (A) [01/15-10/17]"
    b = "Myvi 2011 On 5 Dr Hatch 1.5 SE Plus (A) [01/15-10/17]"
    stats = {"PERODUA|MYVI": {f"PERODUA {b}": 70, f"PERODUA {a}": 5}}
    r0 = pick({"PERODUA": [opt("a", a), opt("b", b)]}, CASE)
    r = pick({"PERODUA": [opt("a", a), opt("b", b)]}, CASE, stats)
    assert r0["status"] == "UNSURE" and r0["closest"] == "a"  # shorter text wins the plain tie
    assert r["closest"] == "b" and r["basis"] == "history"


def test_the_prior_never_lifts_an_option_outside_the_registration_bracket():
    inside = "Myvi 2011 On 5 Dr Hatch 1.5 SE (A) [01/15-10/17]"
    outside = "Myvi 2011 On 5 Dr Hatch 1.5 SE (A) [09/11-12/14]"
    stats = {"PERODUA|MYVI": {f"PERODUA {outside}": 500}}
    r = pick({"PERODUA": [opt("in", inside), opt("out", outside)]}, CASE, stats)
    assert r["closest"] == "in"
    from autopilot_worker.pick_model import history_prior, score

    both = {"PERODUA|MYVI": {f"PERODUA {outside}": 500, f"PERODUA {inside}": 50}}
    prior = history_prior("PERODUA", [(score(o, CASE), o) for o in (opt("in", inside), opt("out", outside))], both)
    assert "out" not in prior and prior["in"] > 0  # the prior itself skips a date-out option, however often it was chosen


def test_a_plain_tie_takes_the_shorter_text_whatever_the_order():
    a = "Myvi 2011 On 5 Dr Hatch 1.5 SE (A) [01/15-10/17]"
    b = "Myvi 2011 On 5 Dr Hatch 1.5 SE Plus (A) [01/15-10/17]"
    assert pick({"PERODUA": [opt("b", b), opt("a", a)]}, CASE)["closest"] == "a"
    assert pick({"PERODUA": [opt("a", a), opt("b", b)]}, CASE)["closest"] == "a"


def test_a_tie_takes_the_green_option_then_the_shorter_text():
    t = "Myvi 2011 On 5 Dr Hatch 1.5 SE (A) [01/15-10/17]"
    r = pick({"PERODUA": [opt("w", t, green=False), opt("g", t + " X", green=True)]}, {**CASE, "rcModel": "PERODUA / MYVI"})
    assert r["closest"] == "g"


def test_the_car_model_line_follows_playbook_09():
    veh = {"rc_model": "MYVI 1.5 SE", "cc": "1495", "reg_date": "10/03/2016"}
    line = car_model_line(veh, "Myvi 2011 On 5 Dr Hatch 1.5 SE (A) 102Bhp (A) [01/15-10/17]", "OK")
    assert line == ("Car model: Registration Date 📅 10/03/2016 · RC MYVI 1.5 SE · 1495cc · Merimen Myvi 2011 On 5 Dr Hatch 1.5 SE (A) 102Bhp (A)"
                    " · 📅 01/15-10/17 · ✅ exact")
    with_trans = car_model_line({**veh, "transmission": "Auto"}, "Myvi 2011 On 5 Dr Hatch 1.5 SE (A) [01/15-10/17]", "OK")
    assert "RC MYVI 1.5 SE · 1495cc · Auto · Merimen" in with_trans
    unsure = car_model_line(veh, "Myvi 2011 On 5 Dr Hatch 1.5 SE (A) [01/15-]", "UNSURE", "model closest match (history); also close: x", white=True)
    assert unsure.endswith("📅 01/15- · closest match (history); also close: x · ⚠️ no price data")


def test_took_says_seconds_then_minutes():
    assert took(41.2) == " (41 s)" and took(125) == " (2 min 05 s)" and took(-1) == " (0 s)"


# Mac b16 2026-12-10 (playbook 12): the grade from the insurance schedule when the RC names none, year-only brackets, a used import
# bracketed by the year made. Both copies (the worker's and tools/batch, which phase_a runs) must give the same answers. Made-up data.
def _both():
    import importlib.util
    import os

    from autopilot_worker import pick_model as worker_copy

    path = os.path.join(os.path.dirname(__file__), "..", "..", "tools", "batch", "pick_model.py")
    spec = importlib.util.spec_from_file_location("tools_batch_pick_model", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return (worker_copy, mod)


CITY = [opt("e", "City 2008 To 2013 4 Dr Sal 1.5 i-VTEC (Grade E) (A) [09/08-12/13]"), opt("s", "City 2008 To 2013 4 Dr Sal 1.5 i-VTEC (Grade S) (A) [09/08-12/13]")]
CITY_CASE = {"make": "HONDA", "rcModel": "HONDA / CITY 1.5L I-VTEC", "cc": "1497", "transmission": "Auto", "body": "4 Dr Sal", "jpjReg": "10/05/2010", "year": "2010"}


def test_b16_rc_without_a_grade_takes_the_schedules_grade_and_an_rc_grade_still_wins():
    for m in _both():
        assert m.pick({"HONDA": CITY}, CITY_CASE)["status"] == "UNSURE"  # E and S tie on the RC alone
        r = m.pick({"HONDA": CITY}, {**CITY_CASE, "schedModel": "HONDA CITY S"})
        assert r["status"] == "OK" and r["pick"] == "s" and "sched-trim:S" in r["why"]
        r = m.pick({"HONDA": CITY}, {**CITY_CASE, "rcModel": "HONDA / CITY 1.5 E", "schedModel": "HONDA CITY S"})
        assert r["pick"] == "e"  # the RC's own grade (+5) beats the schedule's (+3)


def test_b16_year_only_brackets_and_a_used_import_by_the_year_made():
    imp = [opt("a20", "Alphard MPV 2.5 DBA-AGH30W (A) [20-]"), opt("a15", "Alphard MPV 2.5 DBA-AGH30W (A) [15-]")]
    case = {"make": "TOYOTA", "rcModel": "TOYOTA / ALPHARD 2.5", "cc": "2493", "transmission": "Auto", "body": "MPV", "jpjReg": "03/02/2020", "year": "2015"}
    for m in _both():
        assert m.bracket("x [15-]") == ((2015, 1), None) and m.bracket("x [15-19]") == ((2015, 1), (2019, 12))
        assert m.bracket("x [01/15-10/17]") == ((2015, 1), (2017, 10))
        assert m.pick({"TOYOTA": imp}, case)["closest"] == "a20"  # registered 2020: both brackets hold it, the first option wins the tie
        r = m.pick({"TOYOTA": imp}, {**case, "status": "KENDERAAN IMPORT TERPAKAI"})
        assert r["status"] == "OK" and r["pick"] == "a15"  # made 2015: only [15-] holds the year made


# Mac b18 2026-12-15 (playbook 12 rule 5 + 16): Saga 1.3L CVT with no trim word = Executive; the Japanese model code from the RC text or a
# Japanese chassis number decides, and the green Grey Import option with that code wins. Both copies. Made-up data.
SAGA = [opt("std", "Saga 2016 On 4 Dr Sal 1.3 Standard (A) [09/16-12/19]"), opt("exe", "Saga 2016 On 4 Dr Sal 1.3 Executive (A) [09/16-12/19]")]
SAGA_CASE = {"make": "PROTON", "rcModel": "PROTON / SAGA 1.3L CVT", "cc": "1332", "transmission": "Auto", "body": "4 Dr Sal", "jpjReg": "10/05/2018", "year": "2018"}
VELL = [opt("g20", "Vellfire MPV 3.5 DBA-GGH20W (A) [08-]", green=False), opt("a25", "Vellfire MPV 2.4 (Grey Import) DBA-ANH25W (A) [08-]"),
        opt("a20", "Vellfire MPV 2.4 (Grey Import) DBA-ANH20W (A) [08-]")]
VELL_CASE = {"make": "TOYOTA", "rcModel": "TOYOTA / VELLFIRE", "cc": "2362", "transmission": "Auto", "body": "MPV", "jpjReg": "03/02/2014", "year": "2010",
             "status": "KENDERAAN IMPORT TERPAKAI"}


def test_b18_saga_cvt_without_a_trim_is_executive():
    for m in _both():
        r = m.pick({"PROTON": SAGA}, SAGA_CASE)
        assert r["status"] == "OK" and r["pick"] == "exe" and "saga-cvt-executive" in r["why"]
        assert m.pick({"PROTON": SAGA}, {**SAGA_CASE, "rcModel": "PROTON / SAGA 1.3L STANDARD CVT"})["pick"] == "std"  # an RC trim still wins


def test_b18_japanese_model_code_from_the_rc_or_the_chassis():
    for m in _both():
        assert m.pick({"TOYOTA": VELL}, VELL_CASE)["status"] == "UNSURE"   # the RC alone cannot tell ANH20 from ANH25
        r = m.pick({"TOYOTA": VELL}, {**VELL_CASE, "chassis": "ANH25-8055326"})
        assert r["status"] == "OK" and r["pick"] == "a25" and "jcode:ANH25" in r["why"] and "grey-green" in r["why"]
        r = m.pick({"TOYOTA": VELL}, {**VELL_CASE, "rcModel": "TOYOTA / VELLFIRE DBA-ANH20W", "chassis": "ANH25-8055326"})
        assert r["status"] == "OK" and r["pick"] == "a20"   # the RC's own code comes first; DBA- is not a trim word
        assert m.pick({"TOYOTA": VELL}, {**VELL_CASE, "chassis": "JTEBX3FJ10K012345"})["status"] == "UNSURE"   # a local VIN has no code
