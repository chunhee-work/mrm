"""Plan #246 B: labour N / R from the rules table (tools/step2/labour_table.py), the switch, and the gate script."""
import importlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "step2"))
lt = importlib.import_module("labour_table")

LABS = ["Quarter Panel LH", "Quarter Panel RH", "Quarter Panel Inner LH", "Quarter Panel Inner RH", "Bumper Rear", "Bumper Rear R&R",
        "Headlamp Assembly LH (tts)", "Headlamp Assembly RH (tts)", "Door Rear LH", "Door Glass Rear Window LH", "Boot Floor",
        "Fuel Tank R&R", "Suspension Rear R&R", "Rear Panel", "Rear Panel Assembly"]


def T(*rules):
    return {"rules": list(rules)}


def rule(id_, part, N=(), R=(), sides="trigger", **when):
    return {"id": id_, "when": {"area": "any", "part": part, **when}, "sides": sides, "N": list(N), "R": list(R), "keep": False, "src": "test"}


def test_sides_from_triggers_both_and_none():
    t = T(rule("q", "^Quarter Panel( LH| RH)?$", N=[{"label": "Quarter Panel {side}"}], R=["Quarter Panel Inner {side}"]))
    assert lt.run(["Quarter Panel LH", "Quarter Panel RH"], LABS, t)["N"] == ["Quarter Panel LH", "Quarter Panel RH"]
    assert lt.run(["Quarter Panel"], LABS, t)["N"] == []   # side-less trigger, sides "trigger" -> nothing
    t["rules"][0]["sides"] = "both"
    r = lt.run(["Quarter Panel"], LABS, t)
    assert r["N"] == ["Quarter Panel LH", "Quarter Panel RH"] and r["R"] == ["Quarter Panel Inner LH", "Quarter Panel Inner RH"]
    t2 = T(rule("b", "^Bumper Rear", N=[{"label": "Bumper Rear {side}|Bumper Rear"}], sides="none"))
    assert lt.run(["Bumper Rear Cover"], LABS, t2)["N"] == ["Bumper Rear"]


def test_two_rules_one_label_and_n_wins_over_r():
    t = T(rule("a", "^Boot Floor$", N=[{"label": "Fuel Tank R&R", "rr": True}], sides="none"),
          rule("b", "^Rear Panel$", N=[{"label": "Fuel Tank R&R", "rr": True}], R=["Boot Floor"], sides="none"),
          rule("c", "^Boot Floor$", N=[{"label": "Boot Floor"}], sides="none"))
    r = lt.run(["Boot Floor", "Rear Panel"], LABS, t)
    assert r["N"] == ["Boot Floor", "Fuel Tank R&R"] and r["R"] == [] and r["why"]["N|Fuel Tank R&R"] == ["a", "b"]


def test_label_not_in_labs_is_listed():
    t = T(rule("h", "^Headlamp( LH| RH)?$", N=[{"label": "Headlamp Panel {side}"}]))
    assert lt.run(["Headlamp LH"], LABS, t)["unmatched"] == ["Headlamp Panel LH"]


def test_needs_part_same_side_and_rr_jobs():
    t = T(rule("d", "^Door Rear( LH| RH)?$", N=[{"label": "Door Rear {side}", "needs_part": "^Door Rear( LH| RH)?$"},
                                                 {"label": "Door Glass Rear Window {side}", "needs_part": "Door Glass", "rr": False}]))
    assert lt.run(["Door Rear LH"], LABS, t)["N"] == ["Door Rear LH"]
    assert lt.run(["Door Rear LH", "Door Glass Rear RH"], LABS, t)["N"] == ["Door Rear LH"]   # glass on the other side
    assert lt.run(["Door Rear LH", "Door Glass Rear LH"], LABS, t)["N"] == ["Door Glass Rear Window LH", "Door Rear LH"]


def test_part_template_unless_and_with():
    t = T(rule("p", ".", N=[{"label": "{part}"}]))
    r = lt.run(["Boot Floor", "Wheel Rim Alloy"], LABS, t)
    assert r["N"] == ["Boot Floor"] and r["unmatched"] == []
    t = T(rule("u", "^Boot Floor$", N=[{"label": "Fuel Tank R&R"}], sides="none", unless="^Rear Panel$"))
    assert lt.run(["Boot Floor", "Rear Panel"], LABS, t)["N"] == [] and lt.run(["Boot Floor"], LABS, t)["N"] == ["Fuel Tank R&R"]
    t = T(rule("w", "^Quarter Panel( LH| RH)$", R=["Quarter Panel Inner {side}"], **{"with": "^Tailgate"}))
    assert lt.run(["Quarter Panel LH"], LABS, t)["R"] == [] and lt.run(["Quarter Panel LH", "Tailgate"], LABS, t)["R"] == ["Quarter Panel Inner LH"]


def test_base_names_from_cp_labels_and_part_rows():
    assert lt.base("LT0095 [All] Quarter Panel Liner Rear LH (6563858040)") == "Quarter Panel Liner Rear LH"
    assert lt.base("Bumper Clips x15") == "Bumper Clips"


CAT = {"cat": [["70@1", "LT1 [All] Quarter Panel LH (1)", 0], ["70@2", "CT2 [All] Boot Floor (2)", 0]],
       "labs": [[l, 0] for l in LABS]}
TT = T(rule("q", "^Quarter Panel( LH| RH)?$", N=[{"label": "Quarter Panel {side}"}], R=["Quarter Panel Inner {side}"]),
       rule("f", "^Boot Floor$", N=[{"label": "Boot Floor"}, {"label": "Fuel Tank R&R", "rr": True}], sides="none"))
TT["rules"][1]["keep"] = True


def test_switch_on_table_extras_drops_and_keep():
    lines = []
    P = {"CP": ["70@1", "70@2"], "N": [], "R": [], "labour_extra": [
        {"label": "Suspension Rear R&R", "box": "N", "photos": [4], "why": "rear axle bent"},
        {"label": "Rear Panel", "box": "R", "why": "no photo"}],          # no photo numbers -> ignored
        "labour_drop": [{"label": "Quarter Panel Inner LH", "photos": [2], "why": "inner not touched"},
                        {"label": "Fuel Tank R&R", "photos": [3], "why": "x"}]}   # keep rule -> ignored
    notes = lt.plan_labour(P, CAT, plate="TST1", table=TT, out=lines.append)
    assert P["N"] == ["Boot Floor", "Fuel Tank R&R", "Quarter Panel LH", "Suspension Rear R&R"] and P["R"] == []
    assert any(l.startswith("LABOUR EXTRA TST1 Suspension Rear R&R") for l in lines)
    assert any("extra ignored" in l for l in lines) and any("drop ignored, a keep rule: Fuel Tank R&R" in l for l in lines)
    assert len(notes) == 2


def test_old_format_plan_under_on_gets_the_table_and_a_note():
    lines = []
    P = {"CP": ["70@1"], "N": ["Bumper Rear"], "R": []}
    notes = lt.plan_labour(P, CAT, plate="TST1", table=TT, out=lines.append)
    assert P["N"] == ["Quarter Panel LH"] and P["R"] == ["Quarter Panel Inner LH"]
    assert notes == ["labour chosen by the rules table; the AI's older labour list was not used"]
    assert any("older plan" in l and "Bumper Rear" in l for l in lines)


def test_switch_default_off_and_prompt_follows_it(monkeypatch):
    assert not lt.on({}) and lt.on({"LABOUR_TABLE": "on"})
    sys.path.insert(0, str(ROOT / "worker"))
    from autopilot_worker import mac_plan
    monkeypatch.delenv("LABOUR_TABLE", raising=False)
    assert "LABOUR_TABLE=off: write N and R yourself" in mac_plan.prompt("/tmp/b", "TST1")
    monkeypatch.setenv("LABOUR_TABLE", "on")
    assert "do not write N or R" in mac_plan.prompt("/tmp/b", "TST1")


def test_real_table_loads_and_every_rule_is_well_formed():
    t = lt.load()
    ids = [r["id"] for r in t["rules"]]
    assert len(ids) == len(set(ids))
    for r in t["rules"]:
        assert r["src"] and r["when"]["part"] and r.get("sides") in ("trigger", "both", "none")
        __import__("re").compile(r["when"]["part"])


def test_split_is_unchanged_and_has_no_case_ids():
    import labour_split
    assert labour_split.main(["--check"]) == 0
    txt = (ROOT / "tools" / "step2" / "labour" / "labour_holdout.txt").read_text()
    data = json.loads((ROOT / "tools" / "mrm-bot" / "labour_all.json").read_text())
    assert not any(x["cid"] in txt or x["plate"] in txt for x in data)


def test_gate_runs_offline_and_reports_both_sets(capsys):
    import labour_gate
    labour_gate.main(["--set", "both"])
    out = capsys.readouterr().out
    assert "dev:" in out and "holdout:" in out and "GATE" in out


def test_bad_agent_entries_never_stop_the_case():
    lines = []
    P = {"CP": ["70@1"], "labour_drop2": 5, "labour_extra": ["Boot Floor", {"label": "Boot Floor", "box": "N", "photos": 4, "why": "x"}],
         "labour_drop": ["x", {"label": "Rear Panel", "photos": [1], "why": "y"}, {"label": "quarter panel inner lh", "photos": [2], "why": "z"}]}
    lt.plan_labour(P, CAT, plate="TST1", table=TT, out=lines.append)
    assert P["N"] == ["Quarter Panel LH"] and P["R"] == []
    assert any("not in the labour list: Rear Panel" in l for l in lines) and any(l.startswith("LABOUR DROP TST1 Quarter Panel Inner LH") for l in lines)
    P2 = {"CP": ["70@1"], "labour_extra": True, "labour_drop": 5}
    lt.plan_labour(P2, CAT, plate="TST1", table=TT, out=lambda l: None)
    assert P2["N"] == ["Quarter Panel LH"]
