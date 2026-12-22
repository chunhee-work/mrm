"""Plan #254: a case's scripts use the port of the snapshot they started with; a run whose Chrome was restarted is put back."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from autopilot_worker import chrome_ports as cp
from autopilot_worker import mac_phase, mac_run

KEY = cp.key_for("org2")


@pytest.fixture(autouse=True)
def _auto(monkeypatch):
    cp.reset()
    monkeypatch.setenv("WORKER_CHROME_AUTO", "on")
    cp.publish(cp.make_map({"main": 9322, KEY: 51000}, {"owner": "main", "org2": KEY}, {**mac_run.ACCOUNT_OF_PORT, "51000": KEY},
                           auto=[KEY], on=True))
    yield
    cp.reset()


def _env(**kw):
    base = dict(batch="/b", account=KEY, test=False, done=False, plate="ABC1", manager="", adjuster="")
    base.update(kw)
    return mac_run._env(**base)


def test_env_uses_the_jobs_own_port_first():
    assert _env(port=51007)["MRM_CDP"] == "http://127.0.0.1:51007"


def test_env_falls_back_to_the_snapshot_port():
    assert _env()["MRM_CDP"] == "http://127.0.0.1:51000" and _env()["MRM_ACCOUNT"] == KEY and _env()["MRM_WORKER"] == "1"


def test_env_without_any_port_has_no_cdp(monkeypatch):
    cp.publish(cp.make_map({}, {}, {}, on=True))
    assert "MRM_CDP" not in _env()


class Driver:
    def __init__(self, port):
        self.port = port

    def cdp_port_for(self, org):
        return self.port


def _publish(port):
    acc = {"main": 9322, **({KEY: port} if port else {})}
    cp.publish(cp.make_map(acc, {"owner": "main", "org2": KEY}, {**mac_run.ACCOUNT_OF_PORT, **({str(port): KEY} if port else {})},
                           auto=[KEY], on=True, browsers={str(port): "/devtools/browser/b1"} if port else {}))


def test_account_port_from_one_snapshot():
    assert mac_phase._account_port(Driver(None), {"org_id": "org2"}) == (KEY, 51000)  # the snapshot, not the driver
    _publish(None)
    assert mac_phase._account_port(Driver(51000), {"org_id": "org2"}) == (None, None)


def test_account_port_switch_off_hands_no_port(monkeypatch):
    monkeypatch.setenv("WORKER_CHROME_AUTO", "off")
    cp.reset()
    assert mac_phase._account_port(Driver(9222), {"org_id": "x"}) == ("TC0607", None)  # mac_run._env picks the port as before


def _run(code=1, **kw):
    return SimpleNamespace(code=code, photo_stage=kw.get("photo_stage", False), chrome_changed=kw.get("chrome_changed", False),
                           stops=[], plate="ABC1")


def test_chrome_gone_requeues_only_on_positive_evidence():
    common = {}
    _publish(51009)
    out = mac_phase._chrome_gone(Driver(0), {"org_id": "org2"}, 51000, _run(), "A", common)
    assert out is not None and out.job_state == "requeue" and out.error == "chrome_restarted" and "restarted" in out.event
    _publish(51000)
    assert mac_phase._chrome_gone(Driver(0), {"org_id": "org2"}, 51000, _run(), "A", common) is None  # same Chrome: a real failure
    _publish(None)
    assert mac_phase._chrome_gone(Driver(0), {"org_id": "org2"}, 51000, _run(), "B", common) is None  # not known: never guessed
    _publish(51009)
    assert mac_phase._chrome_gone(Driver(0), {"org_id": "org2"}, 51000, _run(code=0), "A", common) is None
    assert mac_phase._chrome_gone(Driver(0), {"org_id": "org2"}, None, _run(), "A", common) is None
    assert mac_phase._chrome_gone(Driver(0), {"org_id": "org2"}, 51000, _run(photo_stage=True), "B", common) is None  # playbook 06
    # the script itself saw another Chrome on its port (exit 76)
    _publish(51000)
    out = mac_phase._chrome_gone(Driver(0), {"org_id": "org2"}, 51000, _run(code=76, chrome_changed=True), "A", common)
    assert out.error == "chrome_restarted" and out.stop_error == "chrome_restarted"  # the last try waits for a person
    # a 76 during the photo stage: the photo script before it was cut off half way, so a person looks (playbook 06)
    photo = _run(code=76, chrome_changed=True, photo_stage=True)
    assert mac_phase._chrome_gone(Driver(0), {"org_id": "org2"}, 51000, photo, "B", common) is None
    assert photo.stops and "playbook 06" in photo.stops[0]


def test_chrome_restarted_on_the_last_try_waits_for_a_person():
    """Plan D: a job that keeps losing its Chrome ends after its tries with the case waiting for a person, never left in phase_a."""
    from autopilot_worker import store
    from autopilot_worker.jobs import MAX_TRIES
    from autopilot_worker.pipeline import Outcome

    from test_store_sql import Rec

    rec = Rec()
    out = Outcome("requeue", error="chrome_restarted", stop_error="chrome_restarted", event="x")
    store.PgRepo("", db=rec).apply({"id": "j", "case_id": "c", "attempts": MAX_TRIES, "step": "phase_a", "org_id": "o"}, out)
    sent = [x for batch in rec.batches for x in batch]
    text = " ".join(str(x) for x in sent)
    assert "failed" in text and "waiting_user" in text


def test_no_account_waits_for_an_auto_org_and_stops_a_static_one():
    _publish(None)
    assert mac_phase._no_account({"org_id": "org2"}, "A").job_state == "requeue"
    out = mac_phase._no_account({"org_id": "stranger"}, "A")
    assert out.job_state == "requeue"  # unmapped org in auto mode is an auto org too
    cp.publish(cp.make_map({"main": 9322}, {"owner": "main"}, {}, on=False))
    assert mac_phase._no_account({"org_id": "x"}, "A").job_state == "failed"
    # a job that knows its try waits for the operator by itself (owner 2026-12-22); only after the last try the case says so
    assert mac_phase._no_account({"org_id": "x"}, "A", SimpleNamespace(attempts=8)).job_state == "requeue"
    last = mac_phase._no_account({"org_id": "x"}, "A", SimpleNamespace(attempts=9))
    assert last.job_state == "failed" and last.error == "no_account" and last.event.startswith("Phase A stopped on our side after 9 tries over about 12 hours. ")


def test_env_sends_the_proven_browser_and_refuses_a_foreign_port():
    _publish(51000)
    e = _env(port=51000)
    assert e["MRM_CDP_BROWSER"] == "/devtools/browser/b1"
    assert _env(port=9322)["MRM_CDP_BROWSER"] == "gone"  # a port that is not this account's own Chrome in this snapshot
    assert "MRM_CDP_BROWSER" not in _env(account="TC0607", port=None)


def test_give_back_requeues_keep_the_try():
    from autopilot_worker.store import GIVE_BACK

    assert {"chrome_wait", "create_busy"} <= set(GIVE_BACK)
    assert "chrome_restarted" not in GIVE_BACK  # review r2: a run that keeps losing its Chrome uses its tries, it never loops for ever


def test_account_port_refuses_an_auto_org_with_old_scripts(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(cp, "scripts_support_auto", lambda path=None: False)
    assert mac_phase._account_port(Driver(None), {"org_id": "org2"}) == (None, None)


def test_scripts_checked_again_after_the_pull(monkeypatch):
    """Plan B: the marker is read again inside the host lock (after any rules pull), right before an auto org's scripts run."""
    monkeypatch.setattr(cp, "scripts_support_auto", lambda path=None: False)
    assert mac_phase._scripts_old_now({"org_id": "org2"}) and not mac_phase._scripts_old_now({"org_id": "owner"})
    monkeypatch.setattr(cp, "scripts_support_auto", lambda path=None: True)
    assert not mac_phase._scripts_old_now({"org_id": "org2"})
