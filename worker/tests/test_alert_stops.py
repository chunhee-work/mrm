"""One mail for each stop that waits for us (owner 2026-12-15), to WORKER_ALERT_EMAIL only."""
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from autopilot_worker import alerts, mac_phase
from autopilot_worker.db import to_numbered
from autopilot_worker.jobs import STOP_LINE
from autopilot_worker.pipeline import Outcome
from autopilot_worker.store import PgRepo
from test_claim import SEED, needs_pg, run

CASE_STOP_TS = (Path(__file__).resolve().parents[2] / "web" / "src" / "lib" / "case-stop.ts").read_text(encoding="utf-8")

OURS = [
    "Phase A stopped on our side after 9 tries over about 12 hours. phase_a.py ended with code 1",
    "Phase A stopped on our side after 9 tries over about 12 hours. the page said: Merimen's list has no Manager \"X\"",  # it only quotes the words
    "Stopped after 9 tries over about 12 hours. It will not be tried again by itself.",
    "Phase A stopped. STOP: ABC1 not created: 2 new open cases of this plate since this batch's submit (1, 2) (playbook 02)",
    "Phase A stopped. STOP: ABC1 not created again: an earlier submit of this batch did not report its result",
    "Stopped: a step tried to change the logged-in Merimen tab. Nothing was done on it; a person checks this case",
    "Worker error",
]
THEIRS = [
    "Phase A stopped. STOP: Merimen's list has no Manager \"X\"",
    "Phase A stopped. STOP: workshop not matched -> \"X\"",
    "Phase A stopped. workshop_missing",
    "Phase A stopped. profile_incomplete (manager)",
]


class _Repo:
    def __init__(self, rows=()):
        self.rows, self.reads = list(rows), 0

    def merimen_work_orgs(self):
        return set()

    def owner_email(self, org):
        return "customer@x"

    def stop_lines(self):
        self.reads += 1
        if isinstance(self.rows, Exception):
            raise self.rows
        return list(self.rows)


@pytest.fixture
def mails(monkeypatch):
    monkeypatch.setenv("WORKER_ALERT_EMAIL", "ops@x")
    got = []
    return SimpleNamespace(got=got, cfg=SimpleNamespace(mailer=lambda to, subj, html: got.append((to, subj, html)) or True))


def test_each_stop_is_mailed_once_also_after_a_restart(mails):
    r = _Repo([(7, "case-1", "phase_a", OURS[0])])
    assert alerts.check(mails.cfg, r) == ["stop:7"]
    assert alerts.check(mails.cfg, r) == [] and len(mails.got) == 1  # the state file is read again at each pass, as after a restart
    to, subject, body = mails.got[0]
    assert to == "ops@x" and subject.startswith("1 个案子停了") and "case-1 (phase_a)" in body
    assert "/admin/flow?internal=1" in body and "/admin/cases?internal=1" in body  # plate and reason; the first 8 characters of the id
    assert "phase_a.py" not in body  # the reason may quote a page of Merimen: it stays on the admin page
    r.rows = [(9, "case-1", "phase_a", OURS[0])]  # started again and stopped again: a new line
    assert alerts.check(mails.cfg, r) == ["stop:9"] and len(mails.got) == 2


def test_the_stops_of_one_pass_share_one_mail(mails):
    r = _Repo([(i, f"case-{i}", "phase_b", OURS[0]) for i in range(1, 41)])
    assert len(alerts.check(mails.cfg, r)) == 40 and len(mails.got) == 1
    assert mails.got[0][1].startswith("40 ") and "case-1 (phase_b), case-2 (phase_b)" in mails.got[0][2]


@pytest.mark.parametrize("line", OURS)
def test_a_stop_that_waits_for_us_is_mailed(mails, line):
    assert alerts.check(mails.cfg, _Repo([(1, "c", "phase_a", line)])) == ["stop:1"]


@pytest.mark.parametrize("line", THEIRS)
def test_a_stop_the_firms_user_mends_is_not(mails, line):
    assert alerts.check(mails.cfg, _Repo([(1, "c", "phase_a", line)])) == [] and mails.got == []


def test_without_the_operators_address_nothing_is_read_sent_or_marked(mails, monkeypatch):
    r = _Repo([(1, "c", "phase_a", OURS[0])])
    monkeypatch.delenv("WORKER_ALERT_EMAIL")
    assert alerts.check(mails.cfg, r) == [] and r.reads == 0 and mails.got == []
    monkeypatch.setenv("WORKER_ALERT_EMAIL", "ops@x")
    assert alerts.check(mails.cfg, r) == ["stop:1"]


def test_a_mail_that_did_not_go_out_is_tried_at_the_next_pass(mails):
    r = _Repo([(1, "c", "phase_a", OURS[0])])
    assert alerts.check(SimpleNamespace(mailer=lambda *a: False), r) == []
    assert alerts.check(mails.cfg, r) == ["stop:1"]


def test_a_failed_read_says_so_and_keeps_no_other_mail_back(mails, monkeypatch, capsys):
    monkeypatch.setattr(alerts, "NO_CHROME", {"org-b": "shared_chrome"})
    r = _Repo()
    r.rows = RuntimeError("the text of the error may hold anything")
    assert alerts.check(mails.cfg, r) == ["nochrome:org-b"]
    err = capsys.readouterr().err
    assert "RuntimeError" in err and "may hold anything" not in err


def test_the_worker_reads_a_stop_as_the_website_does():
    """The website's page and this mail must not disagree about what a stop is and who mends it (web/src/lib/case-stop.ts)."""
    ts = lambda name: json.loads(re.search(rf'export const {name} = (".*?");', CASE_STOP_TS).group(1))  # noqa: E731
    assert STOP_LINE == ts("STOP_LINE") and mac_phase._OUR_STOP.pattern == ts("OUR_STOP")
    for words in mac_phase._USER_MENDS.pattern.split("|"):
        assert words in CASE_STOP_TS, words
    for line in OURS + THEIRS:
        assert re.search(STOP_LINE, line), line


def _rows(event, **more):
    """The case_events rows the store writes for this event, in order."""
    got = []

    class Db:
        def batch(self, statements):
            got.extend(statements)
            return []
    PgRepo("", db=Db()).apply({"id": 1, "case_id": "c1", "step": "phase_a", "org_id": "o1", "attempts": 9}, Outcome("failed", event=event, **more))
    return [a[2] for s, a in got if "INTO case_events (case_id, step, message) SELECT" in s and len(a) > 2]


@pytest.mark.parametrize("line", ["Phase A stopped.", "Phase B stopped on our side.", "Phase A stopped on our side after 9 tries over about 12 hours.", "Phase A blocked."])
def test_a_stop_is_one_row_however_long(line):
    """Review 2026-12-23: cut after its first sentence, the reason stood in the next row, and three readers had to put the two together again."""
    stop = f"{line} STOP: XX1 not created. The form said: " + "Merimen answered this. " * 40
    assert len(stop) > 900 and _rows(stop) == [stop.strip()]
    assert _rows(f"{line} " + "x" * 5000) == [f"{line} " + "x" * (2000 - len(line) - 1)]
    steps = "Case created in Merimen. " + "Adjuster Report saved (41 s); " * 30
    assert len(_rows(steps)) > 1 and " ".join(_rows(steps)) == steps.strip()  # a report of many steps is still cut into rows


def _statement():
    got = []

    class Db:
        def execute(self, sql, params=()):
            got.append((sql, params))
            return []
    PgRepo("", db=Db()).stop_lines()
    return got[0]


def test_the_statement_has_no_bare_percent_sign():
    sql, _ = _statement()  # DB_TRANSPORT=tcp: psycopg reads a % as a placeholder
    assert "%" not in sql.replace("%s", "").replace("%%", "")


@needs_pg
def test_stop_lines_on_a_real_schema():
    ev = lambda case, line, at="now()", step="phase_a": f"INSERT INTO case_events (case_id, step, message, at) VALUES ('{case}', '{step}', '{line}', {at})"  # noqa: E731
    job = lambda case, state="failed", step="phase_a": f"INSERT INTO jobs (case_id, step, state) VALUES ('{case}', '{step}', '{state}')"  # noqa: E731
    more = ("INSERT INTO cases (id, org_id, plate, status) VALUES ('c4','o1','A4','phase_a'), ('c5','o1','A5','phase_a'), ('c6','o1','A6','phase_a'),"
            " ('c7','o1','A7','phase_a'), ('c8','o1','A8','phase_a'), ('c9','o1','A9','phase_b'), ('d1','o1','B1','done'), ('d2','o1','B2','phase_a')")
    seed = SEED[:2] + [
        more,
        job("c1"), ev("c1", "Phase A stopped on our side. old"), ev("c1", "Trying again"), ev("c1", "Phase A stopped on our side. new"), ev("c1", "Worker error", step="photo_model"),
        job("c2", "queued"), ev("c2", "Phase A stopped on our side. it runs again"),
        job("c3"), ev("c3", "Phase A stopped on our side. long ago", "now() - interval '4 days'"),
        job("c4"), ev("c4", "Phase A stopped. STOP: workshop not matched -> 12 rows"), ev("c4", "NOTE A4: check"),
        job("c5"), ev("c5", "Phase A stopped on our side. deleted since"), "UPDATE cases SET deleted_at = now() WHERE id = 'c5'",
        job("c6"), ev("c6", "A6 pending RC"),
        job("c7", step="photo_model"), ev("c7", "Worker error", step="photo_model"),
        job("c8"), ev("c8", "Phase A stopped on our side after 9 tries over about 12 hours. A8: createpar2_sinar.mjs crashed: " + "boom " * 100),
        # the failed job stays when a newer one is made (完成 again, new files): the case runs again, or is done
        job("c9"), ev("c9", "Phase A stopped on our side. it went on"), job("c9", "queued", "phase_b"),
        job("d1"), ev("d1", "Phase A stopped on our side. finished since"),
        job("d2"), ev("d2", "Phase A stopped on our side. a photo job is no Merimen step"), job("d2", "done", "photo_model"),
    ]
    rows = run([dict(zip(("sql", "params"), to_numbered(*_statement())))], seed=seed)[0]
    assert sorted(tuple(r[1:]) for r in rows) == [
        ("c1", "phase_a", "Phase A stopped on our side. new"),
        ("c4", "phase_a", "Phase A stopped. STOP: workshop not matched -> 12 rows"),
        ("c8", "phase_a", "Phase A stopped on our side after 9 tries over about 12 hours. A8: createpar2_sinar.mjs crashed: " + "boom " * 100),
        ("d2", "phase_a", "Phase A stopped on our side. a photo job is no Merimen step"),
    ]


def test_a_state_file_that_cannot_be_written_does_not_mail_the_same_stop_again(mails, tmp_path, monkeypatch, capsys):
    """A full disk: the stop was mailed again every minute until the mail service's day was used up."""
    folder = tmp_path / "locks"
    folder.write_text("in the way")
    monkeypatch.setenv("WORKER_LOCK_DIR", str(folder))
    r = _Repo([(7, "case-1", "phase_a", OURS[0])])
    assert alerts.check(mails.cfg, r) == ["stop:7"]
    assert alerts.check(mails.cfg, r) == [] and alerts.check(mails.cfg, r) == [] and len(mails.got) == 1
    r.rows.append((8, "case-2", "phase_b", OURS[0]))
    assert alerts.check(mails.cfg, r) == ["stop:8"] and "case-1" not in mails.got[1][2]
    assert capsys.readouterr().err.count("could not be written down (NotADirectoryError)") == 1
    folder.unlink()
    folder.mkdir()  # there is room again: the next pass writes all of it down
    assert alerts.check(mails.cfg, r) == [] and alerts._unsaved == [None]
    assert json.loads((folder / Path(alerts._state_path()).name).read_text())["stops"] == [7, 8]
