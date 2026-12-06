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
    assert cp == ["CP 100@123", "CM Fogging"]   # owner 2026-12-06: still off or not on the page -> manual rows, never a hand step
    assert lines[0].startswith("WYP5152 kept the N/R already ticked") and "R Bodyside Section Front RH" in lines[0]
    assert lines[1].startswith("WYP5152 LABOUR NOT TICKED") and "N Front Pillar Outer RH" in lines[1]
    assert "planned but not on the page" in lines[2] and "N Bonnet" in lines[2] and "Fogging" not in lines[2]


def test_manual_rows_from_parts_and_misc():
    cat = {"cat": [["100@123", "Door Mirror RH (87910-0D)", ""], ["10@1", "Bumper Front Cover", ""], ["70@9", "Bumper Rear Cover", ""]]}
    plan = {"manual": [["10", "Bumper Clips", "", "15", ""]], "qty": {"Door Mirror RH": 1}, "cmt": {}}
    rows = tc.manual_rows(["CP 100@123", "CM Number plate, rear", "CP 10@404"], cat, plan)
    assert rows[0] == ["100", "Door Mirror RH", "", "1", ""]          # catalogue label, part number dropped, its own group
    assert rows[1] == ["70", "Number plate, rear", "", "1", ""]       # a misc: the rear bumper's group
    assert len(rows) == 2                                              # a value with no catalogue label is skipped
    assert tc.manual_rows(["CM Bumper Clips"], cat, plan) == []        # already a manual row of the plan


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
    assert body.count("_tickall(p,c,e,{'CP':mv('CP')") == 1
    assert "m.startswith(('CP ','CM '))" in body   # labour alone never runs tickall again
    assert "tick_readback(p,c,e,o,P,C)" in src[src.index("def one(p):"):]
    assert "parts not ticked" not in body   # owner 2026-12-06: no hand-tick stop any more


def test_selcheck_reads_values_and_labels(browser):  # noqa: F811
    src = (ROOT / "tools/mrm-bot/selcheck.mjs").read_text()
    fn = re.search(r"const r=await page\.evaluate\((\(T\)=>\{.*?return \{sel:o,miss,gone,n:all\.CP\.length\};\}),T\);", src, re.S).group(1)
    p = browser.new_page()
    p.set_content("""<span><input type=checkbox name=CP value="10@1" checked>Bumper Front</span><br>
      <span><input type=checkbox name=CP value="10@2">Grille</span><br>
      <input type=checkbox name=CL checked>Bodyside Section Front RH<br><input type=checkbox name=CLR>Bodyside Section Front RH<br>
      <input type=checkbox name=CL>Front Pillar Outer RH<br><table><tr><td onclick="MClk(1)">Save</td></tr></table>""")
    r = p.evaluate(fn, {"CP": ["10@1", "10@2", "10@9"], "N": ["Front Pillar Outer RH", "Bodyside Section Front RH"],
                        "R": ["Bodyside Section Front RH"], "CM": []})
    assert r["miss"] == ["CP 10@2", "N Front Pillar Outer RH", "R Bodyside Section Front RH"]
    assert r["gone"] == ["CP 10@9"] and r["n"] == 2 and r["sel"]["CL"] == ["Bodyside Section Front RH"]
    p.close()


def test_a_misc_box_left_off_is_a_manual_row_not_labour():
    lines, stop = tc.readback_lines("X1", {"sel": {}, "miss": ["CM Electrical (check & diagnose)", "N Door Front RH"], "gone": []})
    assert stop == ["CM Electrical (check & diagnose)"]
    assert not any("Electrical" in l for l in lines) and any("LABOUR NOT TICKED" in l and "Door Front RH" in l for l in lines)


def _tick_readback(tmp_path, reads, retick_out="at dsp_selection\n"):
    """apply_plan.tick_readback run on its own (apply_plan.py runs a batch on import): selcheck answers come from `reads`."""
    import json as _json
    import re as _re
    src = (ROOT / "tools/step2/apply_plan.py").read_text()
    body = src[src.index("def _tickall"):src.index("def price_manual")]
    _sg = importlib.util.spec_from_file_location("side_guard_tc", ROOT / "tools/step2/side_guard.py")
    sg = importlib.util.module_from_spec(_sg); _sg.loader.exec_module(sg)
    (tmp_path / "state").mkdir(exist_ok=True)
    (tmp_path / "s2").mkdir(exist_ok=True)
    calls, stops = [], []
    ns = {"json": _json, "re": _re, "H": str(tmp_path), "B": str(tmp_path / "batch"), "os": os, "side_guard": sg,
          "tick_check": tc, "time": __import__("time"),
          "_selcheck": lambda c, e, p: reads.pop(0) if reads else None,
          "run": lambda *a, **k: (calls.append(a[0]), retick_out)[1],   # a[3] = the apply file tickall gets
          "nostop": lambda p, line: stops.append(line)}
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
