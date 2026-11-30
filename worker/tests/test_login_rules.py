"""Owner 2026-11-30 login rules (brief step 6): log in only when a job needs Merimen; a logout soon after our own login means
someone else uses the account: no login for 30 min, one mail."""
from types import SimpleNamespace

from autopilot_worker import loop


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


def test_a_logout_long_after_our_login_is_an_idle_drop():
    t = [10_000.0]
    loop.RELOGIN_OK["o1"] = t[0] - 45 * 60
    assert loop._relogin_wanted(SimpleNamespace(), _Repo({"o1"}), [("o1", 9222)], lambda: t[0]) == [("o1", 9222)]


def test_stuck_job_mails_once_and_billing_once_a_day():
    from autopilot_worker import agent, alerts

    alerts._stuck_mailed.clear()
    alerts._billing_mailed[0] = 0.0
    mails = []

    class R(_Repo):
        def stuck_jobs(self, m):
            return [{"id": 7, "org_id": "o1", "plate": "ABC1", "step": "phase_a"}]
    cfg = SimpleNamespace(mailer=lambda to, subj, html: mails.append(subj))
    r = R({"o1"})
    assert alerts.check(cfg, r, now=lambda: 1e6) == ["stuck:7"]
    assert alerts.check(cfg, r, now=lambda: 1e6) == []
    agent.BILLING_SEEN[0] = 1e6
    try:
        assert alerts.check(cfg, r, now=lambda: 1e6 + 1) == ["billing"]
        assert alerts.check(cfg, r, now=lambda: 1e6 + 3600) == []
        assert alerts.check(cfg, r, now=lambda: 1e6 + 90000) == ["billing"]
    finally:
        agent.BILLING_SEEN[0] = 0.0
    assert len(mails) == 3 and "ABC1" in mails[0]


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
