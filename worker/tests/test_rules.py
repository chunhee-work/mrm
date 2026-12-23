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
    (d / ".git").mkdir()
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
    assert "status" in seen[0] and seen[1][-3:] == ["pull", "--ff-only", "-q"]
    assert "symbolic-ref" in seen[2] and seen[3] == ["bash", str(d / "tools" / "mrm-bot" / "sync.sh"), "install"] and "rev-parse" in seen[4]


def test_the_rules_line_says_when_the_worker_itself_still_runs_older_code(tmp_path, monkeypatch):
    """Design review 2026-12-23: a pull brings new scripts at once, the running worker keeps its own code until it is restarted."""
    monkeypatch.delenv("RULES_DIR", raising=False)
    monkeypatch.setattr(rules, "STARTED", {"sha": ""})
    assert rules.behind(runner=lambda c, **k: _R(1)) == ""  # a test or a script: nobody said what it started from
    assert rules.mark_start(runner=lambda c, **k: _R(0, "aaa111\n")) == "aaa111"
    seen = []
    assert rules.behind(runner=lambda c, **k: seen.append(c) or _R(1)) == " [the worker's own code is still aaa111 until the worker is restarted]"
    assert seen[0][3:] == ["diff", "--quiet", "aaa111", "HEAD", "--", "worker/autopilot_worker", "typesafe/photo_train"]
    assert rules.behind(runner=lambda c, **k: _R(0)) == ""    # only scripts, rules or the website changed
    assert rules.behind(runner=lambda c, **k: _R(128)) == ""  # git does not know that commit (a fresh clone): nothing is claimed
    monkeypatch.setenv("RULES_DIR", str(tmp_path))            # the rules come from another clone: its commits are not the worker's
    assert rules.behind(runner=lambda c, **k: _R(1)) == ""


def test_a_failed_pull_keeps_the_last_commit_and_says_so(tmp_path):
    d = _checkout(tmp_path)

    def run(cmd, **k):
        if "pull" in cmd:
            return _R(1, "", "fatal: unable to access")
        if "rev-parse" in cmd:
            return _R(0, "aaa\n")
        return _R(0, "")
    line = rules.refresh(env={"RULES_DIR": str(d)}, runner=run)
    assert line == "Rules: aaa (pull failed, kept the last commit: fatal: unable to access)"


def test_a_sync_that_fails_or_skips_stops_the_job(tmp_path):
    """egm r4: ~/mrm-bot left on the old commit while tools/*.py moved on would run one job on two commits."""
    d = _checkout(tmp_path)

    def run_with(sync):
        def run(cmd, **k):
            if "rev-parse" in cmd:
                return _R(0, "aaa\n")
            return sync(cmd) if cmd[0] == "bash" else _R(0, "")
        return run

    def timeout(cmd):
        raise subprocess.TimeoutExpired(cmd, 1)
    for sync, why in ((timeout, "sync.sh install failed: TimeoutExpired"), (lambda c: _R(2, "", "no node"), "sync.sh install failed: no node"),
                      (lambda c: _R(0, "SKIPPED rows.mjs"), "sync.sh skipped a script")):
        with pytest.raises(rules.RulesMissing, match=why):
            rules.refresh(env={"RULES_DIR": str(d)}, runner=run_with(sync))
    (d / "tools" / "mrm-bot" / "sync.sh").unlink()
    with pytest.raises(rules.RulesMissing, match="no tools/mrm-bot/sync.sh"):
        rules.refresh(env={"RULES_DIR": str(d)}, runner=run_with(lambda c: _R()))


def test_force_sync_and_a_dirty_checkout_stops(tmp_path):
    d = _checkout(tmp_path)
    seen = []

    def run(cmd, **k):
        seen.append((cmd, (k.get("env") or {}).get("FORCE")))
        if "rev-parse" in cmd:
            return _R(0, "c0ffee\n")
        if "status" in cmd:
            return _R(0, " M tools/batch/mrm.py\n")
        return _R(0, "")
    with pytest.raises(rules.RulesMissing, match="local changes"):
        rules.refresh(env={"RULES_DIR": str(d)}, runner=run)
    assert not [c for c, f in seen if c[0] == "bash" or "pull" in c]  # egm r6: stopped before the pull and the sync
    seen.clear()
    rules.refresh(env={"RULES_DIR": str(d)}, runner=lambda c, **k: run(c, **k) if "status" not in c else _R(0, ""))
    assert [f for c, f in seen if c[0] == "bash"] == ["1"]  # FORCE=1: the checkout is the one source


def test_a_checkout_that_cannot_be_checked_stops(tmp_path):
    """egm r7: a failing git status is not taken as a clean checkout; nothing is pulled or synced."""
    d = _checkout(tmp_path)
    seen = []

    def run(cmd, **k):
        seen.append(cmd)
        if "status" in cmd:
            return _R(128, "", "fatal: detected dubious ownership")
        return _R(0, "c0ffee\n" if "rev-parse" in cmd else "")
    with pytest.raises(rules.RulesMissing, match="could not be checked") as e:
        rules.refresh(env={"RULES_DIR": str(d)}, runner=run)
    assert not e.value.transient  # review r22: a non-zero exit (dubious ownership) is a lasting fault: it stops at once
    assert not [c for c in seen if c[0] == "bash" or "pull" in c]


def test_a_git_status_timeout_is_a_passing_hiccup(tmp_path):
    """review r22: a timeout is put back (transient); nothing is pulled or synced."""
    d = _checkout(tmp_path)

    def run(cmd, **k):
        if "status" in cmd:
            raise subprocess.TimeoutExpired(cmd, 20)
        return _R(0, "c0ffee\n" if "rev-parse" in cmd else "")
    with pytest.raises(rules.RulesMissing, match="could not be checked") as e:
        rules.refresh(env={"RULES_DIR": str(d)}, runner=run)
    assert e.value.transient


def test_a_rules_dir_that_is_not_a_checkout_stops(tmp_path):
    with pytest.raises(rules.RulesMissing):
        rules.refresh(env={"RULES_DIR": str(tmp_path / "nope")}, runner=lambda c, **k: _R())
    d = _checkout(tmp_path)
    (d / ".git").rmdir()
    with pytest.raises(rules.RulesMissing):  # a plain copy is not a checkout: it could never be pulled
        rules.refresh(env={"RULES_DIR": str(d)}, runner=lambda c, **k: _R())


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


@pytest.mark.parametrize("answer", [_R(0, "owner-test\n"), _R(1, "")])
def test_a_checkout_off_main_stops_the_job(tmp_path, answer):
    """egm r16: on another branch or a detached HEAD a pull never brings the owner's rules, so the job stops (3.8 sees it)."""
    d = _checkout(tmp_path)
    synced = []

    def run(cmd, **k):
        if "symbolic-ref" in cmd:
            return answer
        if cmd[0] == "bash":
            synced.append(cmd)
        return _R(0, "f00dfeed1234\n" if "rev-parse" in cmd else "")
    with pytest.raises(rules.RulesMissing, match="^the rules checkout is not on main"):
        rules.refresh(env={"RULES_DIR": str(d)}, runner=run)
    assert synced == []  # nothing copied into ~/mrm-bot from it
