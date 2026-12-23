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


def test_delrow_deletes_only_the_exact_row_next_to_its_bracketed_twin(browser):  # noqa: F811
    src = (ROOT / "tools/mrm-bot/delrow.mjs").read_text()
    fn = re.search(r"const r=await page\.evaluate\((\(DESC\)=>\{.*?return del;\}),DESC\);", src, re.S).group(1)
    p = browser.new_page()
    p.set_content("""<input name=PROWCNT value=2><table>
      <tr><td><input name=PPT1></td><td id=PTDS1>Door Striker [FRT &amp; RR Same]</td></tr>
      <tr><td><input name=PPT2></td><td><input id=PDS2 value="Door Striker"></td></tr></table>
      <script>var q=[];function PQty(i,v){q.push(i+'='+v);}</script>""")
    assert p.evaluate(fn, "Door Striker") == ["2:Door Striker"]
    assert p.evaluate("q") == ["2=0"]   # the catalogue row with the bracket stays
    p.close()


def test_a_door_the_side_guard_keeps_is_never_a_thatcham_add():
    rows = [["Door Front LH", "1", "900.00", "A"], ["Door Rear RH", "1", "900.00", "A"]]
    names = ["Front Door Hinge LH", "Quarter Panel Outer RH"]
    assert sg.why_not("Door Front LH", "CP", sg.photos_of(names)) is None   # guard() keeps it
    assert sg.thatcham_extra(rows, names) == ["Door Rear RH"]


def test_not_deleted_is_exact_first_like_delrow():
    # delrow deletes the exact "Door Striker" (the manual copy) and leaves "Door Striker [FRT & RR Same]": not a NOT DELETED stop
    before = [["Door Striker", "1"], ["Door Striker [FRT & RR Same]", "1"]]
    after = [["Door Striker [FRT & RR Same]", "1"]]
    assert sg.not_deleted(["Door Striker"], after, before) == []
    assert sg.not_deleted(["Door Striker"], before, before) == ["Door Striker"]
    # no exact row before: the bracket-free name counts (WYP5152 Windscreen Front [Tinted Glass])
    assert sg.not_deleted(["Windscreen Front"], ROWS, ROWS) == ["Windscreen Front"]


def test_only_view_photos_or_a_planned_part_delete_nothing():
    assert sg.thatcham_extra(ROWS, ["Front View", "Rear View"]) == []
    names = ["Quarter Panel Outer RH"]
    assert "Windscreen Front" in sg.thatcham_extra(ROWS, names)
    # the plan ticked Windscreen Front itself (cat_<P>.json label): never deleted here
    assert "Windscreen Front" not in sg.thatcham_extra(ROWS, names, keep=["Windscreen Front [Tinted Glass]"])


def test_an_inner_lamp_nobody_photographed_is_named_by_its_whole_text():
    """review 2026-12-23: rows.mjs cuts its first field at 45 characters, and the brackets are written in many ways (labour_all.json)."""
    lamp = lambda br: [f"Lamp Assembly Rear RH (tts) [{br}]"[:45], "1", "100", "Bent", f"Lamp Assembly Rear RH (tts) [{br}]", "catalogue", ""]  # noqa: E731
    for br in ("inner", "Inner - at Tailgate", "Inner (at Bootlid)", "at Tailgate,Inner", "Inner,On Tailgate", "At Bootlid", "at Boot Lid"):
        assert sg.thatcham_extra([lamp(br)], ["Rear Lamp RH"]) == [f"Lamp Assembly Rear RH (tts) [{br}]"]
        assert sg.thatcham_extra([lamp(br)], ["Rear Lamp RH"], keep=[f"lamp assembly rear RH  (tts) [{br}]"]) == []   # the plan ticked it
        assert sg.thatcham_extra([lamp(br)], ["Rear Lamp RH", "Rear Lamp Inner RH"]) == []   # it has its own photo
    for br in ("outer", "Outer - at Quarter panel", "Quarter Panel,Outer", "Clear lens", "LH/RH,Gasket", "GUIDE"):
        assert sg.thatcham_extra([lamp(br)], ["Rear Lamp RH"]) == []


def test_cp_labels_come_from_what_was_ticked(tmp_path):
    import json
    (tmp_path / "s2").mkdir()
    cat = {"cat": [["10@1", "CG0012 [Tinted Glass] Windscreen Front (1)", 1], ["20@1", "LT0030 [All] Door Rear LH (1)", 1]]}
    (tmp_path / "s2" / "cat_X1.json").write_text(json.dumps(cat))
    (tmp_path / "s2" / "final_plan_X1.json").write_text(json.dumps({"CP": ["10@1", "20@1"]}))
    assert sg.cp_labels(str(tmp_path), "X1") == ["Windscreen Front [Tinted Glass]", "Door Rear LH"]
    # apply_<P>.json (guard() took Door Rear LH out) wins: that door is a Thatcham add again, the windscreen stays planned
    (tmp_path / "s2" / "apply_X1.json").write_text(json.dumps({"CP": ["10@1"]}))
    keep = sg.cp_labels(str(tmp_path), "X1")
    tx = sg.thatcham_extra(ROWS, ["Quarter Panel Outer RH"], keep)
    assert "Door Rear LH" in tx and "Windscreen Front" not in tx


# ---- item 3b: the rows file shared by finish.py, checkall.py and the full check ----
def test_rows_read_cuts_noise_retries_and_gives_empty_on_failure():
    outs = ["", "noise [[\"Bonnet\", \"1\"]]"]
    assert sg.parse_rows(lambda: outs.pop(0), sleep=lambda s: None) == [["Bonnet", "1"]]
    assert sg.parse_rows(lambda: "LOGGEDOUT", sleep=lambda s: None) == []


def test_a_failed_read_is_never_written_and_bad_files_are_not_read(tmp_path):
    f = str(tmp_path / "rows_X1_now.json")
    sg.save_rows(f, [["Bonnet", "1"]])
    assert sg.load_rows(f) == [["Bonnet", "1"]]
    sg.save_rows(f, [])   # a failed read removes the file
    assert not os.path.exists(f) and sg.load_rows(f) is None
    for bad in ("[]", "", "{not json"):
        open(f, "w").write(bad)
        assert sg.load_rows(f) is None   # empty or unreadable = not read: checkall reads the page


def test_not_deleted_line_when_the_rows_after_the_delete_are_unreadable():
    assert sg.delete_left(["Windscreen Front"], [], ROWS) == ["Windscreen Front", "(rows unreadable after the delete)"]
    assert sg.delete_left(["Windscreen Front"], ROWS[1:], ROWS) == []
    assert "could not be read" not in " ".join(sg.delete_left(["X"], [], []))


def test_thatcham_labour_to_untick():
    names = ["Quarter Panel Outer Rear RH", "Door Front Hinge LH", "N Front Pillar Outer LH"]
    assert sg.thatcham_labour(names) == ["Door Front RH", "Door Rear LH", "Door Rear RH", "Windscreen Front"]
    assert "Door Rear RH" not in sg.thatcham_labour(names, plan_n=["Door Rear RH"])   # the plan's own N stays
    assert sg.labour_to_untick(["Door Rear RH [x]", "Bonnet", "Door Front LH"], names) == ["Door Rear RH [x]"]
    assert sg.labour_to_untick(["Door Rear RH"], None) == []   # no photo names: never blind
