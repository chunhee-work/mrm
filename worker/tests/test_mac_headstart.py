"""Step 2 head start (playbook 07): plan after Phase A, REVISE only the changed names after 完成."""
import json
import os

from autopilot_worker import mac_headstart as hs, mac_plan


def _w(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f)


def _case(tmp_path, monkeypatch):
    home = tmp_path / "mrm-bot"
    monkeypatch.setattr(mac_plan, "MRM_BOT", str(home))
    b = tmp_path / "case1"
    _w(b / "report" / "final_ABC1.json", [{"n": 1, "name": "Rear Bumper"}, {"n": 2, "name": "Rear Lamp RH"}])
    _w(home / "s2" / "cat_ABC1.json", {"cat": []})
    return str(b), home


class _P:
    pid = 999999


def test_start_snapshots_and_runs_detached(tmp_path, monkeypatch):
    b, _ = _case(tmp_path, monkeypatch)
    seen = {}
    assert hs.start(b, "ABC1", popen=lambda cmd, **k: seen.update(cmd=cmd, k=k) or _P())
    assert seen["cmd"][1:4] == ["-m", "autopilot_worker.mac_headstart", b] and seen["k"]["start_new_session"]
    assert json.load(open(os.path.join(b, "headstart_snap_ABC1.json")))["names"] == {"1": "Rear Bumper", "2": "Rear Lamp RH"}


def test_no_catalogue_no_head_start(tmp_path, monkeypatch):
    b, home = _case(tmp_path, monkeypatch)
    os.remove(home / "s2" / "cat_ABC1.json")
    assert not hs.start(b, "ABC1", popen=lambda *a, **k: _P())


def _ready(b, plan):
    hs.start(b, "ABC1", popen=lambda *a, **k: _P())
    _w(hs._p(b, "plan", "ABC1"), plan)  # in the plan folder (egm r12)
    _w(os.path.join(b, "headstart_done_ABC1.json"), {"ok": True, "note": "ok", "sha": hs._sha(hs._p(b, "plan", "ABC1"))})


def test_unchanged_names_use_the_head_start_plan_without_an_agent(tmp_path, monkeypatch):
    b, _ = _case(tmp_path, monkeypatch)
    _ready(b, {"CP": ["1@1"]})
    ok, note = hs.plan(b, "ABC1", runner=lambda *a, **k: (_ for _ in ()).throw(AssertionError("no agent run")))
    assert ok and "no names changed" in note
    assert json.load(open(mac_plan.plan_path("ABC1"))) == {"CP": ["1@1"]}


def test_changed_names_revise_only_those(tmp_path, monkeypatch):
    b, _ = _case(tmp_path, monkeypatch)
    _ready(b, {"CP": ["1@1"]})
    _w(os.path.join(b, "report", "final_ABC1.json"), [{"n": 1, "name": "Rear Bumper"}, {"n": 2, "name": "Rear Lamp LH"}])
    asked = {}

    class R:
        returncode, stdout, stderr = 0, "revised", ""

    def run(cmd, **k):
        asked["p"] = cmd[cmd.index("-p") + 1]
        _w(mac_plan.private_path(mac_plan.plan_path("ABC1")), {"CP": ["1@2"]})
        return R()
    ok, note = hs.plan(b, "ABC1", runner=run)
    assert ok and "1 changed names" in note
    assert "#2 Rear Lamp RH -> Rear Lamp LH" in asked["p"] and "REVISE" in asked["p"]


def test_a_revise_that_rewrites_nothing_falls_back_to_the_full_plan(tmp_path, monkeypatch):
    """egm r19: the copied head-start plan must not pass as the revise's own output."""
    b, _ = _case(tmp_path, monkeypatch)
    _ready(b, {"CP": ["1@1"]})
    _w(os.path.join(b, "report", "final_ABC1.json"), [{"n": 1, "name": "Rear Bumper"}, {"n": 2, "name": "Rear Lamp LH"}])
    asked = []

    class R:
        returncode, stdout, stderr = 0, "nothing to change", ""

    def run(cmd, **k):
        p = cmd[cmd.index("-p") + 1]
        asked.append(p)
        if "Rear Lamp RH -> Rear Lamp LH" not in p:
            _w(mac_plan.private_path(mac_plan.plan_path("ABC1")), {"CP": ["1@2"]})
        return R()
    ok, note = hs.plan(b, "ABC1", runner=run)
    assert len(asked) == 2 and "Rear Lamp RH -> Rear Lamp LH" in asked[0] and "Rear Lamp RH -> Rear Lamp LH" not in asked[1]
    assert "REVISE failed" in note and "wrote no final plan" in note


def test_failed_head_start_falls_back_to_the_full_plan(tmp_path, monkeypatch):
    b, _ = _case(tmp_path, monkeypatch)
    hs.start(b, "ABC1", popen=lambda *a, **k: _P())
    _w(os.path.join(b, "headstart_done_ABC1.json"), {"ok": False, "note": "not logged in"})
    asked = {}

    class R:
        returncode, stdout, stderr = 0, "full", ""

    def run(cmd, **k):
        asked["p"] = cmd[cmd.index("-p") + 1]
        _w(mac_plan.private_path(mac_plan.plan_path("ABC1")), {"CP": []})
        return R()
    ok, note = hs.plan(b, "ABC1", runner=run, wait=0)
    assert ok and "full plan: head start failed" in note and "IN FULL" in asked["p"]


def test_off_switch(tmp_path, monkeypatch):
    b, _ = _case(tmp_path, monkeypatch)
    monkeypatch.setenv("WORKER_HEADSTART", "off")
    assert not hs.start(b, "ABC1", popen=lambda *a, **k: _P())


def test_rules_moved_since_the_head_start_means_a_full_plan(tmp_path, monkeypatch):
    """The head start runs outside the host lock: when another job's pull moved the rules meanwhile, Phase B plans in full on its
    own commit, so one case never mixes two commits (egm r3)."""
    from autopilot_worker import rules

    b, _ = _case(tmp_path, monkeypatch)
    monkeypatch.setattr(rules, "sha", lambda **k: "aaaa")
    _ready(b, {"CP": ["1@1"]})
    monkeypatch.setattr(rules, "sha", lambda **k: "bbbb")

    class R:
        returncode, stdout, stderr = 0, "full", ""

    def run(cmd, **k):
        _w(mac_plan.private_path(mac_plan.plan_path("ABC1")), {"CP": []})
        return R()
    ok, note = hs.plan(b, "ABC1", runner=run, wait=0)
    assert ok and "rules moved since the head start (aaaa -> bbbb)" in note


def test_the_head_start_cost_is_on_the_phase_b_line(tmp_path, monkeypatch):
    b, _ = _case(tmp_path, monkeypatch)
    _ready(b, {"CP": ["1@1"]})
    _w(os.path.join(b, "headstart_done_ABC1.json"), {"ok": True, "note": "plan written (agent cost US$0.84)", "sha": hs._sha(hs._p(b, "plan", "ABC1"))})
    ok, note = hs.plan(b, "ABC1", runner=lambda *a, **k: (_ for _ in ()).throw(AssertionError("no agent run")))
    assert ok and note.endswith("(agent cost US$0.84)")



def test_an_out_of_credit_head_start_raises_the_alert_in_the_worker(tmp_path, monkeypatch):
    """egm r5: the head start runs in its own process; its out-of-credit answer reaches the worker's alert thread via the done note."""
    from autopilot_worker import agent, mac_plan

    b, _ = _case(tmp_path, monkeypatch)
    _ready(b, {"CP": ["1@1"]})
    _w(os.path.join(b, "headstart_done_ABC1.json"), {"ok": False, "note": "code 1: Credit balance is too low"})
    monkeypatch.setattr(mac_plan, "plan", lambda *a, **k: (False, "code 1: Credit balance is too low"))
    agent.BILLING_SEEN[0] = 0.0
    ok, note = hs.plan(b, "ABC1")
    assert not ok and agent.BILLING_SEEN[0] > 0 and "head start failed" in note


def test_at_most_two_head_starts_run_at_once(tmp_path, monkeypatch):
    """egm r16: a batch of many cases must not run many opus plans at once; the third is not started (Phase B plans in full)."""
    import subprocess
    import sys

    monkeypatch.setenv("WORKER_LOCK_DIR", str(tmp_path / "locks"))  # never the host's real live file
    assert hs._live_max() == 6  # the default since 2026-12-11 (owner "do all"); the cap itself is tested at 2 below
    monkeypatch.setenv("WORKER_HEADSTART_MAX", "2")

    kids = [subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"]) for _ in range(2)]
    try:
        it = iter(kids)
        started = []
        for plate in ("ABC1", "ABC2", "ABC3"):
            b, home = _case(tmp_path, monkeypatch)
            _w(os.path.join(b, "report", f"final_{plate}.json"), [{"n": 1, "name": "Rear Bumper"}])
            _w(str(home / "s2" / f"cat_{plate}.json"), {"cat": []})
            started.append(hs.start(b, plate, popen=lambda *a, **k: next(it)))
        assert started == [True, True, False]
        kids[0].kill()
        kids[0].wait()
        assert len(hs._live()) == 1  # a finished one frees its place
    finally:
        for k in kids:
            k.kill()
            k.wait()


def test_two_slots_ending_phase_a_together_do_not_both_take_the_last_place(tmp_path, monkeypatch):
    """egm-mac r3: the live-file check and write are one locked step, so 8 slots racing for 2 places start exactly 2."""
    import subprocess
    import sys
    import threading

    monkeypatch.setenv("WORKER_HEADSTART_MAX", "2")  # the race is the point here, not the size of the cap
    monkeypatch.setenv("WORKER_LOCK_DIR", str(tmp_path / "locks"))
    os.makedirs(tmp_path / "locks")
    kids = []
    lock = threading.Lock()
    real_live = hs._live

    def slow_live():  # widen the gap between read and write, as on a busy host
        got = real_live()
        import time
        time.sleep(0.05)
        return got

    monkeypatch.setattr(hs, "_live", slow_live)

    def popen(*a, **k):
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        with lock:
            kids.append(p)
        return p

    cases = []
    for i in range(8):
        b, home = _case(tmp_path, monkeypatch)
        b = str(tmp_path / f"case{i}")
        _w(os.path.join(b, "report", f"final_P{i}.json"), [{"n": 1, "name": "Rear Bumper"}])
        _w(str(home / "s2" / f"cat_P{i}.json"), {"cat": []})
        cases.append((b, f"P{i}"))
    res = []
    ts = [threading.Thread(target=lambda c=c: res.append(hs.start(c[0], c[1], popen=popen))) for c in cases]
    try:
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        assert res.count(True) == 2
    finally:
        for k in kids:
            k.kill()
            k.wait()


def test_a_head_start_not_waited_for_any_longer_is_ended(tmp_path, monkeypatch):
    """egm-mac r4: Phase B plans in full after its wait; the head start must not write its plan later (or into the next case)."""
    import subprocess
    import sys

    monkeypatch.setenv("WORKER_LOCK_DIR", str(tmp_path / "locks"))
    b, _ = _case(tmp_path, monkeypatch)
    kid = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], start_new_session=True)
    try:
        assert hs.start(b, "ABC1", popen=lambda *a, **k: kid)  # records kid's start time: stop() may end it

        class R:
            returncode, stdout, stderr = 0, "full", ""

        def run(cmd, **k):
            _w(mac_plan.private_path(mac_plan.plan_path("ABC1")), {"CP": []})
            return R()
        ok, note = hs.plan(b, "ABC1", runner=run, wait=0)
        assert ok and "did not finish" in note
        assert kid.wait(timeout=5) != 0
    finally:
        kid.kill()
        kid.wait()


def test_no_head_start_on_a_catalogue_older_than_this_phase_a(tmp_path, monkeypatch):
    """egm-mac r5: s2/cat_<P>.json is shared by plate; one an earlier case or the owner's run left must not be planned on."""
    monkeypatch.setenv("WORKER_LOCK_DIR", str(tmp_path / "locks"))
    b, home = _case(tmp_path, monkeypatch)
    cat = home / "s2" / "cat_ABC1.json"
    old = os.path.getmtime(os.path.join(b, "report", "final_ABC1.json")) - 3600
    os.utime(cat, (old, old))
    assert not hs.start(b, "ABC1", popen=lambda *a, **k: _P())


def test_a_head_start_plan_changed_after_it_was_written_is_not_used(tmp_path, monkeypatch):
    """egm-mac r6: every planner run can write s2/; Phase B uses the head-start plan only if it is the file that run wrote."""
    b, home = _case(tmp_path, monkeypatch)
    monkeypatch.setenv("WORKER_LOCK_DIR", str(tmp_path / "locks"))
    hs.start(b, "ABC1", popen=lambda *a, **k: _P())
    _w(hs._p(b, "plan", "ABC1"), {"CP": ["mine"]})
    _w(os.path.join(b, "headstart_done_ABC1.json"), {"ok": True, "note": "ok", "sha": hs._sha(hs._p(b, "plan", "ABC1"))})
    _w(hs._p(b, "plan", "ABC1"), {"CP": ["someone else's"]})

    class R:
        returncode, stdout, stderr = 0, "full", ""

    def run(cmd, **k):
        _w(mac_plan.private_path(mac_plan.plan_path("ABC1")), {"CP": []})
        return R()
    ok, note = hs.plan(b, "ABC1", runner=run, wait=0)
    assert ok and "changed after it was written" in note


def test_a_done_file_without_a_hash_is_not_trusted(tmp_path, monkeypatch):
    b, home = _case(tmp_path, monkeypatch)
    monkeypatch.setenv("WORKER_LOCK_DIR", str(tmp_path / "locks"))
    hs.start(b, "ABC1", popen=lambda *a, **k: _P())
    _w(hs._p(b, "plan", "ABC1"), {"CP": ["x"]})
    _w(os.path.join(b, "headstart_done_ABC1.json"), {"ok": True, "note": "ok"})

    class R:
        returncode, stdout, stderr = 0, "full", ""

    def run(cmd, **k):
        _w(mac_plan.private_path(mac_plan.plan_path("ABC1")), {"CP": []})
        return R()
    ok, note = hs.plan(b, "ABC1", runner=run, wait=0)
    assert ok and "changed after it was written" in note


def test_a_later_phase_a_whose_head_start_is_skipped_never_reuses_the_earlier_one(tmp_path, monkeypatch):
    """egm-mac r8: a second Phase A of the case (new files) skipped its head start: Phase B must plan in full, not reuse the old."""
    b, home = _case(tmp_path, monkeypatch)
    monkeypatch.setenv("WORKER_LOCK_DIR", str(tmp_path / "locks"))
    _ready(b, {"CP": ["old"]})
    os.remove(home / "s2" / "cat_ABC1.json")  # the second Phase A wrote no fresh catalogue: no head start this time
    assert not hs.start(b, "ABC1", popen=lambda *a, **k: _P())

    class R:
        returncode, stdout, stderr = 0, "full", ""

    asked = {}

    def run(cmd, **k):
        asked["p"] = cmd[cmd.index("-p") + 1]
        _w(mac_plan.private_path(mac_plan.plan_path("ABC1")), {"CP": []})
        return R()
    ok, note = hs.plan(b, "ABC1", runner=run, wait=0)
    assert ok and "IN FULL" in asked["p"] and "head-start plan used" not in note


def _touch_catalogue(tmp_path):
    import time

    t = time.time() + 2
    os.utime(tmp_path / "mrm-bot" / "s2" / "cat_ABC1.json", (t, t))


def test_the_end_of_phase_a_keeps_the_head_start_phase_a_started_mid_way(tmp_path, monkeypatch):
    """web WUH1984 2026-12-11 speed: phase_a.py starts the head start right after the catalogue; the worker's start() at the end of
    the same Phase A keeps it (same names, rules, catalogue) instead of ending it and planning again from zero."""
    import subprocess
    import sys

    monkeypatch.setenv("WORKER_LOCK_DIR", str(tmp_path / "locks"))
    b, _ = _case(tmp_path, monkeypatch)
    early = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], start_new_session=True)
    try:
        assert hs.start(b, "ABC1", popen=lambda *a, **k: early)
        started = []
        assert hs.start(b, "ABC1", popen=lambda *a, **k: started.append(1) or _P())
        assert started == [] and early.poll() is None  # not restarted, still planning
        assert json.load(open(hs._p(b, "pid", "ABC1")))["pid"] == early.pid
        _w(os.path.join(b, "report", "final_ABC1.json"), [{"n": 1, "name": "Front Bumper"}])  # other names: a new head start
        _touch_catalogue(tmp_path)  # (with its own catalogue, written after the names)
        assert hs.start(b, "ABC1", popen=lambda *a, **k: started.append(1) or _P()) and started == [1]
    finally:
        early.kill()
        early.wait()


def test_a_later_phase_a_ends_the_earlier_head_start_still_planning(tmp_path, monkeypatch):
    """egm-mac r9: a second Phase A of the case (new files) must not leave the first head start planning on old names."""
    import subprocess
    import sys

    monkeypatch.setenv("WORKER_LOCK_DIR", str(tmp_path / "locks"))
    b, _ = _case(tmp_path, monkeypatch)
    old = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], start_new_session=True)
    try:
        assert hs.start(b, "ABC1", popen=lambda *a, **k: old)
        _touch_catalogue(tmp_path)  # the second Phase A wrote its own catalogue (step 12)
        assert hs.start(b, "ABC1", popen=lambda *a, **k: _P())  # the new head start runs, the old one is ended
        assert old.poll() is not None or old.wait(timeout=5) != 0
        assert json.load(open(hs._p(b, "pid", "ABC1")))["pid"] == _P.pid
    finally:
        old.kill()
        old.wait()


def test_a_skipped_later_head_start_still_ends_the_earlier_one(tmp_path, monkeypatch):
    """egm-mac r10: also when the second head start is skipped (stale catalogue), and when Phase B plans with no snapshot."""
    import subprocess
    import sys

    monkeypatch.setenv("WORKER_LOCK_DIR", str(tmp_path / "locks"))
    b, home = _case(tmp_path, monkeypatch)
    old = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], start_new_session=True)
    try:
        assert hs.start(b, "ABC1", popen=lambda *a, **k: old)
        os.remove(home / "s2" / "cat_ABC1.json")  # the second Phase A wrote no fresh catalogue
        assert not hs.start(b, "ABC1", popen=lambda *a, **k: _P())
        old.wait(timeout=5)  # a 30 s sleep that ends within 5 s was killed (TimeoutExpired otherwise)
    finally:
        old.kill()
        old.wait()


def test_phase_b_with_no_snapshot_ends_a_running_head_start(tmp_path, monkeypatch):
    import subprocess
    import sys

    monkeypatch.setenv("WORKER_LOCK_DIR", str(tmp_path / "locks"))
    b, _ = _case(tmp_path, monkeypatch)
    old = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], start_new_session=True)
    try:
        assert hs.start(b, "ABC1", popen=lambda *a, **k: old)
        os.remove(hs._p(b, "snap", "ABC1"))

        class R:
            returncode, stdout, stderr = 0, "full", ""

        def run(cmd, **k):
            _w(mac_plan.private_path(mac_plan.plan_path("ABC1")), {"CP": []})
            return R()
        ok, _ = hs.plan(b, "ABC1", runner=run, wait=0)
        assert ok
        old.wait(timeout=5)  # killed (TimeoutExpired otherwise)
    finally:
        old.kill()
        old.wait()
