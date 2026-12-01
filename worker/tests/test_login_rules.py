"""Owner 2026-11-30 login rules (brief step 6): log in only when a job needs Merimen; a logout soon after our own login means
someone else uses the account: no login for 30 min, one mail."""
from types import SimpleNamespace

import pytest

from autopilot_worker import loop


@pytest.fixture(autouse=True)
def _kick_hold_on(monkeypatch, request):
    """The push-out hold is off since owner 2026-12-01; the tests below pin how it works when WORKER_KICK_HOLD=on brings it back."""
    if not request.node.name.startswith("test_no_hold"):
        monkeypatch.setenv("WORKER_KICK_HOLD", "on")


def test_no_hold_after_a_logout_soon_after_our_login(monkeypatch):
    """Owner 2026-12-01: one Merimen account can be logged in at several places, so a quick logout is no push-out: log in again
    at once, no mail, and an old hold left on file is ignored."""
    monkeypatch.delenv("WORKER_KICK_HOLD", raising=False)
    t = [10_000.0]
    mails = []
    cfg = SimpleNamespace(mailer=lambda to, subj, html: mails.append(subj))
    loop._kick_loaded[0] = True
    loop.RELOGIN_OK["o1"] = t[0] - 5 * 60
    loop.KICKED_UNTIL["o1"] = t[0] + 20 * 60
    assert loop._relogin_wanted(cfg, _Repo({"o1"}), [("o1", 9222)], lambda: t[0]) == [("o1", 9222)]
    assert mails == []
    assert loop._relogin_wanted(cfg, _Repo(set()), [("o1", 9222)], lambda: t[0]) == []  # still only when a job needs Merimen


class _Repo:
    def __init__(self, need):
        self.need = need

    def merimen_work_orgs(self):
        if isinstance(self.need, Exception):
            raise self.need
        return self.need

    def owner_email(self, org):
        return "owner@example.invalid"


def test_no_job_no_login():
    t = [1000.0]
    got = loop._relogin_wanted(SimpleNamespace(), _Repo({"o2"}), [("o1", 9222), ("o2", 9223)], lambda: t[0])
    assert got == [("o2", 9223)]


def test_db_error_leaves_it_to_the_booking():
    t = [1000.0]
    assert loop._relogin_wanted(SimpleNamespace(), _Repo(RuntimeError("down")), [("o1", 9222)], lambda: t[0]) == [("o1", 9222)]


def test_kicked_soon_after_our_login_waits_30_min_and_mails_once():
    t = [10_000.0]
    mails = []
    cfg = SimpleNamespace(mailer=lambda to, subj, html: mails.append(subj))
    repo = _Repo({"o1"})
    loop.RELOGIN_OK["o1"] = t[0] - 5 * 60   # our login worked 5 min ago, now logged out again
    assert loop._relogin_wanted(cfg, repo, [("o1", 9222)], lambda: t[0]) == []
    assert len(mails) == 1 and "30" in mails[0]
    t[0] += 29 * 60
    assert loop._relogin_wanted(cfg, repo, [("o1", 9222)], lambda: t[0]) == [] and len(mails) == 1
    t[0] += 2 * 60   # the 30 min are over: one login may go
    assert loop._relogin_wanted(cfg, repo, [("o1", 9222)], lambda: t[0]) == [("o1", 9222)]
    loop.RELOGIN_OK["o1"] = t[0]  # it worked, and 5 min later the owner pushes us out again
    t[0] += 5 * 60
    assert loop._relogin_wanted(cfg, repo, [("o1", 9222)], lambda: t[0]) == [] and len(mails) == 1  # no second mail
    assert loop.KICKED_UNTIL["o1"] - t[0] == 60 * 60  # the hold doubled
    t[0] += 61 * 60
    assert loop._relogin_wanted(cfg, repo, [("o1", 9222)], lambda: t[0]) == [("o1", 9222)]
    loop.RELOGIN_OK["o1"] = t[0] - 45 * 60  # a login that lasted: the run of kicks is over
    loop._relogin_wanted(cfg, repo, [("o1", 9222)], lambda: t[0])
    assert "o1" not in loop.KICK_COUNT


def test_a_logout_long_after_our_login_is_an_idle_drop():
    t = [10_000.0]
    loop.RELOGIN_OK["o1"] = t[0] - 45 * 60
    assert loop._relogin_wanted(SimpleNamespace(), _Repo({"o1"}), [("o1", 9222)], lambda: t[0]) == [("o1", 9222)]


def test_stuck_job_mails_once_and_billing_once_a_day():
    from autopilot_worker import agent, alerts

    mails = []

    from autopilot_worker import progress

    class R(_Repo):
        def owner_email(self, org):
            return "o@x"
    progress.start(7, org_id="o1", plate="ABC1", step="phase_a", clock=lambda: 0.0)
    cfg = SimpleNamespace(mailer=lambda to, subj, html: mails.append(subj))
    r = R({"o1"})
    progress.tick(7)  # a script line: alive
    assert alerts.check(cfg, r, now=lambda: 1e6) == []
    progress._JOBS[7]["last"] -= 16 * 60  # then nothing for 16 minutes
    assert alerts.check(cfg, r, now=lambda: 1e6) == ["stuck:7"]
    assert alerts.check(cfg, r, now=lambda: 1e6) == []
    agent.BILLING_SEEN[0] = 1e6
    try:
        assert alerts.check(cfg, r, now=lambda: 1e6 + 1) == ["billing"]
        assert alerts.check(cfg, r, now=lambda: 1e6 + 3600) == []
        assert alerts.check(cfg, r, now=lambda: 1e6 + 90000) == []  # no new failure since the mail: no daily repeat
        agent.BILLING_SEEN[0] = 1e6 + 80000  # failed again
        assert alerts.check(cfg, r, now=lambda: 1e6 + 90000) == ["billing"]
    finally:
        agent.BILLING_SEEN[0] = 0.0
    assert len(mails) == 3 and "ABC1" in mails[0]
    assert alerts.check(cfg, r, now=lambda: 1e6 + 90001) == []  # a restart reads what was sent from the state file
    fail = SimpleNamespace(mailer=lambda to, subj, html: (_ for _ in ()).throw(OSError("mail down")))
    import time as _time

    # quiet for 16 min by the same clock the alert reads (a fresh CI machine's monotonic clock can be under 15 min)
    progress.start(8, org_id="o1", plate="XYZ9", step="phase_b", clock=lambda: _time.monotonic() - 16 * 60)
    assert alerts.check(fail, r) == [] and alerts.check(cfg, r) == ["stuck:8"]  # not delivered = not marked: the next pass tries again
    progress.clear()


def test_alerts_go_to_the_fixed_address_and_wait_when_nobody_to_tell(monkeypatch):
    from autopilot_worker import agent, alerts

    mails = []
    cfg = SimpleNamespace(mailer=lambda to, subj, html: mails.append(to))
    agent.BILLING_SEEN[0] = 1e6
    try:
        monkeypatch.delenv("WORKER_ALERT_EMAIL", raising=False)
        assert alerts.check(cfg, _Repo(set()), now=lambda: 1e6) == []  # no org with Merimen work, no fixed address: try later
        monkeypatch.setenv("WORKER_ALERT_EMAIL", "owner@example.com")
        assert alerts.check(cfg, _Repo(set()), now=lambda: 1e6 + 5) == ["billing"] and mails == ["owner@example.com"]
    finally:
        agent.BILLING_SEEN[0] = 0.0


def test_a_stuck_mail_goes_to_its_own_org_even_with_the_fixed_address(monkeypatch):
    """egm r6: the stuck mail names a plate, so it never leaves the job's org; only host-wide mails use WORKER_ALERT_EMAIL."""
    from autopilot_worker import alerts

    monkeypatch.setenv("WORKER_ALERT_EMAIL", "ops@example.com")
    r = _Repo({"o1"})
    to = alerts._owner_to(r, "o2")
    assert callable(to) and to() == "owner@example.invalid" and alerts._owner_to(r) == "ops@example.com"
    monkeypatch.delenv("WORKER_ALERT_EMAIL")
    assert callable(alerts._owner_to(r))  # no fixed address: the first org with work


def test_agent_retries_overload_but_not_billing():
    import json as _j

    from autopilot_worker import agent

    class P:
        def __init__(self, code, out):
            self.returncode, self.stdout, self.stderr = code, out, ""
    seq = [P(1, "API Error: 529 overloaded"), P(1, "API Error: 529 overloaded"), P(0, _j.dumps({"result": "done"}))]
    waits = []
    r = agent.run("x", tools="Read", runner=lambda *a, **k: seq.pop(0), sleep=waits.append)
    assert r.code == 0 and r.text == "done" and waits == [30, 90]
    agent.BILLING_SEEN[0] = 0.0
    r = agent.run("x", tools="Read", runner=lambda *a, **k: P(1, "Credit balance is too low"), sleep=waits.append)
    assert r.code == 1 and agent.BILLING_SEEN[0] > 0 and waits == [30, 90]
    agent.BILLING_SEEN[0] = 0.0


def test_a_kick_hold_survives_a_restart():
    t = [5_000.0]
    loop.RELOGIN_OK["o1"] = t[0] - 60
    assert loop._relogin_wanted(SimpleNamespace(), _Repo({"o1"}), [("o1", 9222)], lambda: t[0]) == []
    loop.KICKED_UNTIL.clear()
    loop.RELOGIN_OK.clear()
    loop._kick_loaded[0] = False  # a new process
    t[0] = 100.0  # its own clock starts again
    assert loop._relogin_wanted(SimpleNamespace(), _Repo({"o1"}), [("o1", 9222)], lambda: t[0]) == []
    assert 100.0 + 29 * 60 < loop.KICKED_UNTIL["o1"] <= 100.0 + 30 * 60


def test_three_failed_pulls_mail_once_until_a_pull_works(monkeypatch):
    from autopilot_worker import alerts, rules

    mails = []
    cfg = SimpleNamespace(mailer=lambda to, subj, html: mails.append(subj))
    monkeypatch.setenv("WORKER_ALERT_EMAIL", "owner@example.com")
    rules.PULL_STATE["fails"] = 2
    assert alerts.check(cfg, _Repo(set())) == []
    rules.PULL_STATE["fails"] = 3
    assert alerts.check(cfg, _Repo(set())) == ["pull"]
    rules.PULL_STATE["fails"] = 4
    assert alerts.check(cfg, _Repo(set())) == []
    rules._mark(True)
    assert alerts.check(cfg, _Repo(set())) == ["pull_ok"] and len(mails) == 1


def test_checks_job_needs_no_login_in_mac_mode(monkeypatch):
    from autopilot_worker import pipeline

    def go():
        return pipeline.handle_job({"step": "checks"}, {}, [], gate="ready", session="logged_out", photo_worker=False, writes=True,
                                   namer=None, driver=None)
    monkeypatch.setenv("WORKER_MAC_SCRIPTS", "on")
    assert go().job_state == "done"
    monkeypatch.setenv("WORKER_MAC_SCRIPTS", "off")
    assert go().job_state == "requeue"


def test_owner_busy_switch_stops_every_login():
    """Owner 2026-11-30 "加开关": while "I am using Merimen" is on, no re-login (and no kick mail: it is not a kick)."""
    mails = []

    class R(_Repo):
        def __init__(self, need, busy):
            super().__init__(need)
            self.busy = busy

        def owner_busy_orgs(self):
            if isinstance(self.busy, Exception):
                raise self.busy
            return self.busy
    cfg = SimpleNamespace(mailer=lambda to, subj, html: mails.append(subj))
    t = [10_000.0]
    loop.RELOGIN_OK["o1"] = t[0] - 60  # our own login a minute ago, and the owner just logged in
    assert loop._relogin_wanted(cfg, R({"o1", "o2"}, {"o1"}), [("o1", 9222), ("o2", 9223)], lambda: t[0]) == [("o2", 9223)]
    assert mails == [] and "o1" not in loop.KICKED_UNTIL
    assert loop._relogin_wanted(cfg, R({"o1", "o2"}, RuntimeError("down")), [("o2", 9223)], lambda: t[0]) == []  # not known: none
    loop.RELOGIN_OK.clear()
    assert loop._relogin_wanted(cfg, R({"o1"}, set()), [("o1", 9222)], lambda: t[0]) == [("o1", 9222)]  # turned off: logs in again


def test_owner_busy_read_before_the_migration_is_nobody():
    from autopilot_worker.store import PgRepo

    class DB:
        def execute(self, *a, **k):
            raise RuntimeError('column "owner_busy_until" does not exist (42703)')
    repo = PgRepo.__new__(PgRepo)
    repo.db = DB()
    assert repo.owner_busy_orgs() == set()


def test_a_push_out_with_no_job_waiting_still_holds_and_the_last_login_survives_a_restart():
    """egm r3: the push-out check runs before the job check, and our last working login is kept in the hold file."""
    t = [10_000.0]
    mails = []
    cfg = SimpleNamespace(mailer=lambda to, subj, html: mails.append(subj))
    loop.RELOGIN_OK["o1"] = t[0] - 60
    loop._kick_loaded[0] = True
    loop._kick_save(t[0])
    loop.RELOGIN_OK.clear()
    loop._kick_loaded[0] = False  # a new process: the login of a minute ago is read back
    assert loop._relogin_wanted(cfg, _Repo(set()), [("o1", 9222)], lambda: t[0]) == []  # no job, but the push-out is seen
    assert loop.KICKED_UNTIL["o1"] > t[0] and len(mails) == 1


def test_the_save_time_check_waits_out_a_push_out_hold():
    from autopilot_worker.config import Config

    seen = []

    class R:
        def claim_verify(self, skip=()):
            seen.append(tuple(skip))
            return None
    loop._kick_loaded[0] = True
    loop.KICKED_UNTIL["o1"] = 1e9
    loop.verify_once(Config.from_env({"MERIMEN_LOGIN": "on"}), R(), None, b"k", now=lambda: 100.0)
    assert seen == [("o1",)]


def test_a_save_time_check_that_logged_in_starts_the_push_out_window(monkeypatch):
    """egm r6: the check is a worker login, so a logout within 20 min of it is a push-out, as after a re-login (rule c)."""
    from autopilot_worker import login_flow
    from autopilot_worker.login_page import finish_verify, RESULT_OK

    done = []

    class R:
        def claim_verify(self, skip=()):
            return {"org_id": "o1"}

        def finish_verify(self, org, decision, email_to=None, poster=None):
            done.append(decision["verify_state"])
    monkeypatch.setattr(login_flow, "run_verify", lambda row, master, fetch: finish_verify(RESULT_OK))
    monkeypatch.setattr(loop, "_kick_save", lambda t: None)
    cfg = SimpleNamespace(accounts={"a": 9222}, org_accounts={}, slots=1, mailer=None)
    monkeypatch.setattr(loop, "account_for", lambda org, accounts, org_accounts: "a")
    loop._kick_loaded[0] = True
    loop.KICKED_UNTIL.clear()
    loop.RELOGIN_OK.clear()
    loop.verify_once(cfg, R(), None, b"k", now=lambda: 500.0)
    assert done == ["ok"] and loop.RELOGIN_OK["o1"] == 500.0
    loop.RELOGIN_OK.clear()


def test_a_check_login_after_an_ended_hold_still_starts_the_push_out_window():
    """egm r10: a hold that ran out while no job waited stays in KICKED_UNTIL; a save-time check then logs in and someone logs
    in elsewhere 5 min later. That is a push-out, not a free re-login."""
    t = [50_000.0]
    loop._kick_loaded[0] = True
    loop.KICK_COUNT.clear()
    loop.KICKED_UNTIL.clear()
    loop.KICKED_UNTIL["o1"] = t[0] - 60          # the hold ended a minute ago, no login went since
    loop.RELOGIN_OK["o1"] = t[0] - 5 * 60        # the save-time check logged in 5 min ago
    import autopilot_worker.loop as L
    saved = L._kick_save
    L._kick_save = lambda now: None
    try:
        assert loop._relogin_wanted(SimpleNamespace(mailer=None), _Repo({"o1"}), [("o1", 9222)], lambda: t[0]) == []
        assert loop.KICKED_UNTIL["o1"] > t[0]
    finally:
        L._kick_save = saved
        loop.KICKED_UNTIL.clear()
        loop.KICK_COUNT.clear()
        loop.RELOGIN_OK.clear()


def test_the_real_mailer_says_when_a_mail_did_not_go(monkeypatch):
    """egm r10: alerts mark a mail sent only when the mailer did not answer False, so the real mailer must answer False on a
    failed send or missing settings, else a stuck mail that never left is never tried again."""
    import urllib.request
    from autopilot_worker import __main__ as m

    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    monkeypatch.delenv("EMAIL_FROM", raising=False)
    assert m._mail("a@example.invalid", "s", "h") is False
    monkeypatch.setenv("RESEND_API_KEY", "k")
    monkeypatch.setenv("EMAIL_FROM", "f@example.invalid")

    def down(req, timeout=10):
        raise OSError("network down")
    monkeypatch.setattr(urllib.request, "urlopen", down)
    assert m._mail("a@example.invalid", "s", "h") is False

    class Ok:
        def read(self):
            return b"{}"
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=10: Ok())
    assert m._mail("a@example.invalid", "s", "h") is True


def test_a_login_dropped_by_the_switch_stays_dropped_after_a_restart():
    """egm r13: the switch drops our last login time on file too, so a restart does not count the next logout as a push-out."""
    mails = []

    class R(_Repo):
        def owner_busy_orgs(self):
            return self.busy
    cfg = SimpleNamespace(mailer=lambda to, subj, html: mails.append(subj))
    t = [10_000.0]
    loop._kick_loaded[0] = True
    loop.RELOGIN_OK["o1"] = t[0] - 60
    loop._kick_save(t[0])  # our login a minute ago is on file
    repo = R({"o1"})
    repo.busy = {"o1"}
    assert loop._relogin_wanted(cfg, repo, [("o1", 9222)], lambda: t[0]) == []
    loop.RELOGIN_OK.clear()
    loop._kick_loaded[0] = False  # a new process, switch now off, a logout seen
    repo.busy = set()
    assert loop._relogin_wanted(cfg, repo, [("o1", 9222)], lambda: t[0]) == [("o1", 9222)]
    assert "o1" not in loop.KICKED_UNTIL and mails == []


def test_a_pull_that_keeps_failing_is_mailed_again_each_day(monkeypatch):
    """egm r16: a pull that can never work (rewritten main, expired login) must not go quiet after one mail."""
    from autopilot_worker import alerts, rules

    mails = []
    cfg = SimpleNamespace(mailer=lambda to, subj, html: mails.append(subj) or True)
    monkeypatch.setenv("WORKER_ALERT_EMAIL", "owner@example.com")
    t = [1_000_000.0]
    rules.PULL_STATE["fails"] = 3
    assert alerts.check(cfg, _Repo(set()), now=lambda: t[0]) == ["pull"]
    t[0] += 3600
    assert alerts.check(cfg, _Repo(set()), now=lambda: t[0]) == []
    t[0] += 24 * 3600
    assert alerts.check(cfg, _Repo(set()), now=lambda: t[0]) == ["pull"] and len(mails) == 2
