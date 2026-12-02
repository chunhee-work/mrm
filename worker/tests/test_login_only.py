"""WORKER_LOGIN_ONLY=on (2026-12-02, Mac migration login test): housekeeping() must never touch a real case's jobs — only
heartbeat and the Merimen login/re-login paths run. See Config.login_only and loop.housekeeping's followup_cases guard."""
from autopilot_worker.config import Config
from autopilot_worker.loop import housekeeping


def test_config_parses_worker_login_only():
    assert Config.from_env({}).login_only is False
    assert Config.from_env({"WORKER_LOGIN_ONLY": "on"}).login_only is True


class FakeRepo:
    """Enough of PgRepo for housekeeping() to run one pass; records whether a real case's jobs were ever touched."""

    def __init__(self, cases):
        self._cases = cases
        self.touched_case_jobs = False

    def heartbeat(self, *a, **k):
        pass

    def reclaim_stale(self, *a, **k):
        return 0

    def ensure_sessions(self):
        pass

    def wanted(self):
        return []

    def followup_cases(self):
        return self._cases

    def gate(self, *a, **k):
        return "ready"

    def enqueue(self, *a, **k):
        self.touched_case_jobs = True


def _run(login_only):
    cfg = Config.from_env({"WORKER_LOGIN_ONLY": "on" if login_only else ""})
    case = {"id": "c1", "org_id": "o1", "status": "phase_a", "merimen_caseid": None, "waiting_photos": 0}
    repo = FakeRepo([(case, [])])
    housekeeping(cfg, repo, launch=lambda a: None, inspect=lambda p: None)
    return repo.touched_case_jobs


def test_login_only_never_enqueues_a_real_case_job():
    assert _run(login_only=True) is False


def test_normal_mode_still_enqueues_followup_jobs():
    assert _run(login_only=False) is True
