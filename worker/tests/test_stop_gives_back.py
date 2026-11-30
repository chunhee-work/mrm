"""A worker stop (restart) gives the running job back at once (owner 2026-11-30: job 85 waited 15 min for its lease)."""
import signal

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
