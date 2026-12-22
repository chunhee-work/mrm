"""2026-12-11 (playbook 07, Mac TBH3142): with no Step 2 head start, Phase B started the planner only after phase_b.py's photo work.
mac_run.phase_b now starts it beside the photo work, the moment phase_b.py says that everything the planner reads is written
(db/names_ready_<PLATE>), and uses its plan only when the names did not change and no guarded batch file did."""
import json
import os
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


def _runner(b, log, names=('[{"name": "Bonnet"}]',), photo_work=2, marker=True):
    """phase_b.py: writes the final names, then the draft and its marker, then does the photo work; then apply_plan.py."""
    fin = os.path.join(b, "report", "final_BNN6055.json")
    os.makedirs(os.path.join(b, "db"), exist_ok=True)

    def runner(cmd, env, timeout):
        script = os.path.basename(cmd[1])
        if script == "phase_b.py":
            time.sleep(0.2)
            with open(fin, "w") as f:
                f.write(names[0])
            time.sleep(0.7)   # the photo plan and the Step 2 draft: longer than the worker's look every 0.5 s
            log.append(("draft", time.time()))
            if marker:
                open(os.path.join(b, "db", "names_ready_BNN6055"), "w").write("1")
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


def test_a_planner_that_changes_a_guarded_file_is_put_back_and_the_plan_is_made_again(tmp_path):
    b, log = _batch(tmp_path), []
    ids = os.path.join(b, "ids.txt")
    good = _planner(log)

    def bad_first(batch, plate, out, test=False):
        if not [w for w, _ in log if w == "plan start"]:
            open(ids, "w").write("BNN6055 11111111 222222\n")
        return good(batch, plate, out)
    run = mac_run.phase_b(b, "BNN6055", planner=bad_first, runner=_runner(b, log))
    assert open(ids).read() == "BNN6055 22549300 998877\n"
    starts = [t for w, t in log if w == "plan start"]
    assert len(starts) == 2 and starts[0] < _t(log, "photos done") < starts[1]   # its plan is not used: made again after the photos
    assert run.ok and any("made again" in l and "ids.txt" in l for l in run.lines) and "apply_plan.py" in [w for w, _ in log]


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


def test_the_plan_beside_the_photos_waits_for_everything_the_planner_reads(tmp_path):
    # review 2026-12-18: the planner started before phase_b.py's own draft step, so its DRAFT came from the model's names
    b, log = _batch(tmp_path), []
    os.makedirs(os.path.join(b, "db"))
    old = os.path.join(b, "db", "names_ready_BNN6055")
    open(old, "w").write("1")
    os.utime(old, (time.time() - 60,) * 2)   # a marker an earlier run left says nothing about this one
    run = mac_run.phase_b(b, "BNN6055", planner=_planner(log), runner=_runner(b, log))
    assert _t(log, "draft") < _t(log, "plan start") < _t(log, "photos done")
    assert any("planned beside the photo work" in l for l in run.lines)
    # no marker (no plan of photos, a name still open): nothing is planned beside the photos, the plan runs in the normal order
    (tmp_path / "2").mkdir()
    b2, log2 = _batch(tmp_path / "2"), []
    run2 = mac_run.phase_b(b2, "BNN6055", planner=_planner(log2), runner=_runner(b2, log2, marker=False))
    assert [w for w, _ in log2].count("plan start") == 1 and _t(log2, "plan start") > _t(log2, "photos done")
    assert not any("planned beside" in l for l in run2.lines)


def test_a_planner_killed_by_a_worker_stop_is_a_cut_off_run_not_a_stop_for_a_person(tmp_path, monkeypatch):
    b, log = _batch(tmp_path), []
    open(os.path.join(b, "headstart_snap_BNN6055.json"), "w").write("{}")

    def killed(batch, plate, out, test=False):
        monkeypatch.setattr(mac_run, "STOPPING", True)
        return False, "the worker is stopping"
    run = mac_run.phase_b(b, "BNN6055", planner=killed, runner=_runner(b, log, photo_work=0.2))
    assert run.code < 0 and "plan not written" in run.stops[-1]
    monkeypatch.setattr(mac_run, "STOPPING", False)
    run = mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (False, "no"), runner=_runner(b, log, photo_work=0.2))
    assert run.code == 0  # a plain planner failure stays a stop
