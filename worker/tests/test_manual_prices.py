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


def _apply(tmp_path, manual, rows, *, lookup=None, names=None, case_id="999", env=None, unread=False, replaced=()):
    """-> (plan, why each row's price needs a look, printed lines, the batch file)"""
    lines = []
    plan = {"manual": [list(m) for m in manual]}
    mp.apply(plan, plate="TST1", batch=str(tmp_path), case_id=case_id, model=MYVI, rows=rows, photo_names=names,
             lookup=lookup or _lookup({}), lists=[], brand="PERODUA", env=env or {}, unread=unread, replaced=replaced, out=lines.append)
    st = mp.load(str(tmp_path), "TST1")
    return plan, [e["check"] for e in st.get("rows", {}).values() if e.get("check") and not e.get("settled")], lines, st


def _settle(tmp_path, rows, plate="TST1", **kw):
    """-> (keys still to check, the PRICE CHECK lines, the rows of the batch file)"""
    lines = []
    left = mp.settle(str(tmp_path), plate, rows, out=lines.append, **kw)
    return left, [x for x in lines if x.startswith("PRICE CHECK")], mp.load(str(tmp_path), plate).get("rows", {})


def test_fixed_comes_first_and_its_qty_replaces_the_agents(tmp_path):
    rows = [_row("Bumper Clips [FRT & RR Bumper Same]", "3.50")]  # a copy row AND a fixed row: the fixed price wins (G1 r1)
    plan, checks, lines, st = _apply(tmp_path, [["10", "Bumper Clips", "99.00", "5", "Front Bumper"]], rows)
    assert plan["manual"][0][2] == "10.00" and plan["manual"][0][3] == "15"
    assert checks == [] and "agent wrote 99.00, ignored" in lines[0]
    assert st["rows"]["manual|Bumper Clips|10"]["source"] == "fixed"


def test_copy_row_takes_the_catalogue_price_even_with_a_long_name(tmp_path):
    long = "Door Striker [All Doors, Front & Rear, LH & RH Same Part]"
    assert len(long) > 45
    plan, checks, lines, _ = _apply(tmp_path, [["50", "Door Striker", "21.90", "1", "Front RH"]], [_row(long, "384.20")])
    assert plan["manual"][0][2] == "384.20" and checks == []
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


def test_copy_tie_writes_the_row_and_says_it_once(tmp_path):
    rows = [_row("Door Hinge [Upr. RH,Lwr. LH]", "40.00"), _row("Door Hinge [Upr. LH,Lwr. RH]", "55.00")]
    plan, checks, lines, st = _apply(tmp_path, [["50", "Door Hinge", "", "1", ""]], rows,
                                    lookup=_lookup({"Door Hinge": {"price": "47.00", "rows": 7, "label": "same model"}}))
    assert plan["manual"][0][2] == "47.00" and checks == ["several catalogue rows have different prices"]


def test_na_twin_gets_the_same_value_in_both_rows(tmp_path):
    rows = [_row("Door Outer Release Handle [LHF & RHR same]", "N/A")]
    lk = _lookup({"Door Outer Release Handle": {"price": "120.00", "rows": 12, "label": "same model"}})
    plan, checks, _, st = _apply(tmp_path, [["50", "Door Outer Release Handle", "", "1", "Rear RH"]], rows, lookup=lk)
    assert plan["manual"][0][2] == "120.00" and not checks
    assert mp.twin_prices(str(tmp_path), "TST1") == {"Door Outer Release Handle [LHF & RHR same]": "120.00"}


def test_nothing_found_twin_and_row_share_the_step5_value_and_one_check(tmp_path):
    rows = [_row("Door Regulator Motor [RHF & LHR same]", "0.00")]
    plan, checks, _, _ = _apply(tmp_path, [["50", "Door Regulator Motor", "", "1", ""]], rows)
    assert plan["manual"][0][2] == "0.00" and len(checks) == 1 and "also Door Regulator Motor" in checks[0]
    assert mp.twin_prices(str(tmp_path), "TST1") == {"Door Regulator Motor [RHF & LHR same]": "0.00"}


def test_other_tier_is_never_used_without_a_check(tmp_path):
    lk = _lookup({"Wiper Cowl": {"price": "88.00", "rows": 30, "label": "ALL models", "other_tier": True}})
    plan, checks, _, st = _apply(tmp_path, [["10", "Wiper Cowl", "", "1", ""]], [], lookup=lk, names={"wiper cowl"})
    assert plan["manual"][0][2] == "88.00" and len(checks) == 1
    assert st["rows"]["manual|Wiper Cowl|10"]["source"] == "other-tier"


def test_a_price_of_the_short_name_is_used_before_zero():
    """owner 2026-11-19 ("put all the price i will preview it"): before 0.00 the price of the part without its side / position words is
    written, the same model's before another tier's, and the row is still one to check."""
    lk = _lookup({"Door Striker": {"price": "384.20", "rows": 44, "label": "same model"},
                  "Wiper Cowl Front": {"price": "88.00", "rows": 9, "label": "ALL models", "other_tier": True},
                  "Wiper Cowl": {"price": "70.00", "rows": 3, "label": "same model"}})
    row = lambda n: mp.price_row(["50", n, "", "1", ""], model=MYVI, page=[], photo_names={n.lower()}, lookup=lk, lists=[], brand="PERODUA")  # noqa: E731
    a, b, c = row("Door Striker Front RH"), row("Wiper Cowl Front"), row("Grille Net LH")
    assert (a["price"], a["source"]) == ("384.20", "short-name") and a["check"]
    assert (b["price"], b["source"]) == ("70.00", "short-name")
    assert (c["price"], c["source"]) == ("0.00", "none") and c["check"]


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


def test_settle_reads_what_a_person_changed_and_says_the_rest_again(tmp_path):
    """owner 2026-12-22 ("never stop and ask user"): a price to check is a line on the case, in every run, until a person types a price
    over it or takes the row off. Only a row an earlier run left on the page (`seen`) can have been changed by a person."""
    b = str(tmp_path)
    mp.save(b, "TST1", {"case_id": "1", "rules_hash": "x", "rows": {
        "manual|Wiper Cowl|10": {"written": "88.00", "count": 2, "check": "no price", "seen": True},
        "manual|Grille Net|10": {"written": "0.00", "count": 1, "check": "no price", "seen": True},
        "manual|Bracket X|10": {"written": "40.00", "count": 1, "check": "no price", "seen": True},
        "manual|Lamp Y|10": {"written": "30.00", "count": 1, "check": "no price", "seen": True},
        "manual|Fuse Z|10": {"written": "12.00", "count": 1, "check": None}}})
    rows = [_row("Lamp Y", "30.00", "manual"), _row("Lamp Y", "30.00", "manual"),  # a person added one more
            _row("Wiper Cowl", "95.00", "manual"),  # one of the two typed, the other deleted (page order irrelevant)
            _row("Grille Net", "0.00", "manual")]
    left, said, st = _settle(tmp_path, rows)
    assert left == ["manual|Grille Net|10", "manual|Lamp Y|10"]
    assert said == ["PRICE CHECK TST1 Grille Net: no price, 0.00 on the estimate: type its price before submitting",
                    "PRICE CHECK TST1 Lamp Y: no price, 30.00 on the estimate: check it before submitting"]
    assert st["manual|Wiper Cowl|10"]["source"] == "typed in Merimen" and st["manual|Wiper Cowl|10"]["settled"]
    assert st["manual|Wiper Cowl|10"]["applied"] == "95.00"
    assert st["manual|Bracket X|10"]["source"] == "removed in Merimen" and st["manual|Bracket X|10"]["settled"]
    assert not st["manual|Lamp Y|10"].get("settled")
    # one of two copies typed, the other still 0.00: said again
    mp.save(b, "TST2", {"rows": {"manual|Wiper Cowl|10": {"written": "0.00", "count": 2, "check": "s", "seen": True}}})
    left, said, _ = _settle(tmp_path, [_row("Wiper Cowl", "0.00", "manual"), _row("Wiper Cowl", "95.00", "manual")], "TST2")
    assert left == ["manual|Wiper Cowl|10"] and "0.00 on the estimate: type its price" in said[0]


def test_the_first_look_after_the_write_takes_nothing_for_a_persons_answer(tmp_path):
    """At the end of the run that wrote the row, another price or no row is Merimen's doing, not a person's."""
    row = {"written": "88.00", "count": 1, "check": "no price"}
    mp.save(str(tmp_path), "TST1", {"rows": {"manual|Wiper Cowl|10": dict(row), "manual|Grille Net|10": dict(row)}})
    left, said, st = _settle(tmp_path, [_row("Wiper Cowl", "95.00", "manual")])
    assert left == ["manual|Grille Net|10", "manual|Wiper Cowl|10"]
    assert said == ["PRICE CHECK TST1 Grille Net: the manual row is not on the estimate: add it before submitting",
                    "PRICE CHECK TST1 Wiper Cowl: no price, 95.00 on the estimate: check it before submitting"]
    assert st["manual|Wiper Cowl|10"]["seen"] and not st["manual|Grille Net|10"].get("seen")
    # from now on a person can have changed it
    left, said, st = _settle(tmp_path, [_row("Wiper Cowl", "99.00", "manual")])
    assert left == ["manual|Grille Net|10"] and st["manual|Wiper Cowl|10"]["applied"] == "99.00"


def test_a_record_from_before_the_stops_became_lines_is_still_said(tmp_path):
    """A case that stopped on a price before 2026-12-22 keeps `stop` / `stop_at` in its file: shown to a person, so it counts as seen."""
    mp.save(str(tmp_path), "TST1", {"rows": {"manual|Wiper Cowl|10": {"written": "88.00", "count": 1, "stop": "no price for this car", "stop_at": 1.0},
                                             "manual|Grille Net|10": {"written": "0.00", "count": 1, "stop": "no price for this car", "stop_at": 1.0}}})
    left, said, st = _settle(tmp_path, [_row("Wiper Cowl", "95.00", "manual"), _row("Grille Net", "0.00", "manual")])
    assert left == ["manual|Grille Net|10"] and st["manual|Wiper Cowl|10"]["applied"] == "95.00"
    assert said == ["PRICE CHECK TST1 Grille Net: no price for this car, 0.00 on the estimate: type its price before submitting"]


def test_a_manual_row_that_is_not_on_the_page_after_apply_is_said():
    lines = []
    gone = mp.missing_after_apply({"manual": [["10", "Wiper Cowl", "1", "1", ""]]}, [_row("Bonnet", "1", "catalogue")], plate="TST1", out=lines.append)
    assert gone == ["Wiper Cowl"] and lines == ["PRICE CHECK TST1 Wiper Cowl: the manual row is not on the estimate: add it before submitting"]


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
    plan, checks, lines, _ = _apply(tmp_path, [["50", "Door Striker", "", "1", ""]], [_row("Door Striker [All]", "384.20")],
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
    mp.save(b, "TST1", {"rows": {f"manual|{long}|10": {"written": "40.00", "count": 1, "check": "s", "seen": True},
                                 "manual|Wiper Cowl|10": {"written": "0.00", "count": 1, "check": "s", "seen": True}}})
    rows = [[long[:45], "1", "44.00", "", "", "manual", ""], _row("WIPER  cowl", "0.00", "manual")]
    left, _, st = _settle(tmp_path, rows)
    assert left == ["manual|Wiper Cowl|10"]  # found (0.00), not "removed"
    assert st[f"manual|{long}|10"]["applied"] == "44.00"


def test_fillprices_takes_the_list_price_of_the_rows_own_variant(monkeypatch):
    """review 2026-12-23: the inner and the outer lamp have one name; the bracket (in front of it on Select Parts) says which part number is which."""
    spec = importlib.util.spec_from_file_location("fillprices", ROOT / "tools" / "batch" / "fillprices.py")
    fp = importlib.util.module_from_spec(spec); spec.loader.exec_module(fp); monkeypatch.setattr(fp, "lookup", lambda *a: (None, 0))
    L = "Lamp Assembly Rear RH (tts)"; cat = [["70@81551", f"LT0071 [outer] {L} (81551)", ""], ["70@81580", "LT0071 [Inner - at Tailgate] - as above - (81580)", ""]]
    lists = [("PERODUA_MYVI.tsv", L, "81551", 300.0), ("PERODUA_MYVI.tsv", L, "81580", 120.0)]
    get = lambda name: {k: v[0] for k, v in fp.plan("TST1", cat, [[name[:45], "1", "N/A", "Bent", name, "catalogue", ""]], lists, MYVI).items()}  # noqa: E731
    assert get(f"{L} [Inner - at Tailgate]") == {f"{L} [Inner - at Tailgate]": "120.00"} and get(f"{L} [outer]") == {f"{L} [outer]": "300.00"}
    assert get(L) == {L: "300.00"}   # the row says no variant: any part of that name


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


def test_unread_estimate_rows_still_get_a_price_and_a_line(tmp_path):
    """owner 2026-11-19 / 2026-12-22: the rows of the page could not be read, so no copy row is known: the reference price is written, the
    row is one to check, and the next apply that adds the row prices it again. A fixed price needs no page."""
    lk = _lookup({"Door Striker": {"price": "50.00", "rows": 9, "label": "same model"}})
    plan, checks, _, st = _apply(tmp_path, [["130", "Door Striker", "99.00", "1", ""], ["10", "Bumper Clips", "", "1", ""], ["10", "Grille Net", "", "1", ""]],
                                 [], lookup=lk, unread=True)
    assert [m[2] for m in plan["manual"]] == ["50.00", "10.00", "0.00"] and len(checks) == 2
    assert st["rows"]["manual|Door Striker|130"]["check"] == "the catalogue rows could not be read"
    left, said, _ = _settle(tmp_path, [_row("Door Striker", "50.00", "manual"), _row("Grille Net", "0.00", "manual")])
    assert left == ["manual|Door Striker|130", "manual|Grille Net|10"] and len(said) == 2
    plan, checks, _, st = _apply(tmp_path, [["130", "Door Striker", "", "1", ""]], [_row("Door Striker [All]", "384.20")], lookup=lk)
    assert plan["manual"][0][2] == "384.20" and checks == [] and st["rows"]["manual|Door Striker|130"]["source"] == "copy"


def test_fillprices_never_fills_a_catalogue_row_sharing_a_stopped_manual_rows_text():
    spec = importlib.util.spec_from_file_location("fillprices", ROOT / "tools" / "batch" / "fillprices.py")
    sys.path.insert(0, str(ROOT / "tools" / "batch"))
    fp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fp)
    rows = [["Door Striker", "1", "N/A", "", "Door Striker", "catalogue", ""], ["Door Striker", "1", "0.00", "", "Door Striker", "manual", ""],
            ["Bumper Clips", "15", "N/A", "", "Bumper Clips", "catalogue", ""], ["Bumper Clips", "15", "0.00", "", "Bumper Clips", "manual", ""]]
    out = fp.plan("TST1", [], rows, [], MYVI, {})
    assert "Door Striker" not in out and out["Bumper Clips"][0] == "10.00"


def test_a_recorded_price_survives_a_run_that_could_not_read_the_rows(tmp_path):
    b, rh = str(tmp_path), mp.rules_hash()
    mp.save(b, "TST1", {"case_id": "999", "rules_hash": rh, "rows": {
        "manual|Door Striker|130": {"written": "50.00", "count": 1, "source": "copy", "check": None}}})
    plan, checks, _, st = _apply(tmp_path, [["130", "Door Striker", "", "1", ""], ["130", "Bumper Clips", "", "1", ""]], [], unread=True)
    assert plan["manual"][0][2] == "50.00" and plan["manual"][1][2:4] == ["10.00", "15"] and checks == []


def test_a_price_the_person_typed_is_used_again_on_the_next_apply(tmp_path):
    # review 2026-12-18: a second apply of the same case (photo names changed, 完成 again) wrote 0.00 again
    manual = [["10", "Wiper Cowl", "", "1", ""]]
    plan, checks, lines, st = _apply(tmp_path, manual, [])
    assert checks and _settle(tmp_path, [_row("Wiper Cowl", "0.00", "manual")])[0]   # the run that wrote it leaves it on the page
    assert _settle(tmp_path, [_row("Wiper Cowl", "88.00", "manual")])[0] == []
    plan, checks, lines, st = _apply(tmp_path, manual, [_row("Wiper Cowl", "88.00", "manual")])
    ent = st["rows"]["manual|Wiper Cowl|10"]
    assert checks == [] and plan["manual"][0][2] == "88.00" and ent["settled"] and ent["applied"] == "88.00"
    # review r6: the "forced once" mark of its twin survives the next full apply (else the person's twin price is written over again)
    d = mp.load(str(tmp_path), "TST1"); d["rows"]["manual|Wiper Cowl|10"]["twin_forced"] = "88.00"; mp.save(str(tmp_path), "TST1", d)
    plan, checks, lines, st = _apply(tmp_path, manual, [_row("Wiper Cowl", "88.00", "manual")])
    assert st["rows"]["manual|Wiper Cowl|10"].get("twin_forced") == "88.00"


def test_a_price_typed_before_a_full_apply_is_found_at_its_end(tmp_path):
    """Names changed and 完成 again: the apply writes nothing over a row that stands there (addparts.mjs skips it), and the look at its end
    knows the row was there before: another price than the recorded one is the person's."""
    manual = [["10", "Wiper Cowl", "", "1", ""]]
    _apply(tmp_path, manual, [])
    _settle(tmp_path, [_row("Wiper Cowl", "0.00", "manual")])
    _apply(tmp_path, manual, [_row("Wiper Cowl", "88.00", "manual")])
    left, said, st = _settle(tmp_path, [_row("Wiper Cowl", "88.00", "manual")])
    assert left == [] and said == [] and st["manual|Wiper Cowl|10"]["applied"] == "88.00"


# review 2026-12-22: the record is what stands on the page. addparts.mjs only adds rows, so a row that stands keeps the price and the line it
# has: another price in the record would read as "typed by a person" at the next look
COWL = [["10", "Wiper Cowl", "", "1", ""]]
def _cowl(price, rows=9): return _lookup({"Wiper Cowl": {"price": price, "rows": rows, "label": "m"}})
def _made(tmp_path, price="88.00", rows=9, **kw):
    """the run that added the row, and the look at its end"""
    _apply(tmp_path, COWL, [], lookup=_cowl(price, rows), **kw)
    return _settle(tmp_path, [_row("Wiper Cowl", price, "manual")])


def test_a_row_that_stands_keeps_its_price_and_line_after_a_rules_change(tmp_path):
    left, said, st = _made(tmp_path, rows=3)
    assert said == ["PRICE CHECK TST1 Wiper Cowl: only 3 reference rows, 88.00 on the estimate: check it before submitting"]
    d = mp.load(str(tmp_path), "TST1"); d["rules_hash"] = "older rules"; mp.save(str(tmp_path), "TST1", d)
    plan, checks, _, st = _apply(tmp_path, COWL, [_row("Wiper Cowl", "88.00", "manual")], lookup=_cowl("70.00"))
    assert plan["manual"][0][2] == "88.00" and checks == ["only 3 reference rows"] and st["rules_hash"] == mp.rules_hash()
    left, again, st = _settle(tmp_path, [_row("Wiper Cowl", "88.00", "manual")])
    assert again == said and not st["manual|Wiper Cowl|10"].get("settled")


def test_a_row_priced_without_the_page_keeps_that_price_while_it_stands(tmp_path):
    left, said, _ = _made(tmp_path, unread=True)
    twin = _row("Wiper Cowl [All]", "384.20")
    plan, checks, _, st = _apply(tmp_path, COWL, [twin, _row("Wiper Cowl", "88.00", "manual")])
    assert plan["manual"][0][2] == "88.00" and checks == ["the catalogue rows could not be read"]
    assert _settle(tmp_path, [twin, _row("Wiper Cowl", "88.00", "manual")])[1] == said
    # the worker takes the row off and adds it again: priced again, now with the page
    plan, checks, _, st = _apply(tmp_path, COWL, [twin, _row("Wiper Cowl", "88.00", "manual")], replaced=["Wiper Cowl"])
    assert plan["manual"][0][2] == "384.20" and checks == [] and "unread" not in st["rows"]["manual|Wiper Cowl|10"]


def test_a_typed_price_goes_with_the_row_the_worker_adds_again(tmp_path):
    """The photo names changed and the row gets another comment: it is taken off and added again (replan.py). Also a row without a line."""
    for rows in (9, 3):
        left, said, st = _made(tmp_path / "a", rows=rows)
        assert len(said) == (rows < 5)
        plan, checks, _, st = _apply(tmp_path / "a", COWL, [_row("Wiper Cowl", "95.00", "manual")], lookup=_cowl("88.00", rows), replaced=["wiper cowl"])
        ent = st["rows"]["manual|Wiper Cowl|10"]
        assert plan["manual"][0][2] == "95.00" and checks == [] and (ent["applied"], ent["settled"]) == ("95.00", True) and "seen" not in ent
        assert _settle(tmp_path / "a", [_row("Wiper Cowl", "95.00", "manual")])[:2] == ([], [])
        # a run that could not read the page keeps it too
        assert _apply(tmp_path / "a", COWL, [], unread=True)[0]["manual"][0][2] == "95.00"
        os.remove(mp.store_path(str(tmp_path / "a"), "TST1"))


def test_a_price_that_stood_there_at_the_last_look_is_not_typed(tmp_path):
    """The price of the worker did not land (a line of its own says so): what the page shows then is Merimen's, in every later run."""
    _apply(tmp_path, COWL, [], lookup=_cowl("88.00"))
    _settle(tmp_path, [_row("Wiper Cowl", "17.00", "manual")])
    plan, _, _, st = _apply(tmp_path, COWL, [_row("Wiper Cowl", "17.00", "manual")], replaced=["Wiper Cowl"])
    assert plan["manual"][0][2] == "88.00" and not st["rows"]["manual|Wiper Cowl|10"].get("settled")


def test_a_price_that_moved_while_the_worker_added_rows_is_not_a_persons(tmp_path):
    """review 2026-12-23: a new manual row moves the price boxes of the rows below it (playbook 08). The look at the end of that run took the
    neighbour's price for one a person had typed, settled it for good and lost a price a person really had typed."""
    line = "PRICE CHECK TST1 Wiper Cowl: not the price it was given ({}), 1510.00 on the estimate: check it before submitting"
    row, moved = lambda p: [_row("Wiper Cowl", p, "manual")], [_row("Wiper Cowl", "1510.00", "manual")]
    _made(tmp_path)
    _apply(tmp_path, COWL, row("88.00"))
    for kw in ({"from_apply": True}, {}):   # said again by the finish-only run: that price stood there at its last look
        left, said, st = _settle(tmp_path, moved, **kw)
        assert left == ["manual|Wiper Cowl|10"] and said == [line.format("88.00")] and not st["manual|Wiper Cowl|10"].get("settled")
    assert _settle(tmp_path, row("88.00"))[:2] == ([], [])   # put right by hand
    left, said, st = _settle(tmp_path, row("95.00"))
    assert said == [] and st["manual|Wiper Cowl|10"]["applied"] == "95.00"
    _apply(tmp_path, COWL, row("95.00"))
    left, said, st = _settle(tmp_path, moved, from_apply=True)
    assert said == [line.format("95.00")] and st["manual|Wiper Cowl|10"]["applied"] == "95.00"
    # apply() could not read the page: what a person typed before that run is found here, as before
    _apply(tmp_path, COWL, row("95.00")); _settle(tmp_path, row("95.00"), from_apply=True)
    _apply(tmp_path, COWL, [], unread=True)
    left, said, st = _settle(tmp_path, row("91.00"), from_apply=True)
    assert said == [] and st["manual|Wiper Cowl|10"]["applied"] == "91.00"


def test_a_price_that_did_not_land_is_said_until_it_is_right(tmp_path):
    """review 2026-12-23: apply_plan.py says it in the run that adds the row only; a run cut off there, or a later one, said nothing."""
    _apply(tmp_path, COWL, [], lookup=_cowl("88.00"))
    for _ in range(2):
        left, said, st = _settle(tmp_path, [_row("Wiper Cowl", "0.00", "manual")])
        assert said == ["PRICE CHECK TST1 Wiper Cowl: not the price it was given (88.00), 0.00 on the estimate: type its price before submitting"]
    assert _settle(tmp_path, [_row("Wiper Cowl", "88.00", "manual")])[:2] == ([], [])
    # two copies of one row, one still with the price of the worker: a person's change on one of them
    two = [["10", "Wiper Cowl", "", "1", c] for c in ("LH", "RH")]
    _apply(tmp_path / "b", two, [], lookup=_cowl("88.00"))
    assert _settle(tmp_path / "b", [_row("Wiper Cowl", p, "manual") for p in ("95.00", "88.00")])[1] == []


def test_a_row_that_stood_there_before_the_worker_is_not_said(tmp_path):
    """A person had added the part by hand: addparts.mjs leaves it, its price is theirs."""
    mine = [_row("Wiper Cowl", "95.00", "manual")]
    for _ in range(2):   # the same plan again: still theirs
        plan, _, _, st = _apply(tmp_path, COWL, mine, lookup=_cowl("88.00"))
        assert st["rows"]["manual|Wiper Cowl|10"]["stood"] and _settle(tmp_path, mine, from_apply=True)[1] == []
    # a second row of the name, added by the worker: which of the two is which the page does not say
    two = [["10", "Wiper Cowl", "", "1", ""], ["50", "Wiper Cowl", "", "1", ""]]
    _apply(tmp_path / "b", two, mine, lookup=_cowl("88.00"))
    assert _settle(tmp_path / "b", mine + [_row("Wiper Cowl", "88.00", "manual")], from_apply=True)[1] == []
    # taken off and added again by the worker: from then on it is the worker's row
    _, _, _, st = _apply(tmp_path, COWL, mine, lookup=_cowl("88.00"), replaced=["Wiper Cowl"])
    assert "stood" not in st["rows"]["manual|Wiper Cowl|10"]


def test_a_row_the_new_plan_puts_in_another_group_keeps_its_record(tmp_path):
    """review 2026-12-23: the record is kept by name and group; the photo names changed and the plan has the same row in another group."""
    other = [["130", "Wiper Cowl", "", "1", ""]]
    left, said, _ = _made(tmp_path, rows=3)
    assert said and _settle(tmp_path, [_row("Wiper Cowl", "95.00", "manual")])[:2] == ([], [])
    plan, checks, _, st = _apply(tmp_path, other, [_row("Wiper Cowl", "95.00", "manual")], lookup=_cowl("88.00", 3), replaced=["Wiper Cowl"])
    assert plan["manual"][0][2] == "95.00" and checks == [] and list(st["rows"]) == ["manual|Wiper Cowl|130"] and st["rows"]["manual|Wiper Cowl|130"]["settled"]
    # two rows of the name in the record: not known which one it is. One that the plan still has in its group is never taken
    b, ent = str(tmp_path), {"written": "88.00", "applied": "95.00", "settled": True, "count": 1}
    for rows, plan in (({"manual|Wiper Cowl|10": ent, "manual|Wiper Cowl|50": ent}, other), ({"manual|Wiper Cowl|10": ent}, COWL + other)):
        mp.save(b, "TST1", {"case_id": "999", "rules_hash": mp.rules_hash(), "rows": rows})
        plan, _, _, st = _apply(tmp_path, plan, [], lookup=_cowl("70.00"))
        assert plan["manual"][-1][2] == "70.00" and not st["rows"]["manual|Wiper Cowl|130"].get("settled")
    # a row a person took off says nothing about another group: it can be another part (front / rear)
    mp.save(b, "TST1", {"case_id": "999", "rules_hash": mp.rules_hash(), "rows": {"manual|Wiper Cowl|10": {**ent, "applied": None, "source": "removed in Merimen"}}})
    assert len(_apply(tmp_path, other, [], lookup=_cowl("70.00"))[0]["manual"]) == 1


def test_the_last_price_a_person_typed_counts(tmp_path):
    _made(tmp_path)
    for typed in ("95.00", "88.00", "91.00"):   # the second one is the worker's own again
        _, _, st = _settle(tmp_path, [_row("Wiper Cowl", typed, "manual")])
        assert st["manual|Wiper Cowl|10"].get("applied") == typed


def test_the_workers_own_delete_is_not_a_persons(tmp_path):
    _apply(tmp_path, COWL, [])
    _settle(tmp_path, [_row("Wiper Cowl", "0.00", "manual")])
    _apply(tmp_path, COWL, [_row("Wiper Cowl", "0.00", "manual")], replaced=["Wiper Cowl"])
    left, said, st = _settle(tmp_path, [_row("Bonnet", "900.00")])   # the new row did not land
    assert said == ["PRICE CHECK TST1 Wiper Cowl: the manual row is not on the estimate: add it before submitting"]
    assert not st["manual|Wiper Cowl|10"].get("settled")


def test_a_typed_price_reaches_the_catalogue_twin_only_when_the_line_named_it(tmp_path):
    for page, rows, twin in (([_row("Wiper Cowl [All]", "40.00")], 9, {}), ([_row("Wiper Cowl [All]", "N/A")], 9, {"Wiper Cowl [All]": "88.00"}),
                             ([_row("Wiper Cowl [All]", "N/A")], 3, {"Wiper Cowl [All]": "95.00"})):
        _, checks, _, st = _apply(tmp_path / "a", COWL, page, lookup=_cowl("88.00", rows))
        assert checks == (["only 3 reference rows (also Wiper Cowl [All])"] if rows == 3 else [])
        own = st["rows"]["manual|Wiper Cowl|10"]["written"]
        _settle(tmp_path / "a", [*page, _row("Wiper Cowl", own, "manual")])
        _settle(tmp_path / "a", [*page, _row("Wiper Cowl", "95.00", "manual")])
        assert mp.twin_prices(str(tmp_path / "a"), "TST1") == twin and mp.settled_twins(str(tmp_path / "a"), "TST1") == ({} if rows == 9 else twin)
        os.remove(mp.store_path(str(tmp_path / "a"), "TST1"))


def test_two_rows_of_one_name_each_have_their_own_price(tmp_path):
    """Two groups, one name: the page does not say which row is which. The price of one was taken for a person's on the other."""
    b, ent = str(tmp_path), {"count": 1, "check": "no price"}
    mp.save(b, "TST1", {"rows": {"manual|Door Striker|50": {**ent, "written": "40.00"}, "manual|Door Striker|130": {**ent, "written": "88.00"}}})
    page = lambda *p: [_row("Door Striker", x, "manual") for x in p]  # noqa: E731
    for _ in range(2):
        left, said, st = _settle(tmp_path, page("88.00", "40.00"))
        assert len(left) == 2 and [x.split(" on the")[0].split(", ")[1] for x in said] == ["88.00", "40.00"] and not any(e.get("settled") for e in st.values())
    left, said, st = _settle(tmp_path, page("40.00", "95.00"))
    assert left == ["manual|Door Striker|50"] and st["manual|Door Striker|130"]["applied"] == "95.00"
    # two copies of one row, one of them typed: the line stays, and the price it says is the worker's
    mp.save(b, "TST2", {"rows": {"manual|Door Striker|50": {**ent, "written": "40.00", "count": 2, "seen": ["40.00", "40.00"]}}})
    left, said, _ = _settle(tmp_path, page("40.00", "35.00"), "TST2")
    assert left and "40.00 on the estimate: check it" in said[0]


def test_a_price_from_fewer_than_five_reference_rows_is_one_to_check():
    """playbook 08: "Never trust a median of 2-3 rows. Flag any price with fewer than 5 reference rows"."""
    row = lambda n, lists=(): mp.price_row(["10", "Wiper Cowl", "", "1", ""], model=MYVI, page=[], photo_names={"wiper cowl"}, lookup=_cowl("88.00", n) if n else _lookup({}), lists=list(lists), brand="PERODUA")  # noqa: E731
    assert [row(n)["check"] for n in (1, 4, 5)] == ["only 1 reference row", "only 4 reference rows", None] and row(1)["price"] == "88.00"
    assert row(0, [("Perodua_Myvi_2017.tsv", "Wiper Cowl", "x", "70.00")])["check"] is None   # the owner's own price list


def test_fillprices_says_a_price_from_few_reference_rows_once_it_is_on_the_page(tmp_path, monkeypatch, capsys):
    """The catalogue rows Merimen shows as N/A: the line is said when the price has landed, and again by a later run while it stands."""
    spec = importlib.util.spec_from_file_location("fillprices", ROOT / "tools" / "batch" / "fillprices.py")
    sys.path.insert(0, str(ROOT / "tools" / "batch"))
    fp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fp)
    rows = [_row("Wiper Cowl [All]", "N/A"), _row("Grille Net", "N/A"), _row("Bonnet", "N/A")]
    refs = {"Wiper Cowl": ("88.00", 3), "Grille Net": ("30.00", 9), "Bonnet": ("900.00", 2)}
    seen = "VERIFY Wiper Cowl [All] x1 @88.00 | Grille Net x1 @30.00 | Bonnet x1 @N/A"   # the last one did not take it
    (tmp_path / "s2").mkdir(), (tmp_path / "s2" / "cat_TST1.json").write_text('{"cat": []}'), (tmp_path / "meta.json").write_text(json.dumps({"TST1": MYVI}))
    for name, f in {"H": str(tmp_path), "ids": lambda f: {"TST1": ("1", "2")}, "par": lambda f, l: [f(x) for x in l], "wait_login": lambda *a: True, "refs": lambda: [],
                    "lookup": lambda n, m="": refs[n], "safe": lambda *a, **k: json.dumps(rows) if a[0] == "rows.mjs" else seen}.items():
        monkeypatch.setattr(fp, name, f)
    monkeypatch.setattr(sys, "argv", ["fillprices.py", str(tmp_path), "TST1"]); monkeypatch.setenv("APPLY", "1"); monkeypatch.delenv("MANUAL_PRICES", raising=False)
    fp.main()
    line = "PRICE CHECK TST1 Wiper Cowl [All]: only 3 reference rows, 88.00 on the estimate: check it before submitting"
    assert [x for x in capsys.readouterr().out.splitlines() if x.startswith("PRICE CHECK")] == [line]
    assert _settle(tmp_path, [_row("Wiper Cowl [All]", "88.00")])[1] == [line]
    _apply(tmp_path, COWL, [])   # a plan made again keeps it
    assert line in _settle(tmp_path, [_row("Wiper Cowl [All]", "88.00")])[1]
    assert line not in _settle(tmp_path, [_row("Wiper Cowl [All]", "91.00")])[1]   # typed by a person, or N/A again: fillprices.py says that one


def test_fillprices_writes_a_price_that_did_not_land_once_more_then_says_it(tmp_path, monkeypatch, capsys):
    """review 2026-12-22: one save Merimen did not take lost the price; a settled price that never landed on the twin was said nowhere."""
    spec = importlib.util.spec_from_file_location("fillprices", ROOT / "tools" / "batch" / "fillprices.py")
    sys.path.insert(0, str(ROOT / "tools" / "batch"))
    fp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fp)
    (tmp_path / "s2").mkdir(), (tmp_path / "s2" / "cat_TST1.json").write_text('{"cat": []}'), (tmp_path / "meta.json").write_text(json.dumps({"TST1": MYVI}))
    twin, copy = "Wiper Cowl [All]", {"manual|Wiper Cowl|10": {"twin": "Wiper Cowl [All]", "twin_price": "66.00", "settled": True, "applied": "66.00"}}
    monkeypatch.setattr(sys, "argv", ["fillprices.py", str(tmp_path), "TST1"]); monkeypatch.setenv("APPLY", "1"); monkeypatch.delenv("MANUAL_PRICES", raising=False)

    def go(*reads):
        """fillprices.py on a page that shows the twin at 40.00 and the Bonnet without a price; reads = the read-back of each setprices.mjs
        -> what each run was asked to write, the PRICE CHECK lines, the price noted as written on the twin"""
        wrote, reads = [], iter(reads)
        mp.save(str(tmp_path), "TST1", {"case_id": "1", "rows": json.loads(json.dumps(copy))})

        def safe(script, *a, env=None, **k):
            if script == "rows.mjs":
                return json.dumps([_row(twin, "40.00"), _row("Bonnet", "N/A")])
            wrote.append((json.load(open(a[-1])), (env or {}).get("FORCE")))
            return next(reads)
        for name, f in {"H": str(tmp_path), "ids": lambda f: {"TST1": ("1", "2")}, "par": lambda f, l: [f(x) for x in l], "wait_login": lambda *a: True,
                        "refs": lambda: [], "lookup": lambda n, m="": ("900.00", 9), "safe": safe}.items():
            monkeypatch.setattr(fp, name, f)
        fp.main()
        return wrote, [x for x in capsys.readouterr().out.splitlines() if x.startswith("PRICE CHECK")], mp.load(str(tmp_path), "TST1")["rows"]["manual|Wiper Cowl|10"].get("twin_forced")
    bonnet, forced = ({"Bonnet": "900.00"}, None), ({twin: "66.00"}, "1")
    ok, settled = "VERIFY Bonnet x1 @900.00", f"VERIFY {twin} x1 @66.00"
    assert go(ok, settled) == ([bonnet, forced], [], "66.00")
    assert go("VERIFY Bonnet x1 @N/A", ok, "page.goto: Timeout 30000ms exceeded.", settled) == ([bonnet, bonnet, forced, forced], [], "66.00")
    line = f"PRICE CHECK TST1 {twin}: its copy row has 66.00, 40.00 on the estimate: check it before submitting"
    assert go(ok, f"VERIFY {twin} x1 @40.00", f"VERIFY {twin} x1 @40.00") == ([bonnet, forced, forced], [line], None)
    # a row that holds another price (its manual copy of the same text) is not written without FORCE: no second save for it
    assert go("VERIFY Bonnet x1 @900.00 | Bonnet x1 @850.00", settled)[0] == [bonnet, forced]


def test_an_unreadable_page_settles_nothing(tmp_path):
    # review 2026-12-18: rows.mjs gave nothing -> every open row was recorded "removed in Merimen"
    _apply(tmp_path, [["10", "Wiper Cowl", "", "1", ""]], [])
    _settle(tmp_path, [_row("Wiper Cowl", "0.00", "manual")])
    left, said, st = _settle(tmp_path, [])
    assert left == ["manual|Wiper Cowl|10"] and not st["manual|Wiper Cowl|10"].get("settled")
    assert said == ["PRICE CHECK TST1 Wiper Cowl: no price for this car, 0.00 on the estimate: type its price before submitting"]


def test_a_row_the_person_deleted_is_not_added_again(tmp_path):
    manual = [["10", "Wiper Cowl", "", "1", ""], ["130", "Door Striker", "", "1", ""]]
    _apply(tmp_path, manual, [])
    _settle(tmp_path, [_row("Wiper Cowl", "0.00", "manual"), _row("Door Striker", "0.00", "manual")])
    left, _, st = _settle(tmp_path, [_row("Door Striker", "55.00", "manual")])   # the person took the Wiper Cowl row off
    ent = st["manual|Wiper Cowl|10"]
    assert left == [] and ent["settled"] and ent["source"] == "removed in Merimen"
    plan, checks, lines, st = _apply(tmp_path, manual, [_row("Door Striker", "55.00", "manual")])
    assert [m[1] for m in plan["manual"]] == ["Door Striker"]
    assert checks == [] and any("removed by the person" in l for l in lines)


def test_a_reference_price_never_comes_from_a_different_part_with_extra_words():
    # review r6/r7: only position words may be extra ("Radiator" never took "Radiator Hose Upper" / "Radiator Fan")
    import price_lookup as pl
    same = [{"model": "PERODUA Myvi 2011", "case": "1", "parts": [["Radiator Hose Upper", "x", "40.00"], ["Radiator Fan", "x", "150.00"]], "totals": ""}]
    other = [{"model": "PERODUA Axia 2016", "case": "2", "parts": [["Radiator", "x", "300.00"]], "totals": ""}]
    info = pl.ref_info(same + other, "Radiator", MYVI)
    assert info is None or info[0] not in (40.0, 150.0, 95.0)
    lh = [{"model": "PERODUA Myvi 2011", "case": "3", "parts": [["Front Bumper Upper", "x", "200.00"]], "totals": ""}]
    assert pl.ref_info(lh, "Front Bumper", MYVI)[0] == 200.0   # a position word is still allowed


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
    """review r22: a manual row's 88.00 may be an unconfirmed other-tier value: the RH catalogue row is not filled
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


def test_a_plan_made_again_gives_its_own_quantity_and_its_price_is_the_recorded_one(tmp_path):
    """2026-12-22 (the photo names changed, the plan was made again): the record gives the price, never the quantity of the earlier plan; the
    quantity of a fixed row stays the fixed one."""
    _apply(tmp_path, [["130", "Door Striker", "", "2", ""], ["10", "Bumper Clips", "", "4", ""]], [], lookup=_lookup({"Door Striker": {"price": "50.00", "rows": 9, "label": "m"}}))
    plan, _, lines, _ = _apply(tmp_path, [["130", "Door Striker", "", "1", ""], ["10", "Bumper Clips", "", "3", ""]], [])
    assert [m[2:4] for m in plan["manual"]] == [["50.00", "1"], ["10.00", "15"]] and any("recorded value reused" in x for x in lines)


def test_a_plan_with_no_manual_row_leaves_no_row_of_the_earlier_plan_in_the_record(tmp_path):
    """The worker takes the rows of the earlier plan off itself: with the record kept, settle() would take that for a person's delete and the
    part would never be added again. The person's hinge comments stay."""
    _apply(tmp_path, [["130", "Door Striker", "", "1", ""]], [])
    mp.save(str(tmp_path), "TST1", {**mp.load(str(tmp_path), "TST1"), "hinge": {"catalogue|Door Hinge|": {"cmt": "Upper LH"}}})
    _settle(tmp_path, [_row("Door Striker", "0.00", "manual")])
    _, _, _, st = _apply(tmp_path, [], [])
    assert st["rows"] == {} and st["hinge"] == {"catalogue|Door Hinge|": {"cmt": "Upper LH"}}
    assert _settle(tmp_path, []) == ([], [], {})
    plan, _, _, _ = _apply(tmp_path, [["130", "Door Striker", "", "1", ""]], [])   # the names changed back: the row is wanted again
    assert [m[1] for m in plan["manual"]] == ["Door Striker"]
    # nothing recorded yet: nothing is written
    mp.apply({"manual": []}, plate="NEW1", batch=str(tmp_path), case_id="999", model=MYVI, rows=[], out=print)
    assert mp.load(str(tmp_path), "NEW1") == {}
