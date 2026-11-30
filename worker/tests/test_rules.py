"""Owner brief 2026-11-30 step 1: one rules checkout (RULES_DIR), pulled before every job, its commit on the timeline."""
import os
import subprocess

import pytest

from autopilot_worker import mac_plan, mac_run, rules


class _R:
    def __init__(self, code=0, out="", err=""):
        self.returncode, self.stdout, self.stderr = code, out, err


def _checkout(tmp_path):
    d = tmp_path / "rules"
    (d / "tools" / "mrm-bot").mkdir(parents=True)
    (d / "tools" / "step2").mkdir(parents=True)
    (d / "CLAUDE.md").write_text("rules")
    (d / "tools" / "mrm-bot" / "sync.sh").write_text("")
    (d / "tools" / "step2" / "brief.md").write_text("brief at /Users/chunhee/Documents/VS Code/gacha-smm-playbook/mrm")
    return d


def test_unset_means_the_website_repo_as_before():
    assert rules.root({}) == rules.REPO
    line = rules.refresh(env={}, runner=lambda c, **k: _R(0, "abc123\n"))
    assert line == "Rules: website repo copy abc123 (RULES_DIR not set)"


def test_pull_sync_and_sha_in_that_order(tmp_path):
    d = _checkout(tmp_path)
    seen = []

    def run(cmd, **k):
        seen.append(cmd)
        return _R(0, "f00dfeed1234\n" if "rev-parse" in cmd else "")
    assert rules.refresh(env={"RULES_DIR": str(d)}, runner=run) == "Rules: f00dfeed1234"
    assert seen[0][-3:] == ["pull", "--ff-only", "-q"] and seen[1] == ["bash", str(d / "tools" / "mrm-bot" / "sync.sh"), "install"]
    assert "rev-parse" in seen[2]


def test_a_failed_pull_keeps_the_last_commit_and_says_so(tmp_path):
    d = _checkout(tmp_path)

    def run(cmd, **k):
        if "pull" in cmd:
            return _R(1, "", "fatal: unable to access")
        if "rev-parse" in cmd:
            return _R(0, "aaa\n")
        raise subprocess.TimeoutExpired(cmd, 1)
    line = rules.refresh(env={"RULES_DIR": str(d)}, runner=run)
    assert line.startswith("Rules: aaa (pull failed, kept the last commit: fatal: unable to access; sync.sh install failed")


def test_a_rules_dir_that_is_not_a_checkout_stops(tmp_path):
    with pytest.raises(rules.RulesMissing):
        rules.refresh(env={"RULES_DIR": str(tmp_path / "nope")}, runner=lambda c, **k: _R())


def test_scripts_and_brief_come_from_the_rules_checkout(tmp_path, monkeypatch):
    d = _checkout(tmp_path)
    monkeypatch.setenv("RULES_DIR", str(d))
    assert mac_run._script("batch", "phase_a.py") == os.path.join(str(d), "tools", "batch", "phase_a.py")
    assert mac_plan._brief("/b") == f"brief at {d}"
    got = []
    mac_run.phase_a("/b", "ABC1", runner=lambda cmd, env, t: (got.append(cmd), (0, ""))[1], test=True)
    assert got[0][1] == os.path.join(str(d), "tools", "batch", "phase_a.py")


def test_script_starts_are_half_a_second_apart(monkeypatch, tmp_path):
    import tempfile
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))
    t = [100.0]
    slept = []

    def sleep(s):
        slept.append(round(s, 3))
        t[0] += s
    for _ in range(3):
        mac_run._gap(clock=lambda: t[0], sleep=sleep)
        t[0] += 0.1
    assert slept == [0.4, 0.4]   # 2nd and 3rd start wait until 0.5 s after the one before
    t[0] += 5
    mac_run._gap(clock=lambda: t[0], sleep=sleep)
    assert slept == [0.4, 0.4]   # a start long after the last one does not wait
