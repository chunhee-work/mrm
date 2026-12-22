"""The claim statement and the migration, run on a real Postgres engine (PGlite from web/node_modules).
Skipped when Node or web/node_modules is not there. PGlite has one connection, so true two-process races cannot be shown here;
what is shown: one statement, the claimed row comes back marked running, a second call gets a different job, nothing is taken twice."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from autopilot_worker.db import to_numbered
from autopilot_worker.jobs import CLAIM_SQL, RECLAIM_SQL, TOUCH_SQL, claim_params

HERE = Path(__file__).resolve().parent
PGLITE = HERE.parent.parent / "web" / "node_modules" / "@electric-sql" / "pglite"
needs_pg = pytest.mark.skipif(not (shutil.which("node") and PGLITE.is_dir()), reason="needs node and web/node_modules")

SEED = [
    "INSERT INTO organizations (id, name) VALUES ('o1', 'One'), ('o2', 'Two')",
    "INSERT INTO cases (id, org_id, plate, status) VALUES ('c1','o1','A1','phase_a'), ('c2','o1','A2','phase_a'), ('c3','o2','B1','phase_a')",
    "INSERT INTO jobs (case_id, step, state, created_at) VALUES ('c1','intake','queued', now() - interval '3 minutes'), ('c2','intake','queued', now() - interval '2 minutes'), ('c3','intake','queued', now() - interval '1 minute')",
]


def claim(worker: str, limit: int = 1):
    sql, args = to_numbered(CLAIM_SQL, claim_params(False, limit, worker))
    return {"sql": sql, "params": args}  # native types: PGlite does not infer from text the way the HTTP endpoint does


def run(steps, seed=SEED):
    p = subprocess.run(["node", str(HERE / "pglite_run.mjs")], input=json.dumps({"seed": seed, "steps": steps}), capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stderr[-500:]
    return json.loads(p.stdout)["results"]


def test_claim_is_one_statement():
    body = CLAIM_SQL.strip()
    assert body.upper().startswith("UPDATE JOBS") and "RETURNING" in body
    assert body.count("SKIP LOCKED") == 1
    assert ";" not in body


@needs_pg
def test_claims_are_exclusive_ordered_and_marked_running():
    r = run([claim("w1"), claim("w2"), claim("w1"), claim("w2"),
             {"sql": "SELECT id, state, locked_by, attempts FROM jobs ORDER BY id"}])
    first, second = r[0], r[1]
    assert len(first) == 1 and first[0][2] == "intake" and first[0][3] == 1  # oldest job, attempts 0 -> 1
    # ORG_CONCURRENCY=1: org o1 already has a running job, so the next claim skips o1's second job and takes o2's
    assert len(second) == 1 and second[0][4] == "o2"
    assert first[0][0] != second[0][0]
    assert r[2] == [] and r[3] == []  # nothing else is claimable
    states = {row[0]: row[1:] for row in r[4]}
    assert sorted(v[0] for v in states.values()) == ["queued", "running", "running"]
    assert {v[1] for v in states.values() if v[0] == "running"} == {"w1", "w2"}


@needs_pg
def test_org_limit_two_lets_the_same_org_run_two_jobs():
    r = run([claim("w1", 2), claim("w2", 2), claim("w3", 2)])
    assert [len(x) for x in r] == [1, 1, 1]
    assert len({x[0][0] for x in r}) == 3


@needs_pg
def test_not_before_is_respected():
    r = run([claim("w1")], seed=SEED[:2] + ["INSERT INTO jobs (case_id, step, state, not_before) VALUES ('c1','intake','queued', now() + interval '1 hour')"])
    assert r[0] == []


@needs_pg
def test_lease_expiry_requeues_with_a_wait_and_gives_up_after_the_last_try():
    seed = SEED[:2] + [
        "INSERT INTO jobs (id, case_id, step, state, attempts, locked_by, locked_at) VALUES "
        "(10,'c1','intake','running',1,'dead', now() - interval '30 minutes'),"
        "(11,'c1','photo_model','running',3,'dead', now() - interval '30 minutes'),"
        "(12,'c2','intake','running',1,'alive', now() - interval '1 minute'),"
        "(13,'c1','phase_a','running',8,'dead', now() - interval '30 minutes'),"
        "(14,'c1','phase_b','running',9,'dead', now() - interval '30 minutes')",
    ]
    reclaim, rargs = to_numbered(RECLAIM_SQL, (900, ""))
    touch, targs = to_numbered(TOUCH_SQL, (12, "alive"))
    wrong, wargs = to_numbered(TOUCH_SQL, (12, "someone-else"))
    r = run([
        {"sql": reclaim, "params": [str(a) for a in rargs]},
        {"sql": touch, "params": [str(a) for a in targs]},
        {"sql": wrong, "params": [str(a) for a in wargs]},
        {"sql": "SELECT id, state, locked_by, round(extract(epoch FROM not_before - now()) / 10) * 10 FROM jobs ORDER BY id"},
        {"sql": "SELECT case_id, step, message FROM case_events ORDER BY step"},
    ], seed=seed)
    assert sorted(x[0] for x in r[0]) == [10, 11, 13, 14]
    assert r[1] == [[12]] and r[2] == []  # only the holder can renew
    assert [[*x[:3], x[3] and int(float(x[3]))] for x in r[3]] == [
        [10, "queued", None, 30], [11, "failed", None, None], [12, "running", "alive", None], [13, "queued", None, 14400], [14, "failed", None, None]]
    # the job given up (the worker hung or died on it) gets the crash line, so its case can be deleted (plan #159); the requeued one not
    assert r[4] == [["c1", "phase_b", "Worker error"], ["c1", "photo_model", "Worker error"]]


def test_crash_line_is_the_one_the_web_matches():
    """loop.py writes WORKER_ERROR when it crashes; the web delete rule (case-delete.ts FAULT_LINE) matches the same text."""
    from autopilot_worker.jobs import WORKER_ERROR
    assert WORKER_ERROR == "Worker error"
    loop = (HERE.parent / "autopilot_worker" / "loop.py").read_text()
    assert 'event=WORKER_ERROR' in loop and '"Worker error"' not in loop
    assert 'event=WORKER_ERROR if last else again' in loop  # review r7: never on a requeue (the same job row runs again)
    web = (HERE.parent.parent / "web" / "src" / "lib" / "case-delete.ts").read_text()
    assert 'FAULT_LINE = "Worker error"' in web


@needs_pg
def test_a_job_this_worker_still_runs_keeps_its_row_after_a_long_db_outage():
    """WORKER_SLOTS > 1 (plan #150 I2): the lease ran out only because the DB was away; the slot still runs the job."""
    seed = SEED[:2] + [
        "INSERT INTO jobs (id, case_id, step, state, attempts, locked_by, locked_at) VALUES "
        "(10,'c1','intake','running',1,'w', now() - interval '30 minutes'),"
        "(11,'c2','intake','running',3,'w', now() - interval '30 minutes')",
    ]
    reclaim, rargs = to_numbered(RECLAIM_SQL, (900, "10,11"))
    r = run([{"sql": reclaim, "params": [str(a) for a in rargs]}, {"sql": "SELECT id, state FROM jobs ORDER BY id"}], seed=seed)
    assert r[0] == [] and r[1] == [[10, "running"], [11, "running"]]


@needs_pg
def test_a_claim_of_a_job_still_closing_in_a_slot_is_given_back_without_a_try():
    from autopilot_worker.jobs import GIVE_BACK_SQL

    seed = SEED[:2] + ["INSERT INTO jobs (id, case_id, step, state, attempts, locked_by, locked_at) VALUES (10,'c1','intake','running',2,'w', now())"]
    sql, args = to_numbered(GIVE_BACK_SQL, (10, "w"))
    r = run([{"sql": sql, "params": [str(a) for a in args]},
             {"sql": "SELECT state, attempts, locked_by, not_before > now() FROM jobs WHERE id = 10"}], seed=seed)
    assert r[1] == [["queued", 1, None, True]]


@needs_pg
def test_migration_0008_applies_twice_and_has_no_delete_grant():
    mig = (HERE.parent.parent / "web" / "drizzle" / "0008_case_screenshots.sql").read_text()
    again = [s for s in mig.split("--> statement-breakpoint") if s.strip()]
    r = run([{"sql": "SELECT count(*) FROM case_screenshots"}], seed=again)  # second run of the same file after the harness's first
    assert r[0] == [[0]]
    assert not re.search(r"GRANT[^;]*DELETE", mig, re.I)
    assert re.search(r"GRANT SELECT, INSERT, UPDATE ON \"case_screenshots\" TO autopilot_worker", mig)


@needs_pg
def test_a_deleted_case_is_never_claimed():
    seed = SEED[:2] + ["INSERT INTO jobs (case_id, step, state) VALUES ('c1','intake','queued')", "UPDATE cases SET deleted_at = now() WHERE id = 'c1'"]
    r = run([claim("w1")], seed=seed)
    assert r[0] == []


@needs_pg
def test_migration_0017_gives_the_worker_select_on_case_extras_only():
    mig = (HERE.parent.parent / "web" / "drizzle" / "0017_worker_case_extras_grant.sql").read_text()
    assert not re.search(r"GRANT[^;]*(DELETE|INSERT|UPDATE|TRUNCATE|ALL)", mig, re.I)
    assert "rolname = 'autopilot_worker'" in mig
    seed = ["CREATE ROLE autopilot_worker", mig, mig]  # runs twice with the role present
    r = run([
        {"sql": "SELECT has_table_privilege('autopilot_worker', 'case_extras', 'SELECT'), has_table_privilege('autopilot_worker', 'case_extras', 'INSERT'), has_table_privilege('autopilot_worker', 'case_extras', 'DELETE')"},
    ], seed=seed)
    assert r[0] == [[True, False, False]]


def _merimen_seed(workshops: int, extra=()):
    """One org ready for Merimen work (login ok, worker connected, consent) with a queued Phase A job for case c1."""
    ws = ", ".join("('o1', %d, 'W%d')" % (n, n) for n in range(1, workshops + 1))
    return [
        "INSERT INTO organizations (id, name) VALUES ('o1', 'One')",
        "INSERT INTO \"user\" (id, name, email) VALUES ('u1', 'U', 'u@x.invalid')",
        "INSERT INTO cases (id, org_id, plate, status) VALUES ('c1','o1','A1','phase_a')",
        "INSERT INTO merimen_credentials (org_id, username_hint, wrapped_dek, dek_nonce, username_ct, username_nonce, password_ct, password_nonce, verify_state) VALUES ('o1','h','x','x','x','x','x','x','ok')",
        "INSERT INTO worker_sessions (org_id, status) VALUES ('o1', 'connected')",
        "INSERT INTO ext_org_settings (org_id, enabled, consent_reference) VALUES ('o1', true, 'ref')",
        "INSERT INTO ext_consents (org_id, user_id, wording_version) VALUES ('o1', 'u1', 'v1')",
        "INSERT INTO jobs (case_id, step, state) VALUES ('c1','phase_a','queued')",
    ] + (["INSERT INTO merimen_workshops (org_id, slot, name) VALUES " + ws] if workshops else []) + list(extra)


def mclaim(worker: str = "w1"):
    sql, args = to_numbered(CLAIM_SQL, claim_params(True, 1, worker))
    return {"sql": sql, "params": args}


@needs_pg
def test_phase_a_waits_for_the_workshop_confirm_with_two_workshops():
    # owner 2026-11-29: not confirmed -> the case is not started in Merimen
    assert run([mclaim()], seed=_merimen_seed(2)) == [[]]
    assert run([mclaim()], seed=_merimen_seed(2, ["INSERT INTO merimen_case_workshop (case_id, slot) VALUES ('c1', 2)"])) == [[]]
    # confirmed, or already locked by the worker (the case was made): it goes
    for row in ["INSERT INTO merimen_case_workshop (case_id, slot, confirmed_at) VALUES ('c1', 2, now())",
                "INSERT INTO merimen_case_workshop (case_id, slot, locked_at, locked_name) VALUES ('c1', 1, now(), 'W1')"]:
        r = run([mclaim()], seed=_merimen_seed(2, [row]))
        assert len(r[0]) == 1 and r[0][0][2] == "phase_a", row


@needs_pg
def test_phase_a_needs_no_confirm_with_one_workshop_or_none():
    for n in (0, 1):
        r = run([mclaim()], seed=_merimen_seed(n))
        assert len(r[0]) == 1 and r[0][0][2] == "phase_a", n


@needs_pg
def test_migration_0019_counts_every_existing_case_as_confirmed():
    mig = (HERE.parent.parent / "web" / "drizzle" / "0019_workshop_confirm.sql").read_text()
    assert not re.search(r"\b(DROP|DELETE|TRUNCATE)\b", mig, re.I)
    seed = [
        "INSERT INTO organizations (id, name) VALUES ('o1', 'One')",
        "INSERT INTO cases (id, org_id, plate, status) VALUES ('c1','o1','A1','phase_a'), ('c2','o1','A2','phase_a')",
        "INSERT INTO merimen_case_workshop (case_id, slot) VALUES ('c2', 2)",
    ] + [s for s in mig.split("--> statement-breakpoint") if s.strip()] * 2  # runs twice
    r = run([{"sql": "SELECT case_id, slot, confirmed_at IS NOT NULL FROM merimen_case_workshop ORDER BY case_id"}], seed=seed)
    assert r[0] == [["c1", 1, True], ["c2", 2, True]]


@needs_pg
def test_phase_a_waits_when_the_cases_workshop_was_removed():
    # confirmed on workshop 2, then the user removed workshop 2: wait for a new pick + Confirm (the worker could only stop it)
    two_then_one = _merimen_seed(2, ["INSERT INTO merimen_case_workshop (case_id, slot, confirmed_at) VALUES ('c1', 2, now())",
                                     "DELETE FROM merimen_workshops WHERE org_id = 'o1' AND slot = 2"])
    assert run([mclaim()], seed=two_then_one) == [[]]
    # one workshop left and the case not confirmed, but on the removed slot: waits as well
    assert run([mclaim()], seed=_merimen_seed(1, ["INSERT INTO merimen_case_workshop (case_id, slot) VALUES ('c1', 2)"])) == [[]]
    # moved to the remaining workshop: with one workshop there is nothing to confirm
    r = run([mclaim()], seed=_merimen_seed(1, ["INSERT INTO merimen_case_workshop (case_id, slot) VALUES ('c1', 1)"]))
    assert len(r[0]) == 1


@needs_pg
def test_a_worker_lock_without_a_name_on_a_removed_workshop_waits_like_the_page():
    # the page offers this case a new pick (the lock never named a workshop and that workshop is gone): the worker waits for it
    seed = _merimen_seed(2, ["INSERT INTO merimen_case_workshop (case_id, slot, locked_at) VALUES ('c1', 3, now())"])
    assert run([mclaim()], seed=seed) == [[]]


@needs_pg
def test_the_fallback_claim_has_no_workshop_gate():
    from autopilot_worker.jobs import CLAIM_SQL_NO_WORKSHOPS
    assert "merimen_case_workshop" not in CLAIM_SQL_NO_WORKSHOPS and ";" not in CLAIM_SQL_NO_WORKSHOPS
    sql, args = to_numbered(CLAIM_SQL_NO_WORKSHOPS, claim_params(True, 1, "w1"))
    r = run([{"sql": sql, "params": args}], seed=_merimen_seed(2))
    assert len(r[0]) == 1


def test_store_claim_falls_back_only_when_the_workshop_tables_are_missing():
    from autopilot_worker.jobs import CLAIM_SQL_NO_WORKSHOPS
    from autopilot_worker.store import PgRepo

    class DB:
        def __init__(self, err):
            self.err, self.seen = err, []
        def execute(self, sql, params=None):
            self.seen.append(sql)
            if len(self.seen) == 1:
                raise Exception(self.err)
            return [(1, "c1", "phase_a", 1, "o1")]

    repo = PgRepo.__new__(PgRepo)
    repo.db = DB('column "confirmed_at" does not exist (42703)')
    assert repo.claim(ext_connect=True, worker_id="w")["case_id"] == "c1"
    assert repo.db.seen[1] == CLAIM_SQL_NO_WORKSHOPS
    repo.db = DB("permission denied for table jobs (42501)")
    with pytest.raises(Exception):
        repo.claim(ext_connect=True, worker_id="w")


def test_store_claim_does_not_fall_back_for_other_missing_objects():
    from autopilot_worker.store import PgRepo

    class DB:
        def execute(self, sql, params=None):
            raise Exception('relation "jobs_view" does not exist (42P01)')

    repo = PgRepo.__new__(PgRepo)
    repo.db = DB()
    with pytest.raises(Exception):
        repo.claim(ext_connect=True, worker_id="w")


@needs_pg
def test_a_checks_job_is_taken_without_a_session_in_owner_scripts_mode():
    """egm r12: in owner-scripts mode a checks job only marks the case finished and books no re-login, so a claim that still
    needed a live session left the case in "checking" until another job of the org logged in."""
    seed = ["INSERT INTO organizations (id, name) VALUES ('o1', 'One')",
            "INSERT INTO cases (id, org_id, plate, status) VALUES ('c1','o1','A1','checking')",
            "INSERT INTO ext_org_settings (org_id, enabled, consent_reference) VALUES ('o1', true, 'ref')",
            "INSERT INTO \"user\" (id, name, email) VALUES ('u1', 'U', 'u@x.invalid')",
            "INSERT INTO ext_consents (org_id, user_id, wording_version) VALUES ('o1', 'u1', 'v1')",
            "INSERT INTO jobs (case_id, step, state) VALUES ('c1','checks','queued')"]

    def claim_mode(mac):
        sql, args = to_numbered(CLAIM_SQL, claim_params(True, 1, "w1", mac=mac))
        return {"sql": sql, "params": args}
    assert run([claim_mode(False)], seed=seed) == [[]]
    r = run([claim_mode(True)], seed=seed)
    assert len(r[0]) == 1 and r[0][0][2] == "checks"


@needs_pg
def test_phase_a_waits_while_the_cases_photo_model_is_queued_or_running():
    # owner 2026-12-01: Phase A uploads the photos with the model's names, so it never starts before the model named them
    photo = "INSERT INTO case_photos (case_id, position, orig_n, model_name, name_state, named_by) VALUES ('c1', 0, 1, {}, '{}', {})"
    beat = "INSERT INTO worker_runtimes (id, seen_at, photo_model) VALUES ('w9', now(), 'repo')"  # a photo worker is alive
    for state in ("queued", "running"):
        seed = _merimen_seed(1, [f"INSERT INTO jobs (case_id, step, state, not_before) VALUES ('c1', 'photo_model', '{state}', now() + interval '1 day')",
                                 photo.format("NULL", "pending", "NULL"), beat])
        assert run([mclaim()], seed=seed) == [[]], state  # a photo with no name at all
        seed = _merimen_seed(1, [f"INSERT INTO jobs (case_id, step, state, not_before) VALUES ('c1', 'photo_model', '{state}', now() + interval '1 day')",
                                 photo.format("'Bonnet'", "named", "'claude'"), beat])
        assert run([mclaim()], seed=seed) == [[]], state  # Claude's name: the model replaces it first
        assert run([mclaim()], seed=seed) == [[]], state
        if state == "running":
            continue  # one running job per case (the usual claim rule) still holds
        # every photo already has the model's name: Phase A does not wait for the queued model
        seed = _merimen_seed(1, [f"INSERT INTO jobs (case_id, step, state, not_before) VALUES ('c1', 'photo_model', '{state}', now() + interval '1 day')",
                                 photo.format("'Bonnet'", "named", "'dinov2'")])
        r = run([mclaim()], seed=seed)
        assert len(r[0]) == 1 and r[0][0][2] == "phase_a", state
    # no photo worker alive for 15 minutes: the website says "not available"; Phase A goes on
    stuck = _merimen_seed(1, ["INSERT INTO jobs (case_id, step, state, created_at) VALUES ('c1', 'photo_model', 'queued', now() - interval '16 minutes')",
                              photo.format("NULL", "pending", "NULL")])
    sql_, args_ = to_numbered(CLAIM_SQL, claim_params(True, 1, "w1", photo=False))  # this worker has no photo model
    r = run([{"sql": sql_, "params": args_}], seed=stuck)
    assert len(r[0]) == 1 and r[0][0][2] == "phase_a"
    alive = stuck + ["INSERT INTO worker_runtimes (id, seen_at, photo_model) VALUES ('w9', now(), 'repo')"]
    assert run([{"sql": sql_, "params": args_}], seed=alive) == [[]]
    for state in ("done", "failed", "cancelled"):
        seed = _merimen_seed(1, [f"INSERT INTO jobs (case_id, step, state) VALUES ('c1', 'photo_model', '{state}')"])
        r = run([mclaim()], seed=seed)
        assert len(r[0]) == 1 and r[0][0][2] == "phase_a", state


@needs_pg
def test_migration_0022_marks_old_names_as_claude_and_adds_the_fallback_switch():
    mig = (HERE.parent.parent / "web" / "drizzle" / "0022_photo_named_by.sql").read_text()
    stmts = [s for s in mig.split("--> statement-breakpoint") if s.strip()]
    seed = SEED + [
        "INSERT INTO case_photos (case_id, position, orig_n, model_name, name_state) VALUES ('c1', 0, 1, 'Bonnet', 'named'), ('c1', 1, 2, NULL, 'pending')",
    ]
    r = run([{"sql": s} for s in stmts] + [{"sql": s} for s in stmts] + [
        {"sql": "SELECT orig_n, named_by, model_rev FROM case_photos ORDER BY orig_n"},
        {"sql": "SELECT photo_fallback FROM organizations ORDER BY id"},
    ], seed=seed)
    assert r[-2] == [[1, "claude", None], [2, None, None]]  # no photo_model job ever ran before: every stored name was Claude's
    assert r[-1] == [["off"], ["off"]]


@needs_pg
def test_only_a_worker_with_the_photo_model_takes_a_photo_model_job():
    seed = ["INSERT INTO organizations (id, name) VALUES ('o1', 'One')",
            "INSERT INTO cases (id, org_id, plate, status) VALUES ('c1','o1','A1','phase_a')",
            "INSERT INTO jobs (case_id, step, state) VALUES ('c1','photo_model','queued')"]

    def claim(photo):
        sql, args = to_numbered(CLAIM_SQL, claim_params(False, 1, "w1", photo=photo))
        return {"sql": sql, "params": args}
    assert run([claim(False)], seed=seed) == [[]]
    r = run([claim(True)], seed=seed)
    assert len(r[0]) == 1 and r[0][0][2] == "photo_model"


@needs_pg
def test_the_photo_model_neither_counts_toward_nor_waits_for_the_org_limit():
    # review r36: the photo model runs on its own worker; with org_limit 1 it never holds up the org's Merimen work, nor waits for it
    base = [
        "INSERT INTO organizations (id, name) VALUES ('o1', 'One')",
        "INSERT INTO cases (id, org_id, plate, status) VALUES ('c1','o1','A1','phase_a'), ('c2','o1','A2','phase_a')",
        "INSERT INTO jobs (case_id, step, state, locked_by, locked_at) VALUES ('c1', 'phase_a', 'running', 'x', now())",
        "INSERT INTO jobs (case_id, step, state) VALUES ('c2', 'photo_model', 'queued')",
    ]
    sql_, args_ = to_numbered(CLAIM_SQL, claim_params(False, 1, "w1", photo=True))
    r = run([{"sql": sql_, "params": args_}], seed=base)
    assert len(r[0]) == 1 and r[0][0][2] == "photo_model"
    # a running photo model does not count: the org's other read work is still taken
    busy = [base[0], base[1], "INSERT INTO jobs (case_id, step, state, locked_by, locked_at) VALUES ('c1', 'photo_model', 'running', 'x', now())",
            "UPDATE cases SET status = 'phase_a' WHERE id = 'c2'", "INSERT INTO jobs (case_id, step, state) VALUES ('c2', 'intake', 'queued')"]
    r = run([{"sql": sql_, "params": args_}], seed=busy)
    assert len(r[0]) == 1 and r[0][0][2] == "intake"


@needs_pg
def test_a_mac_checks_job_is_taken_while_the_org_is_held_capped_or_has_no_gate():
    """egm-mac r21: on the Mac path a checks job only deletes files and marks the case done, so an org hold (skip_orgs), the
    Chrome owner rule and the org's running cap never keep a finished case's files on the host; a case the old path parked under
    waiting_user is not marked done unchecked."""
    seed = ["INSERT INTO organizations (id, name) VALUES ('o1', 'One')",
            "INSERT INTO cases (id, org_id, plate, status) VALUES ('c1','o1','A1','checking'), ('c2','o1','A2','phase_a'), ('c3','o1','A3','waiting_user')",
            "INSERT INTO jobs (case_id, step, state) VALUES ('c2','phase_a','running'), ('c1','checks','queued'), ('c3','checks','queued')"]

    def claim_mode(mac):
        sql, args = to_numbered(CLAIM_SQL, claim_params(True, 1, "w1", skip_orgs=("o1",), one_chrome=True, mac=mac))
        return {"sql": sql, "params": args}
    assert run([claim_mode(False)], seed=seed) == [[]]
    r = run([claim_mode(True), claim_mode(True)], seed=seed)
    assert len(r[0]) == 1 and r[0][0][2] == "checks" and r[1] == []


def test_an_outcome_whose_write_dropped_is_sent_again_only_while_the_job_is_still_ours():
    # review 2026-12-18: one lost database answer left a finished phase running for the whole lease, then ran it again in Merimen
    from autopilot_worker import loop
    from autopilot_worker.db import DbError

    class Repo:
        def __init__(self, fails, mine):
            self.fails, self.mine, self.calls, self.guards = fails, mine, 0, []

        def apply(self, job, outcome, guard=None):
            self.calls += 1
            self.guards.append(guard)
            if self.calls <= self.fails:
                raise DbError("database unreachable")

        def still_mine(self, job_id, worker_id):
            if isinstance(self.mine, Exception):
                raise self.mine
            return self.mine

    r = Repo(fails=2, mine=True)
    loop.apply_outcome(r, {"id": 7}, object(), "w", sleep=lambda s: None)
    assert r.calls == 3  # the batch had not landed: sent until it does
    assert r.guards == ["w", "w", "w"]  # every send carries the "still ours" guard, so two sends can never both land
    r = Repo(fails=1, mine=False)
    loop.apply_outcome(r, {"id": 7}, object(), "w", sleep=lambda s: None)
    assert r.calls == 1  # the batch landed and only its answer was lost: never written twice
    r = Repo(fails=9, mine=True)
    try:
        loop.apply_outcome(r, {"id": 7}, object(), "w", sleep=lambda s: None)
        raise AssertionError("must raise")
    except DbError:
        assert r.calls == 4
    # the "is it still ours" question itself got no answer: never sent again blind
    r = Repo(fails=9, mine=DbError("database unreachable"))
    try:
        loop.apply_outcome(r, {"id": 7}, object(), "w", sleep=lambda s: None)
        raise AssertionError("must raise")
    except DbError:
        assert r.calls == 1


def test_the_second_send_of_an_outcome_starts_with_the_ownership_guard():
    from autopilot_worker.pipeline import Outcome
    from autopilot_worker.store import PgRepo

    sent = []

    class Db:
        def batch(self, st):
            sent.append(st)
            return []

    repo = PgRepo.__new__(PgRepo)
    repo.db = Db()
    job = {"id": 7, "case_id": 1, "org_id": "o", "step": "checks", "attempts": 1}
    repo.apply(job, Outcome(job_state="done"))
    repo.apply(job, Outcome(job_state="done"), guard="w1")
    assert "FOR UPDATE" not in sent[0][0][0]
    assert "FOR UPDATE" in sent[1][0][0] and sent[1][0][1] == (7, "w1") and len(sent[1]) == len(sent[0]) + 1


def _fill(repo, running):
    import threading

    from autopilot_worker import __main__ as m

    class Pool:
        def free(self):
            return 1

        def create_running(self):
            return False

        def running(self):
            return running

        def running_ids(self):
            return [j["id"] for j in running]

    class Cfg:
        ext_connect, worker_id, org_limit = True, "w1", 5

    m.fill_slots(Cfg(), repo, Pool(), threading.Event(), relogin_ready=False, skip_orgs=list)


def test_a_running_photo_job_keeps_the_claim_from_taking_a_second_one():
    seen = []

    class Repo:
        def claim(self, **k):
            seen.append(k["no_photo"])
            return None

    _fill(Repo(), [{"id": 3, "step": "photo_model"}])
    _fill(Repo(), [{"id": 3, "step": "phase_a"}])
    assert seen == [True, False]


def test_a_claim_whose_answer_was_lost_is_taken_back_at_once():
    from autopilot_worker.db import DbError

    calls, fresh = [], []

    class Repo:
        def claim(self, **k):
            raise DbError("database unreachable")

        def reclaim_orphans(self, worker_id, running, older_than=60, give_back=False, fresh_within=-1):
            calls.append((worker_id, list(running), older_than, give_back))
            fresh.append(fresh_within)
            return 1

    try:
        _fill(Repo(), [{"id": 3, "step": "phase_a"}])
        raise AssertionError("must raise")
    except DbError:
        pass
    assert calls == [("w1", [3], 0, True)]  # the try is given back: nothing ran
    assert 5 <= fresh[0] <= 10  # only a row locked during this very claim, not a restart orphan or an unwritten outcome


def test_a_restart_orphan_keeps_its_try_counted():
    # a job that kills the worker must still fail on its third claim, and its second run stays the strict one
    from autopilot_worker.store import PgRepo

    sent = []

    class Db:
        def execute(self, sql, params=()):
            sent.append(params)
            return []

    repo = PgRepo.__new__(PgRepo)
    repo.db = Db()
    repo.reclaim_orphans("w1", [4, 5])
    repo.reclaim_orphans("w1", [], older_than=0, give_back=True)
    repo.reclaim_orphans("w1", [], older_than=0, give_back=True, fresh_within=6)
    assert sent == [(0, "w1", 60, -1, 0, "4,5"), (1, "w1", 0, -1, 0, ""), (1, "w1", 0, 6, 6, "")]


@needs_pg
def test_the_lost_claim_take_back_leaves_older_orphans_alone_on_the_engine():
    from autopilot_worker.jobs import ORPHAN_SQL

    seed = [
        "INSERT INTO organizations (id, name) VALUES ('o1', 'One')",
        "INSERT INTO cases (id, org_id, plate, status) VALUES ('c1','o1','A1','phase_a'), ('c2','o1','A2','phase_a'), ('c3','o1','A3','phase_a')",
        # 1: locked this second (the lost claim). 2: locked 40 s ago (restart orphan / unwritten outcome). 3: locked 5 minutes ago
        "INSERT INTO jobs (case_id, step, state, locked_by, locked_at, attempts) VALUES "
        "('c1','phase_a','running','w1', now(), 2), ('c2','phase_a','running','w1', now() - interval '40 seconds', 2), "
        "('c3','phase_a','running','w1', now() - interval '5 minutes', 2)",
    ]

    def orphan(give, older, fresh, keep=""):
        sql, args = to_numbered(ORPHAN_SQL, (give, "w1", older, fresh, max(fresh, 0), keep))
        return {"sql": sql, "params": args}

    look = {"sql": "SELECT case_id, state, attempts, not_before > now() FROM jobs ORDER BY case_id"}
    r = run([orphan(1, 0, 6), look, orphan(0, 60, -1), look], seed=seed)
    # only the fresh claim, its try given back and no wait: nothing ran
    assert [list(x) for x in r[1]] == [["c1", "queued", 1, None], ["c2", "running", 2, None], ["c3", "running", 2, None]]
    # housekeeping: older than 60 s, the try kept, so it waits
    assert [list(x) for x in r[3]] == [["c1", "queued", 1, None], ["c2", "running", 2, None], ["c3", "queued", 2, True]]


@needs_pg
def test_a_job_that_kills_the_worker_waits_and_is_given_up_after_its_last_try_on_the_engine():
    """review r8: the restart take-back fails a row whose last try was counted, with the crash line, instead of queueing it for ever.
    Before that such a job waits like any failed one, so it does not take the worker down again at once."""
    from autopilot_worker.jobs import ORPHAN_SQL

    seed = [
        "INSERT INTO organizations (id, name) VALUES ('o1', 'One')",
        "INSERT INTO cases (id, org_id, plate, status) VALUES ('c1','o1','A1','phase_a'), ('c2','o1','A2','phase_a')",
        "INSERT INTO jobs (case_id, step, state, locked_by, locked_at, attempts) VALUES "
        "('c1','phase_a','running','w1', now() - interval '5 minutes', 9), ('c2','phase_a','running','w1', now() - interval '5 minutes', 2)",
    ]
    sql, args = to_numbered(ORPHAN_SQL, (0, "w1", 60, -1, 0, ""))
    r = run([{"sql": sql, "params": args}, {"sql": "SELECT case_id, state, attempts, round(extract(epoch FROM not_before - now()) / 10) * 10 FROM jobs ORDER BY case_id"},
             {"sql": "SELECT case_id, message FROM case_events ORDER BY case_id"}], seed=seed)
    assert [[*x[:3], x[3] and int(float(x[3]))] for x in r[1]] == [["c1", "failed", 9, None], ["c2", "queued", 2, 120]]
    assert [list(x) for x in r[2]] == [["c1", "Worker error"]]
