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


def test_account_port_from_one_snapshot():
    assert mac_phase._account_port(Driver(51000), {"org_id": "org2"}) == (KEY, 51000)
    assert mac_phase._account_port(Driver(None), {"org_id": "org2"}) == (None, None)
    assert mac_phase._account_port(Driver(40000), {"org_id": "org2"}) == (None, None)  # a port nobody knows: never guessed


def test_chrome_gone_requeues_only_when_port_changed():
    common = {}
    failed = SimpleNamespace(code=1)
    out = mac_phase._chrome_gone(Driver(51009), {"org_id": "org2"}, 51000, failed, "A", common)
    assert out is not None and out.job_state == "requeue" and "restarted" in out.event
    assert mac_phase._chrome_gone(Driver(51000), {"org_id": "org2"}, 51000, failed, "A", common) is None  # same Chrome: a real failure
    assert mac_phase._chrome_gone(Driver(None), {"org_id": "org2"}, 51000, failed, "B", common).job_state == "requeue"  # gone
    assert mac_phase._chrome_gone(Driver(51009), {"org_id": "org2"}, 51000, SimpleNamespace(code=0), "A", common) is None
    assert mac_phase._chrome_gone(Driver(51009), {"org_id": "org2"}, None, failed, "A", common) is None
