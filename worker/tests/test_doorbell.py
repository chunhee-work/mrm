"""Plan #273: the doorbell gate. A quiet pass must never touch Neon; any R2 trouble means a full pass (today's behaviour)."""
import io
import json
import urllib.error

import pytest

from autopilot_worker import alerts, doorbell
from autopilot_worker.blobstore import R2
from autopilot_worker.doorbell import Gate

R = R2(account="a" * 32, key_id="k", bucket="bkt", secret="s")


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class Bell:
    """A fake R2: opener(req, timeout) answers HEAD of the bell with its ETag and records PUTs."""

    def __init__(self):
        self.etag = None  # None = 404
        self.fail = False
        self.puts = []

    def __call__(self, req, timeout=0):
        if self.fail:
            raise OSError("down")
        if req.get_method() == "PUT":
            self.puts.append((req.full_url.split("?")[0].rsplit(".com/", 1)[-1], req.data))
            return _Resp(200, {})
        if self.etag is None:
            raise urllib.error.HTTPError(req.full_url, 404, "nf", {}, io.BytesIO())
        return _Resp(200, {"ETag": self.etag})


class _Resp:
    def __init__(self, status, headers):
        self.status, self.headers = status, headers

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def gate(bell, clock, queued=lambda: None, **kw):
    """queued() -> next_work()'s pair, or one number / None for a queue with one job in it."""
    def pair():
        v = queued()
        return v if isinstance(v, tuple) else (v, v if v is not None and v > doorbell.EXTEND else None)

    return Gate(R, next_work=pair, clock=clock, opener=bell, **kw)


def test_start_is_full_then_quiet_after_grace():
    c, b = Clock(), Bell()
    g = gate(b, c)
    assert g.mode() == "full"  # the start itself is activity
    c.t += 100
    assert g.mode() == "full"  # still inside the 180 s grace
    c.t += 100
    assert g.mode() == "quiet"
    assert g.quiet is True


def test_a_ring_makes_the_next_poll_full_and_only_a_change_counts():
    c, b = Clock(), Bell()
    g = gate(b, c)
    g.mode()
    c.t += 500
    assert g.mode() == "quiet"
    b.etag = '"one"'
    c.t += 2
    assert g.mode() == "full"  # changed (404 -> one): rung
    c.t += 200
    assert g.mode() == "quiet"
    b.etag = '"one"'  # same bell, nobody rang
    c.t += 2
    assert g.mode() == "quiet"
    b.etag = '"two"'
    c.t += 2
    assert g.mode() == "full"
    assert g.rings == 2


def test_a_bell_rung_before_the_start_is_not_a_ring_but_the_start_is_full_anyway():
    c, b = Clock(), Bell()
    b.etag = '"old"'
    g = gate(b, c)
    assert g.mode() == "full"
    c.t += 500
    assert g.mode() == "quiet"  # the old ring is not counted again


def test_r2_error_fails_open_to_full():
    c, b = Clock(), Bell()
    g = gate(b, c)
    g.mode()
    c.t += 500
    assert g.mode() == "quiet"
    b.fail = True
    c.t += 2
    assert g.mode() == "full"


def test_a_running_job_keeps_it_full_and_the_grace_runs_from_its_end():
    c, b = Clock(), Bell()
    g = gate(b, c)
    for _ in range(10):
        c.t += 300
        assert g.mode(busy=True) == "full"
    c.t += 100
    assert g.mode() == "full"
    c.t += 100
    assert g.mode() == "quiet"


def test_queued_job_extends_but_is_capped():
    c, b = Clock(), Bell()
    asked = []

    def queued():
        asked.append(c.t)
        return 0.0  # a job can be taken now

    g = gate(b, c, queued=queued)
    g.mode()
    c.t += 200  # grace over: one look, a job waits
    assert g.mode() == "full"
    assert len(asked) == 1
    c.t += 60
    assert g.mode() == "full"  # inside the extension: no second look
    assert len(asked) == 1
    start = g.activity
    while c.t - start < 1800 + 300:  # the job waits for ever: full only until 30 min after the last activity (+ one extension)
        c.t += 30
        g.mode()
    assert g.mode() == "quiet"
    n = len(asked)
    c.t += 600
    g.mode()
    assert len(asked) == n  # quiet for a good while now


DAY = 86400.0  # WORKER_IDLE_FULL_SECONDS of the Mac mini (owner 2026-12-08)


def _awake(g, c, seconds, step=10.0, each=None):
    """The full stretches of the next `seconds`: [(when it began, how long)], both in seconds. each(clock) runs before every poll."""
    out, t0, on = [], c.t, None
    while c.t - t0 < seconds:
        c.t += step
        if each:
            each(c.t - t0)
        full = g.mode() == "full"
        if full and on is None:
            on = c.t
        elif not full and on is not None:
            out.append((on - t0, c.t - on))
            on = None
    if on is not None:
        out.append((on - t0, c.t - on))
    return out


def test_a_case_that_nobody_can_take_is_tried_again_all_night_while_the_database_sleeps_in_between():
    """Merimen was away for more than half an hour while a case waited: login and Chrome were tried again only when somebody used the website, or
    after a day."""
    c, b = Clock(), Bell()
    asked = []

    def queued():
        asked.append(c.t)
        return 0.0

    g = gate(b, c, queued=queued, idle_full=DAY)
    first, *later = _awake(g, c, 12 * 3600)
    assert first[1] >= 1800  # at first without a break
    n = len(asked)
    assert all(180 <= long <= 200 for _, long in later), later  # Chrome start, login and claim fit in one stretch
    gaps = [b_[0] - (a[0] + a[1]) for a, b_ in zip([first, *later], later)]
    assert [round(x / 600) for x in gaps[:3]] == [3, 6, 12] and all(round(x / 600) == 12 for x in gaps[3:]), gaps  # 30 min, 1 h, then every 2 h
    assert sum(long for _, long in later) < 1500  # awake for less than half an hour of the rest
    assert n < 30
    assert not g.swept


def test_a_login_that_works_again_at_night_is_followed_by_the_claim_and_by_quiet(monkeypatch):
    c, b = Clock(), Bell()
    waits = [True]
    g = gate(b, c, queued=lambda: 0.0 if waits[0] else None, idle_full=DAY)
    monkeypatch.setattr(doorbell, "GATE", g)
    _awake(g, c, 3 * 3600)
    t = c.t
    while g.mode() == "quiet":
        c.t += 10
    assert c.t - t <= 7200  # the next look
    c.t += 170  # the login took its time
    doorbell.logged_in()
    c.t += 170
    assert g.mode() == "full"  # its case is claimed in this pass
    waits[0] = False
    assert _awake(g, c, 20 * 3600)[1:] == []  # nothing waits any more: quiet until the next ring or the daily pass


def test_a_ring_starts_the_gaps_over():
    c, b = Clock(), Bell()
    g = gate(b, c, queued=lambda: 0.0, idle_full=DAY)
    _awake(g, c, 8 * 3600)  # every two hours by now
    b.etag = '"r"'
    first, second, *_ = _awake(g, c, 2 * 3600)
    assert first[0] <= 10 and first[1] >= 1800
    assert 1700 <= second[0] - (first[0] + first[1]) <= 1900


def test_a_look_that_fails_is_one_full_pass_and_no_reason_to_stay_awake():
    c, b = Clock(), Bell()
    g = gate(b, c, queued=lambda: 0.0, idle_full=DAY)
    _awake(g, c, 2 * 3600)

    def broken():
        raise RuntimeError("the database is away")

    g.next_work = broken
    got = _awake(g, c, 6 * 3600)
    assert 6 <= len(got) <= 12 and all(long == 10.0 for _, long in got), got  # one poll each, about every half hour


def test_work_that_nobody_rang_for_gets_more_than_the_one_pass_of_the_sweep():
    """The website could not ring for a Done: the daily pass found the case, its login was out, and one pass is a login, not the case."""
    c, b = Clock(), Bell()
    waits = [False]
    g = gate(b, c, queued=lambda: 0.0 if waits[0] else None, idle_full=DAY)
    assert _awake(g, c, 3600)[1:] == []
    waits[0] = True
    assert _awake(g, c, 22 * 3600) == []  # nothing tells the worker
    sweep, look, *_ = _awake(g, c, 3 * 3600)
    assert sweep[1] == 10.0 and look[0] - sweep[0] <= 130 and look[1] >= 180
    # and with nothing that waits the sweep stays the one pass that it was
    waits[0] = False
    _awake(g, c, 2 * 3600)
    assert [long for _, long in _awake(g, c, 24 * 3600)] == [10.0]


def test_idle_sweep_is_full_once_per_period_and_marked():
    c, b = Clock(), Bell()
    g = gate(b, c, idle_full=1800)
    g.mode()
    c.t += 600
    assert g.mode() == "quiet" and not g.swept
    c.t += 1300
    assert g.mode() == "full" and g.swept
    c.t += 2
    assert g.mode() == "quiet"


def test_quiet_pass_makes_no_neon_call_but_writes_the_heartbeat_file(monkeypatch):
    from autopilot_worker.store import PgRepo

    c, b = Clock(), Bell()
    g = gate(b, c)
    monkeypatch.setattr(doorbell, "GATE", g)
    monkeypatch.setattr(doorbell, "_beat", {"t": -1e9, "host": None, "miss": -1e9})
    g.mode()
    c.t += 500
    assert g.mode() == "quiet"

    class NoDb:
        def execute(self, *a, **k):
            raise AssertionError("Neon touched in a quiet pass")

    repo = PgRepo.__new__(PgRepo)
    repo.db = NoDb()
    repo.heartbeat("w1", "m", chrome_ok=True)
    repo.host_stats("w1", json.dumps({"cpu": 0.1}))
    assert b.puts and b.puts[0][0] == "heartbeat/w1.json"
    repo.heartbeat("w1", "m", chrome_ok=True)  # the host numbers reset the throttle: written again at once
    body = json.loads(b.puts[-1][1])
    assert body["id"] == "w1" and body["chrome_ok"] is True and body["host_stats"] == {"cpu": 0.1}


def test_full_pass_still_writes_the_row(monkeypatch):
    from autopilot_worker.store import PgRepo

    c, b = Clock(), Bell()
    g = gate(b, c)
    monkeypatch.setattr(doorbell, "GATE", g)
    monkeypatch.setattr(doorbell, "_beat", {"t": -1e9, "host": None, "miss": -1e9})
    g.mode()
    seen = []

    class Db:
        def execute(self, sql, params=()):
            seen.append(sql)
            return []

    repo = PgRepo.__new__(PgRepo)
    repo.db = Db()
    repo.heartbeat("w1", "m", chrome_ok=True)
    assert any("worker_runtimes" in s for s in seen)


def test_off_by_default(monkeypatch):
    monkeypatch.delenv("WORKER_DOORBELL", raising=False)

    class Cfg:
        r2 = R

    assert doorbell.start(Cfg, object()) is None
    assert doorbell.is_quiet() is False
    monkeypatch.setenv("WORKER_DOORBELL", "on")

    class NoR2:
        r2 = None

    assert doorbell.start(NoR2, object()) is None


def test_the_alerts_thread_reads_nothing_while_the_worker_is_quiet_and_never_ends(monkeypatch):
    called = []

    def boom(cfg, repo):
        called.append((cfg, repo))
        raise RuntimeError("the database is away")

    monkeypatch.setattr(alerts, "check", boom)
    c, b = Clock(), Bell()
    g = gate(b, c)
    monkeypatch.setattr(doorbell, "GATE", g)
    g.quiet = True
    alerts.look("cfg", "repo")
    assert called == []
    g.quiet = False
    alerts.look("cfg", "repo")
    assert called == [("cfg", "repo")]


def test_a_job_due_later_keeps_it_quiet_until_it_is_due():
    c, b = Clock(), Bell()
    g = gate(b, c, queued=lambda: 400.0)
    g.mode()
    c.t += 200
    assert g.mode() == "quiet"  # asked once: due in 400 s
    c.t += 300
    assert g.mode() == "quiet"
    c.t += 150  # past 400 s since the look
    assert g.mode() == "full"


def test_work_that_comes_due_gets_the_whole_grace_for_a_login_and_the_claim_after_it(monkeypatch):
    """The try of 02:00 came due, the pass logged in again (90 s) and was the last full one: the case waited for the next ring (review 2026-12-22)."""
    c, b = Clock(), Bell()
    g = gate(b, c, queued=lambda: 400.0)
    monkeypatch.setattr(doorbell, "GATE", g)
    g.mode()
    c.t += 200
    assert g.mode() == "quiet"
    c.t += 401
    assert g.mode() == "full"
    c.t += 170  # the login took its time: still full, so the firm is seen connected and its case is taken
    assert g.mode() == "full"
    doorbell.logged_in()
    c.t += 170
    assert g.mode() == "full"
    c.t += 30
    assert g.mode() == "quiet"


def test_work_for_later_wakes_the_worker_also_when_a_job_nobody_can_take_waits_beside_it():
    c, b = Clock(), Bell()
    due = c.t + 7200
    g = gate(b, c, queued=lambda: (0.0, max(0.0, due - c.t)))  # one job waits for ever (no Chrome for its firm), one for its next try
    while c.t < due - 60:
        g.mode()
        c.t += 30
    assert g.mode() == "quiet"  # past the 30 min cap
    c.t = due + 1
    assert g.mode() == "full" and g.swept is False


def test_logged_in_without_a_doorbell_does_nothing(monkeypatch):
    monkeypatch.setattr(doorbell, "GATE", None)
    doorbell.logged_in()


def test_a_chrome_that_lost_its_login_wakes_the_pass_but_not_more_than_every_10_min():
    c, b = Clock(), Bell()
    out = {"v": False}
    g = gate(b, c, health=lambda: out["v"])
    g.mode()
    c.t += 300
    assert g.mode() == "quiet"
    out["v"] = True
    c.t += 61
    assert g.mode() == "full"
    c.t += 400  # grace over, still logged out: not again before 10 min
    assert g.mode() == "quiet"
    c.t += 61
    c.t += 200
    assert g.mode() == "full"


def test_a_ring_clears_an_old_wake_time_so_a_nearer_job_is_seen():
    c, b = Clock(), Bell()
    due = {"v": 1500.0}
    g = gate(b, c, queued=lambda: due["v"])
    g.mode()
    c.t += 200
    assert g.mode() == "quiet" and g.wake_at > 0
    b.etag = '"r"'
    c.t += 2
    assert g.mode() == "full" and g.wake_at == 0  # the ring starts the look over
    due["v"] = 300.0
    c.t += 200
    assert g.mode() == "quiet"  # grace over, due in 300 s
    c.t += 301
    assert g.mode() == "full"


def test_nothing_waiting_is_asked_once_per_activity():
    c, b = Clock(), Bell()
    asked = []
    g = gate(b, c, queued=lambda: asked.append(1))  # returns None
    g.mode()
    for _ in range(15):
        c.t += 130
        g.mode()
    assert len(asked) == 1
    b.etag = '"r"'
    c.t += 2
    g.mode()
    c.t += 200
    g.mode()
    assert len(asked) == 2


def test_keepalive_discard():
    from autopilot_worker.keepalive import KeepAlive

    k = KeepAlive(lambda p: None)
    k.add(9322)
    k.discard(9322)
    assert k.ports() == []
