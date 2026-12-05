"""Owner 2026-12-05: a second case of one plate waits until the first is finished, and a finished case's customer files leave
the Mac mini at once."""
import os

from autopilot_worker import loop, mac_phase, mac_plan, pipeline
from autopilot_worker.db import to_numbered
from autopilot_worker.pipeline import Outcome
from autopilot_worker.store import PLATE_AHEAD_SQL, PLATE_BUSY, PgRepo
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
    assert r == [[], [["abc123"]], [], [], [], []]


@needs_pg
def test_a_merimen_case_between_its_steps_goes_first():
    seed = [ORG,
            "INSERT INTO cases (id, org_id, plate, status, merimen_caseid, created_at) VALUES "
            "('a','o1','P1','waiting_user','M1', now()), ('b','o1','P1','phase_a', NULL, now() - interval '1 hour')",
            "INSERT INTO jobs (id, case_id, step, state, locked_at) VALUES (2,'b','phase_a','running', now())"]
    assert run([_ahead("b", 2)], seed=seed) == [[["P1"]]]


@needs_pg
def test_a_deleted_or_failed_first_case_holds_nothing():
    seed = [ORG,
            "INSERT INTO cases (id, org_id, plate, status, merimen_caseid, created_at, deleted_at) VALUES "
            "('a','o1','P1','waiting_user','M1', now() - interval '1 day', now()), ('b','o1','P1','phase_a', NULL, now(), NULL),"
            "('c','o1','P2','failed','M2', now() - interval '1 day', NULL), ('d','o1','P2','phase_a', NULL, now(), NULL)"]
    seed.append("INSERT INTO jobs (id, case_id, step, state, locked_at) VALUES (2,'b','phase_a','running', now()), (4,'d','phase_a','running', now())")
    assert run([_ahead("b", 2), _ahead("d", 4)], seed=seed) == [[], []]


class _Rec:
    def __init__(self):
        self.batches = []

    def execute(self, sql, params=()):
        return []

    def batch(self, statements):
        self.batches.append(list(statements))
        return []


def test_a_plate_wait_is_not_a_try_and_comes_back_in_2_minutes():
    repo = PgRepo("", db=_Rec())
    repo.apply({"id": 7, "case_id": "c", "org_id": "o", "attempts": 4, "step": "phase_a"},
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

    def apply(self, job, outcome):
        self.applied.append(outcome)


JOBA = {"id": 1, "case_id": "c2", "step": "phase_a", "org_id": "o1", "attempts": 1}


def test_run_job_waits_without_opening_anything_when_another_case_of_the_plate_goes_first(monkeypatch, tmp_path):
    monkeypatch.setenv("WORKER_MAC_SCRIPTS", "on")
    monkeypatch.setenv("WORKER_LOCK_DIR", str(tmp_path))
    repo = _Repo(ahead="ABC1")
    assert loop.run_job(None, repo, JOBA, inspect=None, namer=None, driver=None, download=None) == "phase_a"
    o = repo.applied[0]
    assert o.error == PLATE_BUSY and "ABC1" in o.event and "完成" in o.event and "Claude" not in o.event


def test_two_jobs_of_one_plate_never_run_at_once_on_the_host(monkeypatch, tmp_path):
    """egm-mac r4: the database order alone could let both go (a lease renewal moves locked_at); the host plate lock cannot."""
    monkeypatch.setenv("WORKER_MAC_SCRIPTS", "on")
    monkeypatch.setenv("WORKER_LOCK_DIR", str(tmp_path))
    plate, held = loop._plate_wait(_Repo(), JOBA, {"plate": "ABC 1"})
    assert plate is None and held is not None
    assert loop._plate_wait(_Repo(), {**JOBA, "id": 2, "case_id": "c3"}, {"plate": "abc1"}) == ("ABC1", None)
    assert loop._plate_wait(_Repo(), {**JOBA, "id": 3, "case_id": "c4"}, {"plate": "OTHER9"})[0] is None
    held.close()  # the first job ended: the plate is free again
    plate, again = loop._plate_wait(_Repo(), {**JOBA, "id": 2, "case_id": "c3"}, {"plate": "abc1"})
    assert plate is None and again is not None
    again.close()


def test_the_wait_fails_closed_and_is_only_for_mac_phase_jobs(monkeypatch, tmp_path):
    monkeypatch.setenv("WORKER_LOCK_DIR", str(tmp_path))
    monkeypatch.setenv("WORKER_MAC_SCRIPTS", "off")
    assert loop._plate_wait(_Repo(ahead="X"), JOBA, {"plate": "X"}) == (None, None)
    monkeypatch.setenv("WORKER_MAC_SCRIPTS", "on")
    assert loop._plate_wait(_Repo(ahead="X"), {**JOBA, "step": "checks"}, {"plate": "X"}) == (None, None)
    assert loop._plate_wait(_Repo(boom=True), JOBA, {"plate": "X"}) == ("X", None)  # a failed look waits
    assert loop._plate_wait(_Repo(ahead="X"), JOBA, {"plate": ""}) == (None, None)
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
    (home / "s2").mkdir()
    (home / "s2" / "cat_ABC1.json").write_text("{}")
    (home / "worker_batches" / "case2").mkdir()
    (b / "ids.txt").write_text("ABC1 22549278\n")
    (b / "create_submitted_ABC1").write_text("{}")
    gone = mac_phase.purge({"id": "case1", "plate": "ABC1"}, env)
    assert len(gone) == 5
    # only the duplicate guard's marks stay (plate + Merimen case id): the same claim uploaded again still stops as a duplicate
    assert sorted(os.listdir(b)) == ["create_submitted_ABC1", "ids.txt"]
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
    monkeypatch.setenv("WORKER_MAC_SCRIPTS", "off")
    pipeline.handle_job({"step": "checks"}, {"id": "c8"}, [], gate="ready", session="connected", photo_worker=False, writes=True,
                        namer=None, driver=None)
    assert seen == ["c9"]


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
        (b / "headstart_pid_ABC1.json").write_text(json.dumps({"pid": kid.pid}))
        mac_phase.purge({"id": "case1", "plate": "ABC1"}, {"WORKER_BATCH_ROOT": str(home / "worker_batches")})
        assert kid.wait(timeout=5) != 0
        assert not mac_headstart.stop(str(b), "ABC1")
    finally:
        kid.kill()
        kid.wait()
