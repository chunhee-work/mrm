import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _own_lock_dir(tmp_path, monkeypatch):
    """The per-Chrome lock files of a test go to its own folder, never the machine's temp folder (a test run on the worker machine
    must not hold or leave the live worker's lock file, egm r12)."""
    from autopilot_worker import mac_phase, mac_plan

    own = tmp_path / "_worker_locks"
    own.mkdir(exist_ok=True)
    monkeypatch.setenv("WORKER_LOCK_DIR", str(own))
    # the same for the script lock in ~/mrm-bot/state: a script "running" in another test process skipped this test's rules pull.
    # A test with an MRM_BOT of its own keeps its state in there.
    real, home = mac_phase._state, mac_plan.MRM_BOT
    monkeypatch.setattr(mac_phase, "_state", lambda *parts: real(*parts) if mac_plan.MRM_BOT != home else str(own.joinpath(*parts)))


@pytest.fixture(autouse=True)
def _fresh_login_seen():
    """The "a step met the login form" mark is per job (loop.tick resets it): every test starts without it. The slots module state
    (#150) is reset too, so a test that fails half way never leaks it into the next one (egm r11)."""
    from autopilot_worker import __main__ as main_mod
    from autopilot_worker import case_guard, login_seen, loop, pool, progress, relogin

    def _slots_state():
        loop._busy_since.clear()
        loop._verify_wait.clear()
        loop.RELOGIN_OK.clear()
        main_mod.STEP_TABS.clear()
        main_mod._step_tabs_dir[0] = ""
        case_guard._MINE.st.update(on=False, ids=frozenset(), job="", bad=False)
        case_guard.FUSE.clear()
        loop.SESSION_HOLDER.clear()
        loop._holder_file[0] = ""
        loop._holder_warned[0] = 0.0
        case_guard._ON_USE[0] = None
        main_mod._job_tabs.pages = []
        pool._CURRENT.job = None
        loop._launched.clear()
        progress.clear()
        from autopilot_worker import agent as _agent
        _agent.BILLING_SEEN[0] = 0.0
        from autopilot_worker import rules as _rules
        _rules.PULL_STATE.update(ok_at=0.0, fails=0, loaded=False)
        from autopilot_worker import alerts as _alerts
        _alerts.NO_CHROME.clear()
        _alerts.LOST_OFTEN.clear()
        _alerts.CHROME_OK.clear()  # review r18: filled by verify_once, read by alerts.check
        _alerts._unsaved[0] = None
        main_mod._mail_said[0] = None
        loop._shared_since.clear()  # review r21
        loop._shared_last.clear()
        loop._held_for.clear()

    _slots_state()
    login_seen.reset()
    relogin.reset()
    loop.FORCE_RELOGIN.clear()
    loop.NO_LOGIN.clear()
    loop.ORG_PUTBACKS.clear()
    loop._noted.clear()
    yield
    login_seen.reset()
    loop.FORCE_RELOGIN.clear()
    loop.NO_LOGIN.clear()
    loop.ORG_PUTBACKS.clear()
    loop._noted.clear()
    relogin.reset()
    _slots_state()


@pytest.fixture(autouse=True)
def _no_alert_thread(monkeypatch):
    """loop.tick's housekeeping starts the minute alert thread; in tests it would keep running with the first test's cfg and repo
    and could mark mails sent in a later test's alert file (egm r14). Tests call alerts.check() themselves."""
    from autopilot_worker import alerts

    monkeypatch.setattr(alerts, "ensure_thread", lambda *a, **k: None)


@pytest.fixture(autouse=True)
def _catalogue_written(monkeypatch, request):
    """Phase A's fresh-catalogue check (egm-mac r20) reads the host's s2 folder; tests of other things see it as written.
    Tests marked `real_catalogue` keep the real check."""
    if request.node.get_closest_marker("real_catalogue"):
        return
    from autopilot_worker import mac_phase

    monkeypatch.setattr(mac_phase, "_fresh_catalogue", lambda batch, plate: True)


def pytest_configure(config):
    config.addinivalue_line("markers", "real_catalogue: keep Phase A's real fresh-catalogue check")
