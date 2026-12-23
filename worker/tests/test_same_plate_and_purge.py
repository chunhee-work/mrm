"""Owner 2026-12-05: a second case of one plate waits until the first is finished, and a finished case's customer files leave
the Mac mini at once."""
import os
import types

from autopilot_worker import loop, mac_phase, mac_plan, pipeline
from autopilot_worker.db import to_numbered
from autopilot_worker.pipeline import Outcome
from autopilot_worker.store import CREATE_PRESSED_SQL, PLATE_AHEAD_SQL, PLATE_BUSY, PgRepo
from test_claim import needs_pg, run

ORG = "INSERT INTO organizations (id, name) VALUES ('o1', 'One'), ('o2', 'Two')"


def _ahead(cid, job):
    return dict(zip(("sql", "params"), to_numbered(PLATE_AHEAD_SQL, (job, cid))))


@needs_pg
def test_the_case_that_goes_first_is_never_held_and_the_other_waits():
    seed = [ORG,
            "INSERT INTO cases (id, org_id, plate, status, merimen_caseid, created_at) VALUES "
            # a and b: one plate (spaces and case differ); a has its Merimen case, b was uploaded earlier but has none yet
            "('a','o1','ABC 123','waiting_user','M1', now()), ('b','o2','abc123','phase_a', NULL, now() - interval '1 hour'),"
            # c, d: one plate, neither in Merimen yet: neither holds the other here (running jobs: the host plate lock)
            "('c','o1','XYZ1','phase_a', NULL, now() - interval '2 hours'), ('d','o1','XYZ1','phase_a', NULL, now()),"
            # e: done, f: same plate as e, goes freely; g, h: empty plates never match
            "('e','o1','Q1','done','M9', now() - interval '1 day'), ('f','o1','Q1','phase_a', NULL, now()),"
            "('g','o1','','waiting_user','M7', now() - interval '1 day'), ('h','o1','','phase_a', NULL, now())",
            "INSERT INTO jobs (id, case_id, step, state, locked_at) VALUES (1,'a','phase_b','running', now()),"
            " (2,'b','phase_a','running', now()), (3,'c','phase_a','running', now()), (4,'d','phase_a','running', now()),"
            " (6,'f','phase_a','running', now()), (8,'h','phase_a','running', now())"]
    r = run([_ahead("a", 1), _ahead("b", 2), _ahead("c", 3), _ahead("d", 4), _ahead("f", 6), _ahead("h", 8)], seed=seed)
    assert r == [[], [["abc123", False]], [], [], [], []]  # a and b are of two orgs: b still waits (shared files)


@needs_pg
def test_a_merimen_case_between_its_steps_goes_first():
    seed = [ORG,
            "INSERT INTO cases (id, org_id, plate, status, merimen_caseid, created_at) VALUES "
            "('a','o1','P1','waiting_user','M1', now()), ('b','o1','P1','phase_a', NULL, now() - interval '1 hour')",
            "INSERT INTO jobs (id, case_id, step, state, locked_at) VALUES (2,'b','phase_a','running', now())"]
    assert run([_ahead("b", 2)], seed=seed) == [[["P1", True]]]


@needs_pg
def test_a_deleted_or_failed_first_case_holds_nothing():
    seed = [ORG,
            "INSERT INTO cases (id, org_id, plate, status, merimen_caseid, created_at, deleted_at) VALUES "
            "('a','o1','P1','waiting_user','M1', now() - interval '1 day', now()), ('b','o1','P1','phase_a', NULL, now(), NULL),"
            "('c','o1','P2','failed','M2', now() - interval '1 day', NULL), ('d','o1','P2','phase_a', NULL, now(), NULL)"]
    seed.append("INSERT INTO jobs (id, case_id, step, state, locked_at) VALUES (2,'b','phase_a','running', now()), (4,'d','phase_a','running', now())")
    assert run([_ahead("b", 2), _ahead("d", 4)], seed=seed) == [[], []]


@needs_pg
def test_a_case_whose_create_has_no_known_result_goes_before_the_firms_other_case():
    """Review 2026-12-23: such a case has no Merimen number yet, so it held nobody. The firm's other case of the plate ran up to the create
    guard of phase_a.py, stopped there too, and three days later the guard let it make what may be the second case of one claim."""
    pressed = "'create_submitted','Create pressed in Merimen'"
    seed = [ORG,
            "INSERT INTO cases (id, org_id, plate, status, merimen_caseid, created_at) VALUES "
            # a (Create pressed, stopped) and b, the same claim uploaded again; c is another firm's
            "('a','o1','P1','phase_a', NULL, now() - interval '9 days'), ('b','o1','p 1','phase_a', NULL, now()), ('c','o2','P1','phase_a', NULL, now()),"
            # d: uploaded first and never sent; e: uploaded later, but its Create was pressed: e goes first
            "('d','o1','P2','phase_a', NULL, now() - interval '1 day'), ('e','o1','P2','phase_a', NULL, now()),"
            # f: pressed, then the operator found nothing in Merimen (create_cleared): g is free
            "('f','o1','P3','phase_a', NULL, now() - interval '1 day'), ('g','o1','P3','phase_a', NULL, now()),"
            # h: pressed; i has its Merimen case already and goes on
            "('h','o1','P4','phase_a', NULL, now() - interval '1 day'), ('i','o1','P4','waiting_user','M1', now()),"
            # j and k: pressed, both; the first one uploaded goes first
            "('j','o1','P5','phase_a', NULL, now() - interval '1 day'), ('k','o1','P5','phase_a', NULL, now())",
            "INSERT INTO case_events (case_id, step, message) VALUES "
            f"('a',{pressed}), ('e',{pressed}), ('f',{pressed}), ('f','create_cleared','checked in Merimen: no case'), ('h',{pressed}), ('j',{pressed}), ('k',{pressed})",
            "INSERT INTO jobs (id, case_id, step, state, locked_at) SELECT row_number() OVER (ORDER BY id), id, 'phase_a', 'running', now() FROM cases"]
    ids = "abcdefghijk"
    got = run([_ahead(x, ids.index(x) + 1) for x in ids], seed=seed)
    assert got == [[], [["p 1", True]], [], [["P2", True]], [], [], [], [["P4", True]], [], [], [["P5", True]]]


@needs_pg
def test_a_pressed_create_leaves_one_mark_at_the_case_until_somebody_ends_it():
    """The mark goes out with the outcome, once, and before its event: what reads a case's newest row still finds the stop or the wait there."""
    rec, job = _Rec(), {"id": 7, "case_id": "c1", "org_id": "o1", "attempts": 9, "step": "phase_a"}
    stop = "Phase A stopped. STOP: A1 no case in the worklist after the submit: Merimen gave no answer (a case may exist, playbook 02)"
    for pressed in (True, True, False):
        PgRepo("", db=rec).apply(job, Outcome("failed", event=stop, create_pressed=pressed, script_lines=["== 3 create"]))
    send = lambda b: [dict(zip(("sql", "params"), to_numbered(*st))) for st in b]  # noqa: E731
    look = {"sql": "SELECT step, message FROM case_events ORDER BY id"}
    PgRepo("", db=rec).create_marks("c1").clear()
    steps = [x for b in rec.batches[:3] for x in send(b)] + [look] + [dict(zip(("sql", "params"), to_numbered(*rec.calls[0])))] + send(rec.batches[0]) + [look]
    got = run(steps, seed=[ORG, "INSERT INTO cases (id, org_id, plate, status) VALUES ('c1','o1','A1','phase_a')"])
    own, mark, end = ["phase_a", "== 3 create"], ["create_submitted", "Create pressed in Merimen"], ["phase_a", stop]
    first = [own, mark, end, own, end, own, end]
    assert got[len(steps) - len(send(rec.batches[0])) - 3] == first
    assert [r[0] for r in got[-1][len(first):]] == ["create_cleared", "phase_a", "create_submitted", "phase_a"]


def test_the_website_reads_the_marks_the_worker_writes():
    with open(os.path.join(os.path.dirname(__file__), "..", "..", "web", "src", "lib", "case-delete.ts"), encoding="utf-8") as f:
        src = f.read()
    for step in ("create_submitted", "create_cleared"):
        assert f"step = '{step}'" in src and f"'{step}'" in CREATE_PRESSED_SQL


class _Rec:
    def __init__(self):
        self.batches, self.calls = [], []

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        return []

    def batch(self, statements):
        self.batches.append(list(statements))
        return []


def test_a_plate_wait_is_not_a_try_and_comes_back_in_2_minutes():
    repo = PgRepo("", db=_Rec())
    repo.apply({"id": 7, "case_id": "c", "org_id": "o", "attempts": 9, "step": "phase_a"},
               Outcome("requeue", error=PLATE_BUSY, event="Waiting: another case of plate X is still open."))
    sts = repo.db.batches[0]
    text = " ".join(s for s, _ in sts)
    assert "attempts = GREATEST(attempts - 1, 0)" in text and "'failed'" not in text
    assert any(a and a[0] == "120" for _, a in sts)
    assert not any(s.lstrip().startswith("UPDATE cases") for s, _ in sts)  # the case's error stays as it was


@needs_pg
def test_the_wait_line_is_written_once_however_often_the_job_comes_back():
    rec = _Rec()
    repo = PgRepo("", db=rec)
    job = {"id": 7, "case_id": "c1", "org_id": "o1", "attempts": 1, "step": "phase_a"}
    for _ in range(3):
        repo.apply(job, Outcome("requeue", error=PLATE_BUSY, event="Waiting: another case of plate A1 is still open."))
    steps = [dict(zip(("sql", "params"), to_numbered(*st))) for b in rec.batches for st in b]
    steps.append({"sql": "SELECT count(*)::int FROM case_events WHERE case_id = 'c1'", "params": []})
    seed = [ORG, "INSERT INTO cases (id, org_id, plate, status) VALUES ('c1','o1','A1','phase_a')",
            "INSERT INTO jobs (id, case_id, step, state) VALUES (7,'c1','phase_a','running')"]
    assert run(steps, seed=seed)[-1] == [[1]]


class _Repo:
    def __init__(self, ahead=None, boom=False):
        self.ahead, self.boom, self.applied = ahead, boom, []

    def load(self, cid):
        return {"id": cid, "plate": "ABC 1"}

    def plate_ahead(self, jid, cid):
        if self.boom:
            raise RuntimeError("db down")
        return self.ahead

    def apply(self, job, outcome, guard=None):
        self.applied.append(outcome)
        self.guards = getattr(self, "guards", []) + [guard]  # review r15: the plate wait goes through apply_outcome (guarded)


JOBA = {"id": 1, "case_id": "c2", "step": "phase_a", "org_id": "o1", "attempts": 1}


def test_run_job_waits_without_opening_anything_when_another_case_of_the_plate_goes_first(monkeypatch, tmp_path):
    monkeypatch.setenv("WORKER_MAC_SCRIPTS", "on")
    monkeypatch.setenv("WORKER_LOCK_DIR", str(tmp_path))
    repo = _Repo(ahead=("ABC1", True))
    assert loop.run_job(types.SimpleNamespace(worker_id="w1"), repo, JOBA, inspect=None, namer=None, driver=None, download=None) == "phase_a"
    o = repo.applied[0]
    assert o.error == PLATE_BUSY and "ABC1" in o.event and "完成" in o.event and "Claude" not in o.event
    assert repo.guards == ["w1"]
    # another firm's case: no fix this user cannot do, nothing about that case
    other = _Repo(ahead=("ABC1", False))
    loop.run_job(types.SimpleNamespace(worker_id="w1"), other, {**JOBA, "id": 5}, inspect=None, namer=None, driver=None, download=None)
    assert "完成" not in other.applied[0].event and "account" not in other.applied[0].event


def test_two_jobs_of_one_plate_never_run_at_once_on_the_host(monkeypatch, tmp_path):
    """egm-mac r4: the database order alone could let both go (a lease renewal moves locked_at); the host plate lock cannot."""
    monkeypatch.setenv("WORKER_MAC_SCRIPTS", "on")
    monkeypatch.setenv("WORKER_LOCK_DIR", str(tmp_path))
    plate, held = loop._plate_wait(_Repo(), JOBA, {"plate": "ABC 1"})
    assert plate is None and held is not None
    assert loop._plate_wait(_Repo(), {**JOBA, "id": 2, "case_id": "c3"}, {"plate": "abc1"}) == (loop.WAIT_PLATE_BUSY.format(p="ABC1"), None)
    assert loop._plate_wait(_Repo(), {**JOBA, "id": 3, "case_id": "c4"}, {"plate": "OTHER9"})[0] is None
    held.close()  # the first job ended: the plate is free again
    plate, again = loop._plate_wait(_Repo(), {**JOBA, "id": 2, "case_id": "c3"}, {"plate": "abc1"})
    assert plate is None and again is not None
    again.close()


def test_the_wait_fails_closed_and_is_only_for_mac_phase_jobs(monkeypatch, tmp_path):
    monkeypatch.setenv("WORKER_LOCK_DIR", str(tmp_path))
    monkeypatch.setenv("WORKER_MAC_SCRIPTS", "off")
    assert loop._plate_wait(_Repo(ahead=("X", True)), JOBA, {"plate": "X"}) == (None, None)
    monkeypatch.setenv("WORKER_MAC_SCRIPTS", "on")
    assert loop._plate_wait(_Repo(ahead=("X", True)), {**JOBA, "step": "checks"}, {"plate": "X"}) == (None, None)
    assert loop._plate_wait(_Repo(boom=True), JOBA, {"plate": "X"})[0]  # a failed look waits
    assert loop._plate_wait(_Repo(ahead=("X", True)), JOBA, {"plate": ""}) == (None, None)
    monkeypatch.setenv("WORKER_LOCK_DIR", "/proc/no-such-dir")  # the lock file cannot be made: wait, never run unguarded
    assert loop._plate_wait(_Repo(), JOBA, {"plate": "X"})[0]
    monkeypatch.setenv("WORKER_LOCK_DIR", str(tmp_path))
    # a wait releases the lock at once: the case that goes first can take it
    plate, lock = loop._plate_wait(_Repo(), {**JOBA, "id": 9}, {"plate": "X"})
    assert plate is None and lock is not None
    lock.close()


def test_a_finished_case_leaves_the_mac_at_once(tmp_path, monkeypatch):
    home = tmp_path / "mrm-bot"
    monkeypatch.setattr(mac_plan, "MRM_BOT", str(home))
    env = {"WORKER_BATCH_ROOT": str(home / "worker_batches")}
    b = home / "worker_batches" / "case1"
    (b / "ABC1").mkdir(parents=True)
    (b / "ABC1" / "claim.pdf").write_bytes(b"%PDF")
    (b / "data").mkdir()
    (b / "data" / "ABC1.json").write_text("{}")
    for x in ("cases", "report", "uploads"):
        (home / f"{x}_case1.json").write_text("{}")
    (home / "report_case1.json.tmp").write_text('{"ABC1": {"dname": "A PERS')   # phase_a.py was killed while it wrote the report
    (home / "s2").mkdir()
    (home / "s2" / "cat_ABC1.json").write_text("{}")
    (home / "worker_batches" / "case2").mkdir()
    (b / "ids.txt").write_text("ABC1 22549278\n")
    (b / "create_submitted_ABC1").write_text("{}")
    (b / "plan_applied_ABC1.txt").write_text("h")
    (b / "final_plan_ABC1.json").write_text("{}")
    (b / "ticked_ABC1.json").write_text("{}")
    (b / "oldplan_ABC1.json").write_text("{}")
    (home / "rep_ABC1.png").write_bytes(b"png")   # review r7: the failed-save screenshots hold personal data
    (home / "creg_ABC1.png").write_bytes(b"png")
    (home / "rep_OTHER1.png").write_bytes(b"png")
    gone = mac_phase.purge({"id": "case1", "plate": "ABC1"}, env)
    assert len(gone) == 9 and not (home / "report_case1.json.tmp").exists()
    assert not (home / "rep_ABC1.png").exists() and not (home / "creg_ABC1.png").exists() and (home / "rep_OTHER1.png").exists()
    # only the duplicate guard's marks and the Step 2 plan guards stay (no customer details)
    assert sorted(os.listdir(b)) == ["create_submitted_ABC1", "final_plan_ABC1.json", "ids.txt", "plan_applied_ABC1.txt", "ticked_ABC1.json"]
    assert not any((home / f"{x}_case1.json").exists() for x in ("cases", "report", "uploads"))
    assert (home / "s2" / "cat_ABC1.json").exists() and (home / "worker_batches" / "case2").exists()
    assert mac_phase.purge({"id": "case1", "plate": "ABC1"}, env) == []  # twice is fine
    assert mac_phase.purge({"id": ".."}, env) == [] and mac_phase.purge({"id": ""}, env) == []
    assert (home / "worker_batches").exists()


def test_the_checks_job_purges_before_it_marks_the_case_done(monkeypatch):
    monkeypatch.setenv("WORKER_MAC_SCRIPTS", "on")
    seen = []
    monkeypatch.setattr(mac_phase, "purge", lambda case, env=None: seen.append(case["id"]) or [])
    o = pipeline.handle_job({"step": "checks"}, {"id": "c9"}, [], gate="ready", session="none", photo_worker=False, writes=True,
                            namer=None, driver=None)
    assert o.case_status == "done" and seen == ["c9"]
    monkeypatch.setenv("WORKER_MAC_SCRIPTS", "off")  # after a rollback: a case the scripts started is still purged when done
    pipeline.handle_job({"step": "checks"}, {"id": "c8"}, [], gate="ready", session="connected", photo_worker=False, writes=True,
                        namer=None, driver=None)
    assert seen == ["c9", "c8"]
    # egm-mac r20: on the Mac path a closed gate or no session never keeps a finished case's files on the host
    monkeypatch.setenv("WORKER_MAC_SCRIPTS", "on")
    o = pipeline.handle_job({"step": "checks"}, {"id": "c7"}, [], gate="off", session="none", photo_worker=False, writes=True,
                            namer=None, driver=None)
    assert o.case_status == "done" and seen[-1] == "c7"


def test_pause_leaves_the_checks_step_alone_on_the_mac_path(monkeypatch):
    from autopilot_worker import store

    monkeypatch.setenv("WORKER_MAC_SCRIPTS", "on")
    sql = " ".join(str(s) for s in store.pause_statements("org1", "x"))
    assert "checks" not in sql and "checking" not in sql
    monkeypatch.setenv("WORKER_MAC_SCRIPTS", "off")
    sql = " ".join(str(s) for s in store.pause_statements("org1", "x"))
    assert "checks" in sql


def test_purge_ends_a_head_start_that_still_runs(tmp_path, monkeypatch):
    import json
    import subprocess
    import sys

    from autopilot_worker import mac_headstart

    home = tmp_path / "mrm-bot"
    monkeypatch.setattr(mac_plan, "MRM_BOT", str(home))
    b = home / "worker_batches" / "case1"
    b.mkdir(parents=True)
    kid = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], start_new_session=True)
    try:
        from autopilot_worker import mac_run

        (b / "headstart_pid_ABC1.json").write_text(json.dumps({"pid": kid.pid, "started": mac_run._started(kid.pid)}))
        mac_phase.purge({"id": "case1", "plate": "ABC1"}, {"WORKER_BATCH_ROOT": str(home / "worker_batches")})
        assert kid.wait(timeout=5) != 0
        assert not mac_headstart.stop(str(b), "ABC1")
    finally:
        kid.kill()
        kid.wait()


def _sleeper():
    import subprocess
    import sys

    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], start_new_session=True)


def test_stop_ends_the_agent_too_and_never_a_reused_pid(tmp_path, monkeypatch):
    """egm-mac r5: the agent runs in its own process group (agent._spawn), recorded in the head start's running file; a pid whose
    start time differs (reused) is never touched; a head start that wrote its done file is left alone."""
    import json

    from autopilot_worker import mac_headstart, mac_run

    monkeypatch.setenv("WORKER_LOCK_DIR", str(tmp_path / "locks"))
    os.makedirs(tmp_path / "locks")
    b = tmp_path / "case1"
    b.mkdir()
    hs, agent = _sleeper(), _sleeper()
    try:
        with open(mac_run._running_file(owner=hs.pid), "w") as f:
            json.dump({"owner": mac_run._started(hs.pid), "groups": {str(agent.pid): mac_run._started(agent.pid)}}, f)
        (b / "headstart_pid_ABC1.json").write_text(json.dumps({"pid": hs.pid, "started": "not-this-process"}))
        assert not mac_headstart.stop(str(b), "ABC1") and hs.poll() is None  # start time differs: never killed
        (b / "headstart_pid_ABC1.json").write_text(json.dumps({"pid": hs.pid, "started": mac_run._started(hs.pid)}))
        (b / "headstart_done_ABC1.json").write_text("{}")
        assert not mac_headstart.stop(str(b), "ABC1") and hs.poll() is None  # it ended already (done file)
        os.remove(b / "headstart_done_ABC1.json")
        assert mac_headstart.stop(str(b), "ABC1")
        assert hs.wait(timeout=5) != 0 and agent.wait(timeout=5) != 0
    finally:
        for k in (hs, agent):
            k.kill()
            k.wait()


def test_a_head_start_left_by_another_case_of_the_plate_is_ended(tmp_path, monkeypatch):
    import json

    from autopilot_worker import mac_headstart, mac_run

    monkeypatch.setenv("WORKER_LOCK_DIR", str(tmp_path / "locks"))
    root = tmp_path / "worker_batches"
    old, mine, other = root / "old", root / "mine", root / "other"
    for d in (old, mine, other):
        d.mkdir(parents=True)
    a, c = _sleeper(), _sleeper()
    try:
        (old / "headstart_pid_ABC1.json").write_text(json.dumps({"pid": a.pid, "started": mac_run._started(a.pid)}))
        (other / "headstart_pid_XYZ9.json").write_text(json.dumps({"pid": c.pid, "started": mac_run._started(c.pid)}))
        assert mac_headstart.stop_others(str(root), "ABC1", str(mine)) == 1
        assert a.wait(timeout=5) != 0 and c.poll() is None  # another plate's head start runs on
    finally:
        for k in (a, c):
            k.kill()
            k.wait()


@needs_pg
def test_pgrepo_plate_ahead_tells_same_firm_from_another_firm():
    """egm-mac r6: the method itself (not only its SQL) returns the org flag the wait line is chosen by."""
    seed = [ORG,
            "INSERT INTO cases (id, org_id, plate, status, merimen_caseid, created_at) VALUES "
            "('a','o1','P1','waiting_user','M1', now() - interval '1 hour'), ('b','o1','P1','phase_a', NULL, now()),"
            "('c','o2','P1','phase_a', NULL, now()), ('d','o1','P2','phase_a', NULL, now())",
            "INSERT INTO jobs (id, case_id, step, state, locked_at) VALUES (2,'b','phase_a','running', now()),"
            " (3,'c','phase_a','running', now()), (4,'d','phase_a','running', now())"]

    class Pg:
        def execute(self, sql, params=()):
            text, args = to_numbered(sql, params)
            return run([{"sql": text, "params": args}], seed=seed)[0]

    repo = PgRepo("", db=Pg())
    assert repo.plate_ahead(2, "b") == ("P1", True)
    assert repo.plate_ahead(3, "c") == ("P1", False)
    assert repo.plate_ahead(4, "d") is None


def test_stop_ends_an_agent_its_dead_head_start_left(tmp_path, monkeypatch):
    """egm-mac r6: the head start crashed (no done file) but its agent runs on: still ended, via the running file's owner time."""
    import json

    from autopilot_worker import mac_headstart, mac_run

    monkeypatch.setenv("WORKER_LOCK_DIR", str(tmp_path / "locks"))
    os.makedirs(tmp_path / "locks")
    b = tmp_path / "case1"
    b.mkdir()
    hs = _sleeper()
    began = mac_run._started(hs.pid)
    hs.kill()
    hs.wait()
    agent = _sleeper()
    try:
        with open(mac_run._running_file(owner=hs.pid), "w") as f:
            json.dump({"owner": began, "groups": {str(agent.pid): mac_run._started(agent.pid)}}, f)
        (b / "headstart_pid_ABC1.json").write_text(json.dumps({"pid": hs.pid, "started": began}))
        assert mac_headstart.stop(str(b), "ABC1")
        assert agent.wait(timeout=5) != 0
    finally:
        agent.kill()
        agent.wait()


def test_waiting_for_the_automatic_re_login_is_not_a_try_and_asks_nothing_of_the_user():
    """egm-mac r13: a Phase job claimed while another job's logout is being fixed: no try used, no 'log in' ask."""
    from autopilot_worker import pipeline
    from autopilot_worker.store import SESSION_WAIT

    repo = PgRepo("", db=_Rec())
    repo.apply({"id": 7, "case_id": "c", "org_id": "o", "attempts": 9, "step": "phase_a"},
               Outcome("requeue", error=SESSION_WAIT, event="Waiting for Merimen to be logged in again on the worker"))
    text = " ".join(s for s, _ in repo.db.batches[0])
    assert "attempts = GREATEST(attempts - 1, 0)" in text and "'failed'" not in text
    assert not any(s.lstrip().startswith("UPDATE cases") for s, _ in repo.db.batches[0])
    src = open(pipeline.__file__, encoding="utf-8").read()
    assert "Waiting for you to log in on the worker Chrome" not in src


def test_a_blocked_login_never_parks_a_mac_checks_job(monkeypatch):
    monkeypatch.setenv("WORKER_MAC_SCRIPTS", "on")
    monkeypatch.setattr(mac_phase, "purge", lambda case, env=None: [])
    o = pipeline.handle_job({"step": "checks"}, {"id": "c1"}, [], gate="off", session="none", photo_worker=False, writes=True,
                            namer=None, driver=None, login_result="otp", cred_blocked=True)
    assert o.case_status == "done"


def test_left_folders_of_deleted_done_and_gone_cases_are_purged_hourly(tmp_path, monkeypatch):
    # review 2026-12-18: only the checks step purged, so a deleted case kept its documents on the Mac mini for ever
    import time

    root = tmp_path / "batches"
    for cid in ("deleted1", "done0001", "waiting1", "gone0001", "fresh001", "purged01", "running1"):
        (root / cid / "data").mkdir(parents=True)
        (root / cid / "data" / "P1.json").write_text("{}")
        (root / cid / "ids.txt").write_text("P1 1 2\n")
    import shutil

    shutil.rmtree(root / "purged01" / "data")  # already purged: only the kept marks
    old = time.time() - 7200
    for cid in os.listdir(root):
        if cid != "fresh001":
            os.utime(root / cid, (old, old))
    (root / "gone0002" / "data").mkdir(parents=True)  # not in the database, but only two hours old: kept (a week first)
    (root / "gone0002" / "data" / "P1.json").write_text("{}")
    os.utime(root / "gone0002", (old, old))
    os.utime(root / "gone0001", (old - 8 * 86400, old - 8 * 86400))
    monkeypatch.setenv("WORKER_BATCH_ROOT", str(root))
    monkeypatch.setattr(mac_plan, "MRM_BOT", str(tmp_path / "bot"))
    asked = []

    class Repo:
        def case_ends(self, ids):
            asked.append(sorted(ids))
            return {"deleted1": ("P1", True), "done0001": ("P1", True), "waiting1": ("P1", False), "running1": ("P1", False)}

    assert mac_phase.sweep_batches(Repo()) == 3
    assert asked == [["deleted1", "done0001", "gone0001", "gone0002", "running1", "waiting1"]]  # not the fresh one, not the purged one
    left = {c: sorted(os.listdir(root / c)) for c in os.listdir(root)}
    assert left["deleted1"] == left["done0001"] == left["gone0001"] == ["ids.txt"]  # the duplicate guard's marks stay
    assert left["waiting1"] == left["running1"] == left["fresh001"] == ["data", "ids.txt"] and left["gone0002"] == ["data"]

    class Other:  # a database that knows none of the folders (the worker points at another one): nothing is purged
        def case_ends(self, ids):
            return {}

    (root / "gone0003" / "data").mkdir(parents=True)
    os.utime(root / "gone0003", (old - 8 * 86400, old - 8 * 86400))
    assert mac_phase.sweep_batches(Other()) == 0 and os.path.isdir(root / "gone0003" / "data")
    sql = []

    class Db:
        def execute(self, q, params=()):
            sql.append(q)
            return [("a", "P1", True)]

    repo = PgRepo.__new__(PgRepo)
    repo.db = Db()
    assert repo.case_ends(["a"]) == {"a": ("P1", True)} and "state = 'running'" in sql[0] and "deleted_at IS NOT NULL" in sql[0]
