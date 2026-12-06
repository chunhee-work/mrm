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
    assert cp == ["CP 100@123"]
    assert lines[0].startswith("WYP5152 kept the N/R already ticked") and "R Bodyside Section Front RH" in lines[0]
    assert lines[1].startswith("WYP5152 LABOUR NOT TICKED") and "N Front Pillar Outer RH" in lines[1]
    assert "planned but not on the page" in lines[2]


def test_all_ticked_says_nothing():
    assert tc.readback_lines("X1", {"sel": {}, "miss": [], "gone": []}) == ([], [])


def test_labour_line_is_not_a_case_stop_but_a_part_is(tmp_path):
    (tmp_path / "ids.txt").write_text("WYP5152 1 2\n")
    lab = 'WYP5152 LABOUR NOT TICKED (Merimen took it off, check): ["N Front Pillar Outer RH"]\n'
    assert mac_run.parse("B", "WYP5152", 0, lab, str(tmp_path)).stops == []
    part = 'WYP5152 STOP: parts not ticked after 2 tries: ["CP 100@1"] - tick them in Select Parts by hand, then Try again\n'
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
