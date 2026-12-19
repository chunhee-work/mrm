"""A worker stop (restart) gives the running job back at once (owner 2026-11-30: job 85 waited 15 min for its lease)."""
import signal
from types import SimpleNamespace

from autopilot_worker import __main__ as m, loop, mac_run


class Repo:
    def __init__(self):
        self.back = []

    def give_back(self, job_id, worker_id):
        self.back.append((job_id, worker_id))


class Cfg:
    worker_id = "box"


def test_sigterm_gives_back_the_running_job_and_stops_scripts(monkeypatch):
    repo, ended, stopped = Repo(), [], []
    monkeypatch.setattr(mac_run, "stop_scripts", lambda: stopped.append(1) or 1)
    old = signal.getsignal(signal.SIGTERM), signal.getsignal(signal.SIGINT)
    try:
        m._give_back_on_stop(Cfg(), repo, exit_=ended.append)
        loop.CURRENT_JOB[0] = {"id": 85, "step": "phase_b"}
        signal.getsignal(signal.SIGTERM)(signal.SIGTERM, None)
        assert repo.back == [(85, "box")] and stopped and ended == [0]
        loop.CURRENT_JOB[0] = None
        signal.getsignal(signal.SIGTERM)(signal.SIGTERM, None)
        assert repo.back == [(85, "box")] and ended == [0, 0]
    finally:
        loop.CURRENT_JOB[0] = None
        signal.signal(signal.SIGTERM, old[0])
        signal.signal(signal.SIGINT, old[1])


def test_scripts_are_tracked_while_they_run():
    code, out = mac_run._run(["python3", "-c", "print('hi')"], env=None, timeout=20)
    assert code == 0 and "hi" in out and not mac_run.RUNNING


def test_a_stop_during_a_relogin_waits_for_its_outcome(monkeypatch):
    """egm r14: a stop between a re-login's booking and its outcome would leave an orphan try that blocks re-login until a user
    saves the login again, so the stop runs only once the try's outcome is written."""
    from autopilot_worker import relogin

    class Cfg:
        worker_id = "box"
    ended, order = [], []
    monkeypatch.setattr(mac_run, "stop_scripts", lambda: 0)
    old = signal.getsignal(signal.SIGTERM), signal.getsignal(signal.SIGINT)
    try:
        m._give_back_on_stop(Cfg(), SimpleNamespace(give_back=lambda *a: None), exit_=lambda c: (ended.append(c), order.append("exit")))

        def inner(*a, **k):
            signal.getsignal(signal.SIGTERM)(signal.SIGTERM, None)  # the stop lands mid-try
            assert ended == []  # not yet
            order.append("outcome")
            return "ok"
        monkeypatch.setattr(relogin, "_try_once", inner)
        assert relogin.try_once(None, None, "o1", 9222) == "ok"
        assert order == ["outcome", "exit"] and ended == [0] and not relogin.IN_FLIGHT[0] and relogin.STOP_PENDING[0] is None
    finally:
        relogin.IN_FLIGHT[0], relogin.STOP_PENDING[0] = False, None
        signal.signal(signal.SIGTERM, old[0])
        signal.signal(signal.SIGINT, old[1])


def test_a_stop_during_a_save_time_check_waits_for_it(monkeypatch):
    """egm r15: the save-time login check runs under relogin.in_flight too, so a stop never leaves it 'checking'."""
    from autopilot_worker import relogin

    seen = []
    monkeypatch.setattr(loop, "verify_once", lambda *a, **k: seen.append(relogin.IN_FLIGHT[0]))
    src = __import__("inspect").getsource(loop)
    assert "_relogin_mod.in_flight(verify_once," in src
    relogin.in_flight(loop.verify_once)
    assert seen == [True] and not relogin.IN_FLIGHT[0]



def test_a_slots_stop_gives_back_every_cut_off_job_even_after_one_fails_r10():
    from autopilot_worker.__main__ import _give_back_cut_off

    calls = []

    class Repo:
        def give_back(self, jid, wid):
            calls.append((jid, wid))
            if jid == 2:
                raise RuntimeError("db down")

    assert _give_back_cut_off(Repo(), [1, 2, 3], "w1") == [1, 3]
    assert calls == [(1, "w1"), (2, "w1"), (3, "w1")]
    t = iter([0.0, 0.0, 30.0, 30.0])
    calls.clear()
    assert _give_back_cut_off(Repo(), [1, 3], "w1", budget=25.0, clock=lambda: next(t)) == [1]
    assert calls == [(1, "w1")]   # job 3 is never sent once the budget is spent
