"""2026-12-06 WYP5152: labour ticks Merimen takes off are reported (no stop, no rerun); parts that do not stick become manual rows
(owner 2026-12-06: all automated), and Thatcham's N labour for a door with no photo is unticked."""
import importlib.util
import os
import re
from pathlib import Path

from autopilot_worker import mac_run
from test_merimen_create import browser  # noqa: F401  (fixture)

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("tick_check_t", ROOT / "tools/step2/tick_check.py")
tc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tc)


def test_labour_taken_off_is_reported_and_parts_become_manual_rows():
    st = {"sel": {"CL": ["Bodyside Section Front RH"], "CLR": []},
          "miss": ["R Bodyside Section Front RH", "N Front Pillar Outer RH", "CP 100@123"], "gone": ["CM Fogging", "N Bonnet"]}
    lines, cp = tc.readback_lines("WYP5152", st)
    assert cp == ["CP 100@123"]   # owner 2026-12-06: a part still off -> a manual row, never a hand step
    assert lines[0].startswith("WYP5152 kept the N/R already ticked") and "R Bodyside Section Front RH" in lines[0]
    assert lines[1].startswith("WYP5152 LABOUR NOT TICKED") and "N Front Pillar Outer RH" in lines[1]
    assert lines[2].startswith("WYP5152 MISC NOT TICKED") and "CM Fogging" in lines[2]   # playbook 08: no hand-added misc
    assert "planned but not on the page" in lines[3] and "N Bonnet" in lines[3] and "Fogging" not in lines[3]


def test_manual_rows_take_the_name_without_code_group_part_number_or_bracket():
    cat = {"cat": [["100@123", "Door Mirror RH (87910-0D)", ""],
                   ["130@7", "LT0095 [All] Quarter Panel Liner Rear LH (6563858040)", ""],
                   ["10@1", "CG0012 [Tinted Glass] Windscreen Front (1)", ""]]}
    plan = {"manual": [["10", "Bumper Clips", "", "15", ""]], "qty": {"Quarter Panel Liner Rear LH": 2}, "cmt": {"Windscreen Front": "x"}}
    rows, skipped = tc.manual_rows(["CP 100@123", "CP 130@7", "CP 10@1", "CM Number plate, rear", "CP 10@404"], cat, plan)
    assert rows == [["100", "Door Mirror RH", "", "1", ""],
                    ["130", "Quarter Liner LH", "", "2", ""],   # prefix and part number dropped; playbook 07 name (round 15)
                    ["10", "Windscreen Front", "", "1", "x"]]            # its own catalogue group, the bracket cut
    assert skipped == ["CP 10@404"]                                       # no catalogue label: printed by the caller, never silent
    assert tc.manual_rows(["CP 130@7"], cat, {"manual": [["130", "Quarter Panel Liner Rear LH"]]}) == ([], [])   # already a manual row
    assert tc.manual_rows(["CP 130@7"], {}, {}) == ([], ["CP 130@7"])     # cat_<P>.json missing


def test_the_manual_row_of_another_variant_has_the_name_of_its_item():
    """review 2026-12-23: "- as above -" is a variant of the item with the same code; its manual row was called "- as above -"."""
    cat = {"cat": [["70@1", "CM1145 [FRT & RR Bumper Same] - as above - (9004468378)", ""], ["70@2", "CM1145 [FRT] Bumper Clips (9004467500)", ""],
                   ["70@3", "CE0263 [Red] - as above - (89341BZ010D0)", ""]]}
    assert tc.manual_rows(["CP 70@1"], cat, {"qty": {"Bumper Clips [FRT & RR Bumper Same]": 15}}) == ([["70", "Bumper Clips", "", "15", ""]], [])
    assert tc.names(["CP 70@1", "CP 70@2"], cat) == ["Bumper Clips", "Bumper Clips"]
    assert tc.manual_rows(["CP 70@3"], cat, {}) == ([], ["CP 70@3"]) and tc.names(["CP 70@3"], cat) == ["CP 70@3"]   # its item is not in the list: no row of a wrong name


def test_all_ticked_says_nothing():
    assert tc.readback_lines("X1", {"sel": {}, "miss": [], "gone": []}) == ([], [])


def test_labour_and_auto_manual_lines_are_not_case_stops(tmp_path):
    (tmp_path / "ids.txt").write_text("WYP5152 1 2\n")
    lab = 'WYP5152 LABOUR NOT TICKED (Merimen took it off, check): ["N Front Pillar Outer RH"]\n'
    assert mac_run.parse("B", "WYP5152", 0, lab, str(tmp_path)).stops == []
    am = ('WYP5152 AUTO MANUAL ROWS (not kept on / not on Select Parts): ["CP 100@1"] -> ["Door Mirror RH"]\n'
          'WYP5152 THATCHAM LABOUR UNTICKED: ["Door Rear RH"]\n')
    assert mac_run.parse("B", "WYP5152", 0, am, str(tmp_path)).stops == []


def test_apply_plan_rereads_and_reticks_once():
    src = (ROOT / "tools/step2/apply_plan.py").read_text()
    body = src[src.index("def tick_readback"):src.index("def price_manual")]
    assert body.count("_tickall(p,c,e,") == 2 and body.count("'apply2'") == 1   # the ticks once more, and the untick
    assert "m.startswith(('CP ','CM '))" in body   # labour alone never runs tickall again
    assert "if none else {'CP':mv('CP'),'N':[],'R':[],'CM':mv('CM')}" in body   # nor goes with the parts, but for a Save that kept nothing
    assert "tick_readback(p,c,e,o,P,C)" in src[src.index("def one(p):"):]
    assert "parts not ticked" not in body   # owner 2026-12-06: no hand-tick stop any more


def test_selcheck_reads_values_and_labels(browser):  # noqa: F811
    src = (ROOT / "tools/mrm-bot/selcheck.mjs").read_text()
    fn = re.search(r"const r=await page\.evaluate\((\(T\)=>\{.*?return \{sel:o,miss,gone,n:all\.CP\.length,cp:\[\.\.\.cv\]\};\}),T\);", src, re.S).group(1)
    p = browser.new_page()
    p.set_content("""<span><input type=checkbox name=CP value="10@1" checked>Bumper Front</span><br>
      <span><input type=checkbox name=CP value="10@2">Grille</span><br>
      <input type=checkbox name=CL checked>Bodyside Section Front RH<br><input type=checkbox name=CLR>Bodyside Section Front RH<br>
      <input type=checkbox name=CL>Front Pillar Outer RH<br><table><tr><td onclick="MClk(1)">Save</td></tr></table>""")
    r = p.evaluate(fn, {"CP": ["10@1", "10@2", "10@9"], "N": ["Front Pillar Outer RH", "Bodyside Section Front RH"],
                        "R": ["Bodyside Section Front RH"], "CM": []})
    assert r["miss"] == ["CP 10@2", "N Front Pillar Outer RH", "R Bodyside Section Front RH"]
    assert r["gone"] == ["CP 10@9"] and r["n"] == 2 and r["cp"] == ["10@1"] and r["sel"]["CL"] == ["Bodyside Section Front RH"]
    p.close()


def test_a_misc_box_left_off_is_a_line_not_labour_and_not_a_manual_row():
    lines, cp = tc.readback_lines("X1", {"sel": {}, "miss": ["CM Electrical (check & diagnose)", "N Door Front RH"], "gone": []})
    assert cp == []
    assert any(l.startswith("X1 MISC NOT TICKED") and "Electrical (check & diagnose)" in l for l in lines)
    assert any("LABOUR NOT TICKED" in l and "Door Front RH" in l and "Electrical" not in l for l in lines)


def _tick_readback(tmp_path, reads, retick_out="at dsp_selection\n", prices_on=True):
    """apply_plan.tick_readback run on its own (apply_plan.py runs a batch on import): selcheck answers come from `reads`."""
    import json as _json
    import re as _re
    src = (ROOT / "tools/step2/apply_plan.py").read_text()
    body = src[src.index("def off_of"):src.index("def price_manual")]
    _sg = importlib.util.spec_from_file_location("side_guard_tc", ROOT / "tools/step2/side_guard.py")
    sg = importlib.util.module_from_spec(_sg); _sg.loader.exec_module(sg)
    _rp = importlib.util.spec_from_file_location("replan_tc", ROOT / "tools/step2/replan.py")
    rp = importlib.util.module_from_spec(_rp); _rp.loader.exec_module(rp)
    (tmp_path / "state").mkdir(exist_ok=True)
    (tmp_path / "s2").mkdir(exist_ok=True)
    calls, stops = [], []
    ns = {"json": _json, "re": _re, "H": str(tmp_path), "B": str(tmp_path / "batch"), "os": os, "side_guard": sg,
          "tick_check": tc, "replan": rp, "time": __import__("time"),
          "manual_prices": __import__("types").SimpleNamespace(on=lambda: prices_on),
          "_selcheck": lambda c, e, p: reads.pop(0) if reads else None,
          "run": lambda *a, **k: (calls.append(a[0]), retick_out)[1],   # a[3] = the apply file tickall gets
          "nostop": lambda p, line: (stops.append(line), True)[1]}   # True = the case stops here (a first run; PASS_UNSURE goes on)
    exec(body, ns)
    return ns["tick_readback"], calls, stops


SEL_OK = {"CP": ["Bumper Front"], "CL": ["Bumper Front"], "CLR": [], "CM": [], "btns": ["Save", "Next"]}


def test_readback_labour_only_miss_does_not_retick_and_goes_on(tmp_path):
    f, calls, stops = _tick_readback(tmp_path, [{"sel": SEL_OK, "miss": ["N Front Pillar Outer RH"], "gone": []}])
    assert f("X1", "1", "2", "X1 tick ['ticked 1|2|0|0']") is True and calls == [] and stops == []


def test_readback_part_miss_reticks_once_then_becomes_a_manual_row(tmp_path):
    miss = {"sel": SEL_OK, "miss": ["CP 10@2"], "gone": ["CP 10@9"]}
    f, calls, stops = _tick_readback(tmp_path, [miss, dict(miss)])
    P = {"CP": ["10@1", "10@2", "10@9"], "N": [], "manual": []}
    C = {"cat": [["10@2", "Grille", ""], ["10@9", "Fog Lamp Front LH", ""]]}
    assert f("X1", "1", "2", "ticked 2|1|0|0", P, C) is True and calls == ["tickall.mjs"] and stops == []
    assert [m[1] for m in P["manual"]] == ["Grille", "Fog Lamp Front LH"]
    am = __import__("json").loads((tmp_path / "s2" / "automan_X1.json").read_text())
    assert am["gone"] == ["10@9"] and len(am["manual"]) == 2
    # the retry file holds only the missing part: no labour box is clicked a second time
    import json as _json
    assert _json.loads((tmp_path / "s2" / "apply2_X1.json").read_text()) == {"CP": ["10@2"], "N": [], "R": [], "CM": []}


def test_readback_unreadable_page_and_lost_save_are_stops(tmp_path):
    f, _, stops = _tick_readback(tmp_path, [None])
    assert f("X1", "1", "2", "ticked 1|0|0|0") is False and "did not load" in stops[0]
    f, _, stops = _tick_readback(tmp_path, [{"sel": dict(SEL_OK, btns=[]), "miss": [], "gone": []}])
    assert f("X1", "1", "2", "ticked 1|0|0|0") is False and "did not load" in stops[0]
    empty = {"CP": [], "CL": [], "CLR": [], "CM": [], "btns": ["Save"]}
    f, _, stops = _tick_readback(tmp_path, [{"sel": empty, "miss": [], "gone": []}])
    assert f("X1", "1", "2", "ticked 0|1|0|0") is False and "did not keep the ticks" in stops[0]   # nothing ticked at all
    f, _, stops = _tick_readback(tmp_path, [{"sel": dict(SEL_OK, CL=[]), "miss": [], "gone": []}])
    assert f("X1", "1", "2", "ticked 1|1|0|0") is True and stops == []   # labour alone empty: Merimen took it off


def test_readback_a_retick_that_stops_is_a_stop(tmp_path):
    f, _, stops = _tick_readback(tmp_path, [{"sel": SEL_OK, "miss": ["CM Electrical"], "gone": []}], retick_out="STOP: Save not confirmed\n")
    assert f("X1", "1", "2", "ticked 1|0|0|1") is False and stops == ["STOP: Save not confirmed"]


def test_readback_unticks_thatcham_door_labour_with_no_photo(tmp_path):
    # Quarter Panel Outer Rear RH photo: Thatcham ticks N Door Rear RH; no photo of that door -> the worker unticks it (one tickall)
    import json as _json
    b = tmp_path / "batch" / "report"; b.mkdir(parents=True)
    (b / "final_X1.json").write_text(_json.dumps([{"name": "Quarter Panel Outer Rear RH"}, {"name": "Door Front Hinge LH"}]))
    sel = dict(SEL_OK, CL=["Bumper Front", "Door Rear RH", "Door Front LH"])
    after = dict(SEL_OK, CL=["Bumper Front", "Door Front LH"])
    f, calls, stops = _tick_readback(tmp_path, [{"sel": sel, "miss": [], "gone": []}, {"sel": after, "miss": [], "gone": []}])
    assert f("X1", "1", "2", "ticked 1|1|0|0", {"CP": ["10@1"], "N": ["Bumper Front"]}, {}) is True and stops == []
    assert calls == ["tickall.mjs"]
    assert _json.loads((tmp_path / "s2" / "untick_X1.json").read_text())["UN"] == ["Door Rear RH"]   # the front-LH door has a photo
    assert _json.loads((tmp_path / "state" / "sel_X1_mine.json").read_text())["CL"] == ["Bumper Front", "Door Front LH"]


def test_every_part_off_while_labour_stays_ticked_is_manual_rows_not_a_lost_save(tmp_path, capsys):
    # review round 9: the old chain uses applyall's rule: a lost Save = nothing of any kind ticked
    st = {"sel": dict(SEL_OK, CP=[]), "miss": ["CP 10@2"], "gone": []}
    f, calls, stops = _tick_readback(tmp_path, [st, dict(st)])
    P, C = {"CP": ["10@2"], "N": ["Bumper Front"], "manual": []}, {"cat": [["10@2", "11 [Front] Grille (5311)", ""]]}
    assert f("X1", "1", "2", "ticked 1|1|0|0", P, C) is True and stops == []
    assert [m[1] for m in P["manual"]] == ["Grille"]


def test_an_unreadable_page_after_the_untick_save_is_a_stop(tmp_path):
    import json as _json
    b = tmp_path / "batch" / "report"; b.mkdir(parents=True)
    (b / "final_X1.json").write_text(_json.dumps([{"name": "Quarter Panel Outer Rear RH"}]))
    sel = dict(SEL_OK, CL=["Bumper Front", "Door Rear RH"])
    f, calls, stops = _tick_readback(tmp_path, [{"sel": sel, "miss": [], "gone": []}, None])
    assert f("X1", "1", "2", "ticked 1|1|0|0", {"CP": ["10@1"], "N": ["Bumper Front"]}, {}) is False
    assert calls == ["tickall.mjs"] and "untick after Save could not be read back" in stops[0]


def test_a_second_readback_keeps_the_earlier_auto_rows_in_automan(tmp_path):
    # review round 9: applyall's sel stage made the rows, its det stage failed, the old chain reads back again: automan keeps them
    import json as _json
    st = {"sel": SEL_OK, "miss": [], "gone": []}
    f, _, _ = _tick_readback(tmp_path, [st])
    P = {"CP": ["10@2"], "N": [], "manual": [["10", "Grille", "", "1", ""]],
         "_auto": {"items": ["CP 10@2"], "manual": [["10", "Grille", "", "1", ""]], "gone": ["10@2"]}}
    assert f("X1", "1", "2", "ticked 1|1|0|0", P, {}) is True
    am = _json.loads((tmp_path / "s2" / "automan_X1.json").read_text())
    assert am["manual"] == [["10", "Grille", "", "1", ""]] and am["gone"] == ["10@2"]


def test_auto_rows_with_manual_prices_off_get_a_price_check_line(tmp_path, capsys):
    miss = {"sel": SEL_OK, "miss": [], "gone": ["CP 10@9"]}
    f, _, _ = _tick_readback(tmp_path, [miss], prices_on=False)
    P, C = {"CP": ["10@9"], "N": [], "manual": []}, {"cat": [["10@9", "Fog Lamp Front LH", ""]]}
    assert f("X1", "1", "2", "ticked 1|1|0|0", P, C) is True
    assert "PRICE CHECK X1 Fog Lamp Front LH: no price from the plan" in capsys.readouterr().out


def test_a_label_with_no_code_keeps_its_first_word():
    cat = {"cat": [["10@1", "Windscreen [Tinted Glass] (123)", ""], ["20@1", "AB12 [Rear] Tail Lamp LH (8155)", ""]]}
    rows, skipped = tc.manual_rows(["CP 10@1", "CP 20@1"], cat, {})
    assert [r[1] for r in rows] == ["Windscreen", "Tail Lamp LH"] and skipped == []


def test_gone_parts_with_no_new_row_still_write_automan(tmp_path):
    # review round 10: a gone CP already a manual row of the plan makes no row, but mac_run must still take it out of the box count
    import json as _json
    f, _, _ = _tick_readback(tmp_path, [{"sel": SEL_OK, "miss": [], "gone": ["CP 10@9"]}])
    P = {"CP": ["10@1", "10@9"], "N": [], "manual": [["10", "Fog Lamp Front LH", "", "1", ""]]}
    assert f("X1", "1", "2", "ticked 1|1|0|0", P, {"cat": [["10@9", "Fog Lamp Front LH", ""]]}) is True
    am = _json.loads((tmp_path / "s2" / "automan_X1.json").read_text())
    assert am["gone"] == ["10@9"] and am["manual"] == []


def test_nothing_ticked_after_the_untick_save_is_a_stop(tmp_path):
    import json as _json
    b = tmp_path / "batch" / "report"; b.mkdir(parents=True)
    (b / "final_X1.json").write_text(_json.dumps([{"name": "Quarter Panel Outer Rear RH"}]))
    sel = dict(SEL_OK, CL=["Bumper Front", "Door Rear RH"])
    empty = {"CP": [], "CL": [], "CLR": [], "CM": [], "btns": ["Save"]}
    f, _, stops = _tick_readback(tmp_path, [{"sel": sel, "miss": [], "gone": []}, {"sel": empty, "miss": [], "gone": []}])
    assert f("X1", "1", "2", "ticked 1|1|0|0", {"CP": ["10@1"], "N": ["Bumper Front"]}, {}) is False
    assert "nothing ticked after the untick Save" in stops[0]


def test_a_reapply_of_the_same_plan_does_not_tick_an_auto_row_part_again(tmp_path):
    # review round 10: Try again (now put back by itself) must not bill a part twice (catalogue tick + the earlier manual row)
    import json as _json
    src = (ROOT / "tools/step2/apply_plan.py").read_text()
    body = src[src.index("def prev_auto"):src.index("def tick_readback")]
    (tmp_path / "s2").mkdir()
    (tmp_path / "s2" / "automan_X1.json").write_text(_json.dumps(
        {"items": ["CP 10@2"], "manual": [["10", "Grille", "", "1", ""]], "gone": [], "plan": "h1"}))
    ns = {"json": _json, "H": str(tmp_path)}
    exec(body, ns)
    P = {"CP": ["10@1", "10@2"], "manual": [], "_hash": "h1"}
    ns["prev_auto"]("X1", P)
    assert P["CP"] == ["10@1"] and [m[1] for m in P["manual"]] == ["Grille"] and P["_auto"]["items"] == ["CP 10@2"]
    P2 = {"CP": ["10@1", "10@2"], "manual": [], "_hash": "other"}   # another plan of the plate: the file is not used
    ns["prev_auto"]("X1", P2)
    assert P2["CP"] == ["10@1", "10@2"] and "_auto" not in P2


def test_a_part_with_no_name_is_not_kept_as_an_auto_row_item(tmp_path):
    import json as _json
    f, _, _ = _tick_readback(tmp_path, [{"sel": SEL_OK, "miss": [], "gone": ["CP 10@9", "CP 10@8"]}])
    P = {"CP": ["10@1", "10@8", "10@9"], "N": [], "manual": []}
    assert f("X1", "1", "2", "ticked 1|1|0|0", P, {"cat": [["10@9", "Fog Lamp Front LH", ""]]}) is True
    am = _json.loads((tmp_path / "s2" / "automan_X1.json").read_text())
    assert am["items"] == ["CP 10@9"] and sorted(am["gone"]) == ["10@8", "10@9"]   # 10@8 (no name) is ticked again on a re-apply


def test_a_part_whose_manual_copy_is_planned_is_a_note_not_a_silent_drop():
    # review round 12 (playbook 07 "Same catalogue item needed twice"): the CP did not stick, the plan's manual copy is there
    cat = {"cat": [["10@2", "DS001 [All] Door Striker (123)"]]}
    plan = {"manual": [["2", "Door Striker", "", "1", ""]]}
    copies = []
    rows, skipped = tc.manual_rows(["CP 10@2"], cat, plan, copies)
    assert rows == [] and skipped == [] and copies == ["CP 10@2"]


def test_a_copy_part_is_printed_and_not_kept_as_an_auto_row_item(tmp_path, capsys):
    f, calls, stops = _tick_readback(tmp_path, [{"sel": SEL_OK, "miss": ["CP 10@2"], "gone": []},
                                                {"sel": SEL_OK, "miss": ["CP 10@2"], "gone": []}])
    P = {"manual": [["2", "Door Striker", "", "1", ""]], "CP": ["10@2"]}
    C = {"cat": [["10@2", "DS001 [All] Door Striker (123)"]]}
    assert f("X1", "1", "2", "X1 tick ['ticked 1|1|0|0']", P, C) is True
    out = capsys.readouterr().out
    assert "AUTO MANUAL ROW NOT ADDED (the plan already has a manual copy row" in out and '["CP 10@2"] -> ["Door Striker"]' in out   # named, not only its code
    assert "CP 10@2" not in P["_auto"]["items"]


def test_an_untick_save_not_confirmed_is_a_stop_like_on_applyall(tmp_path):
    # review round 13: PR 251 - no gonext (a Save + Thatcham presses) after a Save that was not confirmed; §9 re-runs it once
    f, calls, stops = _tick_readback(tmp_path, [{"sel": {**SEL_OK, "CL": ["Bumper Front", "Door Rear LH"]}, "miss": [], "gone": []}],
                                     retick_out="STOP: Select Parts save not confirmed\n")
    import types
    f.__globals__["side_guard"] = types.SimpleNamespace(labour_to_untick=lambda *a: ["Door Rear LH"], names_for=lambda *a: ["Bonnet"],
                                                         cp_labels=lambda *a: [])
    assert f("X1", "1", "2", "X1 tick ['ticked 1|2|0|0']", {"N": ["Bumper Front"]}, {}) is False
    assert stops == ["STOP: Select Parts save not confirmed"]


def test_two_parts_of_one_name_are_not_a_manual_copy():
    # review round 23: the second part is never merged or renamed, and never silently dropped: it is a dup (a note)
    cat = {"cat": [["10@2", "BC001 [All] Bumper Clips [FRT] (1)"], ["11@2", "BC002 [All] Bumper Clips [RR] (2)"]]}
    copies, dups = [], []
    rows, skipped = tc.manual_rows(["CP 10@2", "CP 11@2"], cat, {"manual": []}, copies, dups)
    assert [r[1] for r in rows] == ["Bumper Clips"] and copies == [] and dups == ["CP 11@2"]


def test_a_part_matching_an_earlier_auto_row_is_a_dup_not_a_silent_drop():
    cat = {"cat": [["11@2", "BC002 [All] Bumper Clips [RR] (2)"]]}
    plan = {"manual": [["2", "Bumper Clips", "", "1", ""]], "_auto": {"manual": [["2", "Bumper Clips", "", "1", ""]]}}
    dups = []
    rows, skipped = tc.manual_rows(["CP 11@2"], cat, plan, [], dups)
    assert rows == [] and dups == ["CP 11@2"]


def test_auto_manual_prints_a_dup_and_keeps_it_out_of_the_auto_items(tmp_path, capsys):
    f, calls, stops = _tick_readback(tmp_path, [{"sel": SEL_OK, "miss": [], "gone": []}])
    am = f.__globals__["auto_manual"]
    P = {"manual": []}
    C = {"cat": [["10@2", "BC001 [All] Bumper Clips [FRT] (1)"], ["11@2", "BC002 [All] Bumper Clips [RR] (2)"]]}
    am("X1", P, C, ["CP 10@2", "CP 11@2"], [])
    out = capsys.readouterr().out
    assert 'AUTO MANUAL ROW NOT ADDED (same name as another auto row' in out and '["CP 11@2"] -> ["Bumper Clips"]' in out
    assert P["_auto"]["items"] == ["CP 10@2"]
    assert 'AUTO MANUAL ROWS (not kept on / not on Select Parts): ["CP 10@2"] -> ["Bumper Clips"]' in out   # round 24


def test_untick_thatcham_off_saves_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("UNTICK_THATCHAM", "0")
    f, calls, stops = _tick_readback(tmp_path, [{"sel": {**SEL_OK, "CL": ["Bumper Front", "Door Rear LH"]}, "miss": [], "gone": []}])
    import types
    f.__globals__["side_guard"] = types.SimpleNamespace(labour_to_untick=lambda *a: ["Door Rear LH"], names_for=lambda *a: ["Bonnet"],
                                                         cp_labels=lambda *a: [])
    assert f("X1", "1", "2", "X1 tick ['ticked 1|2|0|0']", {"N": ["Bumper Front"]}, {}) is True and calls == []


def test_untick_thatcham_off_still_notes_the_labour_left(tmp_path, monkeypatch, capsys):
    # review round 14: with the switch off the labour stays, and the person is told (a note, `_NOTE` matches it)
    monkeypatch.setenv("UNTICK_THATCHAM", "0")
    f, calls, stops = _tick_readback(tmp_path, [{"sel": {**SEL_OK, "CL": ["Bumper Front", "Door Rear LH"]}, "miss": [], "gone": []}])
    import types
    f.__globals__["side_guard"] = types.SimpleNamespace(labour_to_untick=lambda *a: ["Door Rear LH"], names_for=lambda *a: ["Bonnet"],
                                                         cp_labels=lambda *a: [])
    assert f("X1", "1", "2", "X1 tick ['ticked 1|2|0|0']", {"N": ["Bumper Front"]}, {}) is True and calls == []
    assert 'THATCHAM LABOUR STILL TICKED (untick off): ["Door Rear LH"]' in capsys.readouterr().out


def test_cp_labels_ignore_an_automan_file_of_another_plan(tmp_path):
    import hashlib, json as _j
    s2 = tmp_path / "s2"; s2.mkdir()
    (s2 / "final_plan_X1.json").write_bytes(b'{"CP": []}')
    (s2 / "automan_X1.json").write_text(_j.dumps({"manual": [["2", "Door Rear LH", "", "1", ""]], "file": "old"}))
    _sg = importlib.util.spec_from_file_location("side_guard_cl", ROOT / "tools/step2/side_guard.py")
    sg = importlib.util.module_from_spec(_sg); _sg.loader.exec_module(sg)
    assert "Door Rear LH" not in sg.cp_labels(str(tmp_path), "X1")
    (s2 / "automan_X1.json").write_text(_j.dumps({"manual": [["2", "Door Rear LH", "", "1", ""]],
                                                  "file": hashlib.sha1(b'{"CP": []}').hexdigest()[:16]}))
    assert "Door Rear LH" in sg.cp_labels(str(tmp_path), "X1")


def test_buttons_but_no_part_box_is_a_select_parts_stop(tmp_path):
    # review round 15: not the case's Select Parts -> never turn every planned part into a manual row
    f, calls, stops = _tick_readback(tmp_path, [{"sel": SEL_OK, "miss": [], "gone": ["CP 10@2"], "n": 0}])
    assert f("X1", "1", "2", "X1 tick ['ticked 0|1|0|0']", {"CP": ["10@2"]}, {}) is False
    assert stops and "no part boxes" in stops[0]


def test_a_part_the_untick_save_dropped_becomes_a_manual_row(tmp_path, capsys):
    sel = {**SEL_OK, "CL": ["Bumper Front", "Door Rear LH"]}
    f, calls, stops = _tick_readback(tmp_path, [{"sel": sel, "miss": [], "gone": [], "n": 1},
                                                {"sel": {**SEL_OK, "CP": []}, "miss": ["CP 10@2"], "gone": [], "n": 1}])
    import types
    f.__globals__["side_guard"] = types.SimpleNamespace(labour_to_untick=lambda *a: ["Door Rear LH"], names_for=lambda *a: ["Bonnet"],
                                                         cp_labels=lambda *a: [])
    P = {"N": ["Bumper Front"], "CP": ["10@2"]}
    C = {"cat": [["10@2", "BF001 [All] Bumper Front (1)"]]}
    assert f("X1", "1", "2", "X1 tick ['ticked 1|2|0|0']", P, C) is True and stops == []
    assert any(m[1] == "Bumper Front" for m in P["manual"]) and "CP 10@2" in P["_auto"]["items"]


def test_an_auto_row_follows_the_playbook_quarter_liner_name():
    cat = {"cat": [["10@2", "LT0095 [All] Quarter Panel Liner Rear LH (6563858040)"]]}
    rows, skipped = tc.manual_rows(["CP 10@2"], cat, {"manual": []})
    assert rows[0][1] == "Quarter Liner LH"


def test_a_lost_first_save_stops_before_any_retick(tmp_path):
    # review round 16: a re-tick that lands would hide a lost Save (the labour never saved)
    f, calls, stops = _tick_readback(tmp_path, [{"sel": {"CP": [], "CL": [], "CLR": [], "CM": [], "btns": ["Save", "Next"]},
                                                 "miss": ["CP 10@2", "N Bumper Front"], "gone": [], "n": 1}])
    assert f("X1", "1", "2", "X1 tick ['ticked 1|1|0|0']", {"CP": ["10@2"]}, {}) is False
    assert calls == [] and stops and "before any re-tick" in stops[0]


def test_no_retick_save_on_a_page_with_no_part_box(tmp_path):
    # review round 17: buttons but n = 0 is not the case's Select Parts: STOP with no extra Save (no apply2 tickall)
    f, calls, stops = _tick_readback(tmp_path, [{"sel": {**SEL_OK, "CM": []}, "miss": ["CM 2"], "gone": ["CP 10@2"], "n": 0}])
    assert f("X1", "1", "2", "X1 tick ['ticked 0|1|0|1']", {"CP": ["10@2"], "CM": ["2"]}, {}) is False
    assert calls == [] and stops and "no part boxes" in stops[0]


def test_a_misc_only_plan_on_a_page_with_no_part_box_is_a_stop(tmp_path):
    # review round 18: n = 0 is not the case's Select Parts for a misc-only plan either
    f, calls, stops = _tick_readback(tmp_path, [{"sel": {**SEL_OK, "CM": []}, "miss": ["CM 2"], "gone": [], "n": 0}])
    assert f("X1", "1", "2", "X1 tick ['ticked 0|0|0|1']", {"CM": ["2"]}, {}) is False
    assert calls == [] and stops and "no part boxes" in stops[0]


def test_a_misc_only_plan_with_no_part_box_after_the_untick_save_is_a_stop(tmp_path):
    # review round 19: the n = 0 STOP after the untick Save covers a misc-only plan too
    sel = {**SEL_OK, "CL": ["Bumper Front", "Door Rear LH"], "CM": ["2"]}
    f, calls, stops = _tick_readback(tmp_path, [{"sel": sel, "miss": [], "gone": [], "n": 1},
                                                {"sel": {**SEL_OK, "CM": ["2"]}, "miss": [], "gone": [], "n": 0}])
    import types
    f.__globals__["side_guard"] = types.SimpleNamespace(labour_to_untick=lambda *a: ["Door Rear LH"], names_for=lambda *a: ["Bonnet"],
                                                         cp_labels=lambda *a: [])
    assert f("X1", "1", "2", "X1 tick ['ticked 0|2|0|1']", {"N": ["Bumper Front"], "CM": ["2"]}, {}) is False
    assert stops and "no part boxes" in stops[-1]


def test_applyall_untick_result_is_code_not_a_comment():
    # review round 21: rev 27 left R.untick / R.untickLeft behind a `//` on the same line, so RESULT never carried them
    src = (ROOT / "tools/mrm-bot/applyall.mjs").read_text()
    code = "\n".join(re.sub(r"(^|\s)//.*$", "", l) for l in src.splitlines())   # round 22: any comment, any indent
    assert "R.untick=rd?bad:[]" in code and "R.untickLeft=rd?left:[]" in code


def test_sel_lines_prints_the_applyall_untick_result_as_plate_lines(capsys):
    import ast, json as _j
    src = (ROOT / "tools/step2/apply_plan.py").read_text()
    fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "sel_lines")
    g = {"json": _j}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "sel_lines", "exec"), g)
    g["sel_lines"]("X1", {"untick": ["Door Rear RH", "Door Front RH"], "untickLeft": ["Door Front RH"]})
    out = capsys.readouterr().out
    assert 'X1 THATCHAM LABOUR UNTICKED: ["Door Rear RH"]' in out
    assert 'X1 THATCHAM LABOUR STILL TICKED (Merimen kept it): ["Door Front RH"]' in out


def test_untick_switch_off_in_any_case(tmp_path):
    f, calls, stops = _tick_readback(tmp_path, [])
    assert f.__globals__["untick_on"]({"UNTICK_THATCHAM": "OFF"}) is False and f.__globals__["untick_on"]({}) is True


def test_an_auto_row_not_on_the_estimate_is_said_once():
    # review round 24: missing_after_apply says only the plan's own manual rows; an auto row that did not land is mac_run's
    # "did not fully land" note
    import ast
    src = (ROOT / "tools/step2/apply_plan.py").read_text()
    fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "_plan_manual")
    g = {}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "_plan_manual", "exec"), g)
    auto = ["2", "Bumper Clips", "", "1", ""]
    P = {"manual": [["9", "Wiper Cowl", "", "1", ""], auto], "_auto": {"manual": [auto]}}
    assert g["_plan_manual"](P)["manual"] == [["9", "Wiper Cowl", "", "1", ""]] and len(P["manual"]) == 2
    said = [l for l in src.splitlines() if "missing_after_apply(" in l and "out=lambda l: None" not in l]
    assert len(said) == 2 and all("missing_after_apply(_plan_manual(" in l for l in said)
