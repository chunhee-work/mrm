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
            # c, d: one plate, neither in Merimen; d runs now, c was uploaded first and is untouched
            "('c','o1','XYZ1','phase_a', NULL, now() - interval '2 hours'), ('d','o1','XYZ1','phase_a', NULL, now()),"
            # e: done, f: same plate as e, goes freely
            "('e','o1','Q1','done','M9', now() - interval '1 day'), ('f','o1','Q1','phase_a', NULL, now())",
            # d's job was taken first, c's a minute later (both running now); a's and b's, e's and f's jobs just taken
            "INSERT INTO jobs (id, case_id, step, state, locked_at) VALUES (4,'d','phase_a','running', now() - interval '1 minute'),"
            " (3,'c','phase_a','running', now()), (1,'a','phase_b','running', now()), (2,'b','phase_a','running', now() + interval '1 second'),"
            " (5,'e','checks','queued', NULL), (6,'f','phase_a','running', now())"]
    r = run([_ahead("a", 1), _ahead("b", 2), _ahead("c", 3), _ahead("d", 4), _ahead("f", 6)], seed=seed)
    # b waits for a (a's job taken just before b's), c waits for d (taken first), d goes on, a goes on, f is free
    assert r == [[], [["abc123"]], [["XYZ1"]], [], []]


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


def test_run_job_waits_without_opening_anything_when_another_case_of_the_plate_goes_first(monkeypatch):
    monkeypatch.setenv("WORKER_MAC_SCRIPTS", "on")

    class Repo:
        applied = []

        def load(self, cid):
            return {"id": cid, "plate": "ABC1"}

        def plate_ahead(self, jid, cid):
            return "ABC1"

        def apply(self, job, outcome):
            self.applied.append(outcome)

    repo = Repo()
    step = loop.run_job(None, repo, {"id": 1, "case_id": "c2", "step": "phase_a", "org_id": "o1", "attempts": 1},
                        inspect=None, namer=None, driver=None, download=None)
    assert step == "phase_a" and repo.applied[0].error == PLATE_BUSY and "ABC1" in repo.applied[0].event
    assert "Claude" not in repo.applied[0].event


def test_no_wait_off_the_mac_path_or_for_other_steps(monkeypatch):
    class Repo:
        def plate_ahead(self, jid, cid):
            return "ABC1"

    monkeypatch.setenv("WORKER_MAC_SCRIPTS", "off")
    assert loop._plate_wait(Repo(), {"id": 1, "step": "phase_a", "case_id": "c"}) is None
    monkeypatch.setenv("WORKER_MAC_SCRIPTS", "on")
    assert loop._plate_wait(Repo(), {"id": 1, "step": "checks", "case_id": "c"}) is None
    assert loop._plate_wait(Repo(), {"id": 1, "step": "phase_b", "case_id": "c"}) == "ABC1"

    class Broken:
        def plate_ahead(self, jid, cid):
            raise RuntimeError("db down")

    assert loop._plate_wait(Broken(), {"id": 1, "step": "phase_a", "case_id": "c"}) is None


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
    gone = mac_phase.purge({"id": "case1"}, env)
    assert len(gone) == 4 and not b.exists()
    assert not any((home / f"{x}_case1.json").exists() for x in ("cases", "report", "uploads"))
    assert (home / "s2" / "cat_ABC1.json").exists() and (home / "worker_batches" / "case2").exists()
    assert mac_phase.purge({"id": "case1"}, env) == []  # twice is fine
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
