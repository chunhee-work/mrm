"""2026-12-06 WYP5152: labour ticks Merimen takes off are reported (no stop, no rerun); parts that do not stick stop the case."""
import importlib.util
import re
from pathlib import Path

from autopilot_worker import mac_run
from test_merimen_create import browser  # noqa: F401  (fixture)

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("tick_check_t", ROOT / "tools/step2/tick_check.py")
tc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tc)


def test_labour_taken_off_is_reported_and_parts_stop():
    st = {"sel": {"CL": ["Bodyside Section Front RH"], "CLR": []},
          "miss": ["R Bodyside Section Front RH", "N Front Pillar Outer RH", "CP 100@123"], "gone": ["CM Fogging"]}
    lines, cp = tc.readback_lines("WYP5152", st)
    assert cp == ["CP 100@123"]   # a planned misc not on Select Parts is no stop here (Try again cannot add it): _apply_clean fails it
    assert lines[0].startswith("WYP5152 kept the N/R already ticked") and "R Bodyside Section Front RH" in lines[0]
    assert lines[1].startswith("WYP5152 LABOUR NOT TICKED") and "N Front Pillar Outer RH" in lines[1]
    assert "planned but not on the page" in lines[2]


def test_all_ticked_says_nothing():
    assert tc.readback_lines("X1", {"sel": {}, "miss": [], "gone": []}) == ([], [])


def test_labour_line_is_not_a_case_stop_but_a_part_is(tmp_path):
    (tmp_path / "ids.txt").write_text("WYP5152 1 2\n")
    lab = 'WYP5152 LABOUR NOT TICKED (Merimen took it off, check): ["N Front Pillar Outer RH"]\n'
    assert mac_run.parse("B", "WYP5152", 0, lab, str(tmp_path)).stops == []
    part = 'WYP5152 STOP: parts not ticked after 2 tries: ["CP 100@1"] - tick them in Select Parts by hand (a misc not on Select Parts: add it on the estimate by hand), then Try again\n'
    assert any(re.search("parts not ticked", s) for s in mac_run.parse("B", "WYP5152", 0, part, str(tmp_path)).stops)


def test_apply_plan_rereads_and_reticks_once():
    src = (ROOT / "tools/step2/apply_plan.py").read_text()
    body = src[src.index("def tick_readback"):src.index("def one(p):")]
    assert body.count("run('tickall.mjs'") == 1 and body.count("_selcheck(c,e,p)") == 2
    assert "m.startswith(('CP ','CM '))" in body   # labour alone never runs tickall again
    assert "tick_readback(p,c,e,o)" in src[src.index("def one(p):"):]
    assert "nostop(p,f\"STOP: parts not ticked" in body   # a part still off = a STOP: no Next, no finish.py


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


def test_a_misc_box_left_off_is_a_stop_not_labour():
    lines, stop = tc.readback_lines("X1", {"sel": {}, "miss": ["CM Electrical (check & diagnose)", "N Door Front RH"], "gone": []})
    assert stop == ["CM Electrical (check & diagnose)"]
    assert not any("Electrical" in l for l in lines) and any("LABOUR NOT TICKED" in l and "Door Front RH" in l for l in lines)


def _tick_readback(tmp_path, reads, retick_out="at dsp_selection\n"):
    """apply_plan.tick_readback run on its own (apply_plan.py runs a batch on import): selcheck answers come from `reads`."""
    import json as _json
    import re as _re
    src = (ROOT / "tools/step2/apply_plan.py").read_text()
    body = src[src.index("def tick_readback"):src.index("def price_manual")]
    (tmp_path / "state").mkdir(exist_ok=True)
    (tmp_path / "s2").mkdir(exist_ok=True)
    calls, stops = [], []
    ns = {"json": _json, "re": _re, "H": str(tmp_path), "tick_check": tc, "time": __import__("time"),
          "_selcheck": lambda c, e, p: reads.pop(0) if reads else None,
          "run": lambda *a, **k: (calls.append(a[0]), retick_out)[1],   # a[3] = the apply file tickall gets
          "nostop": lambda p, line: stops.append(line)}
    exec(body, ns)
    return ns["tick_readback"], calls, stops


SEL_OK = {"CP": ["Bumper Front"], "CL": ["Bumper Front"], "CLR": [], "CM": [], "btns": ["Save", "Next"]}


def test_readback_labour_only_miss_does_not_retick_and_goes_on(tmp_path):
    f, calls, stops = _tick_readback(tmp_path, [{"sel": SEL_OK, "miss": ["N Front Pillar Outer RH"], "gone": []}])
    assert f("X1", "1", "2", "X1 tick ['ticked 1|2|0|0']") is True and calls == [] and stops == []


def test_readback_part_miss_reticks_once_then_stops_by_hand(tmp_path):
    miss = {"sel": SEL_OK, "miss": ["CP 10@2"], "gone": []}
    f, calls, stops = _tick_readback(tmp_path, [miss, dict(miss)])
    assert f("X1", "1", "2", "ticked 2|1|0|0") is False and calls == ["tickall.mjs"]
    assert stops and stops[0].startswith("STOP: parts not ticked after 2 tries") and "by hand" in stops[0]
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
