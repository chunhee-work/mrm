"""Plan #254: sync_sessions with WORKER_CHROME_AUTO=on. An org without a static Chrome gets its own; until it is proven the
session row says why and nothing is launched, inspected or logged in for it."""

from __future__ import annotations

import functools
import os

import pytest

from autopilot_worker import chrome_ports as cp
from autopilot_worker import loop
from autopilot_worker.config import Config
from autopilot_worker.loop import sync_sessions

LOGGED_IN = {"urls": ["https://www.merimen.com.my/claims/index.cfm?CFID=1&RID=2"], "has_password": False}
LOGGED_OUT = {"urls": ["https://www.merimen.com.my/"], "has_password": False}


class Host:
    def __init__(self):
        self.procs = {}
        self.launched = []

    def ps(self):
        return "\n".join(f"{pid} chrome --user-data-dir={prof} --x" for prof, (pid, _p, _b) in self.procs.items())

    def version(self, port):
        for pid, p, bid in self.procs.values():
            if p == port:
                return {"webSocketDebuggerUrl": f"ws://127.0.0.1:{p}/devtools/browser/{bid}"}
        raise OSError

    def launch(self, argv):
        self.launched.append(argv)
        prof = next(a.split("=", 1)[1] for a in argv if a.startswith("--user-data-dir="))
        n = len(self.procs)
        self.procs[prof] = (7000 + n, 51000 + n, f"b{n}")
        os.makedirs(prof, exist_ok=True)
        with open(os.path.join(prof, "DevToolsActivePort"), "w") as f:
            f.write(f"{51000 + n}\n/devtools/browser/b{n}\n")


class Repo:
    def __init__(self, rows, work=None):
        self.rows, self.sessions, self.work, self.ports = rows, [], dict(work or {}), None

    def ensure_sessions(self):
        pass

    def seen_connected(self, org):
        pass

    def wanted(self):
        return self.rows

    def gate(self, org, env_on):
        return "ready"

    def set_session(self, org, **k):
        self.sessions.append((org, k))

    def chrome_work(self):
        return dict(self.work)

    def credential_orgs(self):
        return [r["org_id"] for r in self.rows]

    def last_job_at(self):
        return {}

    def set_ports(self, accounts, org_accounts, auto=False):
        self.ports = (accounts, org_accounts, auto)

    def last(self, org):
        return [k for o, k in self.sessions if o == org][-1]


def _row(org):
    return {"org_id": org, "account_key": None, "status": "idle", "wanted": "start", "port": None}


@pytest.fixture
def env(tmp_path, monkeypatch):
    cp.reset()
    loop._launched.clear()
    monkeypatch.setenv("WORKER_CHROME_AUTO", "on")
    host = Host()
    monkeypatch.setattr(cp, "refresh", functools.partial(cp.refresh.__wrapped__ if hasattr(cp.refresh, "__wrapped__") else cp.refresh,
                                                         ps=host.ps, version=host.version, started_at=lambda _p: None,
                                                         supports=True, run_dir=str(tmp_path / "run")))
    monkeypatch.setattr(cp, "_version", host.version)  # same_browser() before a typed login asks the fake DevTools too
    cfg = Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path / "state"), "CHROME_BIN": "/usr/bin/true",
                           "WORKER_ACCOUNTS": "main:9322", "WORKER_ORG_ACCOUNTS": "owner:main"})
    yield cfg, host
    cp.reset()


def _sync(cfg, repo, host, inspect, t=1.0, **kw):
    static_launch = []
    sync_sessions(cfg, repo, launch=static_launch.append, inspect=inspect, now=lambda: t, auto_launch=host.launch, **kw)
    return static_launch


def test_auto_org_without_work_is_idle_no_work_and_nothing_asked(env):
    cfg, host = env
    asked = []
    repo = Repo([_row("owner"), _row("org2")])
    _sync(cfg, repo, host, lambda port: asked.append(port) or LOGGED_IN)
    assert repo.last("org2")["status"] == "idle" and repo.last("org2")["detail"] == "no_work" and repo.last("org2")["port"] is None
    assert asked == [9322] and host.launched == []  # only the owner's static Chrome is asked
    assert repo.last("owner")["status"] == "connected" and repo.last("owner")["port"] == 9322


def test_auto_org_with_work_gets_its_own_chrome_then_logs_in(env):
    cfg, host = env
    asked, tries = [], []
    repo = Repo([_row("owner"), _row("org2")], work={"org2": "t"})
    _sync(cfg, repo, host, lambda port: asked.append(port) or LOGGED_OUT, relogin=lambda o, p: tries.append((o, p)) or "skipped")
    assert len(host.launched) == 1 and repo.last("org2")["detail"] == "chrome_starting" and repo.last("org2")["status"] == "waiting_login"
    assert all(p == 9322 for p in asked)
    asked.clear()
    _sync(cfg, repo, host, lambda port: asked.append(port) or LOGGED_OUT, t=2.0, relogin=lambda o, p: tries.append((o, p)) or "skipped")
    port = cp.current().port("org2")
    assert port and port != 9322 and port in asked
    assert repo.last("org2")["port"] == port and repo.last("org2")["account"] == cp.key_for("org2")
    assert repo.ports[2] is True and repo.ports[0][cp.key_for("org2")] == port  # the claim sees the same map
    assert len(host.launched) == 1
    assert [x for x in tries if x[0] == "org2"] == [("org2", port)]  # logged out in its own Chrome: the re-login is typed there, never on 9322
    _sync(cfg, repo, host, lambda p: LOGGED_IN if p == port else LOGGED_OUT, t=3.0, relogin=lambda o, p: tries.append((o, p)) or "skipped")
    assert repo.last("org2")["status"] == "connected" and repo.last("org2")["port"] == port  # logged in there: connected
    assert [x for x in tries if x[0] == "org2"] == [("org2", port)] and len(host.launched) == 1


def test_chrome_full_shown_and_no_relogin(env, monkeypatch):
    cfg, host = env
    monkeypatch.setenv("WORKER_CHROME_MAX", "0")
    tries, mails = [], []
    repo = Repo([_row("org2")], work={"org2": "t"})
    static = _sync(cfg, repo, host, lambda port: LOGGED_OUT, relogin=lambda o, p: tries.append(o), auto_mail=mails.append)
    assert repo.last("org2")["status"] == "waiting_chrome" and repo.last("org2")["detail"] == "chrome_full"
    assert tries == [] and mails == [] and static == [] and host.launched == []


def test_unmapped_org_never_borrows_the_static_chrome(env):
    cfg, host = env
    repo = Repo([_row("org2")])
    static = _sync(cfg, repo, host, lambda port: LOGGED_IN)
    assert repo.last("org2")["port"] is None and static == []


def test_no_relogin_while_a_script_of_the_org_runs(env, tmp_path):
    cfg, host = env
    repo = Repo([_row("org2")], work={"org2": "t"})
    _sync(cfg, repo, host, lambda port: LOGGED_OUT, relogin=lambda o, p: "skipped")
    run = tmp_path / "run"
    run.mkdir(exist_ok=True)
    pid = os.getpid()
    (run / str(pid)).write_text(f"{cp.key_for('org2')} {pid}")
    import autopilot_worker.chrome_ports as m

    orig = m.refresh
    m.refresh = functools.partial(orig, cmdline=lambda _p: "python3 tools/batch/phase_a.py", alive=lambda _p: True)
    tries = []
    try:
        _sync(cfg, repo, host, lambda port: LOGGED_OUT, t=2.0, relogin=lambda o, p: tries.append(o) or "skipped")
    finally:
        m.refresh = orig
    assert tries == []
    (run / str(pid)).unlink()  # control: with no live script the same tick does try the re-login
    _sync(cfg, repo, host, lambda port: LOGGED_OUT, t=3.0, relogin=lambda o, p: tries.append(o) or "skipped")
    assert tries == ["org2"]


def test_switch_off_keeps_old_behaviour(env, monkeypatch):
    cfg, host = env
    monkeypatch.setenv("WORKER_CHROME_AUTO", "off")
    repo = Repo([_row("org2")], work={"org2": "t"})
    _sync(cfg, repo, host, lambda port: LOGGED_IN)
    assert host.launched == [] and repo.ports is None


def test_session_holder_of_an_auto_port_is_dropped_when_the_port_moves(monkeypatch):
    """Plan risk "a freed port is given to another org's new Chrome": the holder record of an auto port is kept only while that
    port is still the holder org's proven Chrome; a static port's record stays."""
    from types import SimpleNamespace

    monkeypatch.setenv("WORKER_CHROME_AUTO", "on")
    pm = cp.make_map({"main": 9322, "k2": 51001}, {"owner": "main", "o2": "k2"}, {}, auto={"k2"}, on=True)
    monkeypatch.setattr(cp, "refresh", lambda *a, **k: cp.Tick(pm, {}, frozenset()))
    monkeypatch.setattr(loop, "_save_holders", lambda: None)
    monkeypatch.setattr(loop, "SESSION_HOLDER", {9322: "owner", 51000: "o2", 51001: "o2"})
    cfg = SimpleNamespace(accounts={"main": 9322}, org_accounts={"owner": "main"})
    loop._auto_tick(cfg, SimpleNamespace(), [], auto_launch=None, now=lambda: 0.0, step_tabs=(), mail=None)
    assert loop.SESSION_HOLDER == {9322: "owner", 51001: "o2"}


def test_login_check_never_types_under_a_live_script(monkeypatch):
    """Invariant 3: a saved login's check is not typed into an auto org's Chrome while one of its batch scripts runs."""
    monkeypatch.setenv("WORKER_CHROME_AUTO", "on")
    key = cp.key_for("o2")
    cp.publish(cp.make_map({"main": 9322, key: 51001}, {"owner": "main", "o2": key}, {}, auto={key}, on=True))
    monkeypatch.setattr(cp.STATE, "scripts", frozenset({key}))

    class VRepo:
        finished = None

        def claim_verify(self, skip=()):
            return {"org_id": "o2"}

        def owner_email(self, org):
            return None

        def finish_verify(self, org, decision, **k):
            VRepo.finished = decision

    typed = []
    loop._verify_wait.clear()
    try:
        loop.verify_once(Config.from_env({"MERIMEN_LOGIN": "on"}), VRepo(), lambda u, p, port: typed.append(port), b"k" * 32)
        assert loop._verify_wait["o2"]["since"] is None  # it ends with the script: not counted towards the operator's mail
    finally:
        loop._verify_wait.clear()
        cp.STATE.clear()
        cp.reset()
    assert typed == [] and VRepo.finished["reason"] == "steps_running"


@pytest.mark.parametrize("row,reason", [(None, "chrome_starting"), (("waiting_login", "chrome_starting"), "chrome_starting"), (("idle", "no_work"), "chrome_starting"),
                                        (("waiting_chrome", "chrome_full"), "chrome_full"), (("waiting_chrome", "chrome_start_failed"), "chrome_start_failed")])
def test_a_login_check_says_what_its_own_chrome_waits_for(monkeypatch, row, reason):
    """The website reads the word on the firm's cases: a Chrome that is starting ends by itself, one that does not start is ours to mend. It was
    `offline` for all of them, and the operator's mail is the one of the automatic Chromes, not the one for a check that waits."""
    monkeypatch.setenv("WORKER_CHROME_AUTO", "on")
    key = cp.key_for("o2")
    cp.publish(cp.make_map({"main": 9322}, {"owner": "main", "o2": key}, {}, auto={key}, on=True))  # its Chrome is not proven, so it has no port
    if row:
        cp.STATE.status["o2"] = row

    class VRepo:
        finished = None

        def claim_verify(self, skip=()):
            return {"org_id": "o2"}

        def owner_email(self, org):
            return None

        def finish_verify(self, org, decision, **k):
            VRepo.finished = decision

    loop._verify_wait.clear()
    try:
        loop.verify_once(Config.from_env({"MERIMEN_LOGIN": "on"}), VRepo(), lambda u, p, port: {}["typed"], b"k" * 32)
        assert loop._verify_wait["o2"]["since"] is None
    finally:
        loop._verify_wait.clear()
        cp.STATE.clear()
        cp.reset()
    assert VRepo.finished["release"] and VRepo.finished["reason"] == VRepo.finished["audit"] == reason


def test_relogin_reads_live_scripts_again_just_before_typing(env, monkeypatch):
    """Plan invariant 3: a script of the org that starts after the tick read its scripts (for example apply_plan.py after the
    planner) is seen right before the re-login is typed; nothing is typed then. Control: with no live script it is typed."""
    cfg, host = env
    repo = Repo([_row("org2")], work={"org2": "t"})
    _sync(cfg, repo, host, lambda port: LOGGED_OUT, relogin=lambda o, p: "skipped")
    tries = []
    monkeypatch.setattr(cp, "live_script_keys", lambda: {cp.key_for("org2")})
    _sync(cfg, repo, host, lambda port: LOGGED_OUT, t=2.0, relogin=lambda o, p: tries.append(o) or "skipped")
    assert tries == []
    monkeypatch.setattr(cp, "live_script_keys", lambda: {"*"})  # the run folder could not be read: treated as live
    _sync(cfg, repo, host, lambda port: LOGGED_OUT, t=3.0, relogin=lambda o, p: tries.append(o) or "skipped")
    assert tries == []
    monkeypatch.setattr(cp, "live_script_keys", lambda: set())
    _sync(cfg, repo, host, lambda port: LOGGED_OUT, t=4.0, relogin=lambda o, p: tries.append(o) or "skipped")
    assert tries == ["org2"]


def test_relogin_types_nothing_when_another_browser_answers_on_the_port(env, monkeypatch):
    """Plan D: right before a typed re-login the port must still answer with the proven browser id; otherwise nothing is typed."""
    cfg, host = env
    repo = Repo([_row("org2")], work={"org2": "t"})
    _sync(cfg, repo, host, lambda port: LOGGED_OUT, relogin=lambda o, p: "skipped")
    tries = []
    monkeypatch.setattr(cp, "same_browser", lambda _port, version=None: False)
    _sync(cfg, repo, host, lambda port: LOGGED_OUT, t=2.0, relogin=lambda o, p: tries.append(o) or "skipped")
    assert tries == []
    monkeypatch.setattr(cp, "same_browser", lambda _port, version=None: True)
    _sync(cfg, repo, host, lambda port: LOGGED_OUT, t=3.0, relogin=lambda o, p: tries.append(o) or "skipped")
    assert tries == ["org2"]


def test_login_check_is_put_back_offline_when_another_browser_answers(monkeypatch):
    """Plan C/D: right before a login check types, the port must still answer with the proven browser id; else it is released
    as `offline` and nothing is typed."""
    monkeypatch.setenv("WORKER_CHROME_AUTO", "on")
    key = cp.key_for("o2")
    cp.publish(cp.make_map({"main": 9322, key: 51001}, {"owner": "main", "o2": key}, {}, auto={key}, on=True))
    monkeypatch.setattr(cp, "live_script_keys", lambda: set())
    asked = []
    monkeypatch.setattr(cp, "same_browser", lambda port, version=None: asked.append(port) or False)

    class VRepo:
        finished = None

        def claim_verify(self, skip=()):
            return {"org_id": "o2"}

        def owner_email(self, org):
            return None

        def finish_verify(self, org, decision, **k):
            VRepo.finished = decision

        def chrome_taken_by_other(self, org, port):
            return False

    typed = []
    loop._verify_wait.clear()
    try:
        loop.verify_once(Config.from_env({"MERIMEN_LOGIN": "on"}), VRepo(), lambda u, p, port: typed.append(port), b"k" * 32)
    finally:
        loop._verify_wait.clear()
        cp.STATE.clear()
        cp.reset()
    assert asked == [51001] and typed == [] and VRepo.finished["reason"] == "offline"


def test_unknown_running_steps_count_as_stepping(monkeypatch):
    """Plan C: when the worker cannot tell which orgs have a step running, every org counts as stepping, so no Chrome is stopped
    or closed on that guess."""
    from types import SimpleNamespace

    monkeypatch.setenv("WORKER_CHROME_AUTO", "on")
    seen = {}
    pm = cp.make_map({"main": 9322}, {"owner": "main"}, {}, on=True)

    def fake(*a, **k):
        seen["stepping"] = k["stepping"]
        return cp.Tick(pm, {}, frozenset())

    monkeypatch.setattr(cp, "refresh", fake)
    cfg = SimpleNamespace(accounts={"main": 9322}, org_accounts={"owner": "main"})
    loop._auto_tick(cfg, SimpleNamespace(), [], auto_launch=None, now=lambda: 0.0, step_tabs=(), mail=None,
                    busy_orgs=lambda: (_ for _ in ()).throw(RuntimeError()))
    assert seen["stepping"]("any") is True
    loop._auto_tick(cfg, SimpleNamespace(), [], auto_launch=None, now=lambda: 0.0, step_tabs=(), mail=None, busy_orgs=lambda: ["o"])
    assert seen["stepping"]("o") is True and seen["stepping"]("other") is False


def test_only_a_paused_org_counts_as_held_for_chrome(monkeypatch):
    """Plan #254 C: an org whose logout is waiting for a re-login (paused) counts as held for the Chrome rules; there is no other
    hold any more (owner 2026-12-15), so a logged-out org with no forced mark is not held."""
    from types import SimpleNamespace

    from autopilot_worker import loop

    monkeypatch.setenv("WORKER_CHROME_AUTO", "on")
    seen = {}
    pm = cp.make_map({"main": 9322}, {"owner": "main"}, {}, on=True)

    def fake(*a, **k):
        seen["held"] = k["held"]
        return cp.Tick(pm, {}, frozenset())

    monkeypatch.setattr(cp, "refresh", fake)
    monkeypatch.setattr(loop, "paused_orgs", lambda now=None: ["paused"])
    cfg = SimpleNamespace(accounts={"main": 9322}, org_accounts={"owner": "main"})
    rows = [{"org_id": "down", "status": "waiting_login"}]
    loop._auto_tick(cfg, SimpleNamespace(), rows, auto_launch=None, now=lambda: 0.0, step_tabs=(), mail=None)
    assert seen["held"]("paused") is True
    assert seen["held"]("down") is False
    assert seen["held"]("free") is False


def test_a_chrome_host_mail_goes_only_to_the_host_address(monkeypatch):
    """Plan #254 B/C: a Chrome host problem is mailed to WORKER_ALERT_EMAIL only; without it nothing is sent (never a customer)."""
    from autopilot_worker import alerts, loop

    sent = []
    monkeypatch.setattr(alerts, "_send", lambda cfg, to, subject, body: sent.append(to) or True)
    monkeypatch.delenv("WORKER_ALERT_EMAIL", raising=False)
    loop._chrome_mail(None, object(), "o1")
    loop._chrome_mail(None, object(), "o1", "scripts")
    assert sent == []
    monkeypatch.setenv("WORKER_ALERT_EMAIL", "ops@example.invalid")
    loop._chrome_mail(None, object(), "o1", "scripts")
    assert sent == ["ops@example.invalid"]


def test_keepalives_stay_within_the_tick_budget_and_take_turns(monkeypatch):
    """Plan #254 C (round 41): slow Chromes must not stall the tick past the website's 90 s heartbeat. The keepalives of one tick
    stop once KEEP_BUDGET is spent, and the ports left over go first on the next tick."""
    from autopilot_worker import loop

    monkeypatch.setattr(loop, "KEEP_LAST", {})
    t = {"now": 0.0}
    ran = []

    def slow_keep(port):
        ran.append(port)
        t["now"] += 6.0  # each keepalive takes 6 s

    clock = lambda: t["now"]  # noqa: E731
    first = loop._keep_within_budget([9322, 9400, 9401], slow_keep, clock=clock)
    assert first == [9322, 9400]  # 12 s spent: the third waits
    second = loop._keep_within_budget([9322, 9400, 9401], slow_keep, clock=clock)
    assert second[0] == 9401  # the port left over goes first next tick
    assert loop._keep_within_budget([], slow_keep, clock=clock) == []
