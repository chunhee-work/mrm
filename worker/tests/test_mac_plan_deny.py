"""Review 2026-12-18: the Step 2 planner may not open another case's files on the host."""
import os

from autopilot_worker import mac_plan


def test_every_other_case_folder_and_case_file_is_denied_by_name(tmp_path, monkeypatch):
    root = tmp_path / "batches"
    for d in ("mine", "other1", "other2"):
        (root / d / "data").mkdir(parents=True)
    bot = tmp_path / "bot"
    bot.mkdir()
    for f in ("cases_mine.json", "cases_other1.json", "report_other2.json", "uploads_other1.json", "photoplan.json"):
        (bot / f).write_text("{}")
    monkeypatch.setattr(mac_plan, "MRM_BOT", str(bot))
    deny = mac_plan._batch_deny(str(root / "mine"), "BNN6055")
    reads = [r for r in deny if r.startswith("Read(")]
    assert f"Read(/{root}/other1/**)" in reads and f"Read(/{root}/other2/**)" in reads
    assert not any("/mine" in r for r in reads)  # its own case stays readable (the photos)
    assert f"Read(/{bot}/cases_other1.json)" in reads and f"Read(/{bot}/report_other2.json)" in reads and f"Read(/{bot}/uploads_other1.json)" in reads
    assert not any("photoplan" in r for r in reads)
    assert f"Read(/{bot}/rep_*.png)" in reads and f"Read(/{bot}/creg_*.png)" in reads  # review r8: failed-save screenshots
    assert any(r.startswith("Edit(") for r in deny) and "Bash(node *)" in deny  # the old rules are all still there


def test_a_missing_folder_is_not_an_error(tmp_path, monkeypatch):
    monkeypatch.setattr(mac_plan, "MRM_BOT", str(tmp_path / "none"))
    assert isinstance(mac_plan._others_deny(str(tmp_path / "x" / "y")), list)
