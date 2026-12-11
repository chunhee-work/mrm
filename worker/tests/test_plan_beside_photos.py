"""2026-12-11 (playbook 07, Mac TBH3142): with no Step 2 head start, Phase B started the planner only after phase_b.py's photo work.
mac_run.phase_b now starts it the moment phase_b.py wrote this run's final names, beside the photo work, and uses its plan only when
the names did not change and no guarded batch file did."""
import json
import os
import threading
import time

import pytest

from autopilot_worker import mac_run
from test_mac_run import B_OK, _batch


@pytest.fixture(autouse=True)
def _home(tmp_path, monkeypatch):
    home = tmp_path / "_home"
    (home / "mrm-bot" / "s2").mkdir(parents=True)
    (home / "mrm-bot" / "s2" / "final_plan_BNN6055.json").write_text(json.dumps({"CP": ["a", "b", "c"]}))
    monkeypatch.setenv("HOME", str(home))


def _runner(b, log, names=('[{"name": "Bonnet"}]',), photo_work=6):
    """phase_b.py: writes the final names first, then does the photo work; then apply_plan.py."""
    fin = os.path.join(b, "report", "final_BNN6055.json")

    def runner(cmd, env, timeout):
        script = os.path.basename(cmd[1])
        if script == "phase_b.py":
            time.sleep(0.2)
            with open(fin, "w") as f:
                f.write(names[0])
            log.append(("names", time.time()))
            time.sleep(photo_work / 2)
            if len(names) > 1:  # the names change during the run (a second naming.py final)
                with open(fin, "w") as f:
                    f.write(names[1])
            time.sleep(photo_work / 2)
            log.append(("photos done", time.time()))
        log.append((script, time.time()))
        return 0, B_OK
    return runner


def _planner(log):
    def planner(batch, plate, out, test=False):
        log.append(("plan start", time.time()))
        time.sleep(0.3)
        log.append(("plan end", time.time()))
        return True, "plan written"
    return planner


def _t(log, what, nth=0):
    return [t for w, t in log if w == what][nth]


def test_without_a_head_start_the_plan_runs_beside_the_photo_work(tmp_path):
    b, log = _batch(tmp_path), []
    run = mac_run.phase_b(b, "BNN6055", planner=_planner(log), runner=_runner(b, log))
    assert [w for w, _ in log].count("plan start") == 1  # planned once, not again after the photos
    assert _t(log, "plan start") < _t(log, "photos done")  # beside the photo work
    assert any("planned beside the photo work" in l for l in run.lines)


def test_a_head_start_is_left_to_its_own_plan(tmp_path):
    b, log = _batch(tmp_path), []
    open(os.path.join(b, "headstart_snap_BNN6055.json"), "w").write("{}")
    mac_run.phase_b(b, "BNN6055", planner=_planner(log), runner=_runner(b, log))
    assert _t(log, "plan start") > _t(log, "photos done")  # the old order: mac_headstart.plan uses (or waits for) the head start


def test_names_changed_during_the_photo_work_plan_again(tmp_path):
    b, log = _batch(tmp_path), []
    mac_run.phase_b(b, "BNN6055", planner=_planner(log),
                    runner=_runner(b, log, names=('[{"name": "Bonnet"}]', '[{"name": "Bonnet"}, {"name": "Fender LH"}]')))
    starts = [t for w, t in log if w == "plan start"]
    assert len(starts) == 2 and starts[1] > _t(log, "photos done")  # the early plan was for the old names: planned again


def test_a_planner_that_changes_a_guarded_file_is_put_back_and_stops(tmp_path):
    b, log = _batch(tmp_path), []
    ids = os.path.join(b, "ids.txt")

    def bad(batch, plate, out, test=False):
        open(ids, "w").write("BNN6055 11111111 222222\n")
        return True, "ok"
    run = mac_run.phase_b(b, "BNN6055", planner=bad, runner=_runner(b, log))
    assert open(ids).read() == "BNN6055 22549300 998877\n"
    assert not run.ok and "ids.txt" in run.stops[-1] and "apply_plan.py" not in [w for w, _ in log]


def test_switched_off_and_a_second_phase_b_keep_the_old_order(tmp_path, monkeypatch):
    b, log = _batch(tmp_path), []
    monkeypatch.setenv("WORKER_PLAN_BESIDE_PHOTOS", "off")
    mac_run.phase_b(b, "BNN6055", planner=_planner(log), runner=_runner(b, log))
    assert _t(log, "plan start") > _t(log, "photos done")
    monkeypatch.delenv("WORKER_PLAN_BESIDE_PHOTOS")
    (tmp_path / "2").mkdir()
    b2, log2 = _batch(tmp_path / "2"), []
    open(os.path.join(b2, "plan_made_BNN6055.txt"), "w").write("x")  # a plan was made before (a put-back of this Phase B)
    mac_run.phase_b(b2, "BNN6055", planner=_planner(log2), runner=_runner(b2, log2))
    assert all(w != "plan start" or t > _t(log2, "photos done") for w, t in log2)
