"""tools/replay/replay.py on a tiny bundle shaped like the Mac's (NCH5773-like rear-LH hit)."""
import importlib.util
import json
import os
from pathlib import Path

_spec = importlib.util.spec_from_file_location("replay", Path(__file__).resolve().parents[2] / "tools/replay/replay.py")
rp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rp)


def _w(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f)


def test_replay_scores_the_guard_against_the_users_final_rows(tmp_path):
    b, H = tmp_path / "batch14", tmp_path / "mrm-bot"
    names = ["Rear Bumper", "Quarter Panel LH", "Door Rear LH", "Rear Lamp LH"]
    _w(b / "data" / "NCH5773.json", {"case": {"workshop": "Bengkel Kereta Sinar Gemilang (HQ)"}})
    _w(b / "report" / "final_NCH5773.json", [{"n": i + 1, "name": n} for i, n in enumerate(names)])
    _w(b / "report" / "rows_NCH5773.json", [{"n": i + 1, "name": n} for i, n in enumerate(names)])
    _w(H / "s2" / "cat_NCH5773.json", {"cat": [["1@1", "Bumper Rear Cover", 0], ["1@2", "Lamp Assembly Rear RH", 0], ["1@3", "Lamp Assembly Rear LH", 0],
                                                ["1@4", "Bumper Clips [FRT]", 0], ["1@5", "Quarter Panel LH", 0], ["1@6", "Bumper Rear Sensor RH", 0]]})
    _w(H / "s2" / "final_plan_NCH5773.json", {"CP": ["1@1", "1@2", "1@3", "1@4", "1@5", "1@6"], "N": ["Door Front LH"], "R": [], "CM": []})
    # the user deleted the RH lamp and the front clips, and added Door Rear LH
    _w(tmp_path / "final_rows" / "NCH5773.json", [["Bumper Rear Cover", "1", "500", "R"], ["Lamp Assembly Rear LH", "1", "200", "R"],
                                                   ["Quarter Panel LH", "1", "900", "R"], ["Bumper Rear Sensor RH", "1", "80", "R"], ["Door Rear LH", "1", "1200", "R"]])
    assert rp.main([str(tmp_path)]) == 0
    r = json.load(open(tmp_path / "replay_report.json"))
    s, c = r["summary"], r["cases"][0]
    assert s["checked"] == 1 and s["guard_catch"] == 2 and s["guard_wrong"] == 0   # bumper sensor RH kept (bumper pair)
    assert s["extra_before"] == 2 and s["extra_after"] == 0 and s["missed_after"] == 1
    assert c["guard"]["labour"] == ["N Door Front LH (no Door Front LH photo)"]
    assert c["inspect_at"] == ["Bengkel Kereta Sinar Gemilang, Kemaman", True]


def test_replay_skips_a_case_with_no_answer_key(tmp_path):
    _w(tmp_path / "b" / "data" / "ABC123.json", {})
    rp.main([str(tmp_path)])
    assert json.load(open(tmp_path / "replay_report.json"))["summary"]["skipped"] == {"ABC123": "no Mac plan"}


def test_as_above_rows_take_the_label_of_their_part_code_and_cut_names_match():
    cat = {"cat": [["70@1", "CM1145 [FRT] Bumper Clips (1)", 0], ["70@2", "CSR004 [All] Spoiler Rear - Top (2)", 0],
                   ["70@3", "CM1145 [FRT & RR Bumper Same] - as above - (3)", 0]]}
    assert rp.labels(cat)["70@3"] == "Bumper Clips"   # not the row above it (the dump is sorted by label)
    assert rp.same("Bodyside Front Section (Less Reinforcement) RH", "Bodyside Front Section (Less Reinforcement) R")
    assert not rp.same("Door Front LH", "Door Front RH")
