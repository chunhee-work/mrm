"""2026-12-11 (web WUH1984: the brief.md planner took 4 min 40 s): the worker plans with the Mac's short prompt
(tools/step2/slim_brief.py, playbook 07 Autopilot) and falls back to brief.md when it cannot be built."""
import json
import os

from autopilot_worker import mac_headstart, mac_plan


def _w(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f)


def _case(tmp_path, monkeypatch):
    home = tmp_path / "mrm-bot"
    monkeypatch.setattr(mac_plan, "MRM_BOT", str(home))
    b = tmp_path / "case1"
    _w(b / "report" / "final_ABC1.json", [{"n": 1, "name": "Rear Bumper"}, {"n": 2, "name": "Rear Lamp RH"}])
    _w(b / "headstart_names_ABC1.json", [{"n": 1, "name": "Rear Bumper Spoiler"}])
    _w(b / "meta.json", {"ABC1": "PERODUA MYVI 1.3"})
    _w(home / "s2" / "cat_ABC1.json", {"cat": [["70@52159BZ", "CT0001 [All] Bumper Rear Cover (52159BZ)", False]],
                                         "labs": [["Bumper Rear", "0/1@x"]]})
    return str(b), home


def test_the_short_prompt_carries_the_case_and_this_hosts_lines(tmp_path, monkeypatch):
    b, home = _case(tmp_path, monkeypatch)
    out = str(home / "s2" / "final_plan_ABC1.json")
    p = mac_plan.prompt(b, "ABC1", out)
    assert p.startswith("You are a Step 2 PLANNING agent for ONE")
    assert "1. Rear Bumper" in p and "52159BZ|" in p and "Bumper Rear" in p  # names, catalogue, labour inline
    assert "THIS HOST" in p and "MANUAL_PRICES=on" in p and "Do not run the price script" in p
    assert mac_plan._price() in p  # the price script by its absolute path (the only one the planner may run)


def test_the_catalogue_of_the_prompt_names_every_variant(tmp_path, monkeypatch):
    """review 2026-12-23: the codes are cut off in the prompt, so "- as above -" told the planner nothing."""
    b, home = _case(tmp_path, monkeypatch)
    _w(home / "s2" / "cat_ABC1.json", {"cat": [["70@468378", "CM1145 [FRT & RR Bumper Same] - as above - (468378)", False], ["70@467500", "CM1145 [FRT] Bumper Clips (467500)", False],
                                               ["70@9", "CE0263 [Red] - as above - (9)", False]], "labs": [["Bumper Rear", "0/1@x"]]})
    lines = mac_plan.prompt(b, "ABC1", "x.json").splitlines()
    assert "468378|[FRT & RR Bumper Same] Bumper Clips" in lines and "467500|[FRT] Bumper Clips" in lines
    assert "9|[Red] - as above -" in lines   # its item is not in the list: as Select Parts has it


def test_the_head_start_plans_on_its_snapshot_names(tmp_path, monkeypatch):
    b, home = _case(tmp_path, monkeypatch)
    p = mac_plan.prompt(b, "ABC1", str(home / "s2" / "headstart_plan_ABC1.json"), head_start=True)
    assert "1. Rear Bumper Spoiler" in p and "2. Rear Lamp RH" not in p


def test_revise_gets_only_the_changed_names(tmp_path, monkeypatch):
    b, home = _case(tmp_path, monkeypatch)
    out = str(home / "s2" / "final_plan_ABC1.json")
    _w(out, {"CP": ["70@52159BZ"]})
    p = mac_headstart.revise_prompt(b, "ABC1", out, ["#1 Rear Bumper Spoiler -> Rear Bumper"])
    assert "# REVISE MODE" in p and "#1 Rear Bumper Spoiler -> Rear Bumper" in p and '"70@52159BZ"' in p


def test_no_catalogue_or_switched_off_means_the_brief_md_prompt(tmp_path, monkeypatch):
    b, home = _case(tmp_path, monkeypatch)
    monkeypatch.setenv("WORKER_SLIM", "off")
    assert not mac_plan.prompt(b, "ABC1").startswith("You are a Step 2 PLANNING agent for ONE")
    monkeypatch.delenv("WORKER_SLIM")
    os.remove(home / "s2" / "cat_ABC1.json")
    assert mac_plan.slim_prompt(b, "ABC1", "x.json") is None
    assert "brief" in mac_plan.prompt(b, "ABC1").lower()
