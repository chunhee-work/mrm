"""tools/batch/mrm.py _stagger: Merimen scripts never start in the same instant (owner 2026-11-30: 6 at once logged the account
out; 0.5 s apart was fine). mac_run.py relies on it for the .mjs starts inside a batch."""
import importlib.util
import os
import subprocess
import sys
import time

import pytest

_P = os.path.join(os.path.dirname(__file__), "..", "..", "tools", "batch", "mrm.py")


def load(home, monkeypatch):
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("MRM_START_LOCK", str(home / "start.lock"))
    monkeypatch.setenv("MRM_START_LOCK_HOME", str(home / "home.lock"))
    spec = importlib.util.spec_from_file_location("mrm_stagger_t", _P)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_second_start_waits_the_gap(tmp_path, monkeypatch):
    m = load(tmp_path, monkeypatch)
    now = [1000.0]; slept = []
    clock = lambda: now[0]
    def sleep(s):
        slept.append(round(s, 3)); now[0] += s
    m._stagger(clock=clock, sleep=sleep)
    assert slept == []
    now[0] += 0.1
    m._stagger(clock=clock, sleep=sleep)
    assert slept == [0.4]
    now[0] += 5
    m._stagger(clock=clock, sleep=sleep)
    assert slept == [0.4]  # long after the last start: no wait


def test_clock_jump_and_bad_file_never_block(tmp_path, monkeypatch):
    m = load(tmp_path, monkeypatch)
    f = tmp_path / "start.lock"
    f.write_text("9999999999")  # a start far in the "future"
    slept = []
    m._stagger(clock=lambda: 100.0, sleep=slept.append)
    assert slept == []
    f.write_text("garbage")
    m._stagger(clock=lambda: 100.0, sleep=slept.append)
    assert slept == [] and float(f.read_text()) == 100.0


def test_run_staggers_every_start_and_keeps_the_cdp(tmp_path, monkeypatch):
    m = load(tmp_path, monkeypatch)
    calls = []
    monkeypatch.setattr(m, "sync_session", lambda: None)
    monkeypatch.setattr(m, "_stagger", lambda: calls.append("gap"))
    class R:
        stdout, stderr = "ok", ""
    seen = {}
    def fake_run(cmd, **kw):
        seen.update(cmd=cmd, env=kw["env"]); return R()
    monkeypatch.setattr(m.subprocess, "run", fake_run)
    assert m.run("rows.mjs", "1", "2", "session_base.txt", env={"X": "1"}) == "ok"
    assert calls == ["gap"]
    assert seen["cmd"][-1] == m.SESSF and seen["env"]["CDP"] == m.CDP and seen["env"]["X"] == "1"


def test_processes_started_together_are_spread(tmp_path):
    code = ("import importlib.util,os,time;os.environ['HOME']=%r;os.environ['MRM_START_LOCK']=%r;s=importlib.util.spec_from_file_location('m',%r);"
            "m=importlib.util.module_from_spec(s);s.loader.exec_module(m);m._stagger();print(time.time())") % (str(tmp_path), str(tmp_path / "start.lock"), _P)
    os.makedirs(tmp_path / "mrm-bot" / "state", exist_ok=True)
    ps = [subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True) for _ in range(3)]
    ts = sorted(float(p.communicate(timeout=30)[0]) for p in ps)
    assert all(b - a >= 0.45 for a, b in zip(ts, ts[1:])), ts


def test_login_checks_are_staggered_too(tmp_path, monkeypatch):
    m = load(tmp_path, monkeypatch)
    monkeypatch.setenv("MRM_WORKER", "1")   # 2026-12-22: only the worker opens a page to find out; on the Mac no answer = not known
    order = []
    monkeypatch.setattr(m, "sync_session", lambda: None)
    monkeypatch.setattr(m, "_stagger", lambda: order.append("gap"))

    class R:
        stdout = "not sure"

    monkeypatch.setattr(m.subprocess, "run", lambda cmd, **k: (order.append(cmd[1]), R())[1])
    assert m.logged_in() is False
    # review r6: no clear answer (a page that did not load) is read once more, each start spaced like any other
    assert order == ["gap", "chklogin_passive.mjs", "gap", "chklogin.mjs", "gap", "chklogin.mjs"]
    # not one word from any of them (round 3): they never reached Chrome (held by a page without an answer), which is no logout: every script says that itself
    R.stdout = ""
    assert m.logged_in() is None
    m.wait_login(start=True)
    with pytest.raises(SystemExit):   # a script that SAID it is logged out still ends the run
        m.wait_login()
    R.stdout = "not sure"
    monkeypatch.delenv("MRM_WORKER"); order.clear()
    assert m.logged_in() is None and order == ["gap", "chklogin_passive.mjs"]


def test_an_unusable_lock_falls_back_to_the_home_lock_then_a_full_gap(tmp_path, monkeypatch):
    m = load(tmp_path, monkeypatch)
    os.symlink(tmp_path / "elsewhere", tmp_path / "start.lock")   # O_NOFOLLOW refuses a link
    slept = []
    m._stagger(clock=lambda: 100.0, sleep=slept.append)
    m._stagger(clock=lambda: 100.1, sleep=slept.append)
    # the home lock spaces starts that come together (a bare sleep would let them all start in the same instant)
    assert [round(x, 3) for x in slept] == [0.4] and (tmp_path / "home.lock").exists() and not (tmp_path / "elsewhere").exists()
    os.remove(tmp_path / "home.lock"); os.symlink(tmp_path / "elsewhere", tmp_path / "home.lock")
    slept.clear()
    m._stagger(clock=lambda: 100.0, sleep=slept.append)
    assert slept == [m.GAP]   # neither lock opens: one full gap


def test_the_lock_is_per_merimen_account(tmp_path, monkeypatch):
    # owner 2026-12-06: no machine-wide queue. Same account (worker 9322 + owner 9222 both TC0607) = one lock; other accounts run free
    monkeypatch.delenv("MRM_START_LOCK", raising=False)
    monkeypatch.delenv("MRM_START_LOCK_HOME", raising=False)
    monkeypatch.delenv("MRM_WORKER", raising=False)
    def lock(acc, cdp=None):
        monkeypatch.setenv("MRM_ACCOUNT", acc)
        if cdp:
            monkeypatch.setenv("MRM_CDP", cdp)
        else:
            monkeypatch.delenv("MRM_CDP", raising=False)
        spec = importlib.util.spec_from_file_location("mrm_acc_t", _P)
        m = importlib.util.module_from_spec(spec)
        monkeypatch.setenv("HOME", str(tmp_path))
        spec.loader.exec_module(m)
        return m.START_LOCK
    a, b = lock("TC0607"), lock("TC0607", "http://127.0.0.1:9322")
    c = lock("NVISSAC")
    assert a == b == f"/tmp/mrm-start-{os.getuid()}-TC0607" and c != a
