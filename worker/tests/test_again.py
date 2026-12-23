"""`python -m autopilot_worker.again` (review 2026-12-23): after a fault that hit every case, the stopped cases are started again in one go,
as "Try again" on the website does it for one. The rule of a stopped case stands twice, here and in web/src/lib: the first tests keep both the same."""
import json
import re
from pathlib import Path

import pytest

from autopilot_worker import again, jobs
from autopilot_worker.blobstore import R2
from autopilot_worker.config import Config
from autopilot_worker.db import to_numbered
from autopilot_worker.store import PgRepo

from test_claim import SEED, needs_pg, run

LIB = Path(__file__).resolve().parents[2] / "web" / "src" / "lib"
SERVER_TS, STOP_TS = (LIB / "case-stop-server.ts").read_text(encoding="utf-8"), (LIB / "case-stop.ts").read_text(encoding="utf-8")
OURS = "Phase A stopped on our side after 9 tries over about 12 hours. XX1: createpar2_sinar.mjs crashed: boom"
NAME = "Phase A stopped. XX1: Merimen's list has no Manager with the name saved on the Details page: correct the name there"
SHOP = "Phase A stopped. STOP: workshop not matched -> ['XX1 FILL ws=no rep=']"
CHECK = "Phase A stopped. STOP: XX1 not created: another Merimen case of this plate is open already: 6500000 (playbook 02)"


def _flat(sql: str) -> str:
    """One line, every value a `?`: the website writes ${caseId} (and one line break as the two signs \\n), the worker %(case)s."""
    return re.sub(r"\s+", " ", re.sub(r"\$\{[^}]*\}|%\(\w+\)s", "?", sql).replace("%%", "%").replace("\\n", " ")).strip()


def test_the_worker_and_the_website_agree_on_what_a_stopped_case_is_and_how_it_starts_again():
    ts = lambda start, end: re.search(re.escape(start) + r"(.*?)" + re.escape(end), SERVER_TS, re.S).group(1)  # noqa: E731
    stopped, newest = ts("const stoppedSql = sql`", "`;"), ts("const newestJob = sql`", "`;")
    phases = json.loads(json.dumps(ts("const PHASES = sql`", "`;")))
    inline = lambda sql: sql.replace("${stoppedSql}", stopped).replace("${PHASES}", phases)  # noqa: E731
    assert _flat(jobs.STOPPED) == _flat(stopped)
    assert _flat(jobs.NEWEST_JOB) == _flat(inline(newest))
    assert _flat(jobs.STOP_MESSAGE) == _flat(ts("SELECT c.id, j.step,\n      (", ") AS message"))
    assert _flat(jobs.AGAIN_SQL) == _flat("WITH q AS (" + inline(ts("db.execute(sql`WITH q AS (", "`)")))
    assert jobs.AGAIN_LINE == ts('export const AGAIN_LINE = "', '"')


def test_the_worker_and_the_website_agree_on_the_kind_of_every_stop():
    body = STOP_TS[STOP_TS.index("export function classifyStop"):STOP_TS.index("/** Where the button of a stop leads")]
    words = re.findall(r"/((?:[^/\n\\]|\\.)+)/i?(?:\.test\(m\)|\)\)\))", body)
    assert words == [w for _, w in jobs.STOP_KINDS[1:]], "a pattern was added or changed on one side only"
    table = (LIB / "case-stop.test.ts").read_text(encoding="utf-8")
    lines = [(json.loads(a), b) for a, b in re.findall(r'^  \[("(?:[^"\\]|\\.)*"), "(\w+)", ', table, re.M)]
    lines += [(a.replace("${TRIES}", "9 tries over about 12 hours"), b) for a, b in re.findall(r'^  \[`([^`]*)`, "(\w+)", ', table, re.M)]
    assert len(lines) > 35 and {b for _, b in lines} == {"ours", "names", "workshop", "check"}
    for line, kind in lines:
        assert jobs.stop_kind(line) == kind, line
    assert jobs.stop_kind(None) == jobs.stop_kind("") == "ours"


def _steps(*calls):
    """The statements PgRepo sends for these calls, as PGlite steps."""
    got = []

    class Db:
        def execute(self, sql, params=()):
            got.append(dict(zip(("sql", "params"), to_numbered(sql, params))))
            return []
    for name, *args in calls:
        getattr(PgRepo("", db=Db()), name)(*args)
    return got


LIST = ("stopped_cases",)
EV = lambda case, line, step="phase_a": "INSERT INTO case_events (case_id, step, message) VALUES ('%s', '%s', '%s')" % (case, step, line.replace("'", "''"))  # noqa: E731
JOB = lambda case, state="failed", step="phase_a": f"INSERT INTO jobs (case_id, step, state, attempts) VALUES ('{case}', '{step}', '{state}', 9)"  # noqa: E731


@needs_pg
def test_which_cases_are_stopped_on_a_real_schema():
    seed = SEED[:1] + [
        "INSERT INTO cases (id, org_id, plate, status, created_at) SELECT 'c' || n, 'o1', 'A' || n, 'waiting_user', timestamp '2026-01-01' + n * interval '1 minute' FROM generate_series(1, 9) n",
        JOB("c1"), EV("c1", "Phase A stopped. old"), EV("c1", "Trying again"), EV("c1", OURS), EV("c1", "NOTE A1: something else"),
        JOB("c2"), EV("c2", NAME),
        JOB("c3"), EV("c3", OURS), JOB("c3", "queued"),                                   # it runs again already
        JOB("c4"), EV("c4", OURS), "UPDATE cases SET deleted_at = now() WHERE id = 'c4'",
        JOB("c5"), EV("c5", OURS), "UPDATE cases SET status = 'done' WHERE id = 'c5'",
        JOB("c6"), EV("c6", OURS), "UPDATE cases SET status = 'pending_doc' WHERE id = 'c6'",  # it waits for its document
        JOB("c7", step="phase_b"),                                                        # Phase B before 完成: its own user comes first
        JOB("c8", step="phase_b"), "UPDATE cases SET photos_done_at = now() - interval '1 hour' WHERE id = 'c8'",  # it ended without a line
        JOB("c9", "paused"),                                                              # it waits for the login
    ]
    assert run(_steps(LIST), seed=seed)[0] == [
        ["c1", "o1", "A1", "phase_a", OURS], ["c2", "o1", "A2", "phase_a", NAME], ["c8", "o1", "A8", "phase_b", None]]


@needs_pg
def test_a_started_case_is_as_after_try_again():
    seed = SEED[:1] + [
        "INSERT INTO cases (id, org_id, plate, status, photos_done_at) VALUES ('c1','o1','A1','waiting_user', NULL), ('c2','o1','A2','waiting_user', now() - interval '1 hour')",
        "INSERT INTO merimen_case_workshop (case_id, slot, locked_at, locked_name) VALUES ('c1', 2, now(), 'OLD NAME')",
        JOB("c1"), EV("c1", OURS), JOB("c2", step="phase_b"), EV("c2", OURS.replace("Phase A", "Phase B"), "phase_b")]
    again_, other = _steps(("start_again", "c1", "o1"), ("start_again", "c2", "o1")), _steps(("start_again", "c1", "o2"))
    r = run(other + again_ + again_ + [
        {"sql": "SELECT case_id, step, state, attempts, locked_by, not_before <= now() FROM jobs ORDER BY id"},
        {"sql": "SELECT id, status FROM cases ORDER BY id"},
        {"sql": "SELECT slot, locked_at, locked_name, confirmed_at IS NOT NULL FROM merimen_case_workshop"},
        {"sql": "SELECT case_id, message FROM case_events WHERE message LIKE 'Trying again%' ORDER BY id"}], seed=seed)
    assert [len(x) for x in r[:5]] == [0, 1, 1, 0, 0]  # another firm's name starts nothing; a second start neither
    assert r[5] == [["c1", "phase_a", "queued", 1, None, True], ["c2", "phase_b", "queued", 1, None, True]]
    assert r[6] == [["c1", "phase_a"], ["c2", "phase_b"]] and r[7] == [[2, None, None, True]]
    assert r[8] == [["c1", "Trying again: put back by us"], ["c2", "Trying again: put back by us"]]


def test_the_statements_have_no_bare_percent_sign():
    from autopilot_worker.jobs import AGAIN_SQL, STOP_MESSAGE, STOPPED

    for sql in (AGAIN_SQL, STOP_MESSAGE, STOPPED):  # DB_TRANSPORT=tcp: psycopg reads a % as a placeholder
        assert "%" not in re.sub(r"%\(\w+\)s|%%", "", sql)


class _Repo:
    def __init__(self, rows, moved=()):
        self.rows, self.moved, self.started = rows, moved, []

    def stopped_cases(self):
        return self.rows

    def start_again(self, case, org):
        self.started.append((case, org))
        return case not in self.moved


@pytest.fixture
def cli(monkeypatch):
    rows = [("c1", "o1", "A1", "phase_a", OURS), ("c2", "o2", "A2", "phase_b", ""), ("c3", "o1", "A3", "phase_a", NAME),
            ("c4", "o1", "A4", "phase_a", SHOP), ("c5", "o2", "A5", "phase_a", CHECK)]
    box = type("Box", (), {"repo": _Repo(rows), "rings": [], "fail": False})()
    cfg = Config.from_env({"DATABASE_URL": "postgres://x", "WORKER_STATE": "/tmp/x"})
    object.__setattr__(cfg, "r2", R2("a", "k", "b", "s"))
    monkeypatch.setattr(again.Config, "from_env", classmethod(lambda cls: cfg))
    monkeypatch.setattr(again, "PgRepo", lambda *a: box.repo)

    def call(r2, method, key, data=None, **k):
        if box.fail:
            raise OSError("no network")
        box.rings.append((method, key, data))
        return 200, {}
    monkeypatch.setattr(again.doorbell, "_call", call)
    return box


def test_without_a_word_the_command_only_lists(cli, capsys):
    assert again.main([]) == 0 and cli.repo.started == [] and cli.rings == []
    out = capsys.readouterr().out
    assert [ln.split()[0] for ln in out.splitlines()] == ["ours", "ours", "names", "workshop", "check", "5"] and "nothing was changed" in out


@pytest.mark.parametrize("words,started", [
    (["ours"], ["c1", "c2"]), (["workshop"], ["c4"]), (["names"], ["c3"]), (["workshop", "names"], ["c3", "c4"]),
    (["c5"], ["c5"]), (["ours", "c5"], ["c1", "c2", "c5"]),  # a possible second case of the car: by its own number only
])
def test_only_what_was_asked_for_is_started_and_the_worker_is_woken_once(cli, capsys, words, started):
    assert again.main(words) == 0
    assert [c for c, _ in cli.repo.started] == started and dict(cli.repo.started).get("c2", "o2") == "o2"
    (method, key, data), = cli.rings
    assert (method, key) == ("PUT", "doorbell/ring") and data
    assert f"{len(started)} of {len(started)} started again" in capsys.readouterr().out


@pytest.mark.parametrize("words", [["check"], ["our"], ["c1", "c55"], ["--go"]])
def test_a_word_that_means_nothing_starts_nothing(cli, capsys, words):
    assert again.main(words) == 2 and cli.repo.started == [] and cli.rings == []
    assert words[-1] in capsys.readouterr().err


def test_a_case_that_moved_on_meanwhile_is_counted_and_an_unrung_bell_is_said(cli, capsys):
    cli.repo.moved = ("c1",)
    assert again.main(["ours"]) == 0 and "1 of 2 started again; the others are not stopped any more" in capsys.readouterr().out
    cli.fail = True
    assert again.main(["ours"]) == 1 and "restart it" in capsys.readouterr().err
