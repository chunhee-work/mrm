"""Several cases' Mac scripts at once on one host (WORKER_SLOTS > 1, owner 2026-12-02 "a & B"): the host lock is shared by script runs
and exclusive only for the rules pull; the files every case rewrites are merged under a file lock; a new case's create ends the
create hold as soon as phase_a.py is past "4 ids"."""

import importlib.util
import json
import os
import threading
import time

import pytest

from autopilot_worker import mac_phase, mac_plan, mac_run, pool, rules

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


@pytest.fixture
def host(tmp_path, monkeypatch):
    monkeypatch.setattr(mac_plan, "MRM_BOT", str(tmp_path))
    monkeypatch.setattr(mac_phase, "_PULL_TRY", {"at": 0.0})
    monkeypatch.setattr(rules, "sha", lambda **k: "abc123")
    monkeypatch.setattr(time, "sleep", lambda s: original_sleep(min(s, 0.01)))
    return tmp_path


original_sleep = time.sleep


def test_two_script_runs_hold_the_host_together(host):
    pulls = []
    a = mac_phase._lock("TC0607", lambda: pulls.append(1) or "Rules: abc123")
    la = a.__enter__()
    b = mac_phase._lock("TC0607", lambda: pulls.append(2) or "Rules: abc123")
    t0 = time.monotonic()
    lb = b.__enter__()  # not blocked by a's run
    assert time.monotonic() - t0 < 1
    assert la == "Rules: abc123"
    assert lb.startswith("Rules: abc123 (not pulled")  # a's script runs: the pull would change files under it
    assert pulls == [1]
    with b:
        pass
    with a:
        pass


def test_entering_twice_returns_the_same_line_and_pulls_once(host):
    n = []
    lk = mac_phase._lock("TC0607", lambda: n.append(1) or "Rules: abc123")
    assert lk.__enter__() == "Rules: abc123"
    with lk as line:
        assert line == "Rules: abc123"
    assert n == [1]


def test_the_line_says_when_the_worker_itself_runs_older_code(host, monkeypatch):
    monkeypatch.setattr(rules, "behind", lambda **k: " [older worker]")
    a = mac_phase._lock("TC0607", lambda: "Rules: abc123")
    assert a.__enter__() == "Rules: abc123 [older worker]"
    b = mac_phase._lock("TC0607", lambda: "Rules: abc123")  # and on a run that did not pull
    with b as line, a:
        assert line == "Rules: abc123 (not pulled: another case's script was running) [older worker]"


def test_a_failing_pull_leaves_the_host_free(host):
    def broken():
        raise rules.RulesMissing("not a checkout")

    with pytest.raises(rules.RulesMissing):
        mac_phase._lock("TC0607", broken).__enter__()
    mac_phase._PULL_TRY["at"] = 0.0
    with mac_phase._lock("TC0607", lambda: "Rules: abc123") as line:  # exclusive at once: nothing was left locked
        assert line == "Rules: abc123"


def test_a_due_pull_waits_for_running_scripts_and_holds_new_ones_back(host, monkeypatch):
    order = []
    first = mac_phase._lock("TC0607", lambda: "Rules: abc123")
    first.__enter__()  # a case's script is running
    mac_phase._PULL_TRY["at"] = 0.0  # this process has not pulled for PULL_DUE
    monkeypatch.setenv("RULES_DIR", "/opt/rules")

    def pulling():
        with mac_phase._lock("TC0607", lambda: order.append("pull") or "Rules: abc123"):
            order.append("run after pull")

    t = threading.Thread(target=pulling)
    t.start()
    for _ in range(200):
        if (host / "state" / "worker_pull.want").exists():
            break
        original_sleep(0.01)
    assert (host / "state" / "worker_pull.want").exists()
    mac_phase._PULL_TRY["at"] = 0.0  # still due for the newcomer's check too

    def newcomer():
        lk = mac_phase._HostLock(lambda: order.append("newcomer pulled") or "Rules: abc123")
        lk._due = lambda: False  # it would not pull itself: it must wait behind the wanted pull
        with lk:
            order.append("newcomer runs")

    n = threading.Thread(target=newcomer)
    n.start()
    original_sleep(0.2)
    assert order == []  # the pull waits for the first script; the newcomer waits for the pull
    first.__exit__()
    t.join(5)
    n.join(5)
    assert order.index("pull") < order.index("newcomer runs")
    assert not (host / "state" / "worker_pull.want").exists()


def test_a_due_pull_gives_up_after_pull_wait_max_and_runs_on_the_current_commit(host, monkeypatch):
    """review r7: one hung script must not hold every other case of the host back for hours."""
    order = []
    first = mac_phase._lock("TC0607", lambda: "Rules: abc123")
    first.__enter__()  # a script that does not end
    mac_phase._PULL_TRY["at"] = 0.0
    monkeypatch.setenv("RULES_DIR", "/opt/rules")
    monkeypatch.setattr(mac_phase, "PULL_WAIT_MAX", 0.3)
    with mac_phase._lock("TC0607", lambda: order.append("pull") or "Rules: abc123") as line:
        order.append("ran")
    assert order == ["ran"] and "not pulled" in line
    assert not (host / "state" / "worker_pull.want").exists()
    assert not mac_phase._HostLock(lambda: "x")._due()  # the next job does not wait again at once
    first.__exit__()


def test_a_want_mark_of_a_dead_process_is_ignored(host):
    (host / "state").mkdir(exist_ok=True)
    (host / "state" / "worker_pull.want").write_text("999999999:1")
    assert mac_phase._want_holder() == ""
    assert not (host / "state" / "worker_pull.want").exists()


def test_the_line_names_the_commit_another_pull_moved_to(host, monkeypatch):
    monkeypatch.setenv("RULES_DIR", "/opt/rules")
    monkeypatch.setattr(rules, "sha", lambda **k: "def456")
    assert mac_phase._HostLock._same("Rules: abc123") == "Rules: def456 (pulled again by another case just before this one started)"
    assert mac_phase._HostLock._same("Rules: def456 (pull failed)") == "Rules: def456 (pull failed)"


def test_phase_a_past_ids_ends_the_create_hold():
    assert not mac_run._past_create("== 3 create\n")
    assert not mac_run._past_create("== 4 ids\n")
    assert mac_run._past_create("== 5 Adjuster Report\n")
    assert mac_run._past_create("== 12 Step 2 head start (read-only)\n")
    assert not mac_run._past_create("   == 5 not a header\n")


def test_the_script_output_marks_this_slots_job_create_done(monkeypatch, tmp_path):
    job = {"id": 1, "step": "phase_a", "create": True}
    monkeypatch.setattr(mac_run, "_gap", lambda: None)
    pool._CURRENT.job = job
    try:
        code, out = mac_run._run(["sh", "-c", "echo '== 3 create'; echo '== 5 Adjuster Report'"], dict(os.environ), 30, cwd=str(tmp_path))
    finally:
        pool._CURRENT.job = None
    assert code == 0 and "== 5" in out
    assert job.get("create_done") is True


def _naming():
    spec = importlib.util.spec_from_file_location("naming_desk_naming", os.path.join(REPO, "tools", "naming-desk", "naming.py"))
    m = importlib.util.module_from_spec(spec)
    import sys

    sys.path.insert(0, os.path.join(REPO, "tools", "naming-desk"))
    sys.path.insert(0, os.path.join(REPO, "typesafe", "photo_train"))
    try:
        spec.loader.exec_module(m)
    except ImportError as e:  # the naming rules module is not importable here
        if os.environ.get("CI"):  # review r13: in CI a broken naming.py / name_rules fails, never a silent skip
            raise
        pytest.skip(f"naming.py imports: {e}")
    return m


def test_photoplan_merge_keeps_every_plate_written_side_by_side(tmp_path):
    m = _naming()
    pf = str(tmp_path / "photoplan.json")
    json.dump({"OLD1": [["a", "D", "Bonnet"]]}, open(pf, "w"))
    ts = [threading.Thread(target=m.merge_json, args=(pf, {f"P{i}": [[f"x{i}", "D", "Door"]]})) for i in range(12)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    got = json.load(open(pf))
    assert set(got) == {"OLD1"} | {f"P{i}" for i in range(12)}
    assert not [f for f in os.listdir(tmp_path) if f.startswith(".photoplan.")]  # no temp file left


def test_the_scripts_write_their_shared_files_safely():
    ap = open(os.path.join(REPO, "tools", "step2", "apply_plan.py")).read()
    assert "fcntl.flock" in ap and "os.replace" in ap and "json.dump(ext,open(" not in ap
    for f in ("tools/labourfill.mjs", "tools/mrm-bot/labourfill.mjs"):
        s = open(os.path.join(REPO, f)).read()
        assert "'/tmp/lf_parts.json'" not in s and "lf_parts_${process.pid}" in s


def test_without_a_rules_checkout_a_busy_host_never_waits_to_pull(host, monkeypatch):
    monkeypatch.delenv("RULES_DIR", raising=False)
    first = mac_phase._lock("TC0607", lambda: "Rules: website repo copy abc123 (RULES_DIR not set)")
    first.__enter__()
    mac_phase._PULL_TRY["at"] = 0.0
    t0 = time.monotonic()
    with mac_phase._lock("TC0607", lambda: "x") as line:
        assert line.startswith("Rules: abc123 (not pulled")
    assert time.monotonic() - t0 < 1
    assert not (host / "state" / "worker_pull.want").exists()
    with first:
        pass


def test_close_tabs_waits_for_a_run_that_starts_and_skips_while_one_runs(tmp_path):
    import subprocess
    import sys

    code = (
        "import os,sys;sys.path.insert(0,%r);os.environ['HOME']=%r;import mrm;"
        "mrm.safe=lambda *a,**k: print('CLOSED');mrm.close_tabs_if_alone()"
    ) % (os.path.join(REPO, "tools", "batch"), str(tmp_path))
    os.makedirs(tmp_path / "mrm-bot" / "state", exist_ok=True)
    holder = subprocess.Popen([sys.executable, "-c", (
        "import os,sys,time;sys.path.insert(0,%r);os.environ['HOME']=%r;import mrm;print('up',flush=True);time.sleep(3)"
    ) % (os.path.join(REPO, "tools", "batch"), str(tmp_path))], stdout=subprocess.PIPE, text=True)
    assert holder.stdout.readline().strip() == "up"
    for f in os.listdir(tmp_path / "mrm-bot" / "state" / "run"):  # only the lock decides here, not the pid files
        os.remove(tmp_path / "mrm-bot" / "state" / "run" / f)
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30).stdout
    assert "closetabs skipped" in out and "CLOSED" not in out
    holder.wait(10)
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30).stdout
    assert "CLOSED" in out
