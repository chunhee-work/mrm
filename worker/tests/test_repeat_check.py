"""Plan #246 C: the repeat check compares planner runs after the code rules (offline, made-up case)."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "step2"))
import repeat_check as rc  # noqa: E402


def _case(tmp_path, rows):
    home, batch = tmp_path / "home", tmp_path / "batch"
    (home / "s2").mkdir(parents=True)
    (home / "state").mkdir()
    (batch / "report").mkdir(parents=True)
    (home / "s2" / "cat_TST9.json").write_text(json.dumps({"cat": [["50@1", "LT1 [All] Door Striker (1)", 0]], "labs": []}))
    (home / "state" / "rows_TST9_now.json").write_text(json.dumps(rows))
    (batch / "meta.json").write_text(json.dumps({"TST9": "PERODUA MYVI 1.3 2011"}))
    (batch / "report" / "final_TST9.json").write_text(json.dumps([{"n": 1, "name": "Door Front RH"}]))
    rc.H = str(home)
    return str(batch)


ROWS = [["Door Striker [All]", "1", "384.20", "", "Door Striker [All]", "catalogue", ""],
        ["Door Front RH", "1", "900.00", "", "Door Front RH", "catalogue", ""],
        ["Door Front Hinge [RH Upper,LH Lower]", "1", "60.00", "", "Door Front Hinge [RH Upper,LH Lower]", "catalogue", ""]]


def _plans(tmp_path, *prices):
    out = []
    for i, p in enumerate(prices):
        f = tmp_path / f"plan{i}.json"
        f.write_text(json.dumps({"CP": ["50@1"], "manual": [["50", "Door Striker", p, "1", "Front RH"]]}))
        out.append(str(f))
    return out


def test_agent_prices_that_differ_come_out_the_same(tmp_path, capsys):
    b = _case(tmp_path, ROWS)
    assert rc.main([b, "TST9", "--plans", *_plans(tmp_path, "384.20", "21.90", "78.00")]) == 0
    assert "SAME manual prices" in capsys.readouterr().out


def test_switch_off_shows_the_old_difference(tmp_path, capsys):
    b = _case(tmp_path, ROWS)
    assert rc.main([b, "TST9", "--manual-prices", "off", "--plans", *_plans(tmp_path, "384.20", "21.90")]) == 1
    assert "DIFF price Door Striker" in capsys.readouterr().out


def test_snapshot_from_before_the_change_exits_2(tmp_path):
    b = _case(tmp_path, [r[:4] for r in ROWS])
    with pytest.raises(SystemExit) as e:
        rc.main([b, "TST9", "--plans", *_plans(tmp_path, "1")])
    assert e.value.code == 2


def test_labour_compare_same_on_run_one_cp_and_notes_own_cp():
    import repeat_check as rc
    cat = {"cat": [["70@1", "LT1 [All] Boot Floor (1)", 0], ["70@2", "LT2 [All] Quarter Panel LH (2)", 0]],
           "labs": [["Boot Floor", 0], ["Fuel Tank R&R", 0], ["Suspension Rear R&R", 0], ["Quarter Panel LH", 0]]}
    lines = []
    assert rc.labour_compare([{"CP": ["70@1"]}, {"CP": ["70@1", "70@2"]}], cat, out=lines.append) == 0
    assert lines[0].startswith("SAME") and any(l.startswith("note: labour with run 2") for l in lines)
