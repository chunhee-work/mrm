"""2026-12-06 WYP5152 live test: Thatcham adds with no photo (Door Front/Rear LH/RH, Windscreen Front) are deleted on every run;
delrow.mjs also matches the row name without its [bracket]; finish.py says NOT DELETED instead of a bare "deleted"."""
import importlib.util
import os
import re
from pathlib import Path

from test_merimen_create import browser  # noqa: F401  (fixture)

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("side_guard_t", ROOT / "tools/step2/side_guard.py")
sg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sg)

ROWS = [["Windscreen Front [Tinted Glass]", "1"], ["Door Rear LH", "1"], ["Door Front RH", "1"], ["Front Pillar Outer RH", "1"]]


def test_thatcham_rows_without_a_photo():
    names = ["Door Front RH", "Front Pillar Outer RH"]
    assert sg.thatcham_extra(ROWS, names) == ["Windscreen Front", "Door Rear LH"]


def test_a_windscreen_photo_keeps_it_and_no_names_deletes_nothing():
    assert sg.thatcham_extra(ROWS, ["Windscreen Front", "Door Rear LH", "Door Front RH"]) == []
    assert sg.thatcham_extra(ROWS, ["Rear Windscreen", "Wiper Arm Front", "Door Rear LH Moulding", "Door Front RH"]) == ["Windscreen Front"]
    assert sg.thatcham_extra(ROWS, None) == [] and sg.thatcham_extra(ROWS, []) == []


def test_not_deleted_matches_with_and_without_bracket():
    assert sg.not_deleted(["Windscreen Front", "Door Rear LH", "Bonnet"], ROWS) == ["Windscreen Front", "Door Rear LH"]
    assert sg.not_deleted(["Windscreen Front"], ROWS[1:]) == []


def test_delrow_bracket_match(browser):  # noqa: F811
    src = (ROOT / "tools/mrm-bot/delrow.mjs").read_text()
    fn = re.search(r"const r=await page\.evaluate\((\(DESC\)=>\{.*?return del;\}),DESC\);", src, re.S).group(1)
    p = browser.new_page()
    p.set_content("""<input name=PROWCNT value=3><table>
      <tr><td><input name=PPT1></td><td><input id=PDS1 value="Windscreen Front [Tinted Glass]"></td></tr>
      <tr><td><input name=PPT2></td><td id=PTDS2>Door Rear LH</td></tr>
      <tr><td><input name=PPT3></td><td><input id=PDS3 value="Windscreen Front Moulding"></td></tr></table>
      <script>var q=[];function PQty(i,v){q.push(i+'='+v);}</script>""")
    assert p.evaluate(fn, "Windscreen Front|Door Rear LH") == ["1:Windscreen Front [Tinted Glass]", "2:Door Rear LH"]
    assert p.evaluate("q") == ["1=0", "2=0"]
    p.close()


def test_a_door_the_side_guard_keeps_is_never_a_thatcham_add():
    rows = [["Door Front LH", "1", "900.00", "A"], ["Door Rear RH", "1", "900.00", "A"]]
    names = ["Front Door Hinge LH", "Quarter Panel Outer RH"]
    assert sg.why_not("Door Front LH", "CP", sg.photos_of(names)) is None   # guard() keeps it
    assert sg.thatcham_extra(rows, names) == ["Door Rear RH"]
