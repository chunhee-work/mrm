"""WORKER_SLOTS (plan #150): several cases at once, one tab each; the case uploaded first goes first; one Merimen login per Chrome."""
import pathlib
import threading
import time

import pytest

from autopilot_worker import loop, login_seen, relogin
from autopilot_worker.config import Config
from autopilot_worker.pool import JobPool, slot_driver
from autopilot_worker.pipeline import Driver
from test_claim import claim, needs_pg, run


# ---------- the switch ----------

def test_slots_default_one_and_org_limit_follows(tmp_path):
    base = {"WORKER_STATE": str(tmp_path)}
    c = Config.from_env(base)
    assert c.slots == 1 and c.org_limit == 1
    c = Config.from_env({**base, "WORKER_SLOTS": "3"})
    assert c.slots == 3 and c.org_limit == 3  # one user's cases may fill every slot
    c = Config.from_env({**base, "WORKER_SLOTS": "3", "ORG_CONCURRENCY": "1"})
    assert c.slots == 3 and c.org_limit == 1  # an explicit ORG_CONCURRENCY still wins
    assert Config.from_env({**base, "WORKER_SLOTS": "100"}).slots == 100  # owner 2026-12-05: the cap is the machine's memory
    for bad in ("0", "201", "two", "-1"):
        with pytest.raises(ValueError):
            Config.from_env({**base, "WORKER_SLOTS": bad})


# ---------- the pool ----------

def test_pool_runs_at_most_slots_jobs_at_once_and_every_job_once():
    lock = threading.Lock()
    now_running, peak, done, drivers = [0], [0], [], set()

    def run_one(job, driver, extra):
        with lock:
            now_running[0] += 1
            peak[0] = max(peak[0], now_running[0])
        drivers.add(id(driver))
        driver.case = job  # a per-job attribute on the slot's own copy
        time.sleep(0.05)
        assert driver.case is job  # no other slot changed it meanwhile
        with lock:
            now_running[0] -= 1
            done.append((job["id"], extra.get("relogin_ready")))

    pool = JobPool(2, run_one, make_driver=lambda: slot_driver(Driver()))
    submitted = 0
    jobs = [{"id": i, "step": "phase_a", "org_id": "o1"} for i in range(5)]
    while submitted < len(jobs):
        while pool.free() > 0 and submitted < len(jobs):
            pool.submit(jobs[submitted], relogin_ready=True)
            submitted += 1
        time.sleep(0.005)
    assert pool.wait_idle(5)
    assert peak[0] == 2
    assert sorted(d[0] for d in done) == [0, 1, 2, 3, 4] and all(d[1] for d in done)
    assert len(drivers) == 2  # one driver copy per slot thread


def test_pool_refuses_a_job_without_a_free_slot_and_a_crash_frees_the_slot():
    gate = threading.Event()

    def run_one(job, driver, extra):
        if job["id"] == 1:
            raise RuntimeError("boom")
        gate.wait(2)

    pool = JobPool(1, run_one, make_driver=lambda: object())
    pool.submit({"id": 1, "step": "intake"})
    assert pool.wait_idle(2)  # the crash did not keep the slot
    pool.submit({"id": 2, "step": "intake"})
    with pytest.raises(RuntimeError):
        pool.submit({"id": 3, "step": "intake"})
    gate.set()
    assert pool.wait_idle(2)


def test_busy_orgs_counts_only_merimen_steps():
    gate = threading.Event()
    pool = JobPool(3, lambda job, d, e: gate.wait(2), make_driver=lambda: object())
    pool.submit({"id": 1, "step": "photo_model", "org_id": "o1"})
    pool.submit({"id": 2, "step": "phase_b", "org_id": "o2"})
    pool.submit({"id": 3, "step": "intake", "org_id": "o3"})
    assert pool.busy_orgs() == {"o2"}
    gate.set()
    assert pool.wait_idle(2)
    assert pool.busy_orgs() == set()


def test_slot_driver_is_a_copy_without_the_last_jobs_state():
    base = Driver()
    base.case = {"id": "x"}
    base.progress = lambda c: None
    base.jev = "shared-jev"
    d = slot_driver(base)
    assert d is not base and d.case is None and d.progress is None
    assert d.jev == "shared-jev"  # the shared, thread-safe parts are kept
    d.case = {"id": "y"}
    assert base.case == {"id": "x"}


def test_login_seen_is_per_thread():
    login_seen.reset()
    login_seen.mark()
    other = []
    t = threading.Thread(target=lambda: other.append(login_seen.seen()))
    t.start()
    t.join()
    assert login_seen.seen() is True and other == [False]
    login_seen.reset()


# ---------- tabs ----------

class FakePage:
    def __init__(self, tid, opener=None, url="https://www.merimen.com.my/claims/index.cfm?CFID=1&RID=2"):
        self.tid, self.opener, self.url = tid, opener, url
        self.context = FakeCtx(self)


class FakeCtx:
    def __init__(self, page):
        self.page = page
        self.opened = []

    def new_page(self):
        pg = FakePage(f"step-{len(self.opened)}-{self.page.tid}")
        self.opened.append(pg)
        return pg


def info(pg):
    return {"targetId": pg.tid, **({"openerId": pg.opener} if pg.opener else {})}


def test_the_home_tab_records_the_tabs_its_steps_open(monkeypatch):
    from autopilot_worker import __main__ as m

    monkeypatch.setattr(m, "_target_info", info)
    m.STEP_TABS.clear()
    home = FakePage("home")
    wrapped = m.HomeTab(home)
    assert wrapped.url == home.url  # reads go to the real page
    step = wrapped.context.new_page()
    assert step.tid in m.STEP_TABS
    popup = FakePage("pop", opener=step.tid)
    hand = FakePage("hand")
    # another job's step tab and a popup are not the home tab; a second tab opened by hand still is one more (several_tabs, as before)
    assert m.not_step_tabs([home, step, popup], info=info) == [home]
    assert m.not_step_tabs([home, step, hand], info=info) == [home, hand]
    # only a step tab left (the home tab was closed): it is never taken as the home tab
    assert m.not_step_tabs([step], info=info) == []
    m.STEP_TABS.clear()


# ---------- re-login waits for the org's running Merimen jobs ----------

class SessRepo:
    def __init__(self):
        self.sessions = []

    def ensure_sessions(self):
        pass

    def wanted(self):
        return [{"org_id": "o1", "account_key": "default", "status": "waiting_login", "wanted": "start", "port": 9222}]

    def gate(self, org, env_on):
        return "ready"

    def set_session(self, org, **k):
        self.sessions.append((org, k))

    def seen_connected(self, org):
        pass

    def relogin_order(self, orgs):
        return orgs


LOGIN_PAGE = {"urls": ["https://www.merimen.com.my/claims/index.cfm"], "has_password": False}


@pytest.fixture
def fresh():
    relogin.reset()
    loop._launched.clear()
    loop._busy_since.clear()
    yield
    relogin.reset()
    loop._launched.clear()
    loop._busy_since.clear()


def test_relogin_goes_ahead_at_once_by_default_even_while_a_job_runs(tmp_path, fresh):
    """Owner 2026-12-01: after a kick, log in again at once (the logged-out script ends by itself and is put back)."""
    assert loop.RELOGIN_BUSY_WAIT == 0
    cfg = Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "MERIMEN_LOGIN": "on", "MERIMEN_RELOGIN": "on"})
    asked = []
    loop.sync_sessions(cfg, SessRepo(), launch=lambda a: None, inspect=lambda p: LOGIN_PAGE, now=lambda: 1000.0,
                       relogin=lambda org, port: asked.append(org), busy_orgs=lambda: {"o1"})
    assert asked == ["o1"]


def test_relogin_waits_while_a_merimen_job_of_the_org_runs_then_goes_ahead(tmp_path, fresh, monkeypatch):
    monkeypatch.setattr(loop, "RELOGIN_BUSY_WAIT", 600.0)  # a host that sets a wait (the default is none)
    cfg = Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "MERIMEN_LOGIN": "on", "MERIMEN_RELOGIN": "on"})
    t = [1000.0]
    asked = []

    def sync(busy):
        loop.sync_sessions(cfg, SessRepo(), launch=lambda a: None, inspect=lambda p: LOGIN_PAGE, now=lambda: t[0],
                           relogin=lambda org, port: asked.append(org), busy_orgs=lambda: busy)

    sync({"o1"})
    assert asked == []  # a job of o1 still runs: no login typed under it
    t[0] += loop.RELOGIN_BUSY_WAIT - 1
    sync({"o1"})
    assert asked == []
    t[0] += 2  # waited long enough: the re-login goes ahead (its own limits still apply)
    sync({"o1"})
    assert asked == ["o1"]
    asked.clear()
    loop._busy_since.clear()
    sync({"o1"})
    assert asked == []  # a new wait starts
    sync(set())  # the job ended: at once
    assert asked == ["o1"]



def test_a_relogin_try_that_did_not_log_in_keeps_the_wait_over(tmp_path, fresh, monkeypatch):
    monkeypatch.setattr(loop, "RELOGIN_BUSY_WAIT", 600.0)  # a host that sets a wait (the default is none)
    cfg = Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "MERIMEN_LOGIN": "on", "MERIMEN_RELOGIN": "on"})
    t = [1000.0]
    asked = []

    def sync():
        loop.sync_sessions(cfg, SessRepo(), launch=lambda a: None, inspect=lambda p: LOGIN_PAGE, now=lambda: t[0],
                           relogin=lambda org, port: asked.append(org) or "cooldown", busy_orgs=lambda: {"o1"})

    sync()
    t[0] += loop.RELOGIN_BUSY_WAIT + 1
    sync()
    assert asked == ["o1"]  # the wait is over; this try was refused for now (cooldown)
    t[0] += 61
    sync()
    assert asked == ["o1", "o1"]  # the next pass may try again: no new 10-minute wait

def test_a_relogin_wait_ends_when_the_session_comes_back_so_a_later_logout_waits_again(tmp_path, fresh, monkeypatch):
    monkeypatch.setattr(loop, "RELOGIN_BUSY_WAIT", 600.0)  # a host that sets a wait (the default is none)
    cfg = Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "MERIMEN_LOGIN": "on", "MERIMEN_RELOGIN": "on"})
    t = [1000.0]
    asked = []
    page = [LOGIN_PAGE]

    def sync():
        loop.sync_sessions(cfg, SessRepo(), launch=lambda a: None, inspect=lambda p: page[0], now=lambda: t[0],
                           relogin=lambda org, port: asked.append(org), busy_orgs=lambda: {"o1"})

    sync()  # logged out while a job runs: the wait starts
    page[0] = {"urls": ["https://www.merimen.com.my/claims/index.cfm?CFID=1&RID=2"], "has_password": False}
    t[0] += 60
    sync()  # the session came back by itself
    page[0] = LOGIN_PAGE
    t[0] += loop.RELOGIN_BUSY_WAIT + 60
    sync()  # a new logout much later, jobs still running: a new wait, nothing typed under the running steps
    assert asked == []


def test_a_pass_that_did_not_reach_the_chrome_keeps_the_relogin_wait(tmp_path, fresh, monkeypatch):
    monkeypatch.setattr(loop, "RELOGIN_BUSY_WAIT", 600.0)  # a host that sets a wait (the default is none)
    """egm r12: a busy Chrome that misses one answer (or a gate not ready for a moment) does not restart the 10-minute wait, so the
    re-login is never pushed back again and again."""
    cfg = Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "MERIMEN_LOGIN": "on", "MERIMEN_RELOGIN": "on"})
    t = [1000.0]
    asked = []
    page = [LOGIN_PAGE]

    def sync():
        loop.sync_sessions(cfg, SessRepo(), launch=lambda a: None, inspect=lambda p: page[0], now=lambda: t[0], running=lambda p: True,
                           relogin=lambda org, port: asked.append(org), busy_orgs=lambda: {"o1"})

    sync()  # logged out while a job runs: the wait starts
    page[0] = None
    t[0] += loop.RELOGIN_BUSY_WAIT - 60
    sync()  # the Chrome did not answer this pass
    page[0] = LOGIN_PAGE
    t[0] += 61
    sync()  # past 10 minutes from the first pass: the re-login goes ahead
    assert asked == ["o1"]


def test_without_slots_the_relogin_never_waits(tmp_path, fresh):
    cfg = Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "MERIMEN_LOGIN": "on", "MERIMEN_RELOGIN": "on"})
    asked = []
    loop.sync_sessions(cfg, SessRepo(), launch=lambda a: None, inspect=lambda p: LOGIN_PAGE, relogin=lambda org, port: asked.append(org))
    assert asked == ["o1"]


# ---------- the claim ----------

READY = [
    "INSERT INTO \"user\" (id, name, email) VALUES ('u1','U','u1@example.invalid')",
    *[f"INSERT INTO merimen_credentials (org_id, username_hint, wrapped_dek, dek_nonce, username_ct, username_nonce, password_ct, password_nonce, verify_state) "
      f"VALUES ('{o}','u','a','b','c','d','e','f','ok')" for o in ("o1", "o2")],
    *[f"INSERT INTO ext_org_settings (org_id, enabled, consent_reference) VALUES ('{o}', true, 'ref')" for o in ("o1", "o2")],
    *[f"INSERT INTO ext_consents (org_id, user_id, wording_version) VALUES ('{o}', 'u1', 'v1')" for o in ("o1", "o2")],
]
ORGS_CASES = [
    "INSERT INTO organizations (id, name) VALUES ('o1', 'One'), ('o2', 'Two')",
    # user 1 uploaded c1 and c2 first, then user 2 uploaded c3
    "INSERT INTO cases (id, org_id, plate, status, created_at) VALUES ('c1','o1','A1','phase_a', now() - interval '30 minutes'), "
    "('c2','o1','A2','phase_a', now() - interval '29 minutes'), ('c3','o2','B1','phase_a', now() - interval '20 minutes')",
]


def sessions(p1=9222, p2=9222):
    return [f"INSERT INTO worker_sessions (org_id, account_key, port, status, wanted) VALUES ('o1','default',{p1},'connected','start'), "
            f"('o2','default',{p2},'connected','start')"]


def mclaim(worker, limit=3, no_create=False):
    from autopilot_worker.db import to_numbered
    from autopilot_worker.jobs import CLAIM_SQL, claim_params

    sql, args = to_numbered(CLAIM_SQL, claim_params(True, limit, worker, one_chrome=True, no_create=no_create))
    return {"sql": sql, "params": args}


@needs_pg
def test_the_case_uploaded_first_goes_first_even_its_later_step():
    seed = ORGS_CASES + [
        # user 2's photo model was queued before user 1's later intake job, but user 1's case was uploaded first
        "INSERT INTO jobs (id, case_id, step, state, created_at) VALUES (1,'c3','photo_model','queued', now() - interval '10 minutes'), "
        "(2,'c2','intake','queued', now() - interval '5 minutes'), (3,'c1','photo_model','queued', now() - interval '1 minute')",
    ]
    r = run([claim("w", 3), claim("w", 3), claim("w", 3)], seed=seed)
    assert [x[0][0] for x in r] == [3, 2, 1]


@needs_pg
def test_a_free_slot_takes_a_later_cases_job_while_the_earlier_case_waits_for_its_retry_time():
    seed = ORGS_CASES + [
        # user 1's case was uploaded first, but its job waits for a retry time; user 2's photo model can run now
        "INSERT INTO jobs (id, case_id, step, state, not_before) VALUES (1,'c1','intake','queued', now() + interval '5 minutes'), "
        "(2,'c3','photo_model','queued', NULL)",
    ]
    r = run([claim("w", 3)], seed=seed)
    assert r[0][0][0] == 2



@needs_pg
def test_an_owner_that_saves_its_login_again_keeps_the_chrome():
    """egm r10: o1 owns 9222 and saves its Merimen login again (being checked now): o2 must not take over a Chrome that still holds
    o1's session, so o2's Merimen step keeps waiting."""
    seed = ORGS_CASES + READY + sessions() + [
        "UPDATE merimen_credentials SET verify_state = 'queued' WHERE org_id = 'o1'",
        "INSERT INTO jobs (id, case_id, step, state) VALUES (2,'c3','phase_a','queued')",
    ]
    r = run([mclaim("w")], seed=seed)
    assert r[0] == []

@needs_pg
def test_never_two_jobs_of_one_case_at_once():
    seed = ORGS_CASES + ["INSERT INTO jobs (id, case_id, step, state) VALUES (1,'c1','intake','running'), (2,'c1','photo_model','queued')"]
    r = run([claim("w", 5)], seed=seed)
    assert r[0] == []


@needs_pg
def test_another_users_merimen_step_waits_on_the_same_chrome_but_not_its_photo_work():
    seed = ORGS_CASES + READY + sessions() + [
        "INSERT INTO jobs (id, case_id, step, state) VALUES (1,'c1','phase_a','running'), (2,'c3','phase_a','queued'), (3,'c3','photo_model','queued')",
    ]
    r = run([mclaim("w"), mclaim("w")], seed=seed)
    assert [x[0][0] for x in r if x] == [3]  # user 2's photo model may use a free slot; its Merimen step waits for user 1's
    assert r[1] == []


@needs_pg
def test_the_same_users_merimen_steps_run_side_by_side():
    seed = ORGS_CASES + READY + sessions() + [
        "INSERT INTO jobs (id, case_id, step, state) VALUES (1,'c1','phase_a','running'), (2,'c2','phase_a','queued')",
    ]
    r = run([mclaim("w")], seed=seed)
    assert r[0][0][0] == 2


@needs_pg
def test_users_with_their_own_chrome_run_side_by_side():
    seed = ORGS_CASES + READY + sessions(9222, 9223) + [
        "INSERT INTO jobs (id, case_id, step, state) VALUES (1,'c1','phase_a','running'), (2,'c3','phase_a','queued')",
    ]
    r = run([mclaim("w")], seed=seed)
    assert r[0][0][0] == 2


@needs_pg
def test_a_second_user_on_the_same_chrome_never_runs_merimen_even_when_the_first_is_idle():
    """One Chrome = one Merimen login: user 2's case must never be written into user 1's account."""
    seed = ORGS_CASES + READY + sessions() + ["INSERT INTO jobs (id, case_id, step, state) VALUES (2,'c3','phase_a','queued')"]
    r = run([mclaim("w")], seed=seed)
    assert r[0] == []


@needs_pg
def test_a_paused_org_gets_no_new_merimen_step_but_keeps_its_photo_work():
    from autopilot_worker.db import to_numbered
    from autopilot_worker.jobs import CLAIM_SQL, claim_params

    seed = ORGS_CASES + READY + sessions() + ["INSERT INTO jobs (id, case_id, step, state) VALUES (1,'c1','phase_a','queued'), (2,'c2','photo_model','queued')"]
    sql, args = to_numbered(CLAIM_SQL, claim_params(True, 3, "w", skip_orgs=["o1", "o9"], one_chrome=True))
    r = run([{"sql": sql, "params": args}, {"sql": sql, "params": args}], seed=seed)
    assert r[0][0][0] == 2 and r[1] == []



@needs_pg
def test_a_waiting_user_does_not_hold_back_the_next_users_job():
    """Goal 3 exception: user 1's older case waits (re-login or pause), so a free slot takes user 2's job."""
    from autopilot_worker.db import to_numbered
    from autopilot_worker.jobs import CLAIM_SQL, claim_params

    seed = ORGS_CASES + READY + sessions(9222, 9223) + ["INSERT INTO jobs (id, case_id, step, state) VALUES (1,'c1','phase_a','queued'), (2,'c3','phase_a','queued')"]
    sql, args = to_numbered(CLAIM_SQL, claim_params(True, 3, "w", skip_orgs=["o1"], one_chrome=True))
    r = run([{"sql": sql, "params": args}], seed=seed)
    assert r[0][0][0] == 2

# ---------- a job that hangs, the lease, the tabs a job leaves ----------

def test_a_job_past_its_time_limit_keeps_its_slot_and_gets_one_warning(capsys):
    """Never cut off or run twice: a step in Merimen could then be done twice (plan #150 v3). The other slots go on."""
    t = [0.0]
    release = threading.Event()
    pool = JobPool(2, lambda job, d, e: release.wait(5) if job["id"] == 1 else None, make_driver=lambda: object(), warn_seconds=100, now=lambda: t[0])
    pool.submit({"id": 1, "step": "phase_b"})
    time.sleep(0.05)
    t[0] = 101
    assert pool.free() == 1 and pool.free() == 1
    assert capsys.readouterr().err.count("slot job 1 phase_b still running") == 1
    pool.submit({"id": 2, "step": "intake"})  # the other slot still works
    time.sleep(0.05)
    assert pool.free() == 1
    release.set()
    assert pool.wait_idle(2)


def test_a_jobs_own_leftover_tabs_are_closed_when_it_ends_and_the_ids_survive_a_restart(monkeypatch, tmp_path):
    from autopilot_worker import __main__ as m

    monkeypatch.setattr(m, "_target_info", info)
    m.STEP_TABS.clear()
    m.load_step_tabs(str(tmp_path))
    closed = []

    class Tab(FakePage):
        def is_closed(self):
            return self.tid in closed

        def close(self):
            closed.append(self.tid)

    class Ctx:
        def new_page(self):
            return Tab("left")

    home = FakePage("home")
    home.context = Ctx()
    m.HomeTab(home).context.new_page()  # a step opened it and raised before closing it
    m.STEP_TABS.clear()
    assert m.load_step_tabs(str(tmp_path)) == ["left"]  # a restart still knows it is the worker's own
    assert m.end_job_tabs() == 1 and closed == ["left"]
    assert "left" not in m.STEP_TABS
    other = []
    t = threading.Thread(target=lambda: other.append(m.end_job_tabs()))
    t.start()
    t.join()
    assert other == [0]  # another job thread closes nothing of this one
    m._step_tabs_dir[0] = ""
    m.STEP_TABS.clear()



def test_a_job_end_never_closes_chromes_last_tab():
    """egm r15: when the home tab is gone, a job's last step tab is the only tab: closing it would close the Chrome window. It is
    left open and stays recorded (so it never counts as a logged-in tab, and the next start closes it)."""
    from autopilot_worker import __main__ as m

    class Ctx:
        pages = []

    class Tab:
        context = Ctx()
        shut = False

        def is_closed(self):
            return self.shut

        def close(self):
            self.shut = True

    t = Tab()
    Ctx.pages = [t]
    m.STEP_TABS.add("last")
    m._job_tabs.pages = [("last", t)]
    assert m.end_job_tabs() == 0 and not t.shut and "last" in m.STEP_TABS
    m.STEP_TABS.clear()

def test_left_step_tabs_are_closed_at_start_by_their_ids_only(monkeypatch, tmp_path):
    import json
    from autopilot_worker import __main__ as m
    from autopilot_worker import login_flow

    (tmp_path / m.STEP_TABS_FILE).write_text(json.dumps(["a", "b"]))
    seen = []
    monkeypatch.setattr(login_flow, "close_target", lambda port, tid: seen.append((port, tid)))
    cfg = Config.from_env({"WORKER_STATE": str(tmp_path), "WORKER_SLOTS": "2"})
    m._close_left_step_tabs(cfg)
    assert seen == [(9222, "a"), (9222, "b")]
    m._step_tabs_dir[0] = ""
    m.STEP_TABS.clear()


def test_without_slots_the_claim_keeps_its_old_merimen_rule():
    from autopilot_worker.jobs import claim_params

    assert claim_params(True, 1, "w")["one_chrome"] is False and claim_params(True, 1, "w")["skip_orgs"] == ""


def test_chrome_starts_without_slowing_background_tabs():
    from autopilot_worker.chrome import chrome_argv

    argv = chrome_argv("/usr/bin/chrome", 9222, "/var/lib/x/profile")
    assert {"--disable-background-timer-throttling", "--disable-renderer-backgrounding", "--disable-backgrounding-occluded-windows"} <= set(argv)


def test_one_logout_dedupe_is_only_for_slots_and_ends_with_a_relogin(tmp_path):
    from test_session_lost import CountRepo, JOB, LOGIN_PAGE
    from autopilot_worker.pipeline import Outcome

    retry = Outcome("requeue", error="report", event="Phase A not saved")
    for slots, relogin_between, want in (("1", False, 2), ("2", False, 1), ("2", True, 2)):
        loop.ORG_PUTBACKS.clear()
        loop.FORCE_RELOGIN.clear()
        loop.RELOGIN_OK.clear()
        c = Config.from_env({"WORKER_STATE": str(tmp_path), "EXT_CONNECT": "on", "MERIMEN_RELOGIN": "on", "MERIMEN_LOGIN": "on", "WORKER_SLOTS": slots})
        t = [9000.0]
        loop.check_session_after(c, CountRepo(), {**JOB, "case_id": "a"}, retry, inspect=lambda p: LOGIN_PAGE, page_for=None, seen_login=True, now=lambda: t[0])
        t[0] += 30
        if relogin_between:
            loop.RELOGIN_OK["o1"] = t[0]
        t[0] += 30
        loop.check_session_after(c, CountRepo(), {**JOB, "case_id": "b"}, retry, inspect=lambda p: LOGIN_PAGE, page_for=None, seen_login=True, now=lambda: t[0])
        assert len(loop.ORG_PUTBACKS["o1"]) == want, (slots, relogin_between)
    loop.ORG_PUTBACKS.clear()
    loop.FORCE_RELOGIN.clear()
    loop.RELOGIN_OK.clear()


def test_a_second_org_on_a_shared_chrome_is_never_logged_in(tmp_path, fresh):
    """WORKER_SLOTS > 1: the Chrome is never switched to another org's Merimen account (no re-login, never connected)."""
    cfg = Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "MERIMEN_LOGIN": "on",
                           "MERIMEN_RELOGIN": "on", "WORKER_SLOTS": "2"})

    class Shared(SessRepo):
        def chrome_taken_by_other(self, org, port):
            return True

    asked = []
    repo = Shared()
    loop.sync_sessions(cfg, repo, launch=lambda a: None, inspect=lambda p: LOGIN_PAGE, relogin=lambda org, port: asked.append(org))
    assert asked == [] and repo.sessions[-1][1]["detail"] == "shared_chrome" and repo.sessions[-1][1]["status"] == "waiting_login"
    asked.clear()
    repo = SessRepo()  # its own Chrome (or the owner): as before
    loop.sync_sessions(cfg, repo, launch=lambda a: None, inspect=lambda p: LOGIN_PAGE, relogin=lambda org, port: asked.append(org))
    assert asked == ["o1"]


@needs_pg
def test_chrome_taken_sql_matches_the_claim_rule():
    from autopilot_worker.db import to_numbered
    from autopilot_worker.jobs import CHROME_TAKEN_SQL

    q = lambda org, port=9222: dict(zip(("sql", "params"), to_numbered(CHROME_TAKEN_SQL, {"org": org, "port": port, "one_port": True, "org_ports": ""})))  # noqa: E731
    r = run([q("o1"), q("o2")], seed=ORGS_CASES + READY + sessions())
    assert r == [[[False]], [[True]]]
    r = run([q("o2", 9223)], seed=ORGS_CASES + READY + sessions(9222, 9223))
    assert r == [[[False]]]  # its own Chrome: free


@needs_pg
def test_an_org_without_a_live_case_never_owns_the_chrome():
    from autopilot_worker.db import to_numbered
    from autopilot_worker.jobs import CHROME_TAKEN_SQL

    q = lambda org: dict(zip(("sql", "params"), to_numbered(CHROME_TAKEN_SQL, {"org": org, "port": 9222, "one_port": True, "org_ports": ""})))  # noqa: E731
    seed = ["INSERT INTO organizations (id, name) VALUES ('o1', 'One'), ('o2', 'Two')",
            "INSERT INTO cases (id, org_id, plate, status, created_at) VALUES ('c3','o2','B1','phase_a', now())"]
    r = run([q("o1"), q("o2")], seed=seed + READY + sessions())
    assert r == [[[True]], [[False]]]  # o1 has no case: o2 (with a case) owns it


@needs_pg
def test_equal_upload_times_still_give_one_fixed_order():
    seed = ["INSERT INTO organizations (id, name) VALUES ('o1', 'One')",
            "INSERT INTO cases (id, org_id, plate, status, created_at) VALUES ('cb','o1','B','phase_a', '2026-01-01'), ('ca','o1','A','phase_a', '2026-01-01')",
            "INSERT INTO jobs (id, case_id, step, state, created_at) VALUES (1,'cb','intake','queued','2026-01-01'), (2,'ca','intake','queued','2026-01-01')"]
    r = run([claim("w", 5), claim("w", 5)], seed=seed)
    assert [x[0][1] for x in r] == ["ca", "cb"]


def test_an_unreadable_step_tabs_file_starts_empty(tmp_path, capsys):
    from autopilot_worker import __main__ as m

    (tmp_path / m.STEP_TABS_FILE).write_text('["a", ')
    assert m.load_step_tabs(str(tmp_path)) == []
    assert "step tabs file unreadable" in capsys.readouterr().err
    m._step_tabs_dir[0] = ""


def test_a_step_tabs_file_that_cannot_be_saved_prints_a_line(tmp_path, capsys):
    """A full or read-only state folder must show in the log (a lost id later counts as several_tabs)."""
    from autopilot_worker import __main__ as m

    m._step_tabs_dir[0] = str(tmp_path / "missing")
    try:
        m._save_step_tabs()
    finally:
        m._step_tabs_dir[0] = ""
    assert "step tabs file not saved" in capsys.readouterr().err


@needs_pg
def test_while_a_create_runs_no_second_create_is_claimed_but_later_steps_are():
    seed = ORGS_CASES + READY + sessions() + [
        "UPDATE cases SET merimen_caseid = '123456' WHERE id = 'c2'",  # c2 is made already: its Phase A is no create
        "INSERT INTO jobs (id, case_id, step, state) VALUES (2,'c1','phase_a','queued'), (3,'c2','phase_a','queued')",
    ]
    r = run([mclaim("w", no_create=True), mclaim("w", no_create=True)], seed=seed)
    assert r[0][0][0] == 3 and r[1] == []  # c1 (no Merimen case yet) waits for the running create
    r = run([mclaim("w")], seed=seed)
    assert r[0][0][0] == 2  # no create running: the case uploaded first goes first, as before


# ---------- a step tab opens only its own job's Merimen case (GPR-150-3 G1) ----------

def test_a_step_tab_may_open_only_its_own_case():
    import pytest as _pt

    from autopilot_worker import case_guard as g

    class Tab:
        url = ""

        def goto(self, url, **k):
            self.url = url

    t = g.guard_page(Tab())
    g.start("111")
    t.goto("https://www.merimen.com.my/claims/index.cfm?fusebox=MTRadjuster&caseid=111&extid=9")
    with _pt.raises(g.CaseMismatch):
        t.goto("https://www.merimen.com.my/claims/index.cfm?fusebox=MTRadjuster&caseid=222&extid=9")
    assert "caseid=111" in t.url  # the other case was never opened
    g.start(None)  # the create: no case id yet, nothing to mix up
    t.goto("https://www.merimen.com.my/claims/index.cfm?caseid=222")
    g.add("333")  # the create recorded its new case: only that one from now on
    with _pt.raises(g.CaseMismatch):
        t.goto("https://www.merimen.com.my/claims/index.cfm?caseid=222")
    g.stop()
    t.goto("https://www.merimen.com.my/claims/index.cfm?caseid=222")  # outside a job: unchecked



def test_the_document_and_photo_pages_are_checked_by_their_objid():
    import pytest as _pt

    from autopilot_worker import case_guard as g
    from autopilot_worker.merimen_docs import DOC_VIEW
    from autopilot_worker.merimen_photos import UPLOAD_PAGE

    class Tab:
        url = ""

        def goto(self, url, **k):
            self.url = url

    base = "https://www.merimen.com.my/claims/index.cfm?"
    t = g.guard_page(Tab())
    g.start("111")
    try:
        t.goto(base + DOC_VIEW.format(cid="111", ext="9"))
        t.goto(base + UPLOAD_PAGE.format(cid="111"))
        for page in (DOC_VIEW.format(cid="222", ext="9"), UPLOAD_PAGE.format(cid="222"),
                     "fusebox=SVCdoc&fuseaction=dsp_docmanage&domainid=1&objid=222&corole=4"):
            g.start("111")  # a mismatch marks the job; each page is checked on a fresh one
            with _pt.raises(g.CaseMismatch):
                t.goto(base + page)
        g.start("111")
        t.goto(base + "fusebox=X&fuseaction=dsp_other&objid=222")  # objid of another kind of page is not a case number
    finally:
        g.stop()


def test_one_relabel_or_reorder_page_at_a_time_in_the_process():
    import threading

    from autopilot_worker import merimen_photos as mp

    seen = []

    class P(mp.RealPhotos):
        def __init__(self):
            pass

        def _ids(self, case):
            return "1", "2"

        def _relabel_locked(self, cid, ext, mapping):
            seen.append(mp.RELABEL_LOCK.locked())

        def _reorder_locked(self, cid, ext, mapping):
            seen.append(mp.RELABEL_LOCK.locked())

    P().relabel({}, {})
    P().reorder({}, {})
    assert seen == [True, True] and not mp.RELABEL_LOCK.locked()
    assert isinstance(mp.RELABEL_LOCK, type(threading.Lock()))

def test_a_relabel_popup_is_recorded_as_soon_as_the_step_has_it():
    """egm r11: the Relabel/Reorder step works in its popup, not through the step tab, so the popup's tab id is recorded the moment the
    step has it (a stop during Phase B never leaves an unknown tab that counts as a second home tab)."""
    import contextlib

    from autopilot_worker import case_guard
    from autopilot_worker import merimen_photos as mp

    calls = []

    class Popup:
        def wait_for_timeout(self, ms):
            pass

        def evaluate(self, js, *a):
            calls.append("evaluate")
            return 30

    class Info:
        value = Popup()

    class Links:
        def count(self):
            return 1

        def nth(self, i):
            return self

        def click(self):
            pass

    class Tab:
        def locator(self, sel):
            return Links()

        @contextlib.contextmanager
        def expect_popup(self, timeout=None):
            yield Info()

    class MP:
        tabs = []

        def docview(self, cid, ext):
            return Tab()

        def ms(self, n):
            return n

    p = mp.RealPhotos.__new__(mp.RealPhotos)
    p.mp = MP()
    before = case_guard._ON_USE[0]
    case_guard.on_use(lambda: calls.append("recorded"))
    try:
        target, n = p._relabel_page("1", "2")
    finally:
        case_guard._ON_USE[0] = before
    assert n == 30 and calls[0] == "recorded" and "evaluate" in calls



def test_the_document_upload_and_workshop_popups_are_recorded_as_soon_as_the_step_has_them():
    """egm r14: the document upload and the create's workshop search also work in a popup of their own, so a stop there never leaves
    an unknown tab behind either."""
    import contextlib

    import pytest as _pt

    from autopilot_worker import case_guard
    from autopilot_worker import merimen_create as mc
    from autopilot_worker import merimen_docs as md

    calls = []

    class Stop(Exception):
        pass

    class Popup:
        def on(self, *a):
            calls.append("used")
            raise Stop()

        def close(self):
            pass

    class Info:
        value = Popup()

    class Btn:
        first = property(lambda self: self)

        def click(self, **k):
            pass

    class Tab:
        def get_by_role(self, *a, **k):
            return Btn()

        def locator(self, sel):
            return Btn()

        @contextlib.contextmanager
        def expect_popup(self, timeout=None):
            yield Info()

    class MP:
        def docview(self, cid, ext):
            return Tab()

        def ms(self, n):
            return n

        def close_tab(self, t):
            pass

    before = case_guard._ON_USE[0]
    case_guard.on_use(lambda: calls.append("recorded"))
    try:
        with _pt.raises(Stop):
            md._upload_one(MP(), "1", "2", "/x.pdf", "Doc")
        assert calls == ["recorded", "used"]
        calls.clear()
        c = mc.MerimenCreate(None)
        c.cur = Tab()
        spec = type("S", (), {"workshop_name": "ABC Motor"})()
        rep = mc.CreateReport()
        c._workshop(spec, rep)  # the stand-in popup fails at its first use: the create gives up the search
        assert calls == ["recorded", "used"] and rep.problems == ["workshop_popup"]
    finally:
        case_guard._ON_USE[0] = before

def test_only_one_slots_worker_per_state_folder(tmp_path):
    import pytest as _pt

    from autopilot_worker import __main__ as m

    cfg = Config.from_env({"WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "WORKER_SLOTS": "2"})
    try:
        assert m._one_slots_process(cfg) is True
        with _pt.raises(SystemExit) as e:
            m._one_slots_process(cfg)  # a second slots worker refuses to start
        assert "worker_slots.lock" in str(e.value)  # it names the lock file the other worker holds (egm r12)
        assert m._one_slots_process(cfg, hold=False) is False  # a WORKER_SLOTS=1 start leaves the running worker's tabs alone
    finally:
        for f in m._SLOTS_LOCK:
            f.close()
        m._SLOTS_LOCK.clear()
    assert m._one_slots_process(cfg, hold=False) is True  # gone: free again



def test_second_auto_worker_on_the_host_is_refused_across_state_folders(tmp_path, monkeypatch):
    """Plan #254: with WORKER_CHROME_AUTO=on, a second worker with ANOTHER state folder and another static port, sharing only
    WORKER_LOCK_DIR, is refused by the host-wide auto lock (the message names it). Control: with the switch off it starts."""
    import pytest as _pt

    from autopilot_worker import __main__ as m

    monkeypatch.setenv("WORKER_LOCK_DIR", str(tmp_path / "locks"))
    monkeypatch.setenv("WORKER_CHROME_AUTO", "on")
    one = Config.from_env({"WORKER_STATE": str(tmp_path / "s1"), "CHROME_BIN": "/usr/bin/true", "WORKER_SLOTS": "2",
                           "WORKER_ACCOUNTS": "main:9322"})
    two = Config.from_env({"WORKER_STATE": str(tmp_path / "s2"), "CHROME_BIN": "/usr/bin/true", "WORKER_SLOTS": "2",
                           "WORKER_ACCOUNTS": "other:9333"})
    try:
        assert m._one_slots_process(one) is True
        with _pt.raises(SystemExit) as e:
            m._one_slots_process(two)
        assert "autopilot-worker-chrome-auto.lock" in str(e.value)
        monkeypatch.setenv("WORKER_CHROME_AUTO", "off")
        assert m._one_slots_process(two, hold=False) is True  # switch off: only its own folder and port, both free
    finally:
        for f in m._SLOTS_LOCK:
            f.close()
        m._SLOTS_LOCK.clear()


def test_a_lock_file_that_cannot_be_opened_names_the_file_not_another_worker(tmp_path, monkeypatch):
    import pytest as _pt

    from autopilot_worker import __main__ as m

    lock_dir = tmp_path / "locks"
    lock_dir.mkdir()
    (lock_dir / "autopilot-worker-chrome-9222.lock").mkdir()  # cannot be opened as a file
    monkeypatch.setenv("WORKER_LOCK_DIR", str(lock_dir))
    cfg = Config.from_env({"WORKER_STATE": str(tmp_path / "st"), "CHROME_BIN": "/usr/bin/true", "WORKER_SLOTS": "2"})
    with _pt.raises(SystemExit) as e:
        m._one_slots_process(cfg)
    assert "cannot open the worker lock file" in str(e.value) and "another worker" not in str(e.value)
    assert m._SLOTS_LOCK == []

# ---------- review round 1 (egm) ----------

def test_a_second_orgs_login_check_never_types_into_a_shared_chrome(tmp_path, fresh):
    cfg = Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "WORKER_SLOTS": "2"})

    class VRepo:
        finished = None

        def claim_verify(self, skip=()):
            return {"org_id": "o2"}

        def chrome_taken_by_other(self, org, port):
            return True

        def owner_email(self, org):
            return None

        def finish_verify(self, org, decision, **k):
            VRepo.finished = decision

    typed = []
    loop._verify_wait.clear()
    loop.verify_once(cfg, VRepo(), lambda user, password, port: typed.append(port), b"k" * 32)
    assert typed == [] and VRepo.finished["release"] and VRepo.finished["reason"] == "shared_chrome"
    loop._verify_wait.clear()


def test_the_pool_never_starts_a_job_twice_and_knows_a_claimed_create(capsys):
    from autopilot_worker.pool import JobPool

    gate = threading.Event()
    pool = JobPool(2, lambda job, d, extra: gate.wait(5), make_driver=lambda: object())
    pool.submit({"id": 1, "step": "phase_a", "create": True})
    assert pool.has(1) and pool.create_running()
    with pytest.raises(RuntimeError):
        pool.submit({"id": 1, "step": "phase_a", "create": True})
    gate.set()
    assert pool.wait_idle(5) and not pool.create_running()
    out = capsys.readouterr().out
    assert "job 1 phase_a start" in out and "job 1 phase_a end" in out  # the trial reads the overlap from these lines


def test_slots_one_keeps_popups_as_tabs_and_slots_keep_a_lone_home_tab_opened_from_a_link(monkeypatch):
    from autopilot_worker import __main__ as m

    monkeypatch.setattr(m, "_target_info", info)
    m.STEP_TABS.clear()
    home, linked = FakePage("home"), FakePage("linked", opener="someone")
    assert m.not_step_tabs([home, linked], info=info, chain=False) == [home, linked]  # WORKER_SLOTS=1: several_tabs as before
    assert m.not_step_tabs([linked], info=info) == [linked]  # slots, one tab: a home tab opened from a link still works
    step = m.HomeTab(home).context.new_page()
    child = FakePage("child", opener=step.tid)
    grandchild = FakePage("grandchild", opener="child")
    assert m.not_step_tabs([child, grandchild], info=info) == []  # a popup of a step tab (and its popup) is never the home tab
    m.STEP_TABS.clear()


def test_the_home_tab_is_read_only():
    from autopilot_worker import __main__ as m

    home = m.HomeTab(FakePage("home"))
    assert home.url
    for name in ("goto", "click", "fill", "reload", "evaluate", "close"):
        with pytest.raises(m.HomeTabWrite):
            getattr(home, name)


def test_a_case_mismatch_ends_the_job_for_a_person_and_is_not_swallowed():
    from autopilot_worker import case_guard as g

    assert not issubclass(g.CaseMismatch, Exception)  # the steps' own `except Exception` never turns it into a retry
    try:
        try:
            raise g.CaseMismatch("case_mismatch")
        except Exception:  # noqa: BLE001
            raise AssertionError("swallowed")
    except g.CaseMismatch:
        pass


def test_waiting_for_another_create_gives_its_try_back():
    from autopilot_worker.pipeline import Outcome
    from autopilot_worker.store import PgRepo

    class Db:
        def __init__(self):
            self.sql = []

        def batch(self, st, *a, **k):
            self.sql += list(st)
            return []

        def execute(self, *a, **k):
            return []

    repo = PgRepo.__new__(PgRepo)
    repo.db = Db()
    repo.apply({"id": 7, "case_id": "c", "org_id": "o", "attempts": 9, "step": "phase_a"},
               Outcome("requeue", error="create_busy", event="Waiting for another case to be created in Merimen first"))
    text = " ".join(s for s, _ in repo.db.sql)
    assert "attempts = GREATEST(attempts - 1, 0)" in text and "'failed'" not in text


def test_stop_seconds_stay_below_the_supervisor_timeout(tmp_path):
    c = Config.from_env({"WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "WORKER_STOP_SECONDS": "300"})
    assert c.stop_seconds == 85


def test_any_worker_refuses_to_start_beside_a_slots_worker(tmp_path):
    from autopilot_worker import __main__ as m

    cfg = Config.from_env({"WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "WORKER_SLOTS": "2"})
    try:
        assert m._one_slots_process(cfg)
        assert m._one_slots_process(cfg, hold=False) is False  # the lock is taken: a second worker is refused
    finally:
        for f in m._SLOTS_LOCK:
            f.close()
        m._SLOTS_LOCK.clear()


# ---------- egm round 1 / plan review round 4 (GPR-150-4, DPR-150-4) ----------

def test_a_tab_a_person_opened_from_the_home_tab_still_stops_the_pick(monkeypatch):
    from autopilot_worker import __main__ as m

    monkeypatch.setattr(m, "_target_info", info)
    m.STEP_TABS.clear()
    home = FakePage("home")
    by_hand = FakePage("hand-popup", opener="home")  # target=_blank or a middle click from the home tab keeps the opener
    assert m.not_step_tabs([home, by_hand], info=info) == [home, by_hand]  # two tabs: several_tabs, the #147 safe stop
    m.STEP_TABS.clear()


def test_a_job_end_closes_the_popups_its_step_tabs_left_open_also_after_the_step_closed_its_tab(monkeypatch):
    from autopilot_worker import __main__ as m

    class Pg:
        def __init__(self, tid):
            self.tid, self.opener, self.closed, self.handlers = tid, None, False, {}
            self.context = self

        def on(self, name, fn):
            self.handlers[name] = fn

        def new_page(self):
            return Pg("s1")

        def is_closed(self):
            return self.closed

        def close(self):
            self.closed = True

    monkeypatch.setattr(m, "_target_info", info)
    m.STEP_TABS.clear()
    m._job_tabs.pages = []
    home = Pg("home")
    step = m._StepContext(home).new_page()  # a step opens its tab (guarded) from the home tab's context
    real = step._real if hasattr(step, "_real") else step
    pop = Pg("p1")
    real.handlers["popup"](pop)  # the step's upload opens a popup
    grand = Pg("p2")
    pop.handlers["popup"](grand)  # and that popup one more
    real.close()  # the step closes its own tab, the popups stay
    other = Pg("s2")
    assert m.end_job_tabs() == 2
    assert pop.closed and grand.closed and not other.closed and not home.closed
    m.STEP_TABS.clear()


def test_a_popup_of_a_step_tab_is_recorded_in_the_file_at_the_next_use_of_the_tab(monkeypatch, tmp_path):
    import json as _json

    from autopilot_worker import __main__ as m
    from autopilot_worker import case_guard as g

    class Pg(FakePage):
        def __init__(self, tid):
            super().__init__(tid)
            self.handlers = {}
            self.context = self

        def on(self, name, fn):
            self.handlers.setdefault(name, []).append(fn)

        def new_page(self):
            return Pg("s1")

        def is_closed(self):
            return False

        def wait_for_timeout(self, ms):
            return None

        def goto(self, url, **k):
            self.url = url

    monkeypatch.setattr(m, "_target_info", info)
    monkeypatch.setattr(m, "_step_tabs_dir", [str(tmp_path)])
    monkeypatch.setattr(g, "_ON_USE", [m.record_job_tabs])
    m.STEP_TABS.clear()
    m._job_tabs.pages = []
    step = m._StepContext(Pg("home")).new_page()
    for fn in step._real.handlers["popup"]:
        fn(Pg("p1"))  # a Relabel popup: no Chrome call in the event handler
    assert "p1" not in m.STEP_TABS
    step.wait_for_timeout(1)  # the step's next use of its tab, in its own thread
    assert {"s1", "p1"} <= m.STEP_TABS
    assert {"s1", "p1"} <= set(_json.load(open(tmp_path / m.STEP_TABS_FILE)))  # a kill now leaves nothing unknown behind
    m.end_job_tabs()
    assert not m.STEP_TABS
    m._job_tabs.pages = []


def test_the_home_tab_allows_only_reading_its_address_and_opening_a_new_tab():
    from autopilot_worker import __main__ as m

    home = m.HomeTab(FakePage("home"))
    assert home.url and home.context.new_page()
    for name in ("locator", "get_by_role", "keyboard", "mouse", "main_frame", "frames", "expect_navigation", "route"):
        with pytest.raises(m.HomeTabWrite):
            getattr(home, name)
    for name in ("pages", "close"):
        with pytest.raises(m.HomeTabWrite):
            getattr(home.context, name)  # context.pages[i] would reach the home tab, context.close() every tab
    assert not issubclass(m.HomeTabWrite, Exception)  # a step's `except Exception` never swallows it
    m.STEP_TABS.clear()


def test_a_finished_create_lets_the_next_create_be_claimed_while_its_phase_a_goes_on():
    import threading as _th

    from autopilot_worker import pool as pl

    gate, inside = _th.Event(), _th.Event()

    def run_one(job, driver, extra):
        pl.create_done()  # the create let the lock go; the report, documents and photos follow
        inside.set()
        gate.wait(5)

    pool = JobPool(2, run_one, make_driver=lambda: object())
    pool.submit({"id": 1, "step": "phase_a", "create": True, "org_id": "o"})
    assert inside.wait(5)
    assert not pool.create_running()  # the claim may take the next create now
    assert pool.busy_orgs() == {"o"}
    gate.set()
    assert pool.wait_idle(5)


def test_a_checks_job_does_not_count_as_a_merimen_step():
    import threading as _th

    gate = _th.Event()
    pool = JobPool(1, lambda job, d, e: gate.wait(5), make_driver=lambda: object())
    pool.submit({"id": 1, "step": "checks", "org_id": "o"})
    assert pool.busy_orgs() == set()  # it only waits: no keepalive pause, no re-login wait for it
    assert pool.running_ids() == [1]
    gate.set()
    assert pool.wait_idle(5)


def test_waiting_for_another_create_leaves_the_case_as_it_was_and_is_no_logout():
    from autopilot_worker import loop
    from autopilot_worker.pipeline import Outcome
    from autopilot_worker.store import PgRepo

    class Db:
        def __init__(self):
            self.sql = []

        def batch(self, st, *a, **k):
            self.sql += list(st)
            return []

    repo = PgRepo.__new__(PgRepo)
    repo.db = Db()
    busy = Outcome("requeue", error="create_busy", event="Waiting for another case to be created in Merimen first")
    repo.apply({"id": 7, "case_id": "c", "org_id": "o", "attempts": 1, "step": "phase_a"}, busy)
    assert not any(st.lstrip().startswith("UPDATE cases") for st, _ in repo.db.sql)  # the case's error is not overwritten
    assert not loop._may_come_from_logout({"step": "phase_a"}, busy, seen_login=True)


@needs_pg
def test_the_chrome_owner_never_changes_while_its_merimen_step_runs():
    from autopilot_worker.db import to_numbered
    from autopilot_worker.jobs import CHROME_TAKEN_SQL

    q = lambda org: dict(zip(("sql", "params"), to_numbered(CHROME_TAKEN_SQL, {"org": org, "port": 9222, "one_port": True, "org_ports": ""})))  # noqa: E731
    seed = ["INSERT INTO organizations (id, name) VALUES ('o1', 'One'), ('o2', 'Two')",
            "INSERT INTO cases (id, org_id, plate, status, created_at) VALUES ('c1','o1','A1','phase_a', now() - interval '1 day'),"
            " ('c3','o2','B1','phase_a', now())",
            "INSERT INTO jobs (id, case_id, step, state) VALUES (5,'c3','phase_b','running')"]
    r = run([q("o1"), q("o2")], seed=seed + READY + sessions())
    assert r == [[[True]], [[False]]]  # o1's case is older, but o2's step runs now: o2 keeps the Chrome until it ends


def test_a_click_or_redirect_to_another_case_stops_the_next_action_and_ends_the_job():
    import pytest as _pt

    from autopilot_worker import case_guard as g

    handlers = {}

    class Tab:
        url = "https://www.merimen.com.my/claims/index.cfm?caseid=111"

        def on(self, name, fn):
            handlers[name] = fn

        def goto(self, url, **k):
            self.url = url

        def click(self, sel):
            self.url = "https://www.merimen.com.my/claims/index.cfm?caseid=222"  # a link that led to another case

        def locator(self, sel):
            return sel

    g.start("111", 5)
    t = g.guard_page(Tab())
    t.click("a.next")  # the click itself was on the own case
    with _pt.raises(g.CaseMismatch):
        t.locator("#save")  # the next use of the tab stops
    assert g.mismatched()
    g.start("111", 6)  # a new job starts clean
    assert not g.mismatched()

    class Frame:
        parent_frame = None
        url = "https://www.merimen.com.my/claims/index.cfm?caseid=333"

    handlers["framenavigated"](Frame())  # a redirect seen as it happens: the job is marked, run_job ends it as case_mismatch
    assert g.mismatched()

    class Popup:
        url = "https://www.merimen.com.my/claims/index.cfm?caseid=111"

        def on(self, name, fn):
            pass

    g.start("111", 7)
    handlers["popup"](Popup())
    assert not g.mismatched()  # a popup on the own case is fine
    Popup.url = "https://www.merimen.com.my/claims/index.cfm?caseid=444"
    handlers["popup"](Popup())
    assert g.mismatched()
    g.stop()


def test_every_driver_attribute_has_a_threading_model():
    import re as _re
    from pathlib import Path

    from autopilot_worker import __main__ as m
    from autopilot_worker.pool import PER_JOB, SHARED

    names = set(m._CdpDriver("s").__dict__)
    src = Path(m.__file__).read_text() + Path(m.__file__).with_name("loop.py").read_text() + Path(m.__file__).with_name("pipeline.py").read_text()
    names |= set(_re.findall(r"\bdriver\.([a-z_][a-z0-9_]*) = ", src))
    assert names <= SHARED | PER_JOB, names - SHARED - PER_JOB
    assert not SHARED & PER_JOB


# ---------- egm round 3 ----------

def _run_one(tmp_path, monkeypatch, behaviour, step="phase_a", attempts=1):
    """run_job with a step that does `behaviour()` (a fake handle_job): what outcome is written."""

    from autopilot_worker import loop
    from autopilot_worker.pipeline import Driver, Outcome

    applied = []

    class Repo:
        def load(self, case_id):
            return {"id": "c1", "org_id": "o1", "status": "phase_a", "plate": "A1", "case_data": {}, "photos": [], "files": []}

        def was_put_back(self, job): return False
        def gate(self, org, env_on): return "off"
        def session_status(self, org): return "idle"
        def touch(self, *a, **k): return True
        def apply(self, job, outcome, guard=None): applied.append(outcome)
        def __getattr__(self, name): return lambda *a, **k: None

    def fake_handle(*a, **k):
        behaviour()
        return Outcome("done", event="ok")

    monkeypatch.setattr(loop, "handle_job", fake_handle)
    c = Config.from_env({"WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true"})
    loop.run_job(c, Repo(), {"id": 7, "case_id": "c1", "step": step, "attempts": attempts, "org_id": "o1"}, inspect=lambda p: None,
                 namer=None, driver=Driver(), download=lambda *a: None)
    return applied[-1]


def test_a_crash_of_the_worker_s_own_code_is_tried_again_and_only_the_last_one_is_the_crash_line(tmp_path, monkeypatch):
    """Owner 2026-12-22: nothing waits for a person because our code broke. The web lets a case be deleted by the exact crash line
    (case-delete.ts), so a run that is put back never writes it."""
    from autopilot_worker.jobs import MAX_TRIES, PHOTO_TRIES, WORKER_ERROR

    for step, last, line in (("phase_a", MAX_TRIES, "Phase A interrupted (something broke on our side). It runs again by itself."),
                             ("phase_b", MAX_TRIES, "Phase B interrupted (something broke on our side). It runs again by itself."),
                             ("checks", MAX_TRIES, None), ("photo_model", PHOTO_TRIES, None)):
        for attempts, state, event in ((1, "requeue", line), (last - 1, "requeue", line), (last, "failed", WORKER_ERROR)):
            o = _run_one(tmp_path, monkeypatch, lambda: 1 / 0, step=step, attempts=attempts)
            assert (o.job_state, o.event) == (state, event), (step, attempts)


def test_run_job_ends_a_job_whose_tab_was_sent_to_another_case(tmp_path, monkeypatch):
    from autopilot_worker import case_guard as g

    class Frame:
        parent_frame = None
        url = "https://www.merimen.com.my/claims/index.cfm?caseid=999"

    def step():  # the step's tab was redirected to another case, and the step itself returned normally
        g.add("111")
        g._flag(g._MINE.st) if g._other(g._MINE.st, Frame.url) else None

    out = _run_one(tmp_path, monkeypatch, step)
    assert out.job_state == "failed" and out.error == "case_mismatch" and out.case_status == "waiting_user"


def test_a_step_that_fails_after_its_tab_was_sent_to_another_case_is_not_retried(tmp_path, monkeypatch):
    from autopilot_worker import case_guard as g

    def step():  # a redirect marked the job, then the step's next wait timed out with a plain error
        g.add("111")
        g._flag(g._MINE.st)
        raise TimeoutError("locator timed out")

    out = _run_one(tmp_path, monkeypatch, step)
    assert out.job_state == "failed" and out.error == "case_mismatch"


def test_run_job_ends_a_job_that_tried_to_change_the_home_tab(tmp_path, monkeypatch):
    from autopilot_worker import __main__ as m

    def step():
        try:
            m.HomeTab(FakePage("home")).locator("#x")
        except Exception:  # noqa: BLE001  (a step's own handler: it must not swallow it)
            raise AssertionError("swallowed")

    out = _run_one(tmp_path, monkeypatch, step)
    assert out.job_state == "failed" and out.error == "home_tab_write"


def test_a_tab_opened_from_a_step_tab_is_recorded_and_cannot_reach_the_home_tab(monkeypatch):
    from autopilot_worker import __main__ as m

    class Tab(FakePage):
        def goto(self, url, **k):
            self.url = url

    class Ctx:
        def __init__(self):
            self.n = 0

        def new_page(self):
            self.n += 1
            return Tab(f"t{self.n}")

    monkeypatch.setattr(m, "_target_info", info)
    m.STEP_TABS.clear()
    sc = m._StepContext(Ctx())
    tab = sc.new_page()
    second = tab.context.new_page()  # through the step tab's own context
    assert {"t1", "t2"} <= m.STEP_TABS and second is not None
    with pytest.raises(m.HomeTabWrite):
        tab.context.pages  # noqa: B018
    m.end_job_tabs()
    m.STEP_TABS.clear()


def test_two_workers_on_one_chrome_are_refused_even_with_different_state_folders(tmp_path, monkeypatch):
    from autopilot_worker import __main__ as m

    monkeypatch.setenv("WORKER_LOCK_DIR", str(tmp_path))
    a = Config.from_env({"WORKER_STATE": str(tmp_path / "a"), "CHROME_BIN": "/usr/bin/true", "WORKER_SLOTS": "2"})
    b = Config.from_env({"WORKER_STATE": str(tmp_path / "b"), "CHROME_BIN": "/usr/bin/true"})
    try:
        assert m._one_slots_process(a)
        assert m._one_slots_process(b, hold=False) is False  # same Chrome port 9222, other state folder
    finally:
        for f in m._SLOTS_LOCK:
            f.close()
        m._SLOTS_LOCK.clear()
    assert m._one_slots_process(b, hold=False) is True


def test_a_bad_login_never_pauses_a_job_another_slot_is_running():
    # a row paused under a running job would be resumed later and run its Merimen step a second time (I2); the claim already
    # takes no Merimen step while the login is blocked
    from autopilot_worker.store import pause_statements

    sql = pause_statements("o1", "bad login")[0][0]
    assert "state = 'queued'" in sql and "'running'" not in sql
    import inspect

    from autopilot_worker import store

    src = inspect.getsource(store.PgRepo.apply)
    assert "WHERE state = 'queued' AND id <> %s" in src and "state IN ('queued', 'running') AND id <>" not in src


def test_live_writes_with_several_jobs_per_org_and_no_slots_refuse_to_start(tmp_path):
    from autopilot_worker import __main__ as m

    base = {"WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "MERIMEN_WRITES": "on", "WORKER_SUBMIT": "on"}
    with pytest.raises(SystemExit):
        m.refuse_unsafe_start(Config.from_env({**base, "ORG_CONCURRENCY": "2"}))
    m.refuse_unsafe_start(Config.from_env({**base, "ORG_CONCURRENCY": "2", "WORKER_SLOTS": "2"}))  # slots: one process, allowed
    m.refuse_unsafe_start(Config.from_env({**base}))  # one job per org: as before
    m.refuse_unsafe_start(Config.from_env({"WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "ORG_CONCURRENCY": "2"}))  # no writes


def test_the_stop_waits_at_most_the_stop_seconds_for_a_running_job():
    import threading as _t
    import time as _time

    from autopilot_worker.pool import JobPool

    release = _t.Event()
    pool = JobPool(2, lambda job, driver, extra: release.wait(5), make_driver=lambda: object())
    pool.submit({"id": 1, "step": "phase_a"})
    t0 = _time.monotonic()
    assert pool.wait_idle(0.3) is False  # still running after the stop time: the process exits and cuts it off
    assert _time.monotonic() - t0 < 1.0
    release.set()
    assert pool.wait_idle(2) is True


@needs_pg
def test_a_login_blocked_or_a_port_lost_under_a_running_step_never_hands_the_chrome_over():
    """egm r5 B1: the owner's saved login turns blocked, or its row loses the port, while its Merimen step still runs: the other org
    on that Chrome still does not own it until the step ends."""
    from autopilot_worker.db import to_numbered
    from autopilot_worker.jobs import CHROME_TAKEN_SQL

    q = lambda org: dict(zip(("sql", "params"), to_numbered(CHROME_TAKEN_SQL, {"org": org, "port": 9222, "one_port": True, "org_ports": ""})))  # noqa: E731
    running = ["INSERT INTO jobs (id, case_id, step, state) VALUES (5,'c1','phase_a','running')"]
    blocked = ["UPDATE merimen_credentials SET blocked = true WHERE org_id = 'o1'"]
    no_port = ["UPDATE worker_sessions SET port = NULL WHERE org_id = 'o1'"]
    for extra in (blocked, no_port, blocked + no_port):
        r = run([q("o2")], seed=ORGS_CASES + READY + sessions() + running + extra)
        assert r == [[[True]]], extra  # o1's step runs: o2 never gets this Chrome
        r = run([q("o2")], seed=ORGS_CASES + READY + sessions() + extra)
        assert r == [[[False]]], extra  # no step of o1 runs: as before, a blocked o1 (or one with no port) does not count


def test_an_org_that_saw_no_sharer_yet_is_asked_again_before_its_relogin(tmp_path, fresh):
    """egm r5 M1: on a fresh start the first org in the loop sees a sharer whose row has no port yet; the re-login is asked again
    once every port is written, so the Chrome is never logged into the org that does not own it."""
    cfg = Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "MERIMEN_LOGIN": "on",
                           "MERIMEN_RELOGIN": "on", "WORKER_SLOTS": "2"})

    class Later(SessRepo):
        n = 0

        def chrome_taken_by_other(self, org, port):
            self.n += 1
            return self.n > 1  # free in the loop (the sharer had no port), taken when asked again

    asked = []
    repo = Later()
    loop.sync_sessions(cfg, repo, launch=lambda a: None, inspect=lambda p: LOGIN_PAGE, relogin=lambda org, port: asked.append(org))
    assert asked == [] and repo.sessions[-1][1]["detail"] == "shared_chrome"


def test_no_milestone_screenshot_after_a_tab_went_to_another_case():
    from autopilot_worker import case_guard as g

    src = (pathlib.Path(__file__).resolve().parents[1] / "autopilot_worker" / "__main__.py").read_text()
    i = src.index("if own_only:")
    assert src.index("case_guard.mismatched()", i) < src.index("own_open_step_tab()", i)  # checked before the tab is used
    g.start("111", 9)
    g._MINE.st["bad"] = True
    assert g.mismatched()
    g.start("111", 10)


def test_a_phase_a_with_writes_off_lets_the_next_create_be_claimed(monkeypatch):
    from autopilot_worker import pool as pl
    from autopilot_worker.__main__ import _CdpDriver as RealDriver

    monkeypatch.delenv("MERIMEN_DRYRUN", raising=False)
    job = {"id": 1, "step": "phase_a", "create": True}
    pl._CURRENT.job = job
    try:
        RealDriver.dry_run(RealDriver.__new__(RealDriver), "A", ())
        assert job.get("create_done") is True
    finally:
        pl._CURRENT.job = None


def test_session_tabs_reads_the_home_tab_and_only_step_tabs_left_is_logged_out(tmp_path, monkeypatch):
    """egm r5 M3: the real page provider's session look, through a fake Playwright."""
    import sys as _sys
    import types

    from autopilot_worker import __main__ as m

    URL = "https://www.merimen.com.my/claims/index.cfm?CFID=1&CFTOKEN=2&USID=3&RID=4"

    class Cdp:
        def __init__(self, tid):
            self.tid = tid

        def send(self, name):
            return {"targetInfo": {"targetId": self.tid}}

        def detach(self):
            pass

    class Box:
        def __init__(self, shown):
            self.first = self
            self.shown = shown

        def is_visible(self):
            return self.shown

    class Page:
        def __init__(self, tid, box=False):
            self.url, self.tid, self.box, self.context = URL, tid, box, self

        def new_cdp_session(self, pg):
            return Cdp(pg.tid)

        def locator(self, sel):
            return Box(self.box)

    tabs = []

    class Browser:
        @property
        def contexts(self):
            return [types.SimpleNamespace(pages=list(tabs))]

    class PW:
        chromium = types.SimpleNamespace(connect_over_cdp=lambda url: Browser())

        def start(self):
            return self

        def stop(self):
            pass

    fake = types.ModuleType("playwright.sync_api")
    fake.sync_playwright = lambda: PW()
    monkeypatch.setitem(_sys.modules, "playwright", types.ModuleType("playwright"))
    monkeypatch.setitem(_sys.modules, "playwright.sync_api", fake)
    monkeypatch.setattr(m, "STEP_TABS", {"s"})
    for slots, open_tabs, want in (("2", [Page("h"), Page("s", box=True)], [False]),  # the home tab decides, not a step tab's form
                                   ("2", [Page("s")], [True]),  # only step tabs left: logged out
                                   ("1", [Page("s", box=True)], [True]),  # one tab at slots 1: read as before
                                   ("1", [Page("s")], [False])):
        tabs[:] = open_tabs
        cfg = Config.from_env({"WORKER_STATE": str(tmp_path), "WORKER_SLOTS": slots})
        assert m._page_provider(cfg).session_tabs("o1") == want, (slots, want)


def test_a_live_create_keeps_no_create_on_until_its_create_ends(monkeypatch):
    """egm r6 B3: with live writes the dry pass before save() must not end `no_create`; only the create itself does."""
    from autopilot_worker import pool as pl
    from autopilot_worker.__main__ import _CdpDriver

    for k, v in (("MERIMEN_WRITES", "on"), ("WORKER_SUBMIT", "on")):
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("MERIMEN_DRYRUN", raising=False)
    monkeypatch.delenv("MERIMEN_CREATE_ONLY_CASE", raising=False)
    job = {"id": 1, "step": "phase_a", "create": True}
    pl._CURRENT.job = job
    try:
        d = _CdpDriver.__new__(_CdpDriver)
        d.case = {"id": "c1"}
        _CdpDriver.dry_run(d, "A", ())
        assert not job.get("create_done")  # still on: the claim takes no second create before this one runs
        monkeypatch.setenv("MERIMEN_CREATE_ONLY_CASE", "other")
        _CdpDriver.dry_run(d, "A", ())
        assert job.get("create_done") is True  # this case is not the supervised one: nothing is created, so it ends at once
    finally:
        pl._CURRENT.job = None


def test_every_pymupdf_use_holds_the_one_process_lock():
    """egm r7: PyMuPDF is not thread-safe; with slots two jobs could render at once. Every module that opens a PDF with fitz does it
    only inside a function entered under mupdf.LOCK."""
    import re

    root = pathlib.Path(__file__).resolve().parents[1] / "autopilot_worker"
    users = sorted(p.name for p in root.glob("*.py") if re.search(r"\bfitz\.open\(", p.read_text()))
    assert users == ["jev_pages.py", "merimen_docs.py"], users  # a new user of fitz must take the lock too, then be added here
    docs = (root / "merimen_docs.py").read_text()
    assert "with LOCK:" in docs[docs.index("def shrink("):docs.index("def _shrink(")]
    jev = (root / "jev_pages.py").read_text()
    i = jev.index("return _run(jev, case")
    assert "with LOCK:" in jev[i - 300:i]
    assert "_run(" not in jev.replace("def _run(", "").replace("return _run(jev, case", "")  # _run is called only there


def test_a_new_login_is_never_checked_on_a_chrome_another_user_is_on_even_as_owner(tmp_path, fresh):
    """egm r7 B1: o2's first case is older (it would own the Chrome), but o1 is already logged in there: o2's new login is not checked
    on that Chrome, so it can never pass on o1's live session and take the Chrome over."""
    cfg = Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "WORKER_SLOTS": "2"})

    class VRepo:
        finished = None

        def claim_verify(self, skip=()):
            return {"org_id": "o2"}

        def chrome_taken_by_other(self, org, port):
            return False  # o2 would be the owner by first case

        def chrome_used_by_other(self, org, port):
            return True  # o1 is on that Chrome

        def owner_email(self, org):
            return None

        def finish_verify(self, org, decision, **k):
            VRepo.finished = decision

    typed = []
    loop._verify_wait.clear()
    loop.verify_once(cfg, VRepo(), lambda user, password, port: typed.append(port), b"k" * 32)
    assert typed == [] and VRepo.finished["reason"] == "shared_chrome"
    loop._verify_wait.clear()


@needs_pg
def test_chrome_used_sql_sees_any_other_user_on_the_port():
    from autopilot_worker.db import to_numbered
    from autopilot_worker.jobs import CHROME_USED_SQL

    q = lambda org, port=9222, org_ports="", one_port=True: dict(zip(("sql", "params"), to_numbered(  # noqa: E731
        CHROME_USED_SQL, {"org": org, "port": port, "org_ports": org_ports, "one_port": one_port})))
    pending = ["UPDATE merimen_credentials SET verify_state = 'queued' WHERE org_id = 'o2'"]  # o2's login is new, not checked yet
    r = run([q("o2"), q("o1"), q("o2", 9223)], seed=ORGS_CASES + READY + sessions() + pending)
    assert r == [[[True]], [[True]], [[False]]]  # o1 (checked) is on 9222; o2's login is still being checked, it counts too; 9223 is free
    # a fresh start: o1 (checked, logged in on 9222) has no port on its row yet, so the check of o2's new login waits for it
    noport = ["UPDATE worker_sessions SET port = NULL WHERE org_id = 'o1'"]
    r = run([q("o2")], seed=ORGS_CASES + READY + sessions() + pending + noport)
    assert r == [[[True]]]
    # several Chromes: a portless o1 counts only on the Chrome the config gives it, never on another user's own Chrome (egm r11)
    r = run([q("o2", 9223, org_ports="o1:9222,o2:9223", one_port=False), q("o2", 9222, org_ports="o1:9222,o2:9222", one_port=False)],
            seed=ORGS_CASES + READY + sessions() + pending + noport)
    assert r == [[[False]], [[True]]]


def test_the_config_port_map_names_each_mapped_user_and_whether_there_is_one_chrome():
    """egm r11/r12: the ownership queries count a portless row only on the Chrome the config gives that user."""
    from autopilot_worker.jobs import port_map
    from autopilot_worker.store import PgRepo

    assert port_map({"a": 9222}, {}) == {"one_port": True, "org_ports": ""}
    assert port_map({"a": 9222, "b": 9223}, {"o1": "a", "o2": "b", "o3": "gone"}) == {"one_port": False, "org_ports": "o1:9222,o2:9223"}
    seen = []

    class Db:
        def execute(self, sql, params):
            seen.append(params)
            return [] if "SKIP LOCKED" in sql else [[False]]

    repo = PgRepo("", db=Db())
    repo.set_ports({"a": 9222, "b": 9223}, {"o2": "b"})
    repo.chrome_used_by_other("o1", 9222)
    repo.chrome_taken_by_other("o1", 9222)
    repo.claim(ext_connect=True, worker_id="w", one_chrome=True)
    assert all(p["one_port"] is False and p["org_ports"] == "o2:9223" for p in seen) and len(seen) == 3


def test_the_slots_main_loop_fills_free_slots_and_gives_back_a_claim_it_cannot_start(tmp_path):
    """egm r11: the claim pass of the slots main loop. Every free slot gets a job; a running create (or one holding the create lock)
    asks the claim for no second create; a claim of a job a slot still holds, or one that returns after the stop signal, is given back
    with its try and nothing more is claimed in that pass."""
    import threading

    from autopilot_worker import __main__ as m

    cfg = Config.from_env({"WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "WORKER_SLOTS": "3"})

    class Pool:
        def __init__(self, free, creating=False, held=()):
            self.n, self.creating, self.held, self.started = free, creating, set(held), []

        def free(self):
            return self.n - len(self.started)

        def create_running(self):
            return self.creating

        def running(self):
            return []

        def running_ids(self):
            return []

        def has(self, jid):
            return jid in self.held

        def submit(self, job, relogin_ready=False):
            self.started.append(job["id"])

    class Repo:
        def __init__(self, ids, stop=None):
            self.ids, self.stop, self.no_create, self.given = list(ids), stop, [], []

        def claim(self, **k):
            self.no_create.append(k["no_create"])
            if self.stop is not None:
                self.stop.set()  # the stop signal comes while this claim runs
            return {"id": self.ids.pop(0)} if self.ids else None

        def give_back(self, jid, worker):
            self.given.append(jid)

    go = threading.Event()
    pool, repo = Pool(3), Repo([1, 2, 3, 4])
    m.fill_slots(cfg, repo, pool, go, relogin_ready=False, skip_orgs=list)
    assert pool.started == [1, 2, 3] and repo.given == [] and repo.no_create == [False] * 3

    pool, repo = Pool(2, creating=True), Repo([5])
    m.fill_slots(cfg, repo, pool, go, relogin_ready=False, skip_orgs=list)
    assert repo.no_create == [True, True] and pool.started == [5]

    with m._CREATE_LOCK:
        pool, repo = Pool(1), Repo([6])
        m.fill_slots(cfg, repo, pool, go, relogin_ready=False, skip_orgs=list)
    assert repo.no_create == [True]

    pool, repo = Pool(2, held={7}), Repo([7, 8])
    m.fill_slots(cfg, repo, pool, go, relogin_ready=False, skip_orgs=list)
    assert repo.given == [7] and pool.started == []

    stop = threading.Event()
    pool, repo = Pool(2), Repo([9, 10], stop=stop)
    m.fill_slots(cfg, repo, pool, stop, relogin_ready=False, skip_orgs=list)
    assert repo.given == [9] and pool.started == []



@needs_pg
def test_a_portless_user_with_a_running_step_owns_only_the_chrome_the_config_gives_it():
    """egm r12: user 1 lost its port (gate) while its Phase A runs. It still owns its own Chrome, but never user 2's own Chrome."""
    from autopilot_worker.db import to_numbered
    from autopilot_worker.jobs import CHROME_TAKEN_SQL

    q = lambda org, port, org_ports="", one_port=True: dict(zip(("sql", "params"), to_numbered(  # noqa: E731
        CHROME_TAKEN_SQL, {"org": org, "port": port, "org_ports": org_ports, "one_port": one_port})))
    seed = ORGS_CASES + READY + sessions() + [
        "UPDATE worker_sessions SET port = NULL WHERE org_id = 'o1'",
        "UPDATE worker_sessions SET port = 9223 WHERE org_id = 'o2'",
        "INSERT INTO jobs (case_id, step, state, locked_by, locked_at) VALUES ('c1', 'phase_a', 'running', 'w', now())",
    ]
    two = "o1:9222,o2:9223"
    r = run([q("o2", 9223, two, False), q("o2", 9222, two, False), q("o2", 9223)], seed=seed)
    assert r == [[[False]], [[True]], [[True]]]  # not on o2's own Chrome; on o1's Chrome yes; one Chrome: every portless runner counts


@needs_pg
def test_a_stopped_user_hands_the_chrome_on_once_its_merimen_steps_are_done():
    """egm r13: user 1 (first case, ok login) stopped its worker session, which keeps the old port. User 2 must get the Chrome, and
    its new login must be checked, unless a Merimen step of user 1 still runs."""
    from autopilot_worker.db import to_numbered
    from autopilot_worker.jobs import CHROME_TAKEN_SQL, CHROME_USED_SQL

    def q(sql):
        return dict(zip(("sql", "params"), to_numbered(sql, {"org": "o2", "port": 9222, "org_ports": "", "one_port": True})))

    stopped = ORGS_CASES + READY + sessions() + [
        "UPDATE worker_sessions SET status = 'stopped', wanted = 'stop' WHERE org_id = 'o1'",
        "INSERT INTO jobs (id, case_id, step, state) VALUES (2,'c3','phase_a','queued')",
    ]
    r = run([q(CHROME_TAKEN_SQL), q(CHROME_USED_SQL), mclaim("w")], seed=stopped)
    assert r[0] == [[False]] and r[1] == [[False]] and r[2][0][0] == 2
    running = stopped + ["INSERT INTO jobs (id, case_id, step, state, locked_by, locked_at) VALUES (1,'c1','phase_b','running','w',now())"]
    r = run([q(CHROME_TAKEN_SQL), q(CHROME_USED_SQL), mclaim("w")], seed=running)
    assert r[0] == [[True]] and r[1] == [[True]] and r[2] == []


def test_a_slow_claim_is_logged(tmp_path, monkeypatch, capsys):
    """egm r15: the claim's cost grows with the queue; one that takes over 2 s prints `slow claim` (in the hourly grep)."""
    import threading

    from autopilot_worker import __main__ as m

    cfg = Config.from_env({"WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "WORKER_SLOTS": "2"})
    clock = iter([0.0, 3.5, 10.0, 10.5])
    monkeypatch.setattr(m.time, "monotonic", lambda: next(clock))

    class Pool:
        started = []

        def free(self):
            return 2 - len(self.started)

        def create_running(self):
            return False

        def running(self):
            return []

        def running_ids(self):
            return []

        def has(self, jid):
            return False

        def submit(self, job, relogin_ready=False):
            self.started.append(job["id"])

    class Repo:
        ids = [1]

        def claim(self, **k):
            return {"id": self.ids.pop(0)} if self.ids else None

    m.fill_slots(cfg, Repo(), Pool(), threading.Event(), relogin_ready=False, skip_orgs=list)
    err = capsys.readouterr().err
    assert err.count("slow claim") == 1 and "slow claim 3.5 s" in err


# ---------- egm round 16 ----------

def test_a_case_mismatch_or_home_tab_write_sets_the_fuse(tmp_path, monkeypatch):
    """egm r16: the first wrong-case or home-tab event stops all further Merimen claims in this process, not only that one job."""
    from autopilot_worker import __main__ as m
    from autopilot_worker import case_guard as g

    def step():
        g.add("111")
        g._flag(g._MINE.st)

    assert not g.FUSE.is_set()
    _run_one(tmp_path, monkeypatch, step)
    assert g.FUSE.is_set()
    g.FUSE.clear()

    def home():
        m.HomeTab(FakePage("home")).locator("#x")

    _run_one(tmp_path, monkeypatch, home)
    assert g.FUSE.is_set()


def test_after_the_fuse_no_merimen_step_is_claimed(tmp_path, capsys):
    import threading

    from autopilot_worker import __main__ as m
    from autopilot_worker import case_guard as g

    cfg = Config.from_env({"WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "WORKER_SLOTS": "2", "EXT_CONNECT": "on"})
    seen = []

    class Pool:
        def free(self):
            return 1

        def create_running(self):
            return False

        def running(self):
            return []

        def running_ids(self):
            return []

    class Repo:
        def claim(self, **k):
            seen.append(k["ext_connect"])
            return None

    m.fill_slots(cfg, Repo(), Pool(), threading.Event(), relogin_ready=False, skip_orgs=list)
    g.trip("case_mismatch")
    g.trip("case_mismatch")  # printed once
    m.fill_slots(cfg, Repo(), Pool(), threading.Event(), relogin_ready=False, skip_orgs=list)
    assert seen == [cfg.ext_connect, False] and cfg.ext_connect
    assert capsys.readouterr().err.count("merimen fuse: case_mismatch") == 1


def test_the_upload_popup_is_checked_before_anything_is_put_in_it():
    """egm r16: a document-upload popup that opened on another case stops before the file is chosen or the upload starts."""
    import contextlib

    import pytest as _pt

    from autopilot_worker import case_guard as g
    from autopilot_worker import merimen_docs as md

    did = []

    class Popup:
        url = "https://www.merimen.com.my/claims/index.cfm?fuseaction=dsp_docupload&objid=999"

        def on(self, *a):
            pass

        def wait_for_timeout(self, *a):
            pass

        def locator(self, sel):
            did.append("file")
            raise AssertionError("used")

        def close(self):
            pass

    class Info:
        value = Popup()

    class Btn:
        first = property(lambda self: self)

        def click(self, **k):
            pass

    class Tab:
        def get_by_role(self, *a, **k):
            return Btn()

        @contextlib.contextmanager
        def expect_popup(self, timeout=None):
            yield Info()

    class MP:
        def docview(self, cid, ext):
            return Tab()

        def ms(self, v):
            return v

        def close_tab(self, t):
            pass

    g.start("111", job_id=7)
    try:
        with _pt.raises(g.CaseMismatch):
            md._upload_one(MP(), "111", "e", "/x.pdf", "Other")
        assert did == []
    finally:
        g.stop()


def test_the_photo_page_is_checked_before_a_save():
    import pytest as _pt

    from autopilot_worker import case_guard as g
    from autopilot_worker import merimen_photos as mph

    class Target:
        url = "https://www.merimen.com.my/claims/index.cfm?fuseaction=dsp_docmanage&objid=999"

        def evaluate(self, *a):
            raise AssertionError("saved")

    g.start("111", job_id=7)
    try:
        with _pt.raises(g.CaseMismatch):
            mph.RealPhotos._save(object(), Target())
    finally:
        g.stop()


# ---------- egm round 17 ----------

LIVE_PAGE = {"urls": ["https://www.merimen.com.my/claims/index.cfm?CFID=1&RID=2"], "has_password": False}


def test_a_chrome_that_holds_another_orgs_session_never_serves_this_org(tmp_path, fresh):
    """egm r17: the Chrome owner can change without a re-login (a stopped user, a gate turned off). The worker records whose session
    a Chrome holds; another org on it is never counted connected or logged in until that Chrome shows no logged-in tab."""
    cfg = Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "MERIMEN_LOGIN": "on",
                           "MERIMEN_RELOGIN": "on", "WORKER_SLOTS": "2"})

    class Org(SessRepo):
        def __init__(self, org):
            super().__init__()
            self.org = org

        def wanted(self):
            return [{"org_id": self.org, "account_key": "default", "status": "waiting_login", "wanted": "start", "port": 9222}]

        def chrome_taken_by_other(self, org, port):
            return False  # B dropped out: by the claim's rule A owns the Chrome now

    b = Org("oB")
    loop.sync_sessions(cfg, b, launch=lambda a: None, inspect=lambda p: LIVE_PAGE)
    assert loop.SESSION_HOLDER == {9222: "oB"}
    assert (tmp_path / "chrome_holder.json").exists()

    asked = []
    a = Org("oA")
    loop.sync_sessions(cfg, a, launch=lambda a_: None, inspect=lambda p: LIVE_PAGE, relogin=lambda org, port: asked.append(org))
    assert a.sessions[-1][1]["detail"] == "shared_chrome" and a.sessions[-1][1]["status"] == "waiting_login" and asked == []

    loop._holder_file[0] = ""  # a restart reads the file again
    loop.SESSION_HOLDER.clear()
    loop.sync_sessions(cfg, a, launch=lambda a_: None, inspect=lambda p: LIVE_PAGE, relogin=lambda org, port: asked.append(org))
    assert a.sessions[-1][1]["detail"] == "shared_chrome" and asked == []

    # egm r20: no logged-in address does not prove that no account is live (a step tab left open, a page without the marks):
    # the record stays, A still waits and nothing is typed
    loop.sync_sessions(cfg, a, launch=lambda a_: None, inspect=lambda p: LOGIN_PAGE, relogin=lambda org, port: asked.append(org))
    assert asked == [] and loop.SESSION_HOLDER == {9222: "oB"} and a.sessions[-1][1]["detail"] == "shared_chrome"


def test_a_login_check_never_runs_on_a_chrome_holding_another_orgs_session(tmp_path, fresh):
    cfg = Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "WORKER_SLOTS": "2"})
    loop.load_holders(cfg)
    loop.SESSION_HOLDER[9222] = "oB"

    class VRepo:
        finished = None

        def claim_verify(self, skip=()):
            return {"org_id": "oA"}

        def chrome_taken_by_other(self, org, port):
            return False

        def chrome_used_by_other(self, org, port):
            return False

        def owner_email(self, org):
            return None

        def finish_verify(self, org, decision, **k):
            VRepo.finished = decision

    typed = []
    loop._verify_wait.clear()
    loop.verify_once(cfg, VRepo(), lambda user, password, port: typed.append(port), b"k" * 32)
    assert typed == [] and VRepo.finished["reason"] == "shared_chrome"
    loop._verify_wait.clear()


def test_a_holder_check_that_fails_is_its_own_reason_and_never_files_no_chrome(tmp_path, fresh):
    """review r19: a DB blip during the holder check puts the login check back as holder_unknown, never as shared_chrome, so three
    blips never mail the operator that the firm has no Chrome of its own."""
    from autopilot_worker import alerts

    cfg = Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "WORKER_SLOTS": "2"})
    loop.load_holders(cfg)

    class VRepo:
        finished = None

        def claim_verify(self, skip=()):
            return {"org_id": "oA"}

        def chrome_used_by_other(self, org, port):
            raise RuntimeError("db blip")

        def chrome_taken_by_other(self, org, port):
            raise RuntimeError("db blip")

        def owner_email(self, org):
            return None

        def finish_verify(self, org, decision, **k):
            VRepo.finished = decision

    loop._verify_wait.clear()
    for _ in range(4):
        loop._verify_wait.get("oA", {})["until"] = 0
        loop.verify_once(cfg, VRepo(), lambda user, password, port: None, b"k" * 32)
        assert VRepo.finished["reason"] == "holder_unknown"
    assert "oA" not in alerts.NO_CHROME
    loop._verify_wait.clear()


def test_a_holder_lookup_whose_login_list_fails_is_holder_unknown(tmp_path, fresh):
    """review r20: others_on_port swallows a failed login_orgs read (None): that too is holder_unknown, never shared_chrome."""
    from autopilot_worker import alerts

    cfg = Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "WORKER_SLOTS": "2"})
    loop.load_holders(cfg)
    loop.SESSION_HOLDER.clear()

    class VRepo:
        finished = None

        def claim_verify(self, skip=()):
            return {"org_id": "oA"}

        def chrome_used_by_other(self, org, port):
            return False

        def chrome_taken_by_other(self, org, port):
            return False

        def login_orgs(self):
            raise RuntimeError("db blip")

        def owner_email(self, org):
            return None

        def finish_verify(self, org, decision, **k):
            VRepo.finished = decision

    loop._verify_wait.clear()
    for _ in range(4):
        loop._verify_wait.get("oA", {})["until"] = 0
        loop.verify_once(cfg, VRepo(), lambda user, password, port: None, b"k" * 32)
        assert VRepo.finished["reason"] == "holder_unknown"
    assert "oA" not in alerts.NO_CHROME
    loop._verify_wait.clear()


def test_no_chrome_needs_three_put_backs_of_the_same_reason(tmp_path, fresh):
    """review r20: two holder_unknown then two shared_chrome is not three in a row; a third shared_chrome is."""
    from autopilot_worker import alerts

    cfg = Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "WORKER_SLOTS": "2"})
    loop.load_holders(cfg)
    answers = iter(["boom", "boom", True, True, True])

    class VRepo:
        def claim_verify(self, skip=()):
            return {"org_id": "oZ"}

        def chrome_used_by_other(self, org, port):
            a = next(answers)
            if a == "boom":
                raise RuntimeError("db blip")
            return a

        def chrome_taken_by_other(self, org, port):
            return False

        def owner_email(self, org):
            return None

        def finish_verify(self, org, decision, **k):
            pass

    loop._verify_wait.clear()
    for i in range(5):
        loop._verify_wait.get("oZ", {})["until"] = 0
        loop.verify_once(cfg, VRepo(), lambda user, password, port: None, b"k" * 32)
        assert ("oZ" in alerts.NO_CHROME) == (i == 4), i
    loop._verify_wait.clear()


def test_the_one_slot_loop_also_obeys_the_fuse(tmp_path):
    from autopilot_worker import case_guard as g

    cfg = Config.from_env({"WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "EXT_CONNECT": "on"})
    seen = []

    class Repo:
        def claim(self, **k):
            seen.append(k["ext_connect"])
            return None

    import autopilot_worker.loop as lp

    orig = lp.housekeeping
    lp.housekeeping = lambda *a, **k: None
    try:
        g.trip("case_mismatch")
        lp.tick(cfg, Repo(), launch=None, inspect=None, namer=None, driver=None, download=None)
    finally:
        lp.housekeeping = orig
    assert seen == [False]


# ---------- egm round 18 ----------

def test_a_chrome_that_does_not_answer_keeps_the_session_holder(tmp_path, fresh):
    """egm r18: an unanswered /json/list is not known, never read as logged out: the other org's record stays."""
    cfg = Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "MERIMEN_LOGIN": "on",
                           "MERIMEN_RELOGIN": "on", "WORKER_SLOTS": "2"})

    class Org(SessRepo):
        def wanted(self):
            return [{"org_id": "oA", "account_key": "default", "status": "waiting_login", "wanted": "start", "port": 9222}]

        def chrome_taken_by_other(self, org, port):
            return False

    loop.load_holders(cfg)
    loop.SESSION_HOLDER[9222] = "oB"
    asked = []
    a = Org()
    loop.sync_sessions(cfg, a, launch=lambda a_: None, inspect=lambda p: None, running=lambda p: True,
                       relogin=lambda org, port: asked.append(org))
    assert loop.SESSION_HOLDER == {9222: "oB"} and a.sessions[-1][1]["detail"] == "shared_chrome" and asked == []
    loop.sync_sessions(cfg, a, launch=lambda a_: None, inspect=lambda p: LIVE_PAGE, relogin=lambda org, port: asked.append(org))
    assert loop.SESSION_HOLDER == {9222: "oB"} and asked == []


def test_one_slot_forgets_the_session_holder(tmp_path, fresh):
    """egm r18: at 1 slot the record is not kept up to date, so it is removed; slots > 1 later start from a fresh record."""
    import json

    (tmp_path / "chrome_holder.json").write_text(json.dumps({"9222": "oB"}))
    cfg = Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true"})
    loop.sync_sessions(cfg, SessRepo(), launch=lambda a: None, inspect=lambda p: LIVE_PAGE)
    assert not (tmp_path / "chrome_holder.json").exists() and loop.SESSION_HOLDER == {}


# ---------- egm round 20 ----------

class _PortOrgs(SessRepo):
    def __init__(self, org, logins):
        super().__init__()
        self.org, self.logins = org, logins

    def wanted(self):
        return [{"org_id": self.org, "account_key": "default", "status": "waiting_login", "wanted": "start", "port": 9222}]

    def chrome_taken_by_other(self, org, port):
        return False

    def login_orgs(self):
        return self.logins


def _slots_cfg(tmp_path):
    return Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "MERIMEN_LOGIN": "on",
                            "MERIMEN_RELOGIN": "on", "WORKER_SLOTS": "2"})


def test_no_holder_and_another_login_on_that_chrome_records_nobody(tmp_path, fresh):
    """egm r20: after a 1-slot spell (no record) the Chrome may hold any user's session; with another org that can have been
    logged in there, nobody is recorded or counted connected, even the Chrome owner, and nothing is typed."""
    cfg = _slots_cfg(tmp_path)
    asked = []
    a = _PortOrgs("oA", ["oA", "oB"])
    loop.sync_sessions(cfg, a, launch=lambda a_: None, inspect=lambda p: LIVE_PAGE, relogin=lambda org, port: asked.append(org))
    assert loop.SESSION_HOLDER == {} and a.sessions[-1][1]["detail"] == "shared_chrome" and asked == []
    loop.sync_sessions(cfg, a, launch=lambda a_: None, inspect=lambda p: LOGIN_PAGE, relogin=lambda org, port: asked.append(org))
    assert loop.SESSION_HOLDER == {} and a.sessions[-1][1]["detail"] == "shared_chrome" and asked == []


class _Taken(_PortOrgs):
    """chrome_taken_by_other answers these one after the other, the last one again and again."""

    def __init__(self, org, *answers):
        super().__init__(org, [org])
        self.answers = answers

    def chrome_taken_by_other(self, org, port):
        now, self.answers = self.answers[0], self.answers[1:] or self.answers
        return now


@pytest.mark.parametrize("where", ["taken", "holder", "not_known_whose", "taken_before_the_relogin"])
def test_a_chrome_that_holds_another_firms_login_is_told_on_the_firms_cases_after_ten_minutes(tmp_path, fresh, where):
    """Its row said waiting_login for ever, so the website wrote "Working..." on the firm's cases without end, while the operator got his mail
    after ten minutes. The website reads waiting_chrome (web/src/lib/ext/chrome-wait.ts)."""
    from autopilot_worker import alerts

    cfg, t, seen = _slots_cfg(tmp_path), [1000.0], []
    loop.load_holders(cfg)
    if where == "holder":
        loop._set_holder(9222, "oB")
    while t[0] <= 1000 + 660:
        repo = {"taken": lambda: _Taken("oA", True), "holder": lambda: _PortOrgs("oA", ["oA"]), "not_known_whose": lambda: _PortOrgs("oA", ["oA", "oB"]),
                "taken_before_the_relogin": lambda: _Taken("oA", False, True)}[where]()
        loop.sync_sessions(cfg, repo, launch=lambda a: None, inspect=lambda p: LOGIN_PAGE, relogin=lambda org, port: {}["typed"], now=lambda: t[0])
        row = repo.sessions[-1][1]
        assert row["detail"] == "shared_chrome" and row["port"] == 9222 and row["account"] == "default"
        seen.append(row["status"])
        t[0] += 60
    assert seen == ["waiting_login"] * 10 + ["waiting_chrome"] * 2 and alerts.NO_CHROME == {"oA": "shared_chrome"}


def test_no_holder_and_only_this_org_records_it(tmp_path, fresh):
    cfg = _slots_cfg(tmp_path)
    a = _PortOrgs("oA", ["oA"])
    loop.sync_sessions(cfg, a, launch=lambda a_: None, inspect=lambda p: LIVE_PAGE)
    assert loop.SESSION_HOLDER == {9222: "oA"} and a.sessions[-1][1]["status"] == "connected"


def test_an_org_of_another_chrome_does_not_block_the_record(tmp_path, fresh):
    cfg = Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "WORKER_SLOTS": "2",
                           "WORKER_ACCOUNTS": "a:9222,b:9223", "WORKER_ORG_ACCOUNTS": "oA:a,oB:b"})

    class R(_PortOrgs):
        def wanted(self):
            return [{"org_id": "oA", "account_key": "a", "status": "waiting_login", "wanted": "start", "port": 9222}]

    loop.sync_sessions(cfg, R("oA", ["oA", "oB"]), launch=lambda a_: None, inspect=lambda p: LIVE_PAGE)
    assert loop.SESSION_HOLDER == {9222: "oA"}


def test_an_unknown_login_list_leaves_the_org_as_it_is(tmp_path, fresh):
    cfg = _slots_cfg(tmp_path)

    class R(_PortOrgs):
        def login_orgs(self):
            raise RuntimeError("db down")

    r = R("oA", [])
    loop.sync_sessions(cfg, r, launch=lambda a_: None, inspect=lambda p: LIVE_PAGE)
    # egm r21: never left as it was: an earlier `connected` would let the claim take a Merimen step into that Chrome
    assert loop.SESSION_HOLDER == {} and r.sessions[-1][1]["status"] == "waiting_login"
    assert r.sessions[-1][1]["detail"] == "chrome_not_known"


def test_a_login_check_with_no_holder_and_another_login_types_nothing(tmp_path, fresh):
    cfg = Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "WORKER_SLOTS": "2"})

    class VRepo:
        finished = None

        def claim_verify(self, skip=()):
            return {"org_id": "oA"}

        def chrome_taken_by_other(self, org, port):
            return False

        def chrome_used_by_other(self, org, port):
            return False

        def login_orgs(self):
            return ["oA", "oB"]

        def owner_email(self, org):
            return None

        def finish_verify(self, org, decision, **k):
            VRepo.finished = decision

    typed = []
    loop._verify_wait.clear()
    loop.verify_once(cfg, VRepo(), lambda user, password, port: typed.append(port), b"k" * 32)
    assert typed == [] and VRepo.finished["reason"] == "shared_chrome"
    loop._verify_wait.clear()


@needs_pg
def test_the_login_orgs_query_lists_every_session_row_and_saved_login():
    from autopilot_worker.store import PgRepo

    import re as _re
    seen = []

    class Db:
        def execute(self, sql, params=None):
            seen.append(sql)
            return []

    PgRepo("", db=Db()).login_orgs()
    sql = seen[0]
    seed = ["INSERT INTO organizations (id, name) VALUES ('o1', 'One'), ('o2', 'Two'), ('o3', 'Three')",
            "INSERT INTO worker_sessions (org_id, status, wanted) VALUES ('o1', 'stopped', 'none')",
            "INSERT INTO merimen_credentials (org_id, username_hint, wrapped_dek, dek_nonce, username_ct, username_nonce, password_ct, "
            "password_nonce, verify_state, blocked) VALUES ('o2','h','x','x','x','x','x','x','bad', true)"]
    r = run([{"sql": sql}], seed=seed)
    assert sorted((x[0], x[1]) for x in r[0]) == [("o1", None), ("o2", None)] and not _re.search(r"%\(", sql)


# ---------- egm round 21 ----------

def test_an_ownership_read_that_fails_sets_the_row_not_connected(tmp_path, fresh):
    cfg = _slots_cfg(tmp_path)

    class R(_PortOrgs):
        def chrome_taken_by_other(self, org, port):
            raise RuntimeError("db down")

    r = R("oA", ["oA"])
    loop.sync_sessions(cfg, r, launch=lambda a_: None, inspect=lambda p: LIVE_PAGE)
    assert r.sessions[-1][1]["status"] == "waiting_login" and r.sessions[-1][1]["detail"] == "chrome_not_known"


def test_a_row_that_still_names_this_port_blocks_the_record(tmp_path, fresh):
    """egm r21: oB is mapped to another Chrome now, but its row still names 9222, where it may have been logged in."""
    cfg = Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "WORKER_SLOTS": "2",
                           "WORKER_ACCOUNTS": "a:9222,b:9223", "WORKER_ORG_ACCOUNTS": "oA:a,oB:b"})

    class R(_PortOrgs):
        def wanted(self):
            return [{"org_id": "oA", "account_key": "a", "status": "waiting_login", "wanted": "start", "port": 9222}]

    r = R("oA", [("oA", 9222), ("oB", 9222)])
    loop.sync_sessions(cfg, r, launch=lambda a_: None, inspect=lambda p: LIVE_PAGE)
    assert loop.SESSION_HOLDER == {} and r.sessions[-1][1]["detail"] == "shared_chrome"
    r2 = R("oA", [("oA", 9222), ("oB", 9223)])
    loop.sync_sessions(cfg, r2, launch=lambda a_: None, inspect=lambda p: LIVE_PAGE)
    assert loop.SESSION_HOLDER == {9222: "oA"}


def test_a_holder_file_that_cannot_be_removed_is_tried_again(tmp_path, fresh, monkeypatch):
    import json
    import os as _os

    (tmp_path / "chrome_holder.json").write_text(json.dumps({"9222": "oB"}))
    cfg = Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true"})
    real = _os.remove
    calls = []

    def fail_once(path):
        calls.append(path)
        if len(calls) == 1:
            raise PermissionError("no")
        real(path)

    monkeypatch.setattr(loop.os, "remove", fail_once)
    loop.forget_holders(cfg)
    assert (tmp_path / "chrome_holder.json").exists()
    loop.forget_holders(cfg)
    assert not (tmp_path / "chrome_holder.json").exists() and len(calls) == 2
    loop.forget_holders(cfg)
    assert len(calls) == 2  # removed: not tried again


@needs_pg
def test_the_claim_cost_seed_claims_nothing_until_the_one_row_is_added(capsys):
    """egm r21-r23: the step 3 claim-cost script (worker/autopilot_worker/claim_cost.py) runs as printed: its seed loads, `empty`
    claims nothing (its check prints no row), `one` claims its intake job (its check prints only cc4_x), and both can run twice."""
    from autopilot_worker import claim_cost as cc

    def printed(what):
        assert cc.main(["claim_cost", what]) == 0
        out = capsys.readouterr().out.strip()
        assert out.endswith(";")
        return [x.strip() for x in out[:-1].split(";\n")]

    seed, empty, one = printed("seed"), printed("empty"), printed("one")
    assert seed == cc.seed_sql() and empty[0].startswith("EXPLAIN ANALYZE ") and one[-2].startswith("EXPLAIN ANALYZE ")
    steps = [{"sql": x} for x in empty + empty + one + one]
    r = run(steps, seed=seed)
    n_e, n_o = len(empty), len(one)
    assert r[n_e - 1] == [] and r[2 * n_e - 1] == []
    assert [tuple(x) for x in r[2 * n_e + n_o - 1]] == [("cc4_x",)] and [tuple(x) for x in r[-1]] == [("cc4_x",)]
    # every seeded user reaches its per-job subquery (no_create is off) and is stopped there: lift that one stop, and that
    # user's create is claimed
    for lift, org in (("DELETE FROM jobs WHERE case_id = 'cc1_2' AND state = 'running'", "cc1"),  # jobs-per-org count
                      ("DELETE FROM worker_sessions WHERE org_id = 'cc1'", "cc2"),  # Chrome ownership (cc1 no longer on 9222)
                      ("DELETE FROM merimen_workshops WHERE org_id = 'cc3' AND slot = 2", "cc3")):  # workshop gate
        r = run([{"sql": lift}, {"sql": cc.claim_sql()}], seed=seed)
        assert len(r[-1]) == 1 and r[-1][0][4] == org and r[-1][0][2] == "phase_a" and r[-1][0][5] is True, (org, r[-1])

def test_a_holder_file_that_cannot_be_removed_is_reported_again_each_hour(tmp_path, fresh, monkeypatch, capsys):
    """egm r22: while the removal keeps failing the line comes back at most once an hour, so every hourly log check sees it."""
    import json

    (tmp_path / "chrome_holder.json").write_text(json.dumps({"9222": "oB"}))
    cfg = Config.from_env({"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true"})

    def fail(path):
        raise PermissionError("no")

    clock = [10_000.0]
    monkeypatch.setattr(loop.os, "remove", fail)
    monkeypatch.setattr(loop.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(loop, "_holder_warned", [0.0])
    loop.forget_holders(cfg)
    clock[0] += 60
    loop.forget_holders(cfg)
    assert capsys.readouterr().err.count("chrome holder file not removed") == 1
    clock[0] += 3600
    loop.forget_holders(cfg)
    assert capsys.readouterr().err.count("chrome holder file not removed") == 1


def test_the_lease_thread_prints_the_late_job_line_once_at_every_slot_count(capsys):
    """egm r24: a job past WORKER_JOB_MAX_SECONDS is named by its own lease thread, so the line also shows in the one-job loop
    (no pool) and while the main loop is stuck; once per run."""
    import time as _t

    class R:
        def touch_job(self, *a):
            pass

        def heartbeat(self, *a, **k):
            pass

    with loop.LeaseKeeper(R(), 7, "w1", 900, step="phase_a", warn_after=0.02, every=0.01):
        _t.sleep(0.2)
    err = capsys.readouterr().err
    assert err.count("job 7 phase_a still running after 0 s (lease thread)") == 1


def test_mac_scripts_create_new_cases_side_by_side(monkeypatch):
    from autopilot_worker import __main__ as m

    monkeypatch.delenv("WORKER_MAC_SCRIPTS", raising=False)
    assert m._creates_one_at_a_time()  # the worker's own create step: one at a time (plan #150 G1)
    monkeypatch.setenv("WORKER_MAC_SCRIPTS", "on")
    assert not m._creates_one_at_a_time()  # createpar2 makes every plate at once on the owner's Mac too


@needs_pg
def test_auto_chromes_two_users_never_block_each_other():
    """Plan #254: WORKER_CHROME_AUTO=on with ONE static Chrome (the owner's). Each auto user has its own proven port; a portless
    user with a running step never blocks another user's own auto Chrome (one_port is off in auto mode)."""
    from autopilot_worker.chrome_ports import key_for
    from autopilot_worker.db import to_numbered
    from autopilot_worker.jobs import CHROME_TAKEN_SQL, port_map

    k1, k2 = key_for("o1"), key_for("o2")
    pm = port_map({"main": 9322, k1: 51000, k2: 51001}, {"owner": "main", "o1": k1, "o2": k2}, auto=True)
    assert pm["one_port"] is False and "o1:51000" in pm["org_ports"] and "o2:51001" in pm["org_ports"]
    only_static = port_map({"main": 9322}, {"owner": "main"}, auto=True)
    assert only_static["one_port"] is False  # before any auto Chrome runs: an unmapped user never counts on the owner's Chrome

    q = lambda org, port, ports: dict(zip(("sql", "params"), to_numbered(CHROME_TAKEN_SQL, {"org": org, "port": port, **ports})))  # noqa: E731
    seed = ORGS_CASES + READY + sessions() + [
        "UPDATE worker_sessions SET port = NULL WHERE org_id = 'o1'",
        "UPDATE worker_sessions SET port = 51001 WHERE org_id = 'o2'",
        "INSERT INTO jobs (case_id, step, state, locked_by, locked_at) VALUES ('c1', 'phase_a', 'running', 'w', now())",
        "INSERT INTO jobs (case_id, step, state) VALUES ('c3', 'phase_a', 'queued')",
    ]
    from autopilot_worker.jobs import CLAIM_SQL, claim_params

    sql, args = to_numbered(CLAIM_SQL, claim_params(True, 3, "w", one_chrome=True, ports=pm))
    sql1, args1 = to_numbered(CLAIM_SQL, claim_params(True, 3, "w", one_chrome=True, ports={"one_port": True, "org_ports": ""}))
    r = run([q("o2", 51001, pm), q("o2", 51000, pm), q("o2", 51001, only_static), {"sql": sql, "params": args}], seed=seed)
    blocked = run([{"sql": sql1, "params": args1}], seed=seed)
    assert r[:3] == [[[False]], [[True]], [[False]]]
    assert blocked == [[]]  # control: with the old one-Chrome rule user 1's running step blocks user 2
    # the claim itself: user 1 (portless, a step running) never blocks user 2's queued Phase A on user 2's own auto Chrome
    assert r[3] and r[3][0][0] is not None


@needs_pg
def test_auto_chrome_queries_on_a_real_schema():
    """Plan #254: the four reads of auto mode (work, saved logins, newest job, orgs on the static ports) on the real tables."""
    from autopilot_worker.db import to_numbered
    from autopilot_worker.store import PgRepo

    got = []

    class Db:
        def execute(self, sql, params=()):
            got.append(dict(zip(("sql", "params"), to_numbered(sql, params))))
            return []

    repo = PgRepo("", db=Db())
    repo.chrome_work()
    repo.credential_orgs()
    repo.last_job_at()
    repo.orgs_on_ports([9322, 9222])
    seed = ORGS_CASES + READY + sessions(9222, 51000) + [
        "INSERT INTO organizations (id, name) VALUES ('o3', 'Three'), ('o4', 'Four')",
        "INSERT INTO cases (id, org_id, plate, status) VALUES ('c4','o3','C1','phase_b'), ('c5','o4','D1','phase_a')",
        "UPDATE cases SET deleted_at = now() WHERE id = 'c5'",
        # o1: queued Phase A (work); o2: queued Phase B without photos done (not work); o3: Phase B, photos done (work);
        # o4: deleted case (not work)
        "INSERT INTO jobs (case_id, step, state) VALUES ('c1','phase_a','queued'), ('c3','phase_b','queued'), ('c4','phase_b','queued'),"
        " ('c5','phase_a','queued'), ('c2','checks','queued')",
        "UPDATE cases SET photos_done_at = now() WHERE id = 'c4'",
        "INSERT INTO merimen_credentials (org_id, username_hint, wrapped_dek, dek_nonce, username_ct, username_nonce, password_ct, "
        "password_nonce, verify_state) VALUES ('o4','u','a','b','c','d','e','f','queued'), ('o3','u','a','b','c','d','e','f','ok')",
        "INSERT INTO ext_org_settings (org_id, enabled, consent_reference) VALUES ('o3', true, 'ref')",
        "INSERT INTO ext_consents (org_id, user_id, wording_version) VALUES ('o3', 'u1', 'v1')",
        # o5: a queued Phase A but no consent: the claim would never take it, so it never holds a Chrome
        "INSERT INTO organizations (id, name) VALUES ('o5', 'Five')",
        "INSERT INTO cases (id, org_id, plate, status) VALUES ('c6','o5','E1','phase_a')",
        "INSERT INTO jobs (case_id, step, state) VALUES ('c6','phase_a','queued')",
        "INSERT INTO merimen_credentials (org_id, username_hint, wrapped_dek, dek_nonce, username_ct, username_nonce, password_ct, "
        "password_nonce, verify_state) VALUES ('o5','u','a','b','c','d','e','f','ok')",
        # o6: everything ready, but two workshops and the case's workshop not confirmed: the claim waits for the user's Confirm
        "INSERT INTO organizations (id, name) VALUES ('o6', 'Six'), ('o7', 'Seven')",
        "INSERT INTO merimen_workshops (org_id, slot, name) VALUES ('o6', 1, 'W1'), ('o6', 2, 'W2')",
        "INSERT INTO cases (id, org_id, plate, status) VALUES ('c7','o6','F1','phase_a'), ('c8','o7','G1','phase_b')",
        "INSERT INTO jobs (case_id, step, state) VALUES ('c7','phase_a','queued')",
        "INSERT INTO merimen_credentials (org_id, username_hint, wrapped_dek, dek_nonce, username_ct, username_nonce, password_ct, "
        "password_nonce, verify_state) VALUES ('o6','u','a','b','c','d','e','f','ok')",
        "INSERT INTO ext_org_settings (org_id, enabled, consent_reference) VALUES ('o6', true, 'ref')",
        "INSERT INTO ext_consents (org_id, user_id, wording_version) VALUES ('o6', 'u1', 'v1')",
        # o7: only a running Phase B (its login since blocked): a running step always keeps its Chrome
        "INSERT INTO jobs (case_id, step, state, locked_by, locked_at) VALUES ('c8','phase_b','running','w',now())",
        # o3 stops its session: its queued Phase B is never claimed, so it holds no Chrome
        "INSERT INTO worker_sessions (org_id, account_key, port, status, wanted) VALUES ('o3','default',NULL,'stopped','none'), "
        "('o7','default',NULL,'stopped','none')",  # o7 stopped too, but its running step keeps its Chrome
        # o8: a first check running now (work); o9: a check left at 'checking' by a worker that died 20 min ago (no work);
        # o10: its login was stopped and saved again: `blocked` stands until this check passes, and the check needs the Chrome (work)
        "INSERT INTO organizations (id, name) VALUES ('o8', 'Eight'), ('o9', 'Nine'), ('o10', 'Ten')",
        "INSERT INTO merimen_credentials (org_id, username_hint, wrapped_dek, dek_nonce, username_ct, username_nonce, password_ct, "
        "password_nonce, verify_state, blocked) VALUES ('o10','u','a','b','c','d','e','f','queued',true)",
        "INSERT INTO merimen_credentials (org_id, username_hint, wrapped_dek, dek_nonce, username_ct, username_nonce, password_ct, "
        "password_nonce, verify_state, updated_at) VALUES ('o8','u','a','b','c','d','e','f','checking',now()), "
        "('o9','u','a','b','c','d','e','f','checking',now() - interval '20 minutes')",
    ]
    r = run(got, seed=seed)
    assert sorted(row[0] for row in r[0]) == ["o1", "o10", "o4", "o7", "o8"]  # o4: its saved login waits for the first check; o3 stopped
    assert sorted(row[0] for row in r[1]) == ["o1", "o10", "o2", "o3", "o4", "o5", "o6", "o8", "o9"]
    assert sorted(row[0] for row in r[2]) == ["o1", "o2", "o3", "o4", "o5", "o6", "o7"] and all(float(row[1]) > 0 for row in r[2])
    assert [row[0] for row in r[3]] == ["o1"]  # o2 sits on its own auto port


@needs_pg
def test_the_same_car_in_another_org_waits_for_the_earlier_case():
    """Plan #254 invariant 8 (owner 2026-12-05: same plate twice, the second waits): two orgs' cases of one plate never run Merimen
    steps side by side. A started case goes first, then the earlier upload; a not-started case that has no Merimen step queued (a
    missing document, a failed read) holds nobody back; an empty plate matches nothing; one org alone is not affected."""
    from autopilot_worker.chrome_ports import key_for
    from autopilot_worker.db import to_numbered
    from autopilot_worker.jobs import CLAIM_SQL, claim_params, port_map
    from autopilot_worker.store import PgRepo

    pm = port_map({"main": 9322, key_for("o1"): 51000, key_for("o2"): 51001}, {"o1": key_for("o1"), "o2": key_for("o2")}, auto=True)
    sql, args = to_numbered(CLAIM_SQL, claim_params(True, 3, "w", one_chrome=True, ports=pm))
    claim = {"sql": sql, "params": args}
    got = []

    class Db:
        def execute(self, sql, params=()):
            got.append(dict(zip(("sql", "params"), to_numbered(sql, params))))
            return []

    PgRepo("", db=Db()).chrome_work()
    work = got[0]
    seed = ORGS_CASES + READY + sessions(51000, 51001)
    car = ["UPDATE cases SET plate = 'abc 123' WHERE id = 'c1'", "UPDATE cases SET plate = 'ABC-123' WHERE id = 'c3'"]

    def claimed(extra, n=1):
        r = run([claim] * n + [work], seed=seed + car + extra)
        return [row[0][1] if row else None for row in r[:n]], {w[0] for w in r[n]}

    # both not started, both queued: the earlier one (org 1) goes; then org 2 waits while it runs, and is no work meanwhile
    both = ["INSERT INTO jobs (case_id, step, state) VALUES ('c1', 'phase_a', 'queued'), ('c3', 'phase_a', 'queued')"]
    ids, work_now = claimed(both, 2)
    assert ids == ["c1", None] and "o2" not in work_now
    # the earlier case is done: the later one goes
    assert claimed(both + ["UPDATE cases SET status = 'done' WHERE id = 'c1'"])[0] == ["c3"]
    # the earlier case is stuck before Merimen (nothing of it queued): it holds nobody back
    assert claimed(["INSERT INTO jobs (case_id, step, state) VALUES ('c3', 'phase_a', 'queued')"])[0] == ["c3"]
    # the later case is under way (a Merimen case made) and the earlier one's plate was read late: the earlier one waits
    late = ["UPDATE cases SET merimen_caseid = 'M1', status = 'waiting_user' WHERE id = 'c3'",
            "INSERT INTO jobs (case_id, step, state) VALUES ('c1', 'phase_a', 'queued')"]
    ids, work_now = claimed(late)
    assert ids == [None] and "o1" not in work_now
    # the later case runs now, and the earlier one (started long ago, then failed, now read again) is queued: it waits (rule 1)
    rerun = ["UPDATE cases SET merimen_caseid = NULL, status = 'phase_a' WHERE id = 'c3'",
             "INSERT INTO jobs (case_id, step, state, attempts, created_at) VALUES ('c1', 'phase_a', 'failed', 1, now() - interval '1 day')",
             "INSERT INTO jobs (case_id, step, state, attempts, locked_by, locked_at) VALUES ('c3', 'phase_a', 'running', 1, 'w', now())"]
    assert claimed(late + rerun)[0] == [None]
    # once the later case's step has ended, the one that started first goes first (rule 3), not the one uploaded first
    first = ["UPDATE jobs SET state = 'done' WHERE case_id = 'c3' AND state = 'running'",
             "UPDATE jobs SET created_at = now() - interval '2 days' WHERE case_id = 'c3'"]
    assert claimed(late + rerun + first)[0] == [None]
    # a case that started and then failed still holds the car (it may be read again and carry on): the other org's case waits,
    # so the two never take turns on the car's files; one that failed before it started holds nothing
    held = ["INSERT INTO jobs (case_id, step, state, attempts, created_at) VALUES ('c1', 'phase_a', 'failed', 1, now() - interval '1 day')",
            "UPDATE cases SET status = 'failed' WHERE id = 'c1'",
            "INSERT INTO jobs (case_id, step, state) VALUES ('c3', 'phase_a', 'queued')"]
    assert claimed(held)[0] == [None]
    assert claimed(["UPDATE cases SET status = 'failed' WHERE id = 'c1'",
                    "INSERT INTO jobs (case_id, step, state) VALUES ('c3', 'phase_a', 'queued')"])[0] == ["c3"]
    # a job paused by a refused login gives its try back (attempts 0, see test_store_sql) and so is not a start, nor a Phase A stopped
    # before any script (pending_doc)
    paused = ["INSERT INTO jobs (case_id, step, state, attempts, created_at) VALUES ('c1', 'phase_a', 'paused', 0, now() - interval '1 day')",
              "INSERT INTO jobs (case_id, step, state) VALUES ('c3', 'phase_a', 'queued')",
              "DELETE FROM merimen_credentials WHERE org_id = 'o1'"]
    assert claimed(paused)[0] == ["c3"]
    nodoc = ["INSERT INTO jobs (case_id, step, state, attempts, created_at) VALUES ('c1', 'phase_a', 'failed', 1, now() - interval '1 day')",
             "UPDATE cases SET status = 'pending_doc' WHERE id = 'c1'",
             "INSERT INTO jobs (case_id, step, state) VALUES ('c3', 'phase_a', 'queued')"]
    assert claimed(nodoc)[0] == ["c3"]
    # a case read again (a new intake) with no Merimen case starts afresh: its Phase A that stopped for a missing document days ago is
    # no start, so it does not cut in front of the other org's case that started meanwhile; without the new read it would
    redo = ["INSERT INTO jobs (case_id, step, state, attempts, created_at) VALUES ('c1', 'intake', 'done', 1, now() - interval '3 days'), "
            "('c1', 'phase_a', 'failed', 1, now() - interval '3 days' + interval '1 minute'), "
            "('c3', 'phase_a', 'done', 1, now() - interval '2 days')",
            "UPDATE cases SET status = 'waiting_user' WHERE id = 'c3'",
            "INSERT INTO jobs (case_id, step, state) VALUES ('c1', 'phase_a', 'queued')"]
    reread = ["INSERT INTO jobs (case_id, step, state, attempts, created_at) VALUES ('c1', 'intake', 'done', 1, now() - interval '1 hour')"]
    assert claimed(redo + reread)[0] == [None]
    assert claimed(redo)[0] == ["c1"]
    # a read with no new intake row (Read again on the case page) is marked by its "Reading documents" event; while the case waits
    # for or is in that read it has not started either
    event = ["INSERT INTO case_events (case_id, step, message, at) VALUES ('c1', 'read_docs', 'Reading documents', now() - interval '1 hour')"]
    assert claimed(redo + event)[0] == [None]
    for st in ("uploaded", "reading"):
        waiting = redo[:2] + [f"UPDATE cases SET status = '{st}' WHERE id = 'c1'", "INSERT INTO jobs (case_id, step, state) VALUES ('c3', 'phase_b', 'queued')",
                              "UPDATE cases SET status = 'phase_b', photos_done_at = now() WHERE id = 'c3'"]
        assert claimed(waiting)[0] == ["c3"], st
    # an earlier case that can never run (its org has no saved login) holds nobody back (rule 4)
    nologin = both + ["DELETE FROM merimen_credentials WHERE org_id = 'o1'"]
    assert claimed(nologin)[0] == ["c3"]
    # review r19: an earlier case still waiting for its own user's workshop Confirm (two workshops, none confirmed) can never run
    # until then: it holds nobody back either
    unconfirmed = both + ["INSERT INTO merimen_workshops (org_id, slot, name) VALUES ('o1', 1, 'W1'), ('o1', 2, 'W2')"]
    assert claimed(unconfirmed)[0] == ["c3"]
    confirmed = unconfirmed + ["INSERT INTO merimen_case_workshop (case_id, slot, confirmed_at) VALUES ('c1', 1, now())"]
    assert claimed(confirmed)[0] == ["c1"]
    # review r20: nor one whose firm waits for a Chrome of its own (another firm owns that Chrome, none is mapped, or it does not answer), or that
    # the worker cannot log in
    for why in ("shared_chrome", "no_account", "chrome_start_failed", "login_fails"):
        held = both + [f"INSERT INTO worker_sessions (org_id, account_key, port, status, wanted, detail) VALUES ('o1','default',NULL,'waiting_login','start','{why}') ON CONFLICT ON CONSTRAINT worker_sessions_pkey DO UPDATE SET status = EXCLUDED.status, detail = EXCLUDED.detail"]
        assert claimed(held)[0] == ["c3"], why
    # empty plates never match
    assert claimed(both + ["UPDATE cases SET plate = '' WHERE id IN ('c1', 'c3')"], 2)[0] == ["c1", "c3"]
    # the long-wait mail's read: each waiting case with the case that goes first
    waits = run([dict(zip(("sql", "params"), to_numbered(*_same_car_waits_sql())))], seed=seed + car + late)
    assert [tuple(w) for w in waits[0]] == [("c1", "c3")]
    # one org alone: not this rule's business
    r = run([claim, claim], seed=seed + ["UPDATE cases SET plate = 'ABC123' WHERE id IN ('c1', 'c2')",
                                         "INSERT INTO jobs (case_id, step, state) VALUES ('c1', 'phase_a', 'queued'), ('c2', 'phase_a', 'queued')"])
    assert sorted(row[0][1] for row in r if row) == ["c1", "c2"]


def test_the_website_uses_the_same_car_rule_of_the_claim():
    """The case line's "same car" wait (web/src/lib/ext/chrome-wait.ts SAME_CAR_SQL) is the claim's own SQL, word for word."""
    import json
    import re
    from pathlib import Path

    from autopilot_worker.jobs import SAME_CAR

    ts = (Path(__file__).resolve().parents[2] / "web" / "src" / "lib" / "ext" / "chrome-wait.ts").read_text()
    web = json.loads(re.search(r"export const SAME_CAR_SQL =\s*(\".*?\");", ts, re.S).group(1))
    ours = re.sub(r"\s+", " ", " ".join(ln.split("--")[0].strip() for ln in SAME_CAR.splitlines() if ln.split("--")[0].strip()))
    assert web == ours


def _same_car_waits_sql():
    from autopilot_worker.store import PgRepo

    got = []

    class Db:
        def execute(self, sql, params=()):
            got.append((sql, params))
            return []

    PgRepo("", db=Db()).same_car_waits()
    return got[0]


def test_a_verified_org_held_as_shared_chrome_for_ten_minutes_is_filed():
    """review r21: sync_sessions holds an org whose login is already ok; after 10 minutes without a break the operator is told,
    and seeing it connected clears it."""
    from autopilot_worker import alerts

    t = [1000.0]
    loop._shared_since.clear()
    for _ in range(10):  # held at every sync pass (about once a minute) for 9 min 59 s
        loop._held_shared("oB", now=lambda: t[0])
        t[0] += 59.9
    t[0] -= 59.9
    assert "oB" not in alerts.NO_CHROME
    t[0] += 61
    loop._held_shared("oB", now=lambda: t[0])
    assert alerts.NO_CHROME.get("oB") == "shared_chrome"
    loop._shared_since.clear()
    alerts.NO_CHROME.clear()
    loop._shared_last.clear()


def test_a_break_in_the_shared_chrome_hold_starts_the_ten_minutes_again():
    """review r22: an org held once, then not held for a while, is not filed at once when it is held again days later."""
    from autopilot_worker import alerts

    t = [1000.0]
    loop._held_shared("oB", now=lambda: t[0])
    t[0] += 86400
    loop._held_shared("oB", now=lambda: t[0])
    assert "oB" not in alerts.NO_CHROME
    loop._shared_since.clear()
    loop._shared_last.clear()



def test_review_r24_shared_break_follows_the_doorbell_idle_gap(monkeypatch):
    """review r24: WORKER_IDLE_FULL_SECONDS can be raised: an idle full pass at that gap is not a break in the hold."""
    from types import SimpleNamespace

    from autopilot_worker import alerts, doorbell

    monkeypatch.setattr(doorbell, "GATE", SimpleNamespace(idle_full=3600.0), raising=False)
    assert loop._shared_break() == 3700.0
    t = [1000.0]
    for _ in range(4):
        loop._held_shared("oC", now=lambda: t[0])
        t[0] += 3600
    assert alerts.NO_CHROME.get("oC") == "shared_chrome"
    monkeypatch.setattr(doorbell, "GATE", None, raising=False)
    assert loop._shared_break() == loop.SHARED_BREAK
    loop._shared_since.clear()
    alerts.NO_CHROME.clear()
    loop._shared_last.clear()
