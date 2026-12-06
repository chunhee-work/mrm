"""Plan #254: one Chrome per website org, started by the worker (WORKER_CHROME_AUTO=on). No real Chrome: the process list, the
DevTools handshake, the database and the launch are fakes."""

from __future__ import annotations

import os
import stat
import time
from types import SimpleNamespace

import pytest

from autopilot_worker import chrome_ports as cp


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    cp.reset()
    monkeypatch.setenv("WORKER_CHROME_AUTO", "on")
    monkeypatch.delenv("WORKER_CHROME_MAX", raising=False)
    monkeypatch.delenv("WORKER_CHROME_IDLE_MIN", raising=False)
    yield
    cp.reset()


class Host:
    """Fake machine: Chromes running (profile -> pid, port, browser id) and the DevTools answers."""

    def __init__(self):
        self.procs: dict[str, tuple[int, int, str]] = {}
        self.launched: list[list[str]] = []
        self.next_pid = 5000
        self.next_port = 50000

    def ps(self):
        lines = ["1 /sbin/launchd"]
        for prof, (pid, _port, _bid) in self.procs.items():
            lines.append(f"{pid} /Applications/Google Chrome --remote-debugging-port=0 --user-data-dir={prof} --no-first-run")
            lines.append(f"{pid + 1} /Applications/Google Chrome Helper --type=renderer --user-data-dir={prof}")
        return "\n".join(lines)

    def version(self, port):
        for _prof, (_pid, p, bid) in self.procs.items():
            if p == port:
                return {"webSocketDebuggerUrl": f"ws://127.0.0.1:{port}/devtools/browser/{bid}"}
        raise OSError("refused")

    def start(self, prof, *, write=True):
        pid, port = self.next_pid, self.next_port
        self.next_pid += 10
        self.next_port += 1
        bid = f"b{pid}"
        self.procs[prof] = (pid, port, bid)
        if write:
            os.makedirs(prof, exist_ok=True)
            with open(os.path.join(prof, "DevToolsActivePort"), "w") as f:
                f.write(f"{port}\n/devtools/browser/{bid}\n")
        return port

    def launch(self, argv, *, answer=True):
        self.launched.append(argv)
        prof = next(a.split("=", 1)[1] for a in argv if a.startswith("--user-data-dir="))
        if answer:
            self.start(prof)
        return None


class Repo:
    def __init__(self, work=None, creds=None, last=None, on_ports=()):
        self.work = dict(work or {})
        self.creds = list(creds or [])
        self.last = dict(last or {})
        self.on_ports = list(on_ports)
        self.fail = False

    def chrome_work(self):
        if self.fail:
            raise RuntimeError("db")
        return dict(self.work)

    def credential_orgs(self):
        return list(self.creds)

    def last_job_at(self):
        return dict(self.last)

    def orgs_on_ports(self, ports):
        return list(self.on_ports)


def _cfg(tmp_path, **kw):
    return SimpleNamespace(state_dir=str(tmp_path / "state"), chrome_bin="/opt/chrome", accounts=kw.get("accounts", {"main": 9322}),
                           org_accounts=kw.get("org_accounts", {"owner": "main"}))


def _tick(cfg, repo, host, t, **kw):
    kw.setdefault("supports", True)
    kw.setdefault("run_dir", os.path.join(cfg.state_dir, "run"))
    return cp.refresh(cfg, repo, kw.pop("rows", []), launch=kw.pop("launch", host.launch), now=lambda: t, ps=host.ps,
                      version=host.version, started_at=lambda _pid: None, **kw)


# --------------------------------------------------------------------------------------------------------- keys, paths, settings


def test_key_is_stable_hex_and_names_no_org():
    k = cp.key_for("org-1")
    assert cp.KEY_RE.match(k) and k == cp.key_for("org-1") and k != cp.key_for("org-2") and "org" not in k


def test_profile_path_refuses_other_names(tmp_path):
    assert cp.profile_for(str(tmp_path) + "/", cp.key_for("x")).endswith("/chrome/" + cp.key_for("x"))
    for bad in ("main", "../a", "a" + "0" * 31, "A" + "0" * 32):
        with pytest.raises(ValueError):
            cp.profile_for(str(tmp_path), bad)


def test_settings_defaults_and_bad_values():
    assert cp.chrome_max({}) == 2 and cp.chrome_max({"WORKER_CHROME_MAX": "0"}) == 0 and cp.chrome_max({"WORKER_CHROME_MAX": "x"}) == 2
    assert cp.chrome_max({"WORKER_CHROME_MAX": "-3"}) == 0
    assert cp.idle_seconds({}) == 1200 and cp.idle_seconds({"WORKER_CHROME_IDLE_MIN": "0"}) == 60
    assert cp.auto_on({"WORKER_CHROME_AUTO": " ON "}) and not cp.auto_on({}) and not cp.auto_on({"WORKER_CHROME_AUTO": "1"})


def test_static_map_off_keeps_single_fallback(monkeypatch):
    monkeypatch.delenv("WORKER_CHROME_AUTO")
    pm = cp.make_map({"main": 9322}, {}, {}, on=False)
    assert pm.port("any-org") == 9322  # today's behaviour: one profile serves every org
    pm_on = cp.make_map({"main": 9322}, {}, {}, on=True)
    assert pm_on.port("any-org") is None  # auto mode: an unmapped org never borrows the static Chrome


# ------------------------------------------------------------------------------------------------------------- the process list


def test_parse_ps_paths_with_spaces_and_helpers(tmp_path):
    k1, k2 = cp.key_for("a"), cp.key_for("b")
    text = "\n".join([
        f"10 /Applications/Google Chrome.app/Contents/MacOS/Google Chrome --user-data-dir=/Users/x/My State/chrome/{k1} --no-first-run",
        f"11 /Applications/Google Chrome Helper --type=gpu-process --user-data-dir=/Users/x/My State/chrome/{k1}",
        f"20 chrome --user-data-dir=/w/chrome/{k2}",
        f"30 chrome --user-data-dir=/w/chrome/{k2}x --no-first-run",  # same start, longer name: not an auto profile
        "40 chrome --user-data-dir=/w/chrome/main --no-first-run",
        "garbage line",
    ])
    assert cp.parse_ps(text) == {f"/Users/x/My State/chrome/{k1}": 10, f"/w/chrome/{k2}": 20}


# ------------------------------------------------------------------------------------------------------------- ownership proof


def test_prove_needs_process_file_and_matching_browser(tmp_path):
    host = Host()
    prof = cp.profile_for(str(tmp_path), cp.key_for("o"))
    port = host.start(prof)
    pid = host.procs[prof][0]
    assert cp.prove(prof, pid, version=host.version, started_at=lambda _p: None) == port
    assert cp.prove(prof, None, version=host.version, started_at=lambda _p: None) is None
    # another Chrome answers on that port (port reused): browser id differs
    assert cp.prove(prof, pid, version=lambda _p: {"webSocketDebuggerUrl": f"ws://127.0.0.1:{port}/devtools/browser/other"},
                    started_at=lambda _p: None) is None
    # the file is older than the process: left by an earlier run
    assert cp.prove(prof, pid, version=host.version, started_at=lambda _p: time.time() + 60) is None
    # nothing answers
    assert cp.prove(prof, pid, version=lambda _p: (_ for _ in ()).throw(OSError()), started_at=lambda _p: None) is None


def test_read_active_port_rejects_bad_files(tmp_path):
    p = tmp_path / "DevToolsActivePort"
    for body in ("", "abc\n/devtools/browser/x", "70000\n/devtools/browser/x", "9222\n/other/x"):
        p.write_text(body)
        assert cp.read_active_port(str(tmp_path)) is None
    p.write_text("9333\n/devtools/browser/x\n")
    assert cp.read_active_port(str(tmp_path))[:2] == (9333, "/devtools/browser/x")


# ------------------------------------------------------------------------------------------------------------------ starting


def test_start_for_work_then_proven_and_published(tmp_path):
    host, cfg = Host(), _cfg(tmp_path)
    repo = Repo(work={"org1": "2026-12-05T10:00"})
    tk = _tick(cfg, repo, host, 100.0)
    assert len(host.launched) == 1 and "--remote-debugging-port=0" in host.launched[0]
    assert tk.waiting == {"org1": ("waiting_login", "chrome_starting")}
    prof = cp.profile_for(cfg.state_dir, cp.key_for("org1"))
    assert stat.S_IMODE(os.stat(prof).st_mode) == 0o700
    tk = _tick(cfg, repo, host, 101.0)
    assert tk.waiting == {} and tk.pm.port("org1") == host.procs[prof][1]
    assert cp.current() is tk.pm and tk.pm.is_auto("org1") and not tk.pm.is_auto("owner")
    assert tk.pm.port("owner") == 9322 and tk.pm.script_account(tk.pm.port("org1")) == cp.key_for("org1")
    assert len(host.launched) == 1  # not started twice


def test_no_work_no_chrome(tmp_path):
    host, cfg = Host(), _cfg(tmp_path)
    tk = _tick(cfg, Repo(), host, 1.0, rows=[{"org_id": "org1"}, {"org_id": "owner"}])
    assert host.launched == [] and tk.waiting == {"org1": ("idle", "no_work")}


def test_max_limits_starts_and_counts_running(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKER_CHROME_MAX", "2")
    host, cfg = Host(), _cfg(tmp_path)
    repo = Repo(work={f"o{i}": f"2026-12-05T10:0{i}" for i in range(3)})
    tk = _tick(cfg, repo, host, 1.0)
    assert len(host.launched) == 2
    assert sorted(v for v in tk.waiting.values()) == [("waiting_chrome", "chrome_full"), ("waiting_login", "chrome_starting"),
                                                      ("waiting_login", "chrome_starting")]
    assert tk.waiting["o2"] == ("waiting_chrome", "chrome_full")  # oldest work first


def test_max_zero_starts_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKER_CHROME_MAX", "0")
    host, cfg = Host(), _cfg(tmp_path)
    tk = _tick(cfg, Repo(work={"o": "t"}), host, 1.0)
    assert host.launched == [] and tk.waiting == {"o": ("waiting_chrome", "chrome_full")}


def test_fairness_longest_waiting_first(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKER_CHROME_MAX", "1")
    host, cfg = Host(), _cfg(tmp_path)
    busy = cp.profile_for(cfg.state_dir, cp.key_for("busy"))
    host.start(busy)
    repo = Repo(work={"busy": "a", "late": "2026-12-05T09:00", "early": "2026-12-05T11:00"})
    _tick(cfg, repo, host, 1.0)  # "early" (newer work) and "late" both wait from t=1
    repo.work["new"] = "2026-12-05T08:00"  # oldest work, but it only starts waiting now
    _tick(cfg, repo, host, 2.0)
    host.procs.pop(busy)
    repo.work.pop("busy")
    _tick(cfg, repo, host, 3.0)
    started = [a for a in host.launched[-1] if a.startswith("--user-data-dir=")][0]
    assert started.endswith(cp.key_for("late"))  # among those waiting since t=1, the oldest work


def test_failed_start_backoff_and_one_mail(tmp_path):
    host, cfg = Host(), _cfg(tmp_path)
    repo = Repo(work={"o": "t"})
    mails = []
    no_answer = lambda argv: host.launch(argv, answer=False)  # noqa: E731
    t = 0.0
    waits = []
    for _ in range(4):
        _tick(cfg, repo, host, t, launch=no_answer, mail=mails.append)
        t += cp.LAUNCH_LIMIT + 1
        tk = _tick(cfg, repo, host, t, launch=no_answer, mail=mails.append)
        assert tk.waiting["o"] == ("waiting_chrome", "chrome_start_failed")
        waits.append(cp.STATE.retry_at[cp.key_for("o")] - t)
        assert _tick(cfg, repo, host, cp.STATE.retry_at[cp.key_for("o")] - 1, launch=no_answer).waiting["o"][1] == "chrome_start_failed"
        t = cp.STATE.retry_at[cp.key_for("o")] + 1
    assert waits == [60.0, 300.0, 900.0, 900.0]  # 1, 5, then 15 minutes between starts
    assert cp.STATE.fails[cp.key_for("o")] == 4 and mails == ["o"]  # mailed once after 3 failures
    assert len(host.launched) == 4


def test_db_error_starts_nothing(tmp_path):
    host, cfg = Host(), _cfg(tmp_path)
    prof = cp.profile_for(cfg.state_dir, cp.key_for("o"))
    host.start(prof)
    repo = Repo(work={"x": "t"})
    repo.fail = True
    closed = []
    tk = _tick(cfg, repo, host, 99999.0, rows=[{"org_id": "o"}], close=lambda *a: closed.append(a))
    assert host.launched == [] and closed == [] and os.path.isdir(prof)
    assert tk.pm.port("o") == host.procs[prof][1]  # proven Chromes still mapped


def test_scripts_without_marker_start_nothing(tmp_path):
    host, cfg = Host(), _cfg(tmp_path)
    mails = []
    tk = _tick(cfg, Repo(work={"o": "t"}), host, 1.0, supports=False, mail=lambda *a: mails.append(a))
    _tick(cfg, Repo(work={"o": "t"}), host, 2.0, supports=False, mail=lambda *a: mails.append(a))
    assert host.launched == [] and tk.waiting == {"o": ("waiting_chrome", "chrome_scripts_old")}
    assert mails == [("o", "scripts")]  # one mail to the people who run the worker computer


def test_static_orgs_never_get_an_auto_chrome(tmp_path):
    host, cfg = Host(), _cfg(tmp_path)
    tk = _tick(cfg, Repo(work={"owner": "t"}), host, 1.0)
    assert host.launched == [] and tk.waiting == {} and tk.pm.port("owner") == 9322


# ------------------------------------------------------------------------------------------------------------------ idle close


def _running(cfg, host, org):
    prof = cp.profile_for(cfg.state_dir, cp.key_for(org))
    host.start(prof)
    return prof


def test_idle_close_after_idle_time_only(tmp_path):
    host, cfg = Host(), _cfg(tmp_path)
    _running(cfg, host, "o")
    closed = []
    repo = Repo(creds=["o"], last={"o": time.time()})
    _tick(cfg, repo, host, 0.0, rows=[{"org_id": "o"}], close=lambda *a: closed.append(a))
    _tick(cfg, repo, host, 1199.0, rows=[{"org_id": "o"}], close=lambda *a: closed.append(a))
    assert closed == []
    _tick(cfg, repo, host, 1200.0, rows=[{"org_id": "o"}], close=lambda *a: closed.append(a))
    _tick(cfg, repo, host, 1300.0, rows=[{"org_id": "o"}], close=lambda *a: closed.append(a))
    assert len(closed) == 1  # sent once


@pytest.mark.parametrize("why", ["work", "held", "script", "tab", "tabs_unknown", "stepping"])
def test_idle_close_never_while_busy(tmp_path, monkeypatch, why):
    host, cfg = Host(), _cfg(tmp_path)
    _running(cfg, host, "o")
    closed = []
    repo = Repo(work={"o": "t"} if why == "work" else {})
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    kw = {}
    if why == "held":
        kw["held"] = lambda org: org == "o"
    if why == "stepping":  # a step runs (e.g. its planner) while the work query no longer counts it (consent turned off)
        kw["stepping"] = lambda org: org == "o"
    if why == "script":
        (run_dir / "4242").write_text(f"{cp.key_for('o')} 4242")
        kw.update(alive=lambda _p: True, cmdline=lambda _p: "python3 tools/batch/phase_a.py")
    if why in ("tab", "tabs_unknown"):
        kw["step_tabs"] = {"T1"}
    if why == "tab":  # the Chrome lists a step tab of a running job
        import io
        import json as _json

        monkeypatch.setattr("urllib.request.urlopen", lambda url, timeout=0: io.BytesIO(_json.dumps([{"id": "T1"}]).encode()))
    if why == "tabs_unknown":  # the tab list cannot be read: counted busy, a Chrome is never closed on a guess
        def refuse(url, timeout=0):
            raise OSError("refused")

        monkeypatch.setattr("urllib.request.urlopen", refuse)
    for t in (0.0, 5000.0, 10000.0):
        _tick(cfg, repo, host, t, rows=[{"org_id": "o"}], run_dir=str(run_dir), close=lambda *a: closed.append(a), **kw)
    assert closed == []


def test_close_chrome_terms_only_if_still_running():
    calls, kills = [], []
    cp.close_chrome(1, 77, cdp_close=calls.append, alive=lambda _p: False, sleep=lambda _s: None, kill=lambda *a: kills.append(a))
    assert calls == [1] and kills == []
    cp.close_chrome(1, 77, cdp_close=lambda _p: (_ for _ in ()).throw(RuntimeError()), alive=lambda _p: True, sleep=lambda _s: None,
                    kill=lambda *a: kills.append(a))
    assert kills and kills[0][0] == 77


# -------------------------------------------------------------------------------------------------------------------- scripts


def test_script_keys(tmp_path):
    d = tmp_path / "run"
    d.mkdir()
    k = cp.key_for("o")
    (d / "100").write_text(f"{k} 100")
    (d / "200").write_text(f"{k} 999")  # pid mismatch
    (d / "300").write_text("NVISSAC 300")
    (d / "400").write_text(f"{k} 400")  # dead: removed
    (d / "x").write_text("junk")
    alive = lambda p: p != 400  # noqa: E731
    cmd = lambda p: "python3 /r/tools/batch/phase_b.py" if p in (100, 200) else "/bin/sleep 9"  # noqa: E731
    assert cp.script_keys(str(d), cmdline=cmd, alive=alive) == {k}
    assert not (d / "400").exists()


def test_scripts_support_auto(tmp_path):
    p = tmp_path / "mrm.py"
    p.write_text("import os\nAUTO_ACCOUNTS = 1\n")
    assert cp.scripts_support_auto(str(p))
    p.write_text("import os\n# AUTO_ACCOUNTS = 1\n")
    assert not cp.scripts_support_auto(str(p)) and not cp.scripts_support_auto(str(tmp_path / "none.py"))


def test_no_start_under_a_live_script(tmp_path):
    host, cfg = Host(), _cfg(tmp_path)
    d = tmp_path / "run"
    d.mkdir()
    (d / "55").write_text(f"{cp.key_for('o')} 55")
    tk = _tick(cfg, Repo(work={"o": "t"}), host, 1.0, run_dir=str(d), alive=lambda _p: True,
               cmdline=lambda _p: "python3 tools/batch/x.py")
    assert host.launched == [] and "o" in tk.scripts and tk.waiting["o"] == ("waiting_login", "chrome_starting")


# -------------------------------------------------------------------------------------------------------------------- cleanup


def _folder(cfg, org, age_days=0.0):
    prof = cp.profile_for(cfg.state_dir, cp.key_for(org))
    os.makedirs(prof, exist_ok=True)
    old = time.time() - age_days * 86400
    os.utime(prof, (old, old))
    return prof


def test_cleanup_deletes_one_per_tick(tmp_path):
    host, cfg = Host(), _cfg(tmp_path)
    gone1, gone2 = _folder(cfg, "nocred1"), _folder(cfg, "nocred2")
    old = _folder(cfg, "old")
    fresh = _folder(cfg, "fresh")
    repo = Repo(creds=["old", "fresh", "keep"], last={"old": time.time() - 31 * 86400, "fresh": time.time() - 86400})
    _tick(cfg, repo, host, 1.0)
    left = [p for p in (gone1, gone2, old) if os.path.isdir(p)]
    assert len(left) == 2 and os.path.isdir(fresh)
    _tick(cfg, repo, host, 2.0)
    _tick(cfg, repo, host, 3.0)
    assert not any(os.path.isdir(p) for p in (gone1, gone2, old)) and os.path.isdir(fresh)


def test_cleanup_skips_on_empty_credentials_and_running_or_working(tmp_path):
    host, cfg = Host(), _cfg(tmp_path)
    a = _folder(cfg, "a")
    _tick(cfg, Repo(creds=[]), host, 1.0)
    assert os.path.isdir(a)  # an empty answer is never believed
    run = _folder(cfg, "run")
    host.start(run)
    work = _folder(cfg, "work")
    held = _folder(cfg, "held", 40)
    repo = Repo(creds=["held", "x"], work={"work": "t"}, last={"held": 0})
    for t in range(1, 6):
        _tick(cfg, repo, host, float(t), launch=lambda argv: None, held=lambda o: o == "held")
    assert os.path.isdir(run) and os.path.isdir(work) and os.path.isdir(held) and not os.path.isdir(a)


# ---------------------------------------------------------------------------------------------------------- start check, misc


def test_start_check(tmp_path):
    cfg = _cfg(tmp_path)
    assert cp.start_check(cfg, Repo(on_ports=["owner"])) is None
    msg = cp.start_check(cfg, Repo(on_ports=["owner", "stranger"]))
    assert msg and "WORKER_ORG_ACCOUNTS" in msg and "stranger" not in msg  # no org ids in the line
    bad = Repo()
    bad.orgs_on_ports = lambda ports: (_ for _ in ()).throw(RuntimeError())
    assert "cannot read" in cp.start_check(cfg, bad)
    assert cp.start_check(_cfg(tmp_path, accounts={}), Repo(on_ports=["x"])) is None


def test_many_orgs_each_their_own_chrome(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKER_CHROME_MAX", "12")
    host, cfg = Host(), _cfg(tmp_path)
    repo = Repo(work={f"org{i:02d}": f"t{i:02d}" for i in range(12)})
    _tick(cfg, repo, host, 1.0)
    tk = _tick(cfg, repo, host, 2.0)
    ports = {tk.pm.port(o) for o in repo.work}
    keys = {tk.pm.account(o) for o in repo.work}
    assert len(host.launched) == 12 and len(ports) == 12 and None not in ports and len(keys) == 12
    assert 9322 not in ports and tk.waiting == {}


def test_twelve_orgs_ten_chromes_idle_close_frees_a_slot(tmp_path, monkeypatch):
    """Plan test 17: 12 orgs with work, WORKER_CHROME_MAX=10: 10 own profiles on their own ports, 2 wait; when one org's work ends
    its Chrome closes after WAIT_IDLE, and once it is gone the longest-waiting org starts in its own profile."""
    monkeypatch.setenv("WORKER_CHROME_MAX", "10")
    host, cfg = Host(), _cfg(tmp_path)
    orgs = [f"org{i:02d}" for i in range(12)]
    repo = Repo(work={o: f"t{i:02d}" for i, o in enumerate(orgs)})
    _tick(cfg, repo, host, 1.0)
    tk = _tick(cfg, repo, host, 2.0)
    started = [o for o in orgs if tk.pm.port(o)]
    waiting = sorted(o for o, st in tk.waiting.items() if st == ("waiting_chrome", "chrome_full"))
    assert len(started) == 10 and len({tk.pm.port(o) for o in started}) == 10 and waiting == ["org10", "org11"]
    for o in started:  # every org's map entry is its own profile's Chrome
        assert tk.pm.account(o) == cp.key_for(o)
    del repo.work["org00"]
    closed = []

    def close(port, pid):
        closed.append(port)
        host.procs.pop(cp.profile_for(cfg.state_dir, cp.key_for("org00")), None)

    _tick(cfg, repo, host, 3.0, close=close)
    tk = _tick(cfg, repo, host, 3.0 + cp.WAIT_IDLE + 1, close=close)
    assert len(closed) == 1 and tk.pm.port("org00") is None
    tk = _tick(cfg, repo, host, 3.0 + cp.WAIT_IDLE + 2, close=close)
    assert tk.waiting.get("org10") == ("waiting_login", "chrome_starting") and tk.waiting.get("org11") == ("waiting_chrome", "chrome_full")
    assert host.launched[-1][-1] != "" and any(cp.key_for("org10") in a for a in host.launched[-1])


def test_selftest_passes_and_cleans_up(tmp_path):
    host = Host()
    state = {"closed": False}

    def ps():
        return "" if state["closed"] else host.ps()

    rc = cp.selftest("/opt/chrome", base=str(tmp_path), launch=lambda argv: host.launch(argv), ps=ps, version=host.version,
                     started_at=lambda _p: None, close=lambda _port: state.update(closed=True), sleep=lambda _s: None)
    assert rc == 0 and not os.listdir(tmp_path / "chrome")


def test_selftest_fails_when_not_proven(tmp_path):
    host = Host()
    rc = cp.selftest("/opt/chrome", base=str(tmp_path), launch=lambda argv: host.launch(argv, answer=False), ps=host.ps,
                     version=host.version, started_at=lambda _p: None, wait=1.0, sleep=lambda _s: None)
    assert rc == 1


# ------------------------------------------------------------------------------------------------- review round 1 (PR #255)


def test_ps_failure_keeps_the_map_and_starts_nothing(tmp_path):
    host, cfg = Host(), _cfg(tmp_path)
    prof = _running(cfg, host, "o")
    repo = Repo(work={"o": "t", "p": "t"})
    tk = _tick(cfg, repo, host, 1.0)
    port = tk.pm.port("o")
    assert port
    host.launched.clear()
    closed = []
    tk = cp.refresh(cfg, repo, [], launch=host.launch, now=lambda: 99999.0, ps=lambda: None, version=host.version,
                    started_at=lambda _p: None, supports=True, run_dir=str(tmp_path / "run"), close=lambda *a: closed.append(a))
    assert tk.pm.port("o") == port and host.launched == [] and closed == []
    assert os.path.exists(os.path.join(prof, "DevToolsActivePort"))  # a live Chrome's file is never removed on a failed ps


def test_slow_devtools_answer_keeps_a_proven_chrome(tmp_path):
    host, cfg = Host(), _cfg(tmp_path)
    _running(cfg, host, "o")
    repo = Repo(work={"o": "t"})
    port = _tick(cfg, repo, host, 1.0).pm.port("o")
    slow = lambda _p: (_ for _ in ()).throw(TimeoutError())  # noqa: E731
    tk = cp.refresh(cfg, repo, [], launch=host.launch, now=lambda: 1.0 + cp.ALIVE_EVERY, ps=host.ps, version=slow,
                    started_at=lambda _p: None, supports=True, run_dir=str(tmp_path / "run"))  # asked again: a slow answer
    assert tk.pm.port("o") == port and tk.pm.browsers[str(port)].startswith("/devtools/browser/")


def test_chrome_of_an_org_that_left_the_list_is_closed(tmp_path):
    host, cfg = Host(), _cfg(tmp_path)
    _running(cfg, host, "gone")  # e.g. the user pressed Stop: no row, no work
    closed = []
    for t in (0.0, 1300.0):
        _tick(cfg, Repo(), host, t, close=lambda *a: closed.append(a))
    assert len(closed) == 1


def test_short_idle_while_someone_waits(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKER_CHROME_MAX", "1")
    host, cfg = Host(), _cfg(tmp_path)
    _running(cfg, host, "idle")
    closed = []
    repo = Repo(work={"waiter": "t"})
    _tick(cfg, repo, host, 0.0, close=lambda *a: closed.append(a))
    _tick(cfg, repo, host, cp.WAIT_IDLE - 1, close=lambda *a: closed.append(a))
    assert closed == []
    _tick(cfg, repo, host, cp.WAIT_IDLE + 1, close=lambda *a: closed.append(a))
    assert len(closed) == 1


def test_a_held_org_gives_its_slot_to_a_waiting_org(tmp_path, monkeypatch):
    """Plan C (Rev 12): a re-login hold (cap, failures, kick wait) keeps the Chrome only while nobody waits. While another org
    waits, the held org's queued work does not keep it either: none of it can run, and closing types no login."""
    monkeypatch.setenv("WORKER_CHROME_MAX", "1")
    host, cfg = Host(), _cfg(tmp_path)
    _running(cfg, host, "held")
    closed = []
    held = lambda o: o == "held"  # noqa: E731
    alone = Repo(work={"held": "t0"})
    for t in (0.0, 5000.0):
        _tick(cfg, alone, host, t, rows=[{"org_id": "held"}], held=held, close=lambda *a: closed.append(a))
    assert closed == []  # nobody waits: the hold keeps it
    both = Repo(work={"held": "t0", "waiter": "t1"})
    _tick(cfg, both, host, 5001.0, rows=[{"org_id": "held"}], held=held, close=lambda *a: closed.append(a))
    _tick(cfg, both, host, 5001.0 + cp.WAIT_IDLE + 1, rows=[{"org_id": "held"}], held=held, close=lambda *a: closed.append(a))
    assert len(closed) == 1


def test_held_orgs_start_last(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKER_CHROME_MAX", "1")
    host, cfg = Host(), _cfg(tmp_path)
    tk = _tick(cfg, Repo(work={"held": "t0", "ok": "t9"}), host, 0.0, held=lambda o: o == "held")
    assert tk.waiting["ok"] == ("waiting_login", "chrome_starting") and tk.waiting["held"] == ("waiting_chrome", "chrome_full")


def test_a_closing_chrome_leaves_the_map_in_the_close_tick(tmp_path):
    """Risk 1: the org still has its session row; the map published at the close tick no longer hands its port out."""
    host, cfg = Host(), _cfg(tmp_path)
    _running(cfg, host, "o")
    rows = [{"org_id": "o"}]
    tk = _tick(cfg, Repo(), host, 0.0, rows=rows, close=lambda *a: None)
    assert tk.pm.port("o") is not None
    tk = _tick(cfg, Repo(), host, 1300.0, rows=rows, close=lambda *a: None)
    assert tk.pm.port("o") is None and cp.current().port("o") is None


def test_same_browser_before_a_login_is_typed():
    key = cp.key_for("o")
    cp.publish(cp.make_map({key: 51000, "main": 9322}, {"o": key}, {}, auto={key}, on=True, browsers={"51000": "/devtools/browser/B1"}))
    try:
        ans = lambda bid: (lambda _p: {"webSocketDebuggerUrl": f"ws://127.0.0.1:51000/devtools/browser/{bid}"})  # noqa: E731
        assert cp.same_browser(51000, version=ans("B1"))
        assert not cp.same_browser(51000, version=ans("B2"))
        assert not cp.same_browser(51000, version=lambda _p: (_ for _ in ()).throw(OSError("refused")))
        assert cp.same_browser(9322, version=ans("X"))  # static: no browser id, as today
        assert not cp.same_browser(52000, version=ans("B1"))  # a port in no map: fail closed, nothing typed
    finally:
        cp.reset()
    cp.publish(cp.make_map({}, {}, {}, auto=set(), on=True, browsers={}))
    try:  # switch on but no map yet (the first tick): the static Chrome's first login check is not held back
        assert cp.same_browser(9322, version=lambda _p: {})
    finally:
        cp.reset()


def test_old_scripts_put_a_running_chromes_org_on_chrome_scripts_old(tmp_path):
    host, cfg = Host(), _cfg(tmp_path)
    _running(cfg, host, "o")
    tk = _tick(cfg, Repo(work={"o": "t"}), host, 0.0, supports=False)
    assert tk.waiting["o"] == ("waiting_chrome", "chrome_scripts_old")


def test_chrome_of_another_state_folder_is_stopped_not_counted_for_ever(tmp_path, monkeypatch):
    """Plan review (Rev 8): an auto Chrome under an old WORKER_STATE counts toward the limit, so it is stopped like an unproven one
    (the host lock means no other worker uses it); never while a script of its account runs."""
    monkeypatch.setenv("WORKER_CHROME_MAX", "1")
    host, cfg = Host(), _cfg(tmp_path)
    other = os.path.join(str(tmp_path), "old-state", "chrome", cp.key_for("x"))
    host.start(other)
    pid = host.procs[other][0]
    kills = []
    for t in (0.0, cp.LAUNCH_LIMIT - 1):
        tk = _tick(cfg, Repo(work={"o": "t"}), host, t, kill=lambda *a: kills.append(a))
    assert kills == [] and tk.waiting["o"] == ("waiting_chrome", "chrome_full")
    _tick(cfg, Repo(work={"o": "t"}), host, cp.LAUNCH_LIMIT + 1, kill=lambda *a: kills.append(a))
    assert kills == [(pid, cp.signal.SIGTERM)]


def test_unproven_chrome_is_stopped_after_the_launch_limit(tmp_path):
    host, cfg = Host(), _cfg(tmp_path)
    prof = cp.profile_for(cfg.state_dir, cp.key_for("o"))
    host.procs[prof] = (6100, 52000, "bx")  # runs, but writes no DevToolsActivePort (an earlier worker's, wedged)
    kills = []
    for t in (0.0, cp.LAUNCH_LIMIT - 1, cp.LAUNCH_LIMIT + 1):
        tk = _tick(cfg, Repo(work={"o": "t"}), host, t, kill=lambda *a: kills.append(a))
    assert kills == [(6100, cp.signal.SIGTERM)] and tk.waiting["o"] == ("waiting_login", "chrome_starting")


def test_a_launch_that_raises_is_a_failed_start_and_others_go_on(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKER_CHROME_MAX", "3")
    host, cfg = Host(), _cfg(tmp_path)
    bad = cp.key_for("bad")

    def launch(argv):
        if any(a.endswith(bad) for a in argv):
            raise FileNotFoundError("chrome")
        return host.launch(argv)

    tk = _tick(cfg, Repo(work={"bad": "t1", "ok": "t2"}), host, 1.0, launch=launch)
    assert tk.waiting["bad"] == ("waiting_chrome", "chrome_start_failed") and tk.waiting["ok"] == ("waiting_login", "chrome_starting")
    assert cp.STATE.fails[bad] == 1


def test_a_close_that_does_not_end_the_chrome_is_killed(tmp_path):
    host, cfg = Host(), _cfg(tmp_path)
    prof = _running(cfg, host, "o")
    pid = host.procs[prof][0]
    kills = []
    _tick(cfg, Repo(), host, 0.0, close=lambda *a: None, kill=lambda *a: kills.append(a))
    _tick(cfg, Repo(), host, 1300.0, close=lambda *a: None, kill=lambda *a: kills.append(a))
    _tick(cfg, Repo(), host, 1300.0 + cp.CLOSE_WAIT + cp.KILL_AFTER, close=lambda *a: None, kill=lambda *a: kills.append(a))
    assert (pid, cp.signal.SIGKILL) in kills
    closes = []  # it survives the kill: a new idle time starts, never a close on every tick
    for t in (1300.0 + cp.CLOSE_WAIT + cp.KILL_AFTER + 1, 1300.0 + cp.CLOSE_WAIT + cp.KILL_AFTER + 2):
        _tick(cfg, Repo(), host, t, close=lambda *a: closes.append(a), kill=lambda *a: kills.append(a))
    assert closes == []


def test_idle_close_sequence_never_waits_inside_the_tick(tmp_path):
    """Plan C: Browser.close is only sent; SIGTERM after CLOSE_WAIT and SIGKILL after CLOSE_WAIT + KILL_AFTER, on later ticks."""
    host, cfg = Host(), _cfg(tmp_path)
    prof = _running(cfg, host, "o")
    pid = host.procs[prof][0]
    kills, sent = [], []
    run = lambda t: _tick(cfg, Repo(), host, t, close=lambda *a: sent.append(a), kill=lambda *a: kills.append(a))  # noqa: E731
    run(0.0)
    run(1300.0)
    assert len(sent) == 1 and kills == []
    run(1300.0 + cp.CLOSE_WAIT)
    assert kills == [(pid, cp.signal.SIGTERM)]
    run(1300.0 + cp.CLOSE_WAIT + 1)
    assert kills == [(pid, cp.signal.SIGTERM)]  # once
    run(1300.0 + cp.CLOSE_WAIT + cp.KILL_AFTER)
    assert kills[-1] == (pid, cp.signal.SIGKILL)


def test_unproven_chrome_is_never_stopped_under_a_live_script(tmp_path):
    host, cfg = Host(), _cfg(tmp_path)
    prof = cp.profile_for(cfg.state_dir, cp.key_for("o"))
    host.procs[prof] = (6100, 52000, "bx")  # runs, no DevToolsActivePort
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / "4242").write_text(f"{cp.key_for('o')} 4242")
    kills = []
    for t in (0.0, cp.LAUNCH_LIMIT + 1, 3 * cp.LAUNCH_LIMIT):
        _tick(cfg, Repo(work={"o": "t"}), host, t, run_dir=str(run_dir), alive=lambda _p: True,
              cmdline=lambda _p: "python3 tools/batch/phase_b.py", kill=lambda *a: kills.append(a))
    assert kills == []


def test_an_org_in_start_backoff_holds_no_slot(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKER_CHROME_MAX", "1")
    host, cfg = Host(), _cfg(tmp_path)
    repo = Repo(work={"bad": "t1", "good": "t2"})
    _tick(cfg, repo, host, 0.0, launch=lambda argv: host.launch(argv, answer=False))  # "bad" (oldest work) starts, never answers
    tk = _tick(cfg, repo, host, cp.LAUNCH_LIMIT + 1)
    assert tk.waiting["bad"] == ("waiting_chrome", "chrome_start_failed")
    assert tk.waiting["good"] == ("waiting_login", "chrome_starting")  # the slot went to the next org


def test_refused_start_configs(monkeypatch):
    from types import SimpleNamespace

    from autopilot_worker.__main__ import refuse_auto_start

    monkeypatch.setenv("WORKER_CHROME_AUTO", "on")
    repo = SimpleNamespace(orgs_on_ports=lambda ports: [])
    with pytest.raises(SystemExit, match="same port"):
        refuse_auto_start(SimpleNamespace(accounts={"a": 9322, "b": 9322}, org_accounts={}, slots=2), repo)
    with pytest.raises(SystemExit, match="auto form"):
        refuse_auto_start(SimpleNamespace(accounts={"a" + "0" * 32: 9322}, org_accounts={}, slots=2), repo)
    with pytest.raises(SystemExit, match="WORKER_SLOTS"):
        refuse_auto_start(SimpleNamespace(accounts={"main": 9322}, org_accounts={"owner": "main"}, slots=1), repo)
    refuse_auto_start(SimpleNamespace(accounts={"main": 9322}, org_accounts={"owner": "main"}, slots=2), repo)


def test_old_scripts_hand_out_no_auto_chrome(tmp_path):
    """Plan B/D: with an mrm.py that lacks AUTO_ACCOUNTS = 1, a Chrome that already runs (e.g. kept over a restart) is not handed
    out either: an old mrm.py would send the auto account to TC0607's session file."""
    host, cfg = Host(), _cfg(tmp_path)
    _running(cfg, host, "o")
    tk = _tick(cfg, Repo(work={"o": "t"}), host, 0.0, supports=False)
    assert tk.pm.port("o") is None and cp.current().port("o") is None
    tk = _tick(cfg, Repo(work={"o": "t"}), host, 1.0, supports=True)
    assert tk.pm.port("o") is not None


def test_a_chrome_that_ignores_sigterm_is_killed_and_counts_as_a_failed_start(tmp_path):
    host, cfg = Host(), _cfg(tmp_path)
    prof = cp.profile_for(cfg.state_dir, cp.key_for("o"))
    host.procs[prof] = (6100, 52000, "bx")  # wedged: no DevToolsActivePort, and SIGTERM does nothing
    kills = []
    for t in (0.0, cp.LAUNCH_LIMIT + 1, cp.LAUNCH_LIMIT + 2, cp.LAUNCH_LIMIT + 1 + cp.KILL_AFTER):
        _tick(cfg, Repo(work={"o": "t"}), host, t, kill=lambda *a: kills.append(a))
    assert kills == [(6100, cp.signal.SIGTERM), (6100, cp.signal.SIGKILL)]
    assert cp.STATE.fails.get(cp.key_for("o")) == 1


def test_a_held_org_with_a_running_step_keeps_its_chrome(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKER_CHROME_MAX", "1")
    host, cfg = Host(), _cfg(tmp_path)
    _running(cfg, host, "held")
    closed = []
    both = Repo(work={"held": "t0", "waiter": "t1"})
    for t in (0.0, 1.0, cp.WAIT_IDLE + 2, 5 * cp.WAIT_IDLE):
        _tick(cfg, both, host, t, rows=[{"org_id": "held"}], held=lambda o: o == "held", stepping=lambda o: o == "held",
              close=lambda *a: closed.append(a))
    assert closed == []  # e.g. its planner runs between two scripts


def test_a_held_waiter_does_not_shorten_others_idle_time(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKER_CHROME_MAX", "1")
    host, cfg = Host(), _cfg(tmp_path)
    _running(cfg, host, "idle")
    closed = []
    repo = Repo(work={"heldwaiter": "t1"})
    for t in (0.0, 1.0, cp.WAIT_IDLE + 2):
        _tick(cfg, repo, host, t, rows=[{"org_id": "idle"}], held=lambda o: o == "heldwaiter", close=lambda *a: closed.append(a))
    assert closed == []  # the 20-minute idle time still applies


def test_idle_close_connects_by_the_proven_browser_id(tmp_path, monkeypatch):
    """Plan C: the idle close is sent to the proven browser id, so a Chrome that took over the port is never the one closed."""
    host, cfg = Host(), _cfg(tmp_path)
    prof = _running(cfg, host, "o")
    sent = []
    monkeypatch.setattr(cp, "send_close", lambda p, i, b=None: sent.append((p, i, b)))
    _tick(cfg, Repo(), host, 0.0, close=None, kill=lambda *a: None)
    _tick(cfg, Repo(), host, 1300.0, close=None, kill=lambda *a: None)
    pid, port, bid = host.procs[prof]
    assert len(sent) == 1 and sent[0][0] == port and sent[0][2] and bid in sent[0][2]

    import sys
    import types

    urls = []

    class _B:
        def new_browser_cdp_session(self):
            return types.SimpleNamespace(send=lambda _m: None)

    class _PW:
        def __enter__(self):
            return types.SimpleNamespace(chromium=types.SimpleNamespace(connect_over_cdp=lambda u, timeout: urls.append(u) or _B()))

        def __exit__(self, *a):
            return False

    fake = types.ModuleType("playwright.sync_api")
    fake.sync_playwright = _PW
    monkeypatch.setitem(sys.modules, "playwright.sync_api", fake)
    cp._cdp_close(port, wait=False, browser=sent[0][2])
    cp._cdp_close(port, wait=False)
    assert urls == [f"ws://127.0.0.1:{port}{sent[0][2]}", f"http://127.0.0.1:{port}"]


def test_cleanup_keeps_the_folder_of_an_org_with_work_by_itself(tmp_path):
    """Plan B clean-up: an org with work keeps its folder from the work rule alone (no launch, no Chrome, no hold covers it here).
    Control: the same folder without work is deleted."""
    cfg = _cfg(tmp_path)
    work = _folder(cfg, "work", 40)
    repo = Repo(creds=["x"], last={})
    assert cp.STATE.launched_at == {}
    cp._cleanup(cfg, repo, {}, {"work": "t"}, set(), lambda _o: False)
    assert os.path.isdir(work)
    cp._cleanup(cfg, repo, {}, {}, set(), lambda _o: False)
    assert not os.path.isdir(work)


def test_slow_ps_counts_as_failed(monkeypatch):
    """Plan A: `ps` gets 10 s; one that does not answer in time is a failed `ps` (None), like one that cannot run."""
    seen = {}

    def slow(argv, **kw):
        seen.update(kw)
        raise cp.subprocess.TimeoutExpired(argv, kw.get("timeout"))

    monkeypatch.setattr(cp.subprocess, "run", slow)
    assert cp._ps() is None and seen.get("timeout") == 10


def test_a_proven_chrome_that_stops_answering_is_stopped_and_counts_as_a_failed_start(tmp_path, monkeypatch):
    """Plan C: a proven Chrome is asked again every ALIVE_EVERY. Silence keeps it in the map; once it has been silent for
    DEAD_AFTER and nothing of its org uses it (no live script, no running step), the close sequence stops it at once and it is a
    failed start of its org. Queued work does not keep a silent Chrome."""
    host, cfg = Host(), _cfg(tmp_path)
    prof = _running(cfg, host, "o")
    pid = host.procs[prof][0]
    repo = Repo(work={"o": "t"})
    assert _tick(cfg, repo, host, 0.0).pm.port("o")
    monkeypatch.setattr(host, "version", lambda _p: (_ for _ in ()).throw(TimeoutError()))  # wedged: the process runs, no answer
    kills = []
    k = lambda *a: kills.append(a)  # noqa: E731
    for t in (60.0, 120.0, 180.0, 239.0):
        assert _tick(cfg, repo, host, t, kill=k).pm.port("o")  # slow for a while: kept
    # silent since 60 s: at 240 s it is DEAD_AFTER, but a step of its org runs: kept, nothing sent
    assert _tick(cfg, repo, host, 240.0, kill=k, stepping=lambda o: o == "o").pm.port("o") and kills == []
    tk = _tick(cfg, repo, host, 241.0, kill=k)  # the step ended: stopped now
    assert tk.pm.port("o") is None and kills == [(pid, cp.signal.SIGTERM)] and cp.STATE.fails[cp.key_for("o")] == 1
    _tick(cfg, repo, host, 241.0 + cp.KILL_AFTER, kill=k)
    assert kills[-1] == (pid, cp.signal.SIGKILL)


def test_a_silent_chrome_is_never_stopped_under_a_live_script(tmp_path, monkeypatch):
    host, cfg = Host(), _cfg(tmp_path)
    prof = _running(cfg, host, "o")
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / "4242").write_text(f"{cp.key_for('o')} 4242")
    _tick(cfg, Repo(work={"o": "t"}), host, 0.0)
    monkeypatch.setattr(host, "version", lambda _p: (_ for _ in ()).throw(TimeoutError()))
    kills = []
    for t in (60.0, 120.0, 180.0, 240.0, 600.0):
        tk = _tick(cfg, Repo(work={"o": "t"}), host, t, run_dir=str(run_dir), alive=lambda _p: True,
                   cmdline=lambda _p: "python3 tools/batch/phase_b.py", kill=lambda *a: kills.append(a))
        assert tk.pm.port("o")
    assert kills == [] and prof in cp.STATE.proof


def test_a_proven_chrome_whose_port_answers_with_another_browser_loses_its_proof(tmp_path, monkeypatch):
    host, cfg = Host(), _cfg(tmp_path)
    prof = _running(cfg, host, "o")
    repo = Repo(work={"o": "t"})
    port = _tick(cfg, repo, host, 0.0).pm.port("o")
    monkeypatch.setattr(host, "version", lambda p: {"webSocketDebuggerUrl": f"ws://127.0.0.1:{p}/devtools/browser/OTHER"})
    assert _tick(cfg, repo, host, 1.0).pm.port("o") == port  # not asked again before ALIVE_EVERY
    assert _tick(cfg, repo, host, cp.ALIVE_EVERY + 1).pm.port("o") is None and prof not in cp.STATE.proof


def test_a_chrome_sent_sigterm_is_not_handed_out_even_if_it_proves_itself(tmp_path):
    host, cfg = Host(), _cfg(tmp_path)
    prof = _running(cfg, host, "o")
    assert _tick(cfg, Repo(work={"o": "t"}), host, 0.0).pm.port("o")
    cp.STATE.stopping[prof] = (host.procs[prof][0], 1.0)
    assert _tick(cfg, Repo(work={"o": "t"}), host, 2.0, kill=lambda *a: None).pm.port("o") is None


def test_a_chrome_sent_sigterm_that_answers_later_is_still_killed(tmp_path):
    """Plan C: a Chrome stopped as unproven that proves itself later is never handed out, and still gets SIGKILL after
    KILL_AFTER; its org then starts again after the backoff (no slot held for ever)."""
    host, cfg = Host(), _cfg(tmp_path)
    repo = Repo(work={"o": "t"})
    _tick(cfg, repo, host, 0.0, launch=lambda argv: host.launch(argv, answer=False))
    prof = cp.profile_for(cfg.state_dir, cp.key_for("o"))
    host.start(prof, write=False)
    pid = host.procs[prof][0]
    kills = []
    k = lambda *a: kills.append(a)  # noqa: E731
    _tick(cfg, repo, host, cp.LAUNCH_LIMIT + 1, kill=k)
    assert (pid, cp.signal.SIGTERM) in kills
    host.start(prof)  # it writes its file and answers now, with the same process
    host.procs[prof] = (pid,) + host.procs[prof][1:]
    assert _tick(cfg, repo, host, cp.LAUNCH_LIMIT + 5, kill=k).pm.port("o") is None and prof in cp.STATE.proof  # proven, never handed out
    _tick(cfg, repo, host, cp.LAUNCH_LIMIT + 1 + cp.KILL_AFTER, kill=k)
    assert kills[-1] == (pid, cp.signal.SIGKILL)


def test_someone_waits_ignores_orgs_that_cannot_use_a_freed_chrome(tmp_path, monkeypatch):
    """Plan C: an org in start backoff does not shorten another org's idle time to WAIT_IDLE."""
    monkeypatch.setenv("WORKER_CHROME_MAX", "1")
    host, cfg = Host(), _cfg(tmp_path)
    _running(cfg, host, "idle")
    closed = []
    repo = Repo(work={"waiter": "t"})
    _tick(cfg, repo, host, 0.0, close=lambda *a: closed.append(a))
    cp.STATE.retry_at[cp.key_for("waiter")] = 10_000.0  # the waiter's own start failed: it waits out its backoff
    _tick(cfg, repo, host, cp.WAIT_IDLE + 1, close=lambda *a: closed.append(a))
    assert closed == []
    cp.STATE.retry_at.clear()  # backoff over, but a live script of the waiter's own key holds its start
    run_dir = tmp_path / "run2"
    run_dir.mkdir()
    (run_dir / "4242").write_text(f"{cp.key_for('waiter')} 4242")
    _tick(cfg, repo, host, cp.WAIT_IDLE + 2, close=lambda *a: closed.append(a), run_dir=str(run_dir), alive=lambda _p: True,
          cmdline=lambda _p: "python3 tools/batch/phase_a.py")
    assert closed == []
    _tick(cfg, repo, host, cp.WAIT_IDLE + 3, close=lambda *a: closed.append(a))  # control: a waiter that can use it
    assert len(closed) == 1


def test_a_sigkill_survivor_is_not_a_second_failed_start(tmp_path):
    host, cfg = Host(), _cfg(tmp_path)
    repo = Repo(work={"o": "t"})
    _tick(cfg, repo, host, 0.0, launch=lambda argv: host.launch(argv, answer=False))
    prof = cp.profile_for(cfg.state_dir, cp.key_for("o"))
    host.start(prof, write=False)
    kills = []
    k = lambda *a: kills.append(a)  # noqa: E731
    t = cp.LAUNCH_LIMIT + 1
    _tick(cfg, repo, host, t, kill=k)
    assert cp.STATE.fails[cp.key_for("o")] == 1
    t += cp.KILL_AFTER
    _tick(cfg, repo, host, t, kill=k)
    assert kills[-1][1] == cp.signal.SIGKILL
    for dt in (1, cp.LAUNCH_LIMIT + 2):  # it survives: stopped again, but counted once
        _tick(cfg, repo, host, t + dt, kill=k)
    assert kills[-1][1] == cp.signal.SIGTERM and cp.STATE.fails[cp.key_for("o")] == 1


def test_a_start_that_timed_out_under_a_live_script_is_counted_once(tmp_path):
    """A start past LAUNCH_LIMIT counts as failed once; when its script ends and the unproven rule stops it, nothing more."""
    host, cfg = Host(), _cfg(tmp_path)
    repo = Repo(work={"o": "t"})
    _tick(cfg, repo, host, 0.0, launch=lambda argv: host.launch(argv, answer=False))
    prof = cp.profile_for(cfg.state_dir, cp.key_for("o"))
    host.start(prof, write=False)
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / "4242").write_text(f"{cp.key_for('o')} 4242")
    kills = []
    k = lambda *a: kills.append(a)  # noqa: E731
    live = dict(run_dir=str(run_dir), alive=lambda _p: True, cmdline=lambda _p: "python3 tools/batch/phase_b.py", kill=k)
    _tick(cfg, repo, host, cp.LAUNCH_LIMIT + 1, **live)
    assert cp.STATE.fails[cp.key_for("o")] == 1 and kills == []  # counted, not stopped under the script
    (run_dir / "4242").unlink()
    t = cp.LAUNCH_LIMIT + 2
    for dt in (0, cp.LAUNCH_LIMIT + 1, 2 * cp.LAUNCH_LIMIT + 2):
        _tick(cfg, repo, host, t + dt, run_dir=str(run_dir), kill=k)
    assert kills and kills[0][1] == cp.signal.SIGTERM
    assert cp.STATE.fails[cp.key_for("o")] == 1  # stopping it later counts nothing more


def test_an_org_whose_old_chrome_still_runs_waits_at_chrome_starting_and_is_no_waiter(tmp_path, monkeypatch):
    """Plan B/E: one profile per org. While its previous Chrome still runs or closes, no Chrome starts for it; `chrome_starting`
    comes before the limit (`chrome_full`) and after old scripts (E's order), and it does not count as a waiting org for C."""
    monkeypatch.setenv("WORKER_CHROME_MAX", "1")
    host, cfg = Host(), _cfg(tmp_path)
    prof = cp.profile_for(cfg.state_dir, cp.key_for("o"))
    host.procs[prof] = (6100, 52000, "bx")  # still running, not (or no longer) proven
    tk = _tick(cfg, Repo(work={"o": "t"}), host, 1.0)
    assert tk.waiting["o"] == ("waiting_login", "chrome_starting") and host.launched == []
    assert "o" not in cp.STATE.wait_since
    tk = _tick(cfg, Repo(work={"o": "t"}), host, 2.0, supports=False)
    assert tk.waiting["o"] == ("waiting_chrome", "chrome_scripts_old")


def test_a_ps_that_fails_part_way_counts_as_failed(monkeypatch):
    """Plan A: a ps with an error exit may print a partial list, which would make a running Chrome look gone."""
    monkeypatch.setattr(cp.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=1, stdout="1 /sbin/launchd\n"))
    assert cp._ps() is None
    monkeypatch.setattr(cp.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=0, stdout="1 /sbin/launchd\n"))
    assert cp._ps() == "1 /sbin/launchd\n"


def test_a_read_that_keeps_failing_is_logged_and_mailed_once(tmp_path, monkeypatch):
    """Plan A: a failed `ps` or work query decides nothing; one that keeps failing is noted and mailed to the host address once."""
    host, cfg = Host(), _cfg(tmp_path)
    notes, mails = [], []
    monkeypatch.setattr(cp, "_note", notes.append)
    repo = Repo(work={"o": "t"})
    repo.fail = True
    for t in (0.0, 100.0, cp.BLIND_MAIL_AFTER + 1, cp.BLIND_MAIL_AFTER + 50):
        _tick(cfg, repo, host, t, mail=lambda org, kind="start": mails.append(kind))
    assert mails == ["blind"] and sum("work read failed" in n for n in notes) == 1
    repo.fail = False
    _tick(cfg, repo, host, cp.BLIND_MAIL_AFTER + 60, mail=lambda org, kind="start": mails.append(kind))
    assert any("works again" in n for n in notes) and "work" not in cp.STATE.blind_since
