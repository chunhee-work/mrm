"""Review 2026-12-18: the Step 2 planner may not open another case's files on the host."""
import os
import pwd
import types

import pytest

from autopilot_worker import agent, mac_plan, rules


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


@pytest.fixture
def host(tmp_path, monkeypatch):
    """The Mac mini: the owner's home, with the worker's HOME, the rules checkout and the batches in a folder of it."""
    home = tmp_path / "Users" / "owner"
    for d in ("Documents/bank", "mrm-bot", "Library/LaunchAgents", "Bot [old]", "apc-worker/mrm/tools", "apc-worker/home/mrm-bot/s2", "apc-worker/logs",
              "apc-worker/home/batches/mine", "apc-worker/home/batches/other/data", "../Shared"):
        (home / d).mkdir(parents=True)
    (home / "notes.txt").write_text("x")
    monkeypatch.setattr(pwd, "getpwuid", lambda uid: types.SimpleNamespace(pw_dir=str(home)))
    monkeypatch.setattr(rules, "root", lambda: str(home / "apc-worker" / "mrm"))
    monkeypatch.setattr(mac_plan, "MRM_BOT", str(home / "apc-worker" / "home" / "mrm-bot"))
    return home


def _closed(denied: list[str], path) -> bool:
    """Is `path` in a folder one of the rules names (as the CLI reads them: // = an absolute path)?"""
    import fnmatch

    parts = str(path).split("/")
    return any(fnmatch.fnmatch("/".join(parts[:i]), r[len("Read(/"):-1]) for r in denied for i in range(2, len(parts) + 1))


def test_the_planner_reads_nothing_else_in_the_login_users_home(host):
    """Review 2026-12-23: only its hidden files were closed; the owner's documents, own ~/mrm-bot and the service file with the worker's
    settings could be read by a run that takes text from customers' documents."""
    deny = mac_plan._others_deny(str(host / "apc-worker" / "home" / "batches" / "mine"))
    for shut in ("Documents/bank/a.pdf", "mrm-bot/session_base.txt", "Library/LaunchAgents/com.apc.worker.plist", "notes.txt", "Bot [old]/x", "../Shared/x",
                 ".zsh_history", ".aws/credentials", "apc-worker/logs/out.log", "apc-worker/home/batches/other/data/P.json"):
        assert _closed(deny, os.path.normpath(host / shut)), shut
    for open_ in ("apc-worker/mrm/tools/x.py", "apc-worker/home/mrm-bot/s2/cp_P.json", "apc-worker/home/batches/mine/data/P.json"):
        assert not _closed(deny, host / open_), open_


def test_the_second_reader_reads_only_its_photos(host, tmp_path, monkeypatch):
    """The second look at a colour or odometer photo is the same program with its Read tool: nothing of the home is open to it."""
    from autopilot_worker import mac_phase

    seen = {}
    monkeypatch.setattr(agent, "run", lambda task, **k: seen.update(k) or agent.Result(0, "Red", None, ""))
    monkeypatch.setattr(mac_phase.mac_batch, "_jpeg", lambda raw: raw)
    assert mac_phase._look_again({"id": "c"}, lambda blob: b"x", [{"blob_path": "second-reader-test"}], "Colour photo", lambda paths: "?", lambda line: line) == "Red"
    for shut in ("Documents/bank/a.pdf", "apc-worker/mrm/tools/x.py", "apc-worker/home/batches/mine/data/P.json"):
        assert _closed(seen["extra_deny"], host / shut), shut
    assert not _closed(seen["extra_deny"], os.path.join(seen["add_dirs"][0], "photo1.jpg"))


def test_the_workers_home_is_the_login_users_home_nothing_is_added(monkeypatch):
    monkeypatch.setattr(pwd, "getpwuid", lambda uid: types.SimpleNamespace(pw_dir=os.path.expanduser("~")))
    assert agent.home_deny("/x") == []  # a development machine: agent.DENY's ~/ rules hold there, and the worker refuses to start on it


def test_a_missing_folder_is_not_an_error(tmp_path, monkeypatch):
    monkeypatch.setattr(mac_plan, "MRM_BOT", str(tmp_path / "none"))
    assert isinstance(mac_plan._others_deny(str(tmp_path / "x" / "y")), list)
