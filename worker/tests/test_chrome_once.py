"""Item 8 (2026-11-27): the worker started Chrome on every pass, and each start on a profile that is already open adds one claims tab."""
import os
import re
import tempfile
from pathlib import Path

import pytest

from autopilot_worker import alerts, config, loop, store
from autopilot_worker.chrome import chrome_argv, chrome_running
from autopilot_worker.config import Config
from autopilot_worker.loop import sync_sessions

LOGGED = {"urls": ["https://www.merimen.com.my/claims/index.cfm?fusebox=MTRroot&fuseaction=dsp_home&CFID=1&CFTOKEN=2&USID=3&RID=4"], "has_password": False}


class Repo:
    def __init__(self):
        self.sessions = []

    def ensure_sessions(self):
        return []

    def wanted(self):
        return [{"org_id": "o1", "account_key": "default", "status": "idle", "wanted": "start", "port": None}]

    def gate(self, org, env_on):
        return "ready"

    def set_session(self, org, **k):
        self.sessions.append(k)


def run(passes, answers, *, running=lambda _p: False, clock=None):
    loop._launched.clear()
    cfg = Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": tempfile.mkdtemp(prefix="wstate-")})  # writable without root (CI)
    launches, repo = [], Repo()
    t = {"now": 0.0}
    for i in range(passes):
        sync_sessions(cfg, repo, launch=launches.append, inspect=lambda _port: answers(i), keep=lambda _p: None,
                      now=lambda: t["now"], running=running)
        t["now"] += clock or 2.0
    return launches, repo


def test_a_chrome_that_answers_is_never_started_again():
    launches, repo = run(50, lambda _i: LOGGED)
    assert launches == []
    assert repo.sessions[-1]["status"] == "connected"


def test_a_silent_port_starts_chrome_once_then_waits_for_it():
    launches, _ = run(10, lambda i: None if i < 5 else LOGGED)  # 10 s before the port answers: one start, not five
    assert len(launches) == 1


def test_a_chrome_that_holds_the_profile_is_not_started_even_if_the_port_is_slow():
    launches, _ = run(20, lambda _i: None, running=lambda _p: True)
    assert launches == []


def test_a_port_that_never_answers_is_retried_only_every_30_seconds():
    launches, _ = run(60, lambda _i: None)  # 2 min of 2 s passes
    assert len(launches) == 4


def test_chrome_running_reads_the_profile_lock_and_asks_whose_process_it_names(tmp_path):
    p = str(tmp_path / "chrome" / "main")
    os.makedirs(p)
    lock = os.path.join(p, "SingletonLock")
    ours = " ".join(chrome_argv("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", 9322, p))
    assert not chrome_running(p, cmdline=lambda pid: ours)  # no lock
    os.symlink(f"box-{os.getpid()}", lock)
    asked = []
    assert chrome_running(p, cmdline=lambda pid: asked.append(pid) or ours + "\n")
    assert asked == [os.getpid()]
    assert chrome_running(p, cmdline=lambda pid: "")  # not readable: assume Chrome is there
    # after a power cut the lock is still there and its number belongs to another program: Chrome was never started again
    assert not chrome_running(p, cmdline=lambda pid: "/usr/libexec/logd")
    assert not chrome_running(p, cmdline=lambda pid: ours.replace(p, p + "2"))  # the Chrome of another account
    link = str(tmp_path / "link")
    os.symlink(str(tmp_path / "chrome"), link)
    assert chrome_running(os.path.join(link, "main"), cmdline=lambda pid: ours)  # the same folder under another name
    assert not chrome_running(p)  # read for real: this process is no Chrome
    os.remove(lock)
    os.symlink("box-999999999", lock)  # a crashed Chrome's lock does not count
    assert not chrome_running(p, cmdline=lambda pid: ours)


# ---- a fixed Chrome that cannot be started, hangs, or is not set up (review round 3) ----

class Firms(Repo):
    """Firms whose saved login was accepted before: only sync_sessions looks at them."""

    def __init__(self, *orgs):
        super().__init__()
        self.orgs = orgs

    def wanted(self):
        return [{"org_id": o, "account_key": o, "status": "connected", "wanted": "start", "port": None} for o in self.orgs]

    def set_session(self, org, **k):
        self.sessions.append((org, k["status"], k["detail"]))


def _cfg(tmp_path, **env):
    return Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path), "CHROME_BIN": "/no/such/chrome", **env})


TWO = {"WORKER_ACCOUNTS": "a:9322,b:9323", "WORKER_ORG_ACCOUNTS": "o1:a,o2:b"}


@pytest.mark.parametrize("error", [FileNotFoundError("chrome"), BlockingIOError("no process left"), ValueError("profile")])
def test_a_chrome_that_cannot_be_started_costs_only_its_own_firm(tmp_path, capsys, error):
    repo, t = Firms("o1", "o2"), [0.0]

    def boom(argv):
        raise error

    for _ in range(5):
        sync_sessions(_cfg(tmp_path, **TWO), repo, launch=boom, inspect=lambda port: LOGGED if port == 9323 else None, now=lambda: t[0], running=lambda p: False)
        t[0] += 40
    assert repo.sessions == [("o1", "waiting_login", "not_logged_in"), ("o2", "connected", None)] * 5
    said = [ln for ln in capsys.readouterr().err.splitlines() if "CHROME_BIN" in ln]
    assert said == [f"the Chrome of account a could not be started ({type(error).__name__}): look at CHROME_BIN"]  # not once a minute


def test_a_chrome_that_does_not_answer_for_ten_minutes_is_told_and_taken_back_when_it_answers(tmp_path):
    repo, t, up = Firms("o1"), [0.0], [None]
    go = lambda: sync_sessions(_cfg(tmp_path), repo, launch=lambda a: None, inspect=lambda port: up[0], now=lambda: t[0], running=lambda p: True)  # noqa: E731
    while t[0] < 600:
        go()
        t[0] += 60
    assert set(repo.sessions) == {("o1", "waiting_login", "not_logged_in")} and alerts.NO_CHROME == {}
    go()
    assert repo.sessions[-1] == ("o1", "waiting_chrome", "chrome_start_failed") and alerts.NO_CHROME == {"o1": "no_answer"}
    up[0] = {"urls": []}  # it answers, nobody is logged in yet
    go()
    assert repo.sessions[-1][1:] == ("expired", "not_logged_in") and alerts.NO_CHROME == {}
    up[0] = None  # silent again later: a new ten minutes
    t[0] += 60
    go()
    assert repo.sessions[-1] == ("o1", "waiting_login", "not_logged_in") and alerts.NO_CHROME == {}


def test_a_firm_that_no_chrome_is_set_up_for_is_told_after_ten_minutes(tmp_path):
    repo, t = Firms("o1", "o3"), [0.0]
    go = lambda: sync_sessions(_cfg(tmp_path, **TWO), repo, launch=lambda a: None, inspect=lambda port: LOGGED, now=lambda: t[0])  # noqa: E731
    go()
    assert repo.sessions[-1] == ("o3", "idle", "no_account") and alerts.NO_CHROME == {}
    t[0] = 601
    go()
    assert repo.sessions[-2:] == [("o1", "connected", None), ("o3", "waiting_chrome", "no_account")] and alerts.NO_CHROME == {"o3": "no_account"}


def test_the_ten_minutes_start_again_when_the_reason_changes(tmp_path):
    for t, why in ((0, "no_account"), (500, "no_account"), (550, "no_answer"), (1100, "no_answer")):
        assert loop._held_shared("o1", now=lambda t=t: float(t), why=why) is False
    assert loop._held_shared("o1", now=lambda: 1150.0, why="no_answer") is True
    loop._hold_over("o1", "no_answer")
    assert alerts.NO_CHROME == {}
    loop._held_shared("o1", now=lambda: 0.0)
    assert loop._held_shared("o1", now=lambda: 700.0) is True
    loop._hold_over("o1", "no_answer")  # that Chrome answers, but it holds another firm's login: still filed
    assert alerts.NO_CHROME == {"o1": "shared_chrome"}


def test_the_website_knows_the_worker_s_words_for_a_chrome_that_is_missing():
    ts = (Path(__file__).resolve().parents[2] / "web" / "src" / "lib" / "ext" / "chrome-wait.ts").read_text(encoding="utf-8")
    broken = re.search(r'if \((.*?)\) return "broken";', ts).group(1)
    assert all(f's.detail === "{w}"' in broken for w in ("chrome_start_failed", "chrome_scripts_old", "no_account", "shared_chrome", "login_fails"))
    # a login check that is put back says the same after the same ten minutes; a Chrome that starts and a step that runs end by themselves
    minutes = re.search(r"FILED_AFTER_MS = (\d+) \* 60_000;", ts).group(1)
    assert float(minutes) * 60 == loop.SHARED_MAIL_AFTER == loop.CHECK_MAIL_AFTER
    assert 'const PUT_BACK = "login_released_";' in ts and "login_released_" in Path(store.__file__).read_text(encoding="utf-8")
    assert 'if (why === "chrome_starting" || why === "steps_running") return null;' in ts


def test_a_mac_finds_its_chrome_without_a_setting(monkeypatch):
    assert Config.from_env({"CHROME_BIN": "/x/chrome"}).chrome_bin == "/x/chrome"
    monkeypatch.setattr(config.sys, "platform", "linux")
    assert Config.from_env({}).chrome_bin == "google-chrome"
    monkeypatch.setattr(config.sys, "platform", "darwin")
    assert Config.from_env({}).chrome_bin == "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
