"""Owner 2026-11-30 login rules (brief step 6): log in only when a job needs Merimen; a logout soon after our own login means
someone else uses the account: no login for 30 min, one mail."""
from types import SimpleNamespace

import pytest

from autopilot_worker import loop


def test_login_only_tries_login_even_with_no_job_waiting(monkeypatch):
    """WORKER_LOGIN_ONLY=on (2026-12-02, Mac migration login test): a worker with no real case to run must still be able to try
    logging in — the "no job" gate (note "relogin_no_job") would otherwise hold every login forever on a freshly started host."""
    t = [10_000.0]
    cfg = SimpleNamespace(mailer=None, login_only=True)
    assert loop._relogin_wanted(cfg, _Repo(set()), [("o1", 9222)], lambda: t[0]) == [("o1", 9222)]
    cfg_off = SimpleNamespace(mailer=None, login_only=False)
    assert loop._relogin_wanted(cfg_off, _Repo(set()), [("o1", 9222)], lambda: t[0]) == []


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


def test_a_logout_long_after_our_login_is_an_idle_drop():
    t = [10_000.0]
    loop.RELOGIN_OK["o1"] = t[0] - 45 * 60
    assert loop._relogin_wanted(SimpleNamespace(), _Repo({"o1"}), [("o1", 9222)], lambda: t[0]) == [("o1", 9222)]


def test_review_r24_photo_job_mails_after_its_own_longer_limit():
    """review r24: a photo job hung in the weights download or a file lock still mails, after PHOTO_STUCK_MIN, not STUCK_MIN."""
    from autopilot_worker import alerts, progress

    mails = []

    class R(_Repo):
        def owner_email(self, org):
            return "o@x"
    progress.start(71, org_id="o1", plate="PH1", step="photo_model")
    cfg = SimpleNamespace(mailer=lambda to, subj, html: mails.append(subj + "\n" + html))
    r = R({"o1"})
    progress._JOBS[71]["last"] -= (alerts.PHOTO_STUCK_MIN - 1) * 60
    assert alerts.check(cfg, r, now=lambda: 1e6) == []
    progress._JOBS[71]["last"] -= 2 * 60
    assert alerts.check(cfg, r, now=lambda: 1e6) == ["stuck:71"]
    subj, body = mails[0].split("\n", 1)
    assert "90" in subj and "15" not in subj  # review r26: the subject states the photo limit
    assert "15 minutes" not in body and "5 minutes plus 8 s a photo" in body  # review r27: the body states the real model limit
    progress.end(71)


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


def test_the_real_mailer_says_when_a_mail_did_not_go(monkeypatch, capsys):
    """egm r10: alerts mark a mail sent only when the mailer did not answer False, so the real mailer must answer False on a
    failed send or missing settings, else a stuck mail that never left is never tried again."""
    import urllib.error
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
    capsys.readouterr()
    assert m._mail("a@example.invalid", "s", "h") is False
    assert "mail not sent (OSError)" in capsys.readouterr().err

    def refused(req, timeout=10):
        raise urllib.error.HTTPError(req.full_url, 429, "daily limit", {}, None)
    monkeypatch.setattr(urllib.request, "urlopen", refused)
    assert m._mail("a@example.invalid", "s", "h") is False and capsys.readouterr().err == ""  # said once an hour
    m._mail_said[0] = None
    assert m._mail("a@example.invalid", "s", "h") is False
    err = capsys.readouterr().err
    assert "mail not sent (429)" in err and "example.invalid" not in err

    class Ok:
        def read(self):
            return b"{}"
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=10: Ok())
    assert m._mail("a@example.invalid", "s", "h") is True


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


def test_a_long_same_car_wait_mails_the_host_address_once(monkeypatch):
    """Plan #254 section F: a case that has waited 4 h (timed from the first pass that saw it wait) for the same car in another
    org mails WORKER_ALERT_EMAIL once, naming both case ids; never a customer org's owner (no host address: nothing is sent)."""
    from autopilot_worker import alerts

    mails, waiting = [], [("case-9", "case-1")]

    class R(_Repo):
        def owner_email(self, org):
            return "customer@x"

        def same_car_waits(self):
            return list(waiting)
    cfg = SimpleNamespace(mailer=lambda to, subj, html: mails.append((to, subj, html)))
    monkeypatch.setenv("WORKER_ALERT_EMAIL", "host@x")
    h = 3600.0
    assert alerts.check(cfg, R({"o1"}), now=lambda: 1000.0) == []  # first seen now
    assert alerts.check(cfg, R({"o1"}), now=lambda: 1000.0 + 3.9 * h) == []
    monkeypatch.delenv("WORKER_ALERT_EMAIL")
    assert alerts.check(cfg, R({"o1"}), now=lambda: 1000.0 + 4.1 * h) == []  # no host address: never a customer
    monkeypatch.setenv("WORKER_ALERT_EMAIL", "host@x")
    assert alerts.check(cfg, R({"o1"}), now=lambda: 1000.0 + 4.1 * h) == ["car:case-9"]
    assert alerts.check(cfg, R({"o1"}), now=lambda: 1000.0 + 9 * h) == []
    assert [m[0] for m in mails] == ["host@x"] and "case-9" in mails[0][2] and "case-1" in mails[0][2]
    waiting.clear()
    alerts.check(cfg, R({"o1"}), now=lambda: 1000.0 + 10 * h)  # it no longer waits: forgotten, a new wait is timed afresh
    waiting.append(("case-7", "case-1"))
    assert alerts.check(cfg, R({"o1"}), now=lambda: 1000.0 + 11 * h) == []


def test_an_org_with_no_chrome_of_its_own_mails_the_operator_once(monkeypatch):
    """review r17: a login check put back as shared_chrome waits with no end: WORKER_ALERT_EMAIL is told once per org."""
    from autopilot_worker import alerts

    mails = []
    monkeypatch.setenv("WORKER_ALERT_EMAIL", "ops@x")
    monkeypatch.setattr(alerts, "NO_CHROME", {"org-b": "shared_chrome"})
    cfg = SimpleNamespace(mailer=lambda to, subj, html: mails.append((to, subj)))
    r = _Repo(set())
    assert alerts.check(cfg, r, now=lambda: 1e6) == ["nochrome:org-b"]
    assert alerts.check(cfg, r, now=lambda: 1e6 + 1) == []
    assert mails and mails[0][0] == "ops@x"


def test_a_shared_chrome_org_seen_live_again_is_not_mailed_every_minute(monkeypatch):
    """review r22: sync_sessions' live path takes a filed org out of NO_CHROME too; left there it was mailed again each pass."""
    from autopilot_worker import alerts, loop

    mails = []
    monkeypatch.setenv("WORKER_ALERT_EMAIL", "ops@x")
    monkeypatch.setattr(alerts, "NO_CHROME", {})
    t = [1000.0]
    loop._held_shared("org-b", now=lambda: t[0])
    t[0] += 30
    for _ in range(25):
        t[0] += 30
        loop._held_shared("org-b", now=lambda: t[0])
    assert alerts.NO_CHROME == {"org-b": "shared_chrome"}
    cfg = SimpleNamespace(mailer=lambda to, subj, html: mails.append((to, subj)))
    r = _Repo(set())
    assert alerts.check(cfg, r, now=lambda: 1e6) == ["nochrome:org-b"]
    loop._shared_live("org-b")
    assert "org-b" not in alerts.NO_CHROME and "org-b" in alerts.CHROME_OK
    assert alerts.check(cfg, r, now=lambda: 1e6 + 60) == []
    assert alerts.check(cfg, r, now=lambda: 1e6 + 120) == []
    assert len(mails) == 1


def test_a_mailed_org_seen_live_after_a_restart_is_cleared(monkeypatch):
    """review r23: the mailed mark outlives a restart (the hold timer does not): seen live clears it anyway, so a later loss mails."""
    from autopilot_worker import alerts, loop

    monkeypatch.setattr(alerts, "NO_CHROME", {"org-b": "shared_chrome"})
    loop._shared_since.clear()
    loop._shared_live("org-b")
    assert "org-b" not in alerts.NO_CHROME and "org-b" in alerts.CHROME_OK


def test_a_chrome_that_does_not_answer_has_a_mail_of_its_own(monkeypatch):
    from autopilot_worker import alerts

    mails = []
    monkeypatch.setenv("WORKER_ALERT_EMAIL", "ops@x")
    alerts.NO_CHROME.update({"org-a": "no_answer", "org-b": "no_account"})
    cfg = SimpleNamespace(mailer=lambda to, subj, html: mails.append((subj, html)))
    assert alerts.check(cfg, _Repo(set()), now=lambda: 1e6) == ["nochrome:org-a", "nochrome:org-b"]
    assert alerts.check(cfg, _Repo(set()), now=lambda: 1e6 + 60) == []
    (hangs, a), (none, b) = mails
    assert "does not answer" in hangs and "org-a" in a and "CHROME_BIN" in a and "WORKER_ORG_ACCOUNTS" not in a
    assert "no worker Chrome of its own" in none and "org-b" in b and "WORKER_ORG_ACCOUNTS" in b


def _held_ten_minutes(org, why, start):
    from autopilot_worker import loop

    for s in range(0, 661, 60):
        filed = loop._held_shared(org, now=lambda: start + s, why=why)
    assert filed is True


def test_a_chrome_that_hangs_again_is_mailed_again(monkeypatch):
    """Its Chrome was started again and answers, the login in it is not back yet (Merimen is down): the mailed mark stayed until somebody was seen
    logged in, so the next time that Chrome hung nobody was told."""
    from autopilot_worker import alerts, loop

    mails = []
    monkeypatch.setenv("WORKER_ALERT_EMAIL", "ops@x")
    cfg, r = SimpleNamespace(mailer=lambda to, subj, html: mails.append(subj)), _Repo(set())
    for start in (1000.0, 9000.0):
        _held_ten_minutes("org-a", "no_answer", start)
        assert alerts.check(cfg, r, now=lambda: 1e6) == ["nochrome:org-a"]
        assert alerts.check(cfg, r, now=lambda: 1e6 + 60) == []
        loop._hold_over("org-a", "no_answer")
        assert alerts.check(cfg, r, now=lambda: 1e6 + 120) == [] and alerts.NO_CHROME == {}
    assert len(mails) == 2 and all("does not answer" in m for m in mails)


def test_a_mail_for_one_reason_does_not_keep_the_other_back(monkeypatch):
    from autopilot_worker import alerts, loop

    mails = []
    monkeypatch.setenv("WORKER_ALERT_EMAIL", "ops@x")
    cfg, r = SimpleNamespace(mailer=lambda to, subj, html: mails.append(subj)), _Repo(set())
    _held_ten_minutes("org-a", "no_account", 1000.0)
    assert alerts.check(cfg, r, now=lambda: 1e6) == ["nochrome:org-a"]
    _held_ten_minutes("org-a", "no_answer", 9000.0)  # a Chrome was set up for it since, and that one hangs
    assert alerts.check(cfg, r, now=lambda: 1e6) == ["nochrome:org-a"]
    loop._hold_over("org-a", "no_answer")
    _held_ten_minutes("org-a", "shared_chrome", 20000.0)  # told before that it has no Chrome of its own, and never seen logged in since
    assert alerts.check(cfg, r, now=lambda: 1e6) == []
    loop._shared_live("org-a")
    assert alerts.check(cfg, r, now=lambda: 1e6) == [] and alerts.NO_CHROME == {}
    _held_ten_minutes("org-a", "shared_chrome", 30000.0)
    assert alerts.check(cfg, r, now=lambda: 1e6) == ["nochrome:org-a"]
    assert ["does not answer" in m for m in mails] == [False, True, False]
