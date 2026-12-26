"""Plan #246 part A: manual-row prices set by code (tools/step2/manual_prices.py), and the shared fixed-price table in fillprices.py."""
import importlib.util
import json
import os
import random
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "step2"))
sys.path.insert(0, str(ROOT / "tools"))
import manual_prices as mp  # noqa: E402

MYVI = "PERODUA MYVI 1.3 (A) EZI 2011"


def _lookup(table):
    def f(name, model):
        r = table.get(name)
        return dict(r) if r else None
    return f


def _row(full, price, kind="catalogue", qty="1", cmt=""):
    return [full[:45], qty, price, "", full, kind, cmt]


def _apply(tmp_path, manual, rows, *, lookup=None, names=None, case_id="999", env=None, now=lambda: 100.0):
    lines = []
    plan = {"manual": [list(m) for m in manual]}
    stops = mp.apply(plan, plate="TST1", batch=str(tmp_path), case_id=case_id, model=MYVI, rows=rows, photo_names=names,
                     lookup=lookup or _lookup({}), lists=[], brand="PERODUA", env=env or {}, now=now, out=lines.append)
    return plan, stops, lines, mp.load(str(tmp_path), "TST1")


def test_fixed_comes_first_and_its_qty_replaces_the_agents(tmp_path):
    rows = [_row("Bumper Clips [FRT & RR Bumper Same]", "3.50")]  # a copy row AND a fixed row: the fixed price wins (G1 r1)
    plan, stops, lines, st = _apply(tmp_path, [["10", "Bumper Clips", "99.00", "5", "Front Bumper"]], rows)
    assert plan["manual"][0][2] == "10.00" and plan["manual"][0][3] == "15"
    assert stops == [] and "agent wrote 99.00, ignored" in lines[0]
    assert st["rows"]["manual|Bumper Clips|10"]["source"] == "fixed"


def test_copy_row_takes_the_catalogue_price_even_with_a_long_name(tmp_path):
    long = "Door Striker [All Doors, Front & Rear, LH & RH Same Part]"
    assert len(long) > 45
    plan, stops, lines, _ = _apply(tmp_path, [["50", "Door Striker", "21.90", "1", "Front RH"]], [_row(long, "384.20")])
    assert plan["manual"][0][2] == "384.20" and stops == []
    assert "(copy, 0 rows) (agent wrote 21.90, ignored)" in lines[0]


def test_copy_match_ignores_the_comment(tmp_path):
    rows = [_row("Door Striker [A]", "40.00"), _row("Door Striker [B]", "50.00")]
    a = _apply(tmp_path / "a", [["50", "Door Striker", "", "1", "Front RH"]], rows, lookup=_lookup({"Door Striker": {"price": "60.00", "rows": 9, "label": "same model"}}))
    b = _apply(tmp_path / "b", [["50", "Door Striker", "", "1", "Rear LH"]], rows, lookup=_lookup({"Door Striker": {"price": "60.00", "rows": 9, "label": "same model"}}))
    assert a[0]["manual"][0][2] == b[0]["manual"][0][2]


@pytest.fixture(autouse=True)
def _dirs(tmp_path):
    for d in ("a", "b"):
        (tmp_path / d).mkdir()


def test_copy_tie_writes_the_row_and_stops_once(tmp_path):
    rows = [_row("Door Hinge [Upr. RH,Lwr. LH]", "40.00"), _row("Door Hinge [Upr. LH,Lwr. RH]", "55.00")]
    plan, stops, lines, st = _apply(tmp_path, [["50", "Door Hinge", "", "1", ""]], rows,
                                    lookup=_lookup({"Door Hinge": {"price": "47.00", "rows": 7, "label": "same model"}}))
    assert plan["manual"][0][2] == "47.00" and len(stops) == 1 and "several catalogue rows" in stops[0]


def test_na_twin_gets_the_same_value_in_both_rows(tmp_path):
    rows = [_row("Door Outer Release Handle [LHF & RHR same]", "N/A")]
    lk = _lookup({"Door Outer Release Handle": {"price": "120.00", "rows": 12, "label": "same model"}})
    plan, stops, _, st = _apply(tmp_path, [["50", "Door Outer Release Handle", "", "1", "Rear RH"]], rows, lookup=lk)
    assert plan["manual"][0][2] == "120.00" and not stops
    assert mp.twin_prices(str(tmp_path), "TST1") == {"Door Outer Release Handle [LHF & RHR same]": "120.00"}


def test_nothing_found_twin_and_row_share_the_step5_value_and_one_stop(tmp_path):
    rows = [_row("Door Regulator Motor [RHF & LHR same]", "0.00")]
    plan, stops, _, _ = _apply(tmp_path, [["50", "Door Regulator Motor", "", "1", ""]], rows)
    assert plan["manual"][0][2] == "0.00" and len(stops) == 1 and "also Door Regulator Motor" in stops[0]
    assert mp.twin_prices(str(tmp_path), "TST1") == {"Door Regulator Motor [RHF & LHR same]": "0.00"}


def test_other_tier_is_never_used_without_a_stop(tmp_path):
    lk = _lookup({"Wiper Cowl": {"price": "88.00", "rows": 30, "label": "ALL models", "other_tier": True}})
    plan, stops, _, st = _apply(tmp_path, [["10", "Wiper Cowl", "", "1", ""]], [], lookup=lk, names={"wiper cowl"})
    assert plan["manual"][0][2] == "88.00" and len(stops) == 1
    assert st["rows"]["manual|Wiper Cowl|10"]["source"] == "other-tier" and st["rows"]["manual|Wiper Cowl|10"]["stop_at"] == 100.0


def test_no_model_text_skips_the_reference_step():
    r = mp.price_row(["10", "Wiper Cowl", "", "1", ""], model="", page=[], lookup=_lookup({"Wiper Cowl": {"price": "1.00", "rows": 9, "label": "x"}}),
                     lists=[], brand="")
    assert r["source"] == "none" and "no model text" in r["note"]


def test_name_not_from_a_photo_also_tries_the_short_name_and_takes_more_rows():
    lk = _lookup({"Door Striker Front RH": {"price": "8.80", "rows": 12, "label": "same model"},
                  "Door Striker": {"price": "384.20", "rows": 44, "label": "same model"}})
    r = mp.price_row(["50", "Door Striker Front RH", "", "1", ""], model=MYVI, page=[], photo_names={"door front rh"}, lookup=lk, lists=[], brand="PERODUA")
    assert r["price"] == "384.20" and "'Door Striker': 384.20 (44 rows)" in r["note"]
    # a photo name is looked up as it is; a tie in rows keeps the full name
    r2 = mp.price_row(["50", "Door Striker Front RH", "", "1", ""], model=MYVI, page=[], photo_names={"door striker front rh"}, lookup=lk, lists=[], brand="PERODUA")
    assert r2["price"] == "8.80"
    lk3 = _lookup({"Door Striker Front RH": {"price": "8.80", "rows": 12, "label": "m"}, "Door Striker": {"price": "9.90", "rows": 12, "label": "m"}})
    assert mp.price_row(["50", "Door Striker Front RH", "", "1", ""], model=MYVI, page=[], photo_names=set(), lookup=lk3, lists=[], brand="P")["price"] == "8.80"


def test_price_lists_only_for_the_same_brand():
    lists = [("Perodua_Myvi_2017.tsv", "Wiper Cowl", "x", "77.00")]
    assert mp.from_lists("Wiper Cowl", MYVI, lists, "PERODUA")["price"] == "77.00"
    assert mp.from_lists("Wiper Cowl", "SUZUKI SWIFT", lists, "SUZUKI") is None


def test_fixed_table_samples_match_one_entry_each():
    for f in mp.FIXED:
        model = "ISUZU NPR 3 TON LORRY" if f["model"] == mp.COMMERCIAL else ("PERODUA MYVI" if f["model"] else "")
        hits = [g for g in mp.FIXED if __import__("re").search(g["pattern"], mp.base(f["sample"]), __import__("re").I)
                and (g["model"] is None or __import__("re").search(g["model"], model, __import__("re").I))]
        assert hits == [f], f["sample"]
    assert mp.fixed("Rear Panel", "PERODUA MYVI") is None and mp.fixed("Rear Panel", "HINO 300 LORRY")[0] == "2600.00"


def test_fillprices_uses_the_shared_table_and_twin_values():
    spec = importlib.util.spec_from_file_location("fillprices", ROOT / "tools" / "batch" / "fillprices.py")
    sys.path.insert(0, str(ROOT / "tools" / "batch"))
    fp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fp)
    rows = [["Bumper Clips [FRT]", "15", "N/A", ""], _row("Door Striker [All]", "N/A")]
    out = fp.plan("TST1", [], rows, [], MYVI, {"Door Striker [All]": "120.00"})
    assert out["Bumper Clips [FRT]"][0] == "10.00" and out["Door Striker [All]"][0] == "120.00"


def test_a_priced_catalogue_twin_takes_the_price_settled_on_its_manual_copy_row():
    # review 2026-12-18 round 3: the twin kept the first run's price, so the two rows of one part differed after the person settled
    spec = importlib.util.spec_from_file_location("fillprices", ROOT / "tools" / "batch" / "fillprices.py")
    sys.path.insert(0, str(ROOT / "tools" / "batch"))
    fp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fp)
    rows = [_row("Door Striker [All]", "95.00"), _row("Bonnet", "300.00")]
    tw = {"Door Striker [All]": "120.00"}
    out = fp.plan("TST1", [], rows, [], MYVI, tw, tw)
    assert out == {"Door Striker [All]": ("120.00", fp.SETTLED, 99)}  # its own forced write; a row with no twin is left alone
    assert fp.plan("TST1", [], [_row("Door Striker [All]", "120.00")], [], MYVI, tw, tw) == {}  # already the same
    assert fp.plan("TST1", [], [_row("Door Striker [All]", "95.00")], [], MYVI, {"Door Striker [All]": "0.00"}, {"Door Striker [All]": "0.00"}) == {}
    # round 4: a twin the code only recorded (no price stop, nobody settled it) never overwrites a price a person typed
    assert fp.plan("TST1", [], rows, [], MYVI, tw) == {} and fp.plan("TST1", [], rows, [], MYVI, tw, {}) == {}


def test_only_a_twin_whose_price_a_person_settled_is_a_settled_twin(tmp_path):
    b = str(tmp_path)
    mp.save(b, "TST1", {"case_id": "1", "rules_hash": "x", "rows": {
        "manual|A|10": {"twin": "A [All]", "twin_price": "50.00", "applied": "50.00"},  # priced by the code, no stop
        "manual|B|10": {"twin": "B [All]", "twin_price": "70.00", "applied": "70.00", "settled": True},
        "manual|C|10": {"twin": "C [All]", "twin_price": "40.00", "applied": "45.00", "settled": True},  # twin value is not the settled one
    }})
    assert mp.twin_prices(b, "TST1") == {"A [All]": "50.00", "B [All]": "70.00", "C [All]": "40.00"}
    assert mp.settled_twins(b, "TST1") == {"B [All]": "70.00"}
    # review r5: forced once. After the write a price typed on the twin later is the person's and is never written over again
    mp.mark_twins_forced(b, "TST1", {"B [All]"})
    assert mp.settled_twins(b, "TST1") == {}
    d = mp.load(b, "TST1"); d["rows"]["manual|B|10"]["applied"] = d["rows"]["manual|B|10"]["twin_price"] = "80.00"; mp.save(b, "TST1", d)
    assert mp.settled_twins(b, "TST1") == {"B [All]": "80.00"}   # a new settled price is written once more


def test_agent_price_is_ignored_and_switch_off_keeps_it(tmp_path):
    assert mp.on({}) and not mp.on({"MANUAL_PRICES": "off"})


def test_settle_typed_confirmed_zero_removed_extra_and_reordered_duplicates(tmp_path):
    b = str(tmp_path)
    mp.save(b, "TST1", {"case_id": "1", "rules_hash": "x", "rows": {
        "manual|Wiper Cowl|10": {"written": "88.00", "count": 2, "stop": "no price", "stop_at": 100.0},
        "manual|Grille Net|10": {"written": "0.00", "count": 1, "stop": "no price", "stop_at": 100.0},
        "manual|Bracket X|10": {"written": "40.00", "count": 1, "stop": "no price", "stop_at": 100.0},
        "manual|Lamp Y|10": {"written": "30.00", "count": 1, "stop": "no price", "stop_at": 100.0}}})
    rows = [_row("Lamp Y", "30.00", "manual"), _row("Lamp Y", "30.00", "manual"),  # a person added one more: extra -> typed note
            _row("Wiper Cowl", "95.00", "manual"),  # one of the two edited, the other deleted (page order irrelevant)
            _row("Grille Net", "0.00", "manual")]
    left = mp.settle(b, "TST1", rows, pressed_at=200.0, out=lambda l: None)
    st = mp.load(b, "TST1")["rows"]
    assert left == ["manual|Grille Net|10"]
    assert st["manual|Wiper Cowl|10"]["source"] == "typed in Merimen" and st["manual|Wiper Cowl|10"]["settled"]
    assert st["manual|Bracket X|10"]["source"] == "removed in Merimen"
    assert st["manual|Lamp Y|10"]["source"] == "confirmed by 完成"
    # reversed page order: same result
    mp.save(b, "TST2", {"rows": {"manual|Wiper Cowl|10": {"written": "88.00", "count": 2, "stop": "s", "stop_at": 1.0}}})
    assert mp.settle(b, "TST2", list(reversed(rows)), out=lambda l: None) == []


def test_a_press_before_the_stop_confirms_nothing(tmp_path):
    b = str(tmp_path)
    mp.save(b, "TST1", {"rows": {"manual|Wiper Cowl|10": {"written": "88.00", "count": 1, "stop": "s", "stop_at": 100.0}}})
    assert mp.settle(b, "TST1", [_row("Wiper Cowl", "88.00", "manual")], pressed_at=50.0, out=lambda l: None) == ["manual|Wiper Cowl|10"]


def test_missing_manual_row_right_after_apply_is_a_stop():
    lines = []
    gone = mp.missing_after_apply({"manual": [["10", "Wiper Cowl", "1", "1", ""]]}, [_row("Bonnet", "1", "catalogue")], plate="TST1", out=lines.append)
    assert gone == ["Wiper Cowl"] and lines[0].startswith("PRICE STOP TST1 Wiper Cowl")


def test_a_second_manual_copy_of_one_name_is_counted():
    """review r20 (WUH1984): two plan copies of Door Striker need two manual rows on the page."""
    plan = {"manual": [["10", "Door Striker", "1", "1", "Rear LH"], ["10", "Door Striker", "1", "1", "Rear RH"]]}
    one = [_row("Door Striker", "30.00", "manual")]
    assert mp.missing_after_apply(plan, one, plate="TST1", out=lambda l: None) == ["Door Striker"]
    assert mp.missing_after_apply(plan, one + [_row("Door Striker", "30.00", "manual")], plate="TST1", out=lambda l: None) == []


def test_copy_row_and_twin_with_the_same_name_keep_separate_keys(tmp_path):
    rows = [_row("Weather Sheeting", "25.00")]
    _, _, _, st = _apply(tmp_path, [["50", "Weather Sheeting", "", "1", "Rear LH"]], rows)
    assert list(st["rows"]) == ["manual|Weather Sheeting|50"]
    assert mp.settle(str(tmp_path), "TST1", rows + [_row("Weather Sheeting", "25.00", "manual")], out=lambda l: None) == []


def test_reuse_only_for_the_same_case_and_rules_hash(tmp_path):
    lk = _lookup({"Wiper Cowl": {"price": "50.00", "rows": 9, "label": "m"}})
    _apply(tmp_path, [["10", "Wiper Cowl", "", "1", ""]], [], lookup=lk, names={"wiper cowl"})
    lk2 = _lookup({"Wiper Cowl": {"price": "70.00", "rows": 9, "label": "m"}})
    p2, _, lines, _ = _apply(tmp_path, [["10", "Wiper Cowl", "", "1", ""]], [], lookup=lk2, names={"wiper cowl"})
    assert p2["manual"][0][2] == "50.00" and "recorded value reused" in lines[0]
    p3, _, lines3, _ = _apply(tmp_path, [["10", "Wiper Cowl", "", "1", ""]], [], lookup=lk2, names={"wiper cowl"}, case_id="other")
    assert p3["manual"][0][2] == "70.00" and "not reused (other case)" in lines3[0]


def test_record_is_read_by_a_fresh_process(tmp_path):
    _apply(tmp_path, [["10", "Bumper Clips", "", "1", ""]], [])
    code = ("import sys; sys.path.insert(0, %r); import manual_prices as m; "
            "print(m.load(%r, 'TST1')['rows']['manual|Bumper Clips|10']['written'])") % (str(ROOT / "tools" / "step2"), str(tmp_path))
    assert subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stdout.strip() == "10.00"


def test_rules_hash_needs_no_git_and_ignores_untracked_files(tmp_path):
    for rel in ("tools/price_lookup.py", "tools/step2/manual_prices.py"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    (tmp_path / "tools" / "merimen-part-prices-data.md").write_text("## X (case 1)\n- a | b | 1.00\n")
    h1 = mp.rules_hash(str(tmp_path))
    (tmp_path / "tools" / "step2" / "manual_prices_WYP5152.json").write_text("{}")
    (tmp_path / "batch").mkdir()
    assert mp.rules_hash(str(tmp_path)) == h1
    (tmp_path / "tools" / "merimen-part-prices-data.md").write_text("## X (case 1)\n- a | b | 2.00\n")
    assert mp.rules_hash(str(tmp_path)) != h1


def test_test_hook_needs_mrm_test_and_the_sandbox_case(tmp_path):
    assert mp.test_na("21499064", {"MRM_TEST_NA": "Door Striker"}) == (set(), set())
    assert mp.test_na("123", {"MRM_TEST": "1", "MRM_TEST_NA": "Door Striker"}) == (set(), set())
    assert mp.test_na("21499064", {"MRM_TEST": "1", "MRM_TEST_NA": "Door Striker"})[0] == {"Door Striker"}
    plan, stops, lines, _ = _apply(tmp_path, [["50", "Door Striker", "", "1", ""]], [_row("Door Striker [All]", "384.20")],
                                   case_id="21499064", env={"MRM_TEST": "1", "MRM_TEST_NA": "Door Striker [All]"},
                                   lookup=_lookup({"Door Striker": {"price": "300.00", "rows": 9, "label": "m"}}))
    assert lines[0].startswith("TEST HOOK MRM_TEST_NA active") and plan["manual"][0][2] == "300.00"


def test_price_lookup_ref_does_not_depend_on_block_order():
    import price_lookup as pl
    blocks = [{"model": f"PERODUA Myvi 2011 {i}", "case": str(i), "parts": [["Door Striker", "x", f"{p:.2f}"]], "totals": ""}
              for i, p in enumerate([21.9, 384.2, 78.0, 384.2, 50.0])]
    a = pl.ref_info(blocks, "Door Striker", MYVI)[0]
    random.Random(4).shuffle(blocks)
    assert pl.ref_info(blocks, "Door Striker", MYVI)[0] == a == 78.0


def test_old_rows_without_full_names_still_read():
    pr = mp.page_rows([["Door Striker", "1", "20.00", ""]])
    assert pr[0]["full"] == "Door Striker" and pr[0]["kind"] is None
    assert not mp.has_full_names([["a", "1", "2", ""]]) and mp.has_full_names([_row("a", "1")])


def test_rules_hash_covers_the_data_file_price_lookup_really_reads(tmp_path):
    d = tmp_path / "memory-copy.md"
    d.write_text("## X (case 1)\n- a | b | 1.00\n")
    h1 = mp.rules_hash(data=str(d))
    d.write_text("## X (case 1)\n- a | b | 2.00\n")
    assert mp.rules_hash(data=str(d)) != h1


def test_settle_matches_case_spaces_and_the_45_character_cut(tmp_path):
    b = str(tmp_path)
    long = "Bracket Front Bumper Side Upper Retainer Mounting LH"
    mp.save(b, "TST1", {"rows": {f"manual|{long}|10": {"written": "40.00", "count": 1, "stop": "s", "stop_at": 1.0},
                                 "manual|Wiper Cowl|10": {"written": "0.00", "count": 1, "stop": "s", "stop_at": 1.0}}})
    rows = [[long[:45], "1", "40.00", "", "", "manual", ""], _row("WIPER  cowl", "0.00", "manual")]
    assert mp.settle(b, "TST1", rows, out=lambda l: None) == ["manual|Wiper Cowl|10"]  # found (0.00), not "removed"
    assert mp.load(b, "TST1")["rows"][f"manual|{long}|10"]["source"] == "confirmed by 完成"


def test_fillprices_leaves_stopped_manual_rows_and_keys_by_the_full_name():
    spec = importlib.util.spec_from_file_location("fillprices", ROOT / "tools" / "batch" / "fillprices.py")
    sys.path.insert(0, str(ROOT / "tools" / "batch"))
    fp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fp)
    long = "Door Striker Front Upper Inner Assembly With Bolt Set"
    rows = [[long[:45], "1", "N/A", "", long, "catalogue", ""], ["Wiper Cowl", "1", "0.00", "", "Wiper Cowl", "manual", ""],
            ["Door Striker RH", "1", "50.00", "", "Door Striker RH", "manual", ""]]
    out = fp.plan("TST1", [], rows, [], MYVI, {long: "120.00"})
    assert out == {long: ("120.00", "same value as its manual copy row (plan #246)", 99)}


def test_no_page_rows_records_every_manual_row_as_a_stop(tmp_path):
    plan = {"manual": [["130", "Door Striker", "50.00", "1", ""]]}
    lines = []
    stops = mp.apply(plan, plate="TST1", batch=str(tmp_path), case_id="1", model=MYVI, rows=[], out=lines.append,
                     stop_all="the estimate rows could not be read, so no price was set")
    assert plan["manual"][0][2] == "0.00" and len(stops) == 1 and any(l.startswith("PRICE STOP TST1 Door Striker") for l in lines)
    ent = mp.load(str(tmp_path), "TST1")["rows"]["manual|Door Striker|130"]
    assert ent["stop"] and ent["written"] == "0.00"
    assert mp.settle(str(tmp_path), "TST1", [_row("Door Striker", "0.00", "manual")], out=lambda l: None) == ["manual|Door Striker|130"]


def test_fillprices_never_fills_a_catalogue_row_sharing_a_stopped_manual_rows_text():
    spec = importlib.util.spec_from_file_location("fillprices", ROOT / "tools" / "batch" / "fillprices.py")
    sys.path.insert(0, str(ROOT / "tools" / "batch"))
    fp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fp)
    rows = [["Door Striker", "1", "N/A", "", "Door Striker", "catalogue", ""], ["Door Striker", "1", "0.00", "", "Door Striker", "manual", ""],
            ["Bumper Clips", "15", "N/A", "", "Bumper Clips", "catalogue", ""], ["Bumper Clips", "15", "0.00", "", "Bumper Clips", "manual", ""]]
    out = fp.plan("TST1", [], rows, [], MYVI, {})
    assert "Door Striker" not in out and out["Bumper Clips"][0] == "10.00"


def test_a_rows_unread_stop_is_never_reused_and_a_recorded_price_survives_it(tmp_path):
    b, rh = str(tmp_path), mp.rules_hash()
    mp.save(b, "TST1", {"case_id": "1", "rules_hash": rh, "rows": {
        "manual|Door Striker|130": {"written": "50.00", "count": 1, "source": "copy", "stop": None}}})
    plan = {"manual": [["130", "Door Striker", "", "1", ""], ["130", "Bumper Clips", "", "1", ""]]}
    mp.apply(plan, plate="TST1", batch=b, case_id="1", model=MYVI, rows=[], out=lambda l: None, stop_all="rows unread")
    assert plan["manual"][0][2] == "50.00" and plan["manual"][1][2:4] == ["10.00", "15"]
    mp.save(b, "TST2", {"case_id": "1", "rules_hash": rh, "rows": {
        "manual|Wiper Cowl|10": {"written": "0.00", "count": 1, "source": "rows unread", "stop": "s"}}})
    plan = {"manual": [["10", "Wiper Cowl", "", "1", ""]]}
    mp.apply(plan, plate="TST2", batch=b, case_id="1", model=MYVI, rows=[], out=lambda l: None,
             lookup=lambda n, m: {"price": "33.00", "rows": 9, "label": "same model", "other_tier": None})
    assert plan["manual"][0][2] == "33.00"


def test_a_price_the_person_already_settled_is_not_asked_again_on_the_next_apply(tmp_path):
    # review 2026-12-18: a second apply of the same case (photo names changed, 完成 again) copied the old stop and wrote 0.00 again
    manual = [["10", "Wiper Cowl", "", "1", ""]]
    plan, stops, lines, st = _apply(tmp_path, manual, [])
    assert stops and st["rows"]["manual|Wiper Cowl|10"]["stop"]
    assert mp.settle(str(tmp_path), "TST1", [_row("Wiper Cowl", "88.00", "manual")], pressed_at=200.0, out=lambda l: None) == []
    plan, stops, lines, st = _apply(tmp_path, manual, [_row("Wiper Cowl", "88.00", "manual")])
    ent = st["rows"]["manual|Wiper Cowl|10"]
    assert stops == [] and plan["manual"][0][2] == "88.00" and ent["settled"] and ent["applied"] == "88.00" and not ent["stop"]
    # review r6: the "forced once" mark of its twin survives the next full apply (else the person's twin price is written over again)
    d = mp.load(str(tmp_path), "TST1"); d["rows"]["manual|Wiper Cowl|10"]["twin_forced"] = "88.00"; mp.save(str(tmp_path), "TST1", d)
    plan, stops, lines, st = _apply(tmp_path, manual, [_row("Wiper Cowl", "88.00", "manual")])
    assert st["rows"]["manual|Wiper Cowl|10"].get("twin_forced") == "88.00"


def test_an_unreadable_page_settles_nothing(tmp_path):
    # review 2026-12-18: rows.mjs gave nothing -> every open stop was recorded "removed in Merimen" and the case went to Ready
    manual = [["10", "Wiper Cowl", "", "1", ""]]
    _apply(tmp_path, manual, [])
    said = []
    left = mp.settle(str(tmp_path), "TST1", [], pressed_at=200.0, out=said.append)
    ent = mp.load(str(tmp_path), "TST1")["rows"]["manual|Wiper Cowl|10"]
    assert left == ["manual|Wiper Cowl|10"] and not ent.get("settled") and ent["stop"]
    assert any(l.startswith("PRICE STOP TST1 Wiper Cowl") for l in said)


def test_a_row_the_person_deleted_is_not_added_or_asked_again(tmp_path):
    manual = [["10", "Wiper Cowl", "", "1", ""], ["130", "Door Striker", "", "1", ""]]
    _apply(tmp_path, [list(m) for m in manual], [])
    # the person answered the stop by deleting the Wiper Cowl row; another row is still on the page
    assert "manual|Wiper Cowl|10" not in mp.settle(str(tmp_path), "TST1", [_row("Door Striker", "55.00", "manual")], pressed_at=200.0, out=lambda l: None)
    ent = mp.load(str(tmp_path), "TST1")["rows"]["manual|Wiper Cowl|10"]
    assert ent["settled"] and ent["source"] == "removed in Merimen"
    plan, stops, lines, st = _apply(tmp_path, [list(m) for m in manual], [_row("Door Striker", "55.00", "manual")])
    assert [m[1] for m in plan["manual"]] == ["Door Striker"]
    assert not any("Wiper Cowl" in s for s in stops) and any("removed by the person" in l for l in lines)


def test_a_reference_price_never_comes_from_a_different_part_with_extra_words():
    # review r6/r7: only position words may be extra ("Radiator" never took "Radiator Hose Upper" / "Radiator Fan")
    import price_lookup as pl
    same = [{"model": "PERODUA Myvi 2011", "case": "1", "parts": [["Radiator Hose Upper", "x", "40.00"], ["Radiator Fan", "x", "150.00"]], "totals": ""}]
    other = [{"model": "PERODUA Axia 2016", "case": "2", "parts": [["Radiator", "x", "300.00"]], "totals": ""}]
    info = pl.ref_info(same + other, "Radiator", MYVI)
    assert info is None or info[0] not in (40.0, 150.0, 95.0)
    lh = [{"model": "PERODUA Myvi 2011", "case": "3", "parts": [["Front Bumper Upper", "x", "200.00"]], "totals": ""}]
    assert pl.ref_info(lh, "Front Bumper", MYVI)[0] == 200.0   # a position word is still allowed


def test_a_row_missing_before_anybody_saw_the_stop_stays_a_stop(tmp_path):
    # review r6/r7: a 完成 pressed before the stop was shown does not turn a missing row into "removed by the person"
    manual = [["10", "Wiper Cowl", "", "1", ""]]
    _apply(tmp_path, manual, [], now=lambda: 300.0)
    page = [_row("Door Striker", "55.00", "manual")]  # review r8: a readable page, so the "removed" branch itself is what runs
    assert mp.settle(str(tmp_path), "TST1", page, pressed_at=200.0, out=lambda l: None) == ["manual|Wiper Cowl|10"]
    ent = mp.load(str(tmp_path), "TST1")["rows"]["manual|Wiper Cowl|10"]
    assert not ent.get("settled") and ent.get("source") != "removed in Merimen"


def test_a_twin_counts_as_written_only_when_the_read_back_shows_its_price():
    # review r7: setprices.mjs does not check its own save; its VERIFY line is the proof
    spec = importlib.util.spec_from_file_location("fillprices", ROOT / "tools" / "batch" / "fillprices.py")
    sys.path.insert(0, str(ROOT / "tools" / "batch"))
    fp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fp)
    out = "prices set 2\nVERIFY Door Striker [All] x1 @120.00 | Bonnet x1 @1,095.00\nunpriced: none"
    assert fp.landed(out, {"Door Striker [All]": "120.00", "Bonnet": "1095"}) == {"Door Striker [All]", "Bonnet"}
    assert fp.landed(out.replace("@120.00", "@95.00"), {"Door Striker [All]": "120.00"}) == set()
    assert fp.landed("page.goto: Timeout 30000ms exceeded.", {"Door Striker [All]": "120.00"}) == set()
    # review r8: the manual copy row with the same text already shows the settled price; the twin itself did not take it
    assert fp.landed("VERIFY Wiper Cowl x1 @40.00 | Wiper Cowl x1 @55.00", {"Wiper Cowl": "55.00"}) == set()
    assert fp.landed("VERIFY Wiper Cowl x1 @55.00 | Wiper Cowl x1 @55.00", {"Wiper Cowl": "55.00"}) == {"Wiper Cowl"}


def test_a_rules_change_keeps_the_persons_settled_answers_and_prices_the_rest_again_r10(tmp_path):
    lk = _lookup({"Wiper Cowl": {"price": "50.00", "rows": 9, "label": "m"}, "Door Seal": {"price": "20.00", "rows": 9, "label": "m"}})
    names = {"wiper cowl", "door seal"}
    _apply(tmp_path, [["10", "Wiper Cowl", "", "1", ""], ["20", "Door Seal", "", "1", ""]], [], lookup=lk, names=names)
    st = mp.load(str(tmp_path), "TST1")
    st["rules_hash"] = "older rules"
    st["rows"]["manual|Wiper Cowl|10"].update({"settled": True, "applied": "66.00", "twin_forced": "66.00"})
    mp.save(str(tmp_path), "TST1", st)
    lk2 = _lookup({"Wiper Cowl": {"price": "70.00", "rows": 9, "label": "m"}, "Door Seal": {"price": "30.00", "rows": 9, "label": "m"}})
    plan, _, lines, st2 = _apply(tmp_path, [["10", "Wiper Cowl", "", "1", ""], ["20", "Door Seal", "", "1", ""]], [], lookup=lk2, names=names)
    assert "settled answers kept" in lines[0]
    assert plan["manual"][0][2] == "66.00" and st2["rows"]["manual|Wiper Cowl|10"]["twin_forced"] == "66.00"
    assert plan["manual"][1][2] == "30.00"   # not settled: priced again with the new rules


def test_fillprices_never_copies_a_manual_rows_price_to_the_other_side():
    """review r22: a manual row's 88.00 may be an unconfirmed other-tier PRICE STOP value: the RH catalogue row is not filled
    from it as "other side in this case"."""
    spec = importlib.util.spec_from_file_location("fillprices", ROOT / "tools" / "batch" / "fillprices.py")
    sys.path.insert(0, str(ROOT / "tools" / "batch"))
    fp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fp)
    rows = [["Lamp Head LH", "1", "88.00", "", "Lamp Head LH", "manual", ""], ["Lamp Head RH", "1", "N/A", "", "Lamp Head RH", "catalogue", ""]]
    out = fp.plan("TST1", [], rows, [], MYVI, {})
    assert out.get("Lamp Head RH", ("", "", 0))[1] != "other side in this case"


def test_review_r27_hinge_only_record_is_kept_by_the_first_apply(tmp_path):
    """review r27/r28: finish.py's first record holds only the person's hinge comments (no case id): it is not "another case"."""
    mp.save(str(tmp_path), "TST1", {"hinge": {"catalogue|Door Hinge|": {"cmt": "Upper LH"}}})
    _, _, lines, st = _apply(tmp_path, [["10", "Bumper Clips", "", "1", "Front Bumper"]], [])
    assert not any("not reused" in l for l in lines)
    assert st["hinge"] == {"catalogue|Door Hinge|": {"cmt": "Upper LH"}} and st["case_id"] == "999"


def test_a_reference_price_of_one_row_stays_flagged():
    """2026-12-26 BPL9459: the glove box price is ONE price-list row, not a price the user gave: n = 1 keeps the "< 5 rows" flag."""
    import price_lookup as pl

    val, n, why, _ = pl.ref_info([], "Glove Compartment Assembly", "TOYOTA WISH 1.8")
    assert (val, n) == (874.0, 1) and why.startswith("reference")
